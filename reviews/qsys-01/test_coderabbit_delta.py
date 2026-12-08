"""D4 regression checks; all authority and observations in mock paths are synthetic."""
import contextlib,copy,hashlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import composed_lab as lab
import test_composed_lab as prior
import mutation_probe as probe
class RabbitDelta(unittest.TestCase):
    def hold(self,result,reason):
        self.assertEqual(result['comparison'],'HOLD',result);self.assertEqual(result['reason'],reason,result)
        self.assertEqual(result['qualification'],'HOLD');self.assertEqual(result['admission'],'HOLD');self.assertIs(result['release_authorized'],False)
    def test_missing_and_unreadable_authority(self):
        c,m,d=prior.Successor().setup_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(lab,'D',Path(tmp)):
                self.hold(lab.composed_successor(prior.REPO,c,m,d,prior.ENV),'successor authority unavailable')
            (Path(tmp)/'chain-authority.json').mkdir()
            with patch.object(lab,'D',Path(tmp)):
                self.hold(lab.composed_successor(prior.REPO,c,m,d,prior.ENV),'successor authority unavailable')
    def test_version_name_matching_observation(self):
        for invalid in (None,'',123):
            with self.subTest(value=invalid):
                c,m,d=prior.Successor().setup_fixture();rec=c['records'][-1];rec['manifest']['versionName']=rec['observation']['versionName']=invalid
                m['policy']='QSYS-SYNTHETIC-'+lab.p.digest(rec['manifest'])
                auth={'kind':'SYNTHETIC_SUCCESSOR_FIXTURE_ONLY','policy_digest':lab.p.digest(lab.POLICY),'anchor_manifest_digest':lab.p.digest(c['anchor']['manifest']),'record_digests':[lab.p.digest(r) for r in c['records']]}
                orig=lab.p.observe
                def observe(repo,head,base,paths):
                    if head==rec['manifest']['head']:return copy.deepcopy(rec['observation'])
                    return orig(repo,head,base,paths)
                with tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp)/'chain-authority.json').write_text(json.dumps(auth))
                    with patch.object(lab,'D',Path(tmp)),patch.object(lab.p,'observe',side_effect=observe):
                        result=lab.composed_successor(prior.REPO,c,m,d,prior.ENV)
                self.hold(result,'version name')
    def test_partial_or_wrong_dependency_report(self):
        doc=json.loads((prior.D/'dependency-recomputed.json').read_text())
        for variant in ('partial','duplicate','base','lab','typescript','all_unchanged'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as tmp:
                x=copy.deepcopy(doc)
                if variant=='partial':x['reports']=x['reports'][-1:]
                elif variant=='duplicate':x['reports'][0]=copy.deepcopy(x['reports'][1])
                elif variant=='all_unchanged':
                    for row in x['reports']:row['changed']=[]
                else:x[variant]='wrong'
                raw=json.dumps(x).encode('utf-8')
                (Path(tmp)/'dependency-recomputed.json').write_bytes(raw)
                reason={'partial':'report count','duplicate':'report entries','base':'report metadata','lab':'report metadata','typescript':'report metadata','all_unchanged':'report changed classification'}[variant]
                # Rebind only the isolated test digest: exercise each semantic
                # guard independently of the real pinned-byte integrity check.
                with patch.object(prior,'D',Path(tmp)),patch.object(prior,'STATIC_REPORT_SHA256',hashlib.sha256(raw).hexdigest()):
                    with self.assertRaisesRegex(AssertionError,reason):prior.Closure().load_report()
    def test_probe_rejects_bad_baseline_and_isolates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'composed_lab.py';source.write_text('def guard():\n    raise ValueError("blocked")\n')
            test=root/'test_probe_fixture.py'
            test.write_text('import unittest,composed_lab\nfrom pathlib import Path\nclass T(unittest.TestCase):\n    def test_guard(self):\n        Path("child-marker").write_text("x")\n        self.assertTrue(False)\n')
            check=[('synthetic','raise ValueError("blocked")','test_probe_fixture.T.test_guard')]
            original=source.read_bytes();buf=io.StringIO()
            with contextlib.redirect_stdout(buf),self.assertRaisesRegex(RuntimeError,'baseline failed'):probe.run_probe(root,check)
            self.assertNotIn('KILLED',buf.getvalue());self.assertEqual(source.read_bytes(),original);self.assertFalse((root/'child-marker').exists())
            test.write_text(test.read_text().replace('self.assertTrue(False)','with self.assertRaises(ValueError):composed_lab.guard()'))
            with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(probe.run_probe(root,check),['synthetic'])
            self.assertEqual(source.read_bytes(),original);self.assertFalse((root/'child-marker').exists())
