import subprocess
import unittest

from build import ROOT, calculate, read_batch


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.batch = read_batch(ROOT/'exports')

    def test_replay_and_missing_usage(self):
        rows = calculate(self.batch)
        self.assertEqual(rows, calculate(self.batch))
        week = [r for r in rows if r['day'] >= '2025-09-08']
        self.assertEqual(sum(r['cents'] for r in week), 68380)
        unknown = [r for r in week if r['team'] is None]
        self.assertEqual(sum(r['cents'] for r in unknown), 4930)
        self.assertTrue(all(r['input_tokens'] is None for r in unknown))

    def test_duplicate(self):
        charges = self.batch['charges']
        charges.append(charges[0])
        with self.assertRaises(subprocess.CalledProcessError):
            calculate(self.batch)

    def test_wrong_amount(self):
        self.batch['charges'][0]['cents'] += 1
        with self.assertRaises(subprocess.CalledProcessError):
            calculate(self.batch)
