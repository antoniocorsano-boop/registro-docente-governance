"""Independent failure paths for COP-01/02; synthetic authority never leaves tests."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import composed_lab as lab
from test_composed_lab import REPO,ENV
import test_composed_lab as prior

class CopilotDelta(unittest.TestCase):
    def assert_hold(self,r,reason):
        self.assertEqual(r['comparison'],'HOLD',r)
        self.assertEqual(r.get('reason'),reason,r)
        self.assertEqual(r['qualification'],'HOLD'); self.assertEqual(r['admission'],'HOLD'); self.assertIs(r['release_authorized'],False)

    def chain(self):
        return prior.Successor().setup_fixture()

    def rebound(self,c,m,d):
        # Only the test can synthesize authority; the original file stays immutable.
        a={'kind':'SYNTHETIC_SUCCESSOR_FIXTURE_ONLY','policy_digest':lab.p.digest(lab.POLICY),'anchor_manifest_digest':lab.p.digest(c['anchor']['manifest']),'record_digests':[lab.p.digest(r) for r in c['records']]}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); (path/'chain-authority.json').write_text(json.dumps(a))
            with patch.object(lab,'D',path):
                return lab.composed_successor(REPO,c,m,d,ENV)

    def test_adapter_exact_types(self):
        for label in ('historical_416','local_rc5'):
            m,d=lab.fixture_for(REPO,label)
            for k,val in [('schema',True),('schema',1.0),('pr',float(m['pr']))]:
                with self.subTest(label=label,k=k,val=val):
                    self.assert_hold(lab.composed(REPO,lab.CASES[label],dict(m,**{k:val}),d,ENV),'fixture identity')

    def test_successor_adapter_exact_types(self):
        c,m,d=self.chain()
        for k,val in [('schema',True),('schema',1.0),('pr',float(m['pr']))]:
            with self.subTest(k=k,val=val):
                self.assert_hold(lab.composed_successor(REPO,c,dict(m,**{k:val}),d,ENV),'fixture identity')

    def test_rebound_manifest_types(self):
        for k,val,reason in [('schema',True,'stable policy/scope binding'),('schema',1.0,'stable policy/scope binding'),('pr',416.0,'stable policy/scope binding'),('versionCode',10007.0,'local successor observation'),('predecessorVersion',10007.0,'local successor observation')]:
            with self.subTest(k=k,val=val):
                c,m,d=self.chain(); c['records'][-1]['manifest'][k]=val
                self.assert_hold(self.rebound(c,m,d),reason)

    def test_rebound_structure(self):
        for k,val,reason in [('purpose','invalid','source-only successor fields'),('parent','0'*40,'exact predecessor chain'),('predecessor_manifest_digest','0'*64,'exact predecessor chain'),('base','0'*40,'stable policy/scope binding'),('policy_digest','0'*64,'stable policy/scope binding'),('tree','0'*40,'local successor observation')]:
            with self.subTest(k=k):
                c,m,d=self.chain(); c['records'][-1]['manifest'][k]=val
                self.assert_hold(self.rebound(c,m,d),reason)
        c,m,d=self.chain(); c['records'][-1]['observation']['tree']='0'*40
        self.assert_hold(self.rebound(c,m,d),'local successor observation')

    def test_rebound_pins(self):
        c,m,d=self.chain(); c['records'][0]['pin_transitions']=[]
        self.assert_hold(self.rebound(c,m,d),'exact successor pin transitions')
        c,m,d=self.chain(); c['records'][-1]['pin_transitions']=copy.deepcopy(c['records'][0]['pin_transitions'])
        self.assert_hold(self.rebound(c,m,d),'exact successor pin transitions')
        c,m,d=self.chain(); c['records'][0]['pin_transitions'][0]['before'][0]='0'*40
        self.assert_hold(self.rebound(c,m,d),'exact successor pin transitions')

    def test_rebound_order(self):
        for variant in ('reverse','missing','duplicate','empty'):
            with self.subTest(variant=variant):
                c,m,d=self.chain(); r=c['records']; c['records']={'reverse':r[::-1],'missing':r[1:],'duplicate':r+[r[-1]],'empty':[]}[variant]
                self.assert_hold(self.rebound(c,m,d),'chain length' if variant=='empty' else 'exact predecessor chain')

    def test_rebound_valid_control(self):
        c,m,d=self.chain(); r=self.rebound(c,m,d)
        self.assertEqual(r['comparison'],'PASS_SYNTHETIC',r); self.assertIs(r['release_authorized'],False); self.assertEqual(r['admission'],'HOLD')
