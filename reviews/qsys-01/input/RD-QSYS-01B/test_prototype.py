import copy,json,unittest
from pathlib import Path
from prototype import check,digest
D=Path(__file__).parent
P=json.loads((D/'policy.json').read_text()); A=json.loads((D/'synthetic-authority.json').read_text()); C=json.loads((D/'cases.json').read_text())

def data(label='local_rc5'):
    c=C[label];return copy.deepcopy((P,c['manifest'],c['observation'],A))
class PrototypeTests(unittest.TestCase):
    def holds(self,p,m,o,a):
        r=check(p,m,o,a);self.assertEqual(r['preflight'],'HOLD',r); self.assertEqual(r['admission'],'HOLD'); self.assertIs(r['release_authorized'],False)
    def passes(self,p,m,o,a):
        r=check(p,m,o,a);self.assertEqual(r['preflight'],'PASS_SYNTHETIC',r);self.assertEqual(r['pins'],39); self.assertEqual((r['workflows_required'],r['jobs_required']),(12,23));self.assertEqual(r['admission'],'HOLD');self.assertIs(r['release_authorized'],False)
    def test_historical(self): self.passes(*data('historical_416'))
    def test_rc5(self): self.passes(*data())
    def test_same_policy_distinct_instances(self):
        self.assertEqual(C['historical_416']['manifest']['policy_digest'],C['local_rc5']['manifest']['policy_digest']);self.assertNotEqual(digest(C['historical_416']['manifest']),digest(C['local_rc5']['manifest']))
    def test_pins_390_mutations(self):
        for label in C:
            for i in range(39):
                for field in ('sha','mode','type','missing','duplicate'):
                    with self.subTest(case=label,pin=i,field=field):
                        p,m,o,a=data(label)
                        if field=='missing':o['pins'].pop(i)
                        elif field=='duplicate':o['pins'].append(copy.deepcopy(o['pins'][i]))
                        elif field=='mode':o['pins'][i]['mode']='100755' if o['pins'][i]['mode']=='100644' else '100644'
                        else:o['pins'][i][field]='0'*40 if field=='sha' else 'tree'
                        self.holds(p,m,o,a)
    def test_mismatch_identity_16(self):
        for label in C:
            for key in ('head','base','parent','tree','delta','applicationId','versionCode','versionName'):
                with self.subTest(label=label,key=key):
                    p,m,o,a=data(label);o[key]=[] if key=='delta' else (10099 if key=='versionCode' else 'different');self.holds(p,m,o,a)
    def test_manifest_not_self_approved(self):
        p,m,o,a=data();m['head']='1'*40;o['head']=m['head'];self.holds(p,m,o,a)
    def test_missing_approval(self):
        p,m,o,a=data();a['manifests']={};self.holds(p,m,o,a)
    def test_authority_kind(self):
        p,m,o,a=data();a['kind']='REAL';self.holds(p,m,o,a)
    def test_policy_drift(self):
        p,m,o,a=data();p['required'].remove('R2');m['policy_digest']=digest(p);self.holds(p,m,o,a)
    def test_policy_bound(self):
        p,m,o,a=data();m['policy_digest']='0'*64;self.holds(p,m,o,a)
    def test_matrix_missing(self):
        p,m,o,a=data();approval=copy.deepcopy(a['manifests'][digest(m)]);p['workflows'].pop();a['policy_digest']=m['policy_digest']=digest(p);a['manifests'][digest(m)]=approval;self.holds(p,m,o,a);self.assertEqual(check(p,m,o,a)['reason'],'mandatory matrix')
    def test_matrix_duplicate(self):
        p,m,o,a=data();approval=copy.deepcopy(a['manifests'][digest(m)]);p['workflows'][0]['id']=p['workflows'][1]['id'];a['policy_digest']=m['policy_digest']=digest(p);a['manifests'][digest(m)]=approval;self.holds(p,m,o,a);self.assertEqual(check(p,m,o,a)['reason'],'matrix uniqueness')
    def test_missing_gate_even_in_fixture(self):
        p,m,o,a=data();approval=copy.deepcopy(a['manifests'][digest(m)]);p['required'].remove('R2');a['policy_digest']=m['policy_digest']=digest(p);a['manifests'][digest(m)]=approval;self.holds(p,m,o,a);self.assertEqual(check(p,m,o,a)['reason'],'mandatory gates')
    def test_missing_pin_transition(self):
        p,m,o,a=data();a['manifests'][digest(m)]['pin_transitions']=[];self.holds(p,m,o,a)
    def test_wrong_transition_before(self):
        p,m,o,a=data();a['manifests'][digest(m)]['pin_transitions'][0]['before']['sha']='0'*40;self.holds(p,m,o,a)
    def test_transition_duplicate(self):
        p,m,o,a=data();l=a['manifests'][digest(m)]['pin_transitions'];l.append(copy.deepcopy(l[0]));self.holds(p,m,o,a)
    def test_wrong_transition_after(self):
        p,m,o,a=data();a['manifests'][digest(m)]['pin_transitions'][0]['after']['sha']='0'*40;self.holds(p,m,o,a)
    def test_transition_not_in_git_delta(self):
        p,m,o,a=data();ch=a['manifests'][digest(m)];m['delta']=o['delta']=[];a['manifests'][digest(m)]=ch;self.holds(p,m,o,a)
    def test_version_downgrade(self):
        p,m,o,a=data();ch=a['manifests'][digest(m)];m['versionCode']=o['versionCode']=1;a['manifests'][digest(m)]=ch;self.holds(p,m,o,a)
    def test_predecessor_mismatch(self):
        p,m,o,a=data();a['manifests'][digest(m)]['parent']='0'*40;self.holds(p,m,o,a)
    def test_no_real_data_scope(self):
        p,m,o,a=data();m['scope']='real_data';self.holds(p,m,o,a)
    def test_false_authorization_field(self):
        p,m,o,a=data();m['release_authorized']=True;self.holds(p,m,o,a)
    def test_invalid_input(self):
        p,m,o,a=data();self.holds(p,None,o,a);self.holds(p,m,None,a);self.holds(p,m,o,None)
if __name__=='__main__':unittest.main()
