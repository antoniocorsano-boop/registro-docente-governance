"""D7 causal checks on synthetic fixtures only; no operational authorities."""
import copy,json,os,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import composed_lab as lab
import test_composed_lab as prior
import mutation_probe as probe

class D7Delta(unittest.TestCase):
    def test_report_git_crlf_checkout(self):
        raw=(prior.D/'dependency-recomputed.json').read_bytes().replace(b'\r\n',b'\n')
        original=prior.Closure().load_report()
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp); report=repo/'dependency-recomputed.json'
            def git(*args):
                return subprocess.run(['git','-C',tmp,*args],check=True,capture_output=True)
            git('init','-q');git('config','core.autocrlf','false')
            report.write_bytes(raw);git('add',report.name)
            git('config','core.autocrlf','true');report.unlink();git('checkout-index','-f','--',report.name)
            self.assertEqual(report.read_bytes(),raw.replace(b'\n',b'\r\n'))
            self.assertNotEqual(report.read_bytes(),raw)
            with patch.object(prior,'D',repo):
                self.assertEqual(prior.Closure().load_report(),original)
    def test_report_content_and_mixed_endings_rejected(self):
        raw=(prior.D/'dependency-recomputed.json').read_bytes().replace(b'\r\n',b'\n');crlf=raw.replace(b'\n',b'\r\n')
        variants={'mixed':crlf.replace(b'\r\n',b'\n',1),'bare_cr':raw.replace(b'\n',b'\r',1),'changed_crlf':crlf.replace(b'5.8.3',b'5.8.4',1),'extra_newline':crlf+b'\r\n'}
        for name,value in variants.items():
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                self.assertNotEqual(value,raw)
                (Path(tmp)/'dependency-recomputed.json').write_bytes(value)
                with patch.object(prior,'D',Path(tmp)),self.assertRaisesRegex(AssertionError,'bounded static report integrity'):
                    prior.Closure().load_report()
    def test_unknown_selectors_before_any_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'composed_lab.py').write_text('pass\n');(root/'test_local.py').write_text('import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n')
            good=('first','pass','test_local.T.test_ok')
            for method in ('missing.T.test_ok','test_local.Missing.test_ok','test_local.T.test_missing'):
                with self.subTest(method=method),patch.object(probe.subprocess,'run') as run:
                    # Even the preceding valid check must not start a child.
                    with self.assertRaisesRegex(ValueError,'unknown test selector'):
                        probe.run_probe(root,[good,('second','pass',method)])
                    run.assert_not_called()
    def test_authority_invalid_values_uniform_hold(self):
        c,m,d=prior.Successor().setup_fixture();good=json.loads((lab.D/'chain-authority.json').read_bytes())
        cases={'oversized_integer':b'{"n":'+b'9'*10000+b'}','invalid_utf8':b'{"kind":"\xff"}','invalid_structure':b'[]','null':b'null','wrong_kind':json.dumps(dict(good,kind='wrong')).encode(),'wrong_digest':json.dumps(dict(good,policy_digest='0'*64)).encode(),'wrong_type':json.dumps(dict(good,record_digests=0)).encode(),'unexpected_key':json.dumps(dict(good,extra=True)).encode()}
        for name,raw in cases.items():
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                (Path(tmp)/'chain-authority.json').write_bytes(raw)
                with patch.object(lab,'D',Path(tmp)):
                    r=lab.composed_successor(prior.REPO,c,m,d,prior.ENV)
                self.assertEqual(r['comparison'],'HOLD');self.assertEqual(r['reason'],'successor authority unavailable');self.assertEqual(r['qualification'],'HOLD');self.assertEqual(r['admission'],'HOLD');self.assertIs(r['release_authorized'],False)
    def test_valid_authority_still_synthetic(self):
        c,m,d=prior.Successor().setup_fixture();r=lab.composed_successor(prior.REPO,c,m,d,prior.ENV)
        self.assertEqual(r['comparison'],'PASS_SYNTHETIC');self.assertEqual(r['admission'],'HOLD');self.assertIs(r['release_authorized'],False)
