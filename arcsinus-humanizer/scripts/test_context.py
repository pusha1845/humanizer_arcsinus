#!/usr/bin/env python3
"""Offline structural tests. Does not invoke Codex or evaluate writing quality."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/build_writer_context.py'

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.i = 0

    def tearDown(self):
        self.temp.cleanup()

    def run_context(self, *args, ok=True):
        self.i += 1
        out = self.root / f'run-{self.i}.md'
        p = subprocess.run([sys.executable, str(SCRIPT), '--out', str(out), *map(str, args)],
                           capture_output=True, text=True)
        if not ok:
            self.assertNotEqual(p.returncode, 0, p.stdout)
            self.assertFalse(out.exists())
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        data = out.read_bytes()
        manifest = json.loads(out.with_suffix('.manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['context_sha256'], hashlib.sha256(data).hexdigest())
        self.assertFalse(manifest['reading_verified'])
        return data.decode('utf-8'), manifest

    def test_all_genres(self):
        for genre in ('services', 'expertise', 'internal', 'client', 'mixed'):
            with self.subTest(genre=genre):
                body, m = self.run_context('--genre', genre)
                self.assertEqual([c['name'] for c in m['collections']], ['narrative', 'language'])
                self.assertIn((ROOT/'assets/narrative-corpus.md').read_text().strip(), body)
                self.assertIn((ROOT/'assets/language-corpus.md').read_text().strip(), body)
                self.assertGreaterEqual(len({x['publisher'] for x in m['reference_links']}), 5)
                self.assertTrue(all(x['status'] == 'link_only_not_yet_read' for x in m['reference_links']))
                self.assertNotIn('AGIMA', body.upper())
                self.assertNotIn('Первый цикл чтения', body)

    def test_ablation(self):
        for mode, expected in (('none', []), ('narrative', ['narrative']), ('language', ['language']), ('both', ['narrative', 'language'])):
            body, m = self.run_context('--mode', mode, '--reference-mode', 'none')
            self.assertEqual([x['name'] for x in m['collections']], expected)
            self.assertEqual(m['reference_links'], [])
            self.assertEqual('## N01.' in body, 'narrative' in expected)
            self.assertEqual('## L01.' in body, 'language' in expected)

    def test_deterministic(self):
        a, ma = self.run_context('--genre', 'mixed')
        b, mb = self.run_context('--genre', 'mixed')
        self.assertEqual(a, b)
        self.assertEqual(ma, mb)

    def test_reject_excluded_or_unavailable(self):
        for ident in ('A07', 'B05', 'A09', 'E06', 'UNKNOWN', 'E07,E07'):
            self.run_context('--ids', ident, ok=False)
        self.run_context('--reference-mode', 'none', '--ids', 'E07', ok=False)

    def test_local_original(self):
        content = 'Synthetic test fixture, not an actual article.\n'
        (self.root / 'fixture.md').write_text(content, encoding='utf-8')
        cfg = self.root / 'originals.json'
        item = {'id': 'E06', 'path': 'fixture.md', 'authorized': True, 'complete': True,
                'permission_basis': 'Synthetic fixture for testing, no external text.'}
        cfg.write_text(json.dumps([item]), encoding='utf-8')
        body, m = self.run_context('--ids', 'E06', '--originals', cfg)
        self.assertIn(content.strip(), body)
        self.assertEqual(m['local_originals'][0]['id'], 'E06')
        self.assertEqual(m['reference_links'][0]['status'], 'local_provided_not_yet_read')
        item['authorized'] = False
        cfg.write_text(json.dumps([item]), encoding='utf-8')
        self.run_context('--originals', cfg, ok=False)
        item['authorized'] = True
        item['sha256'] = 'bad'
        cfg.write_text(json.dumps([item]), encoding='utf-8')
        self.run_context('--originals', cfg, ok=False)

if __name__ == '__main__':
    unittest.main(verbosity=2)
