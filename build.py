"""Validate a full export in PostgreSQL and publish a portable report."""
import base64
import csv
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_batch(folder):
    with (folder/'cloud.csv').open() as stream:
        charges = [dict(day=r['day'], channel=r['channel'], model=r['model'],
                        resource=r['resource'], cents=int(r['usd_cents']),
                        source='cloud.csv', line=i)
                   for i, r in enumerate(csv.DictReader(stream), 2)]
    for i, line in enumerate((folder/'direct.jsonl').read_text().splitlines(), 1):
        r = json.loads(line)
        if type(r['cents']) is not int:
            raise ValueError(f'Expected integer cents on line {i}')
        charges.append(dict(day=r['date'], channel=r['vendor'], model=r['model'],
                            resource=r['project'], cents=r['cents'], source='direct.jsonl', line=i))
    with (folder/'usage.csv').open() as stream:
        usage = [dict(r, input_tokens=int(r['input_tokens'])) for r in csv.DictReader(stream)]
    return dict(charges=charges, usage=usage, owners=json.loads((folder/'owners.json').read_text()),
                controls=json.loads((folder/'controls.json').read_text()))


def calculate(batch):
    data = json.dumps(batch, sort_keys=True).encode()
    revision = hashlib.sha256(data).hexdigest()
    sql = (ROOT/'report.sql').read_text()
    script = f"\\set payload {base64.b64encode(data).decode()}\n\\set revision {revision}\n{sql}"
    result = subprocess.run(
        ['docker','compose','exec','-T','db','psql','-XqAt','-U','postgres','-v','ON_ERROR_STOP=1'],
        cwd=ROOT, input=script, text=True, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout)


if __name__ == '__main__':
    rows = calculate(read_batch(ROOT/'exports'))
    tmp = ROOT/'report.js.tmp'
    tmp.write_text('const facts = '+json.dumps(rows, indent=2)+';\n')
    tmp.replace(ROOT/'report.js')
