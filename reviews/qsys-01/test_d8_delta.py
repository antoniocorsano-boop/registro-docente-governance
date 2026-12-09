"""D8: strictly local synthetic fixtures, no operational authority or release."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import composed_lab as lab
import mutation_probe as probe
import test_composed_lab as prior
import test_d7_delta as d7

class D8Delta(unittest.TestCase):
    def test_duplicate_authority_keys_fail_closed(self):
        c,m,d=prior.Successor().setup_fixture()
        good=json.loads((lab.D/'chain-authority.json').read_bytes())
        raw=json.dumps(good).encode()
        for first in ('wrong',good['kind']):
            value=b'{"kind":'+json.dumps(first).encode()+b','+raw[1:]
            with self.subTest(first=first),tempfile.TemporaryDirectory() as tmp:
                (Path(tmp)/'chain-authority.json').write_bytes(value)
                with patch.object(lab,'D',Path(tmp)):
                    r=lab.composed_successor(prior.REPO,c,m,d,prior.ENV)
                self.assertEqual(r['comparison'],'HOLD');self.assertEqual(r['reason'],'successor authority unavailable')
                self.assertEqual(r['qualification'],'HOLD');self.assertEqual(r['admission'],'HOLD');self.assertIs(r['release_authorized'],False)
    def test_d7_fixtures_pass_on_crlf_checkout(self):
        raw=(prior.D/'dependency-recomputed.json').read_bytes().replace(b'\r\n',b'\n')
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'dependency-recomputed.json').write_bytes(raw.replace(b'\n',b'\r\n'))
            with patch.object(prior,'D',Path(tmp)):
                d7.D7Delta('test_report_git_crlf_checkout').test_report_git_crlf_checkout()
                d7.D7Delta('test_report_content_and_mixed_endings_rejected').test_report_content_and_mixed_endings_rejected()
    def test_async_selector_local_causal_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'composed_lab.py').write_text('def guard():\n    return True\n')
            (root/'test_async.py').write_text('import unittest\nfrom composed_lab import guard\nclass T(unittest.IsolatedAsyncioTestCase):\n    async def test_guard(self):\n        self.assertTrue(guard())\n')
            self.assertEqual(probe.run_probe(root,[('async','return True','test_async.T.test_guard')]),['async'])
    def test_duplicate_nested_parser_rejected(self):
        # The authority schema has no nested objects; ensure the strict parser
        # does not silently collapse duplicate names at any object depth.
        with self.assertRaises(ValueError):
            lab.strict_authority_json('{"outer":{"x":1,"x":2}}')
