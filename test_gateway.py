import tempfile
import unittest
from pathlib import Path

from gateway import Gateway


class GatewayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.gateway = Gateway(self.home)
        self.admin = self.gateway.admin
        status, self.key = self.gateway.request('/api/issue', self.admin, {
            'team': 'Search', 'engineer': 'Alex', 'environment': 'Development'})
        self.assertEqual(status, 201)

    def test_permissions_rotation_and_history(self):
        token = self.key['token']
        for path in ('state', 'issue', 'rotate', 'revoke'):
            self.assertEqual(self.gateway.request('/api/'+path, token, {})[0], 403)
        invoke = {'task': 'search', 'team': 'Forged'}
        self.assertEqual(self.gateway.request('/api/invoke', token, invoke)[0], 200)
        _, new = self.gateway.request('/api/rotate', self.admin, {'id': self.key['id']})
        self.assertEqual(self.gateway.request('/api/invoke', token, invoke)[0], 401)
        self.assertEqual(self.gateway.request('/api/invoke', new['token'], invoke)[0], 200)
        self.gateway.request('/api/revoke', self.admin, {'id': new['id']})
        restarted = Gateway(self.home)
        self.assertEqual(restarted.request('/api/invoke', new['token'], invoke)[0], 401)
        _, data = restarted.request('/api/state', self.admin, {})
        self.assertEqual([k['team'] for k in data['keys']], ['Search', 'Search'])
        self.assertEqual([c['key_id'] for c in data['calls']], [new['id'], self.key['id']])
        self.assertEqual(sum(c['cents'] for c in data['calls']), 28)
        for value in (token, new['token'], self.gateway.vault.read_text(), self.admin):
            self.assertNotIn(value.encode(), self.gateway.database.read_bytes())

    def test_provider_failure_has_unknown_charge(self):
        self.gateway.vault.write_text('wrong')
        status, _ = self.gateway.request('/api/invoke', self.key['token'], {'task': 'search'})
        self.assertEqual(status, 502)
        _, data = self.gateway.request('/api/state', self.admin, {})
        self.assertEqual(data['calls'][0]['status'], 'failed')
        self.assertIsNone(data['calls'][0]['cents'])
