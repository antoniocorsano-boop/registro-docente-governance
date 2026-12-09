"""Independent mutations of the bounded diagnostic report; no live authority."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import composed_lab as lab
import test_composed_lab as prior
import mutation_probe as probe

class SourceryDelta(unittest.TestCase):
    def test_bad_authority_reason(self):
        c,m,d=prior.Successor().setup_fixture()
        deep=b'['*20000+b']'*20000
        with self.assertRaises(RecursionError):json.loads(deep)
        for kind,raw in (('malformed',b'{'),('invalid encoding',b'\xff'),('excessive nesting',deep)):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                (Path(tmp)/'chain-authority.json').write_bytes(raw)
                with patch.object(lab,'D',Path(tmp)):
                    r=lab.composed_successor(prior.REPO,c,m,d,prior.ENV)
                self.assertEqual(r['comparison'],'HOLD');self.assertEqual(r['reason'],'successor authority unavailable')
                self.assertEqual(r['qualification'],'HOLD');self.assertEqual(r['admission'],'HOLD');self.assertIs(r['release_authorized'],False)
    def rejected_report_integrity(self,doc):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'dependency-recomputed.json').write_text(json.dumps(doc,indent=2)+'\n')
            with patch.object(prior,'D',Path(tmp)),self.assertRaisesRegex(AssertionError,'bounded static report integrity'):prior.Closure().load_report()
    def test_integrity_of_truncated_closures_and_changed(self):
        original=prior.Closure().load_report()
        for variant in ('before_path','after_path','changed','edges','consistent_omission'):
            with self.subTest(variant=variant):
                x=copy.deepcopy(original);r=x['reports'][0]
                if variant=='before_path':r['before']['paths'].pop()
                elif variant=='after_path':r['after']['paths'].pop()
                elif variant=='changed':r['changed'].pop()
                elif variant=='edges':r['after']['edges'].pop()
                else:
                    p=r['changed'][-1];r['changed'].remove(p)
                    for key in ('before','after'):
                        r[key]['paths']=[v for v in r[key]['paths'] if v!=p]
                        r[key]['edges']=[e for e in r[key]['edges'] if p not in (e['from'],e['to'])]
                    r['changedDirect']=[v for v in r['changedDirect'] if v!=p]
                self.rejected_report_integrity(x)
    def test_integrity_of_report_metadata_and_fabricated_snapshot(self):
        original=prior.Closure().load_report()
        for variant in ('scope','snapshot','decision','external','unchanged'):
            with self.subTest(variant=variant):
                x=copy.deepcopy(original);r=x['reports'][0]
                if variant=='scope':x['scope']='complete'
                elif variant=='snapshot':r['before']['snapshot']={'fake':'0'*40}
                elif variant=='decision':r['decision']='REUSE_CONTEXT'
                elif variant=='external':r['before']['external']=[]
                else:r['unchangedEntry']=not r['unchangedEntry']
                self.rejected_report_integrity(x)
    def test_probe_rejects_non_test_selector_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'composed_lab.py').write_text('pass\n')
            with patch.object(probe.subprocess,'run') as run:
                with self.assertRaisesRegex(ValueError,'invalid test selector'):
                    probe.run_probe(root,[('invalid','pass','--help')])
                run.assert_not_called()
