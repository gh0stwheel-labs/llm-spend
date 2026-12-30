"""Single-operator local gateway. Run with python3 gateway.py."""
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = {'index.html', 'managed.html', 'style.css', 'managed.js', 'dashboard.js', 'report.js'}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def secret(path, create=True):
    if create and not path.exists():
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(secrets.token_urlsafe(32))
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise PermissionError('Expected a private credential file')
    value = path.read_text().strip()
    if not value:
        raise ValueError('Empty credential')
    return value


class MockProvider:
    def __init__(self, credential):
        self.expected = digest(credential)

    def invoke(self, credential, task):
        if not secrets.compare_digest(digest(credential), self.expected):
            raise PermissionError
        # Fixed test vectors from a fictional metered service.
        return {
            'search': ('Found three matching documents.', 1200, 80, 14),
            'summary': ('Summary ready for review.', 3200, 240, 38)
        }[task]


class Gateway:
    def __init__(self, home):
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if home.is_symlink() or home.stat().st_mode & 0o077:
            raise PermissionError('Expected a private state directory')
        self.vault = home/'mock.credential'
        self.provider = MockProvider(secret(self.vault))
        self.admin = secret(home/'admin.token')
        self.database = home/'ledger.sqlite'
        with closing(sqlite3.connect(self.database)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS keys (
                    id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL,
                    team TEXT NOT NULL, engineer TEXT, project TEXT,
                    environment TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS calls (
                    id TEXT PRIMARY KEY, key_id TEXT NOT NULL REFERENCES keys(id),
                    created TEXT DEFAULT CURRENT_TIMESTAMP, task TEXT NOT NULL,
                    input_tokens INTEGER, output_tokens INTEGER, cents INTEGER,
                    status TEXT NOT NULL
                );
            """)

    def request(self, route, token, body):
        if route != '/api/invoke' and not secrets.compare_digest(digest(token), digest(self.admin)):
            return 403, {'error': 'Enter the operator token from your terminal.'}
        with closing(sqlite3.connect(self.database)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys = ON')
            if route == '/api/state':
                keys = db.execute('SELECT id,team,engineer,project,environment,active FROM keys ORDER BY rowid DESC')
                calls = db.execute('SELECT * FROM calls ORDER BY rowid DESC')
                return 200, {'keys': list(map(dict, keys)), 'calls': list(map(dict, calls))}
            if route == '/api/invoke':
                key = db.execute('SELECT id FROM keys WHERE fingerprint=? AND active=1',
                                 (digest(token),)).fetchone()
                if not key:
                    return 401, {'error': 'Unknown or revoked key.'}
                task = body.get('task')
                if task not in ('search', 'summary'):
                    return 400, {'error': 'Unknown task.'}
                call_id = 'inv_' + secrets.token_hex(8)
                db.execute("INSERT INTO calls(id,key_id,task,status) VALUES(?,?,?,'pending')",
                           (call_id, key['id'], task))
                db.commit()
                try:
                    reply, incoming, outgoing, cents = self.provider.invoke(secret(self.vault, create=False), task)
                except (OSError, ValueError):
                    db.execute("UPDATE calls SET status='failed' WHERE id=?", (call_id,))
                    return 502, {'error': 'Provider credential unavailable or rejected.'}
                db.execute("""UPDATE calls SET input_tokens=?,output_tokens=?,cents=?,
                              status='success' WHERE id=?""", (incoming, outgoing, cents, call_id))
                return 200, {'id': call_id, 'reply': reply}
            if route in ('/api/revoke', '/api/rotate'):
                key_id = body.get('id')
                if not isinstance(key_id, str):
                    return 400, {'error': 'Missing key ID.'}
                row = db.execute('UPDATE keys SET active=0 WHERE id=? AND active=1 RETURNING *',
                                 (key_id,)).fetchone()
                if not row:
                    return 404, {'error': 'Active key not found.'}
                if route == '/api/revoke':
                    return 200, {}
                body = dict(row)
            elif route != '/api/issue':
                return 404, {'error': 'Unknown operation.'}
            fields = ['team', 'engineer', 'project', 'environment']
            values = [body.get(f) for f in fields]
            if (any(v is not None and (not isinstance(v, str) or len(v) > 64 or
                                       not v.isprintable() or not v.strip()) for v in values)
                    or not values[0] or values[3] not in ('Development', 'Production')):
                return 400, {'error': 'Invalid key scope.'}
            key_id = 'key_' + secrets.token_hex(5)
            bearer = 'mb_' + secrets.token_urlsafe(32)
            db.execute('INSERT INTO keys VALUES(?,?,?,?,?,?,1)', (key_id, digest(bearer), *values))
            return 201, {'id': key_id, 'token': bearer}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, data, mime='application/json'):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        name = self.path.lstrip('/') or 'index.html'
        if name not in STATIC:
            return self.send(404, {})
        mime = {'html':'text/html', 'css':'text/css', 'js':'text/javascript'}[name.split('.')[-1]]
        content = (ROOT/name).read_bytes().replace(b'data-mode="sandbox"', b'data-mode="server"')
        self.send(200, content, mime + '; charset=utf-8')

    def do_POST(self):
        host = f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host') != host or self.headers.get('Origin', 'http://'+host) != 'http://'+host:
            return self.send(403, {})
        auth = self.headers.get('Authorization', '')
        if not auth.startswith('Bearer '):
            return self.send(401, {'error': 'Bearer token required.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 4096 or self.headers.get_content_type() != 'application/json':
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.send(400, {'error': 'Expected a small JSON object.'})
        self.send(*self.server.gateway.request(self.path, auth[7:], body))


if __name__ == '__main__':
    os.umask(0o077)
    with HTTPServer(('127.0.0.1', 8787), Handler) as server:
        server.gateway = Gateway(Path.home()/'.meterbook')
        print('http://127.0.0.1:8787/managed.html')
        print('Operator token:', server.gateway.admin)
        server.serve_forever()
