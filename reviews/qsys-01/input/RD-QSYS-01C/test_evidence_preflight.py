import copy,json,os,unittest
from pathlib import Path
from evidence_preflight import *
REPO=os.environ['QSYS_REPO']; LAB=os.environ['QSYS_LAB']; BASE='7f84daacc54df09cbbdc232188bf352648129639'; OLD=json.loads(object_file(REPO,BASE,REG)); NEW=json.loads(object_file(REPO,LAB,REG))
class Registry(unittest.TestCase):
 def test_binding(self):self.assertEqual(check_bound_registry(REPO,BASE,LAB,sha(object_file(REPO,LAB,REG)),Path(REPO)/REG),10)
 def test_wrong_digest(self):
  with self.assertRaises(ValueError):check_bound_registry(REPO,BASE,LAB,'0'*64)
 def test_wrong_checkout(self):
  with self.assertRaises(ValueError):check_bound_registry(REPO,BASE,LAB,sha(object_file(REPO,LAB,REG)),Path(REPO)/'src/utils.ts')
 def test_every_published_field_preserved(self):
  for field in ('id','owner','statement','impactPaths','tests','browserSmoke'):
   with self.subTest(field=field):
    p=copy.deepcopy(NEW); p['invariants'][0][field]=[] if isinstance(p['invariants'][0][field],list) else 'changed';
    with self.assertRaises(ValueError):validate_extension(OLD,p)
 def test_delete_published(self):
  p=copy.deepcopy(NEW);p['invariants'].pop(0)
  with self.assertRaises(ValueError):validate_extension(OLD,p)
 def test_root_removed(self):
  p=copy.deepcopy(NEW);p['guardedRoots'].pop(0)
  with self.assertRaises(ValueError):validate_extension(OLD,p)
 def test_duplicate(self):
  p=copy.deepcopy(NEW);p['invariants'].append(p['invariants'][-1])
  with self.assertRaises(ValueError):validate_extension(OLD,p)
 def test_broad_pattern_rejected(self):
  p=copy.deepcopy(NEW);p['invariants'][-1]['impactPaths']=['src/']
  with self.assertRaises(ValueError):validate_extension(OLD,p)
 def test_invalid_scope(self):
  for path in ('../src/utils.ts','missing.ts','src/','/etc/passwd'):
   with self.subTest(path=path):
    with self.assertRaises(ValueError):snapshot(REPO,LAB,[path])
class Evidence(unittest.TestCase):
 def setup_case(self,path='src/security/vaultGate.test.ts'):
  r=dict(id='synthetic-receipt',status='PASS',commit=BASE,policy='policy-fixture',environment='env-fixture',perimeter='synthetic',kind='COMPONENT_CONTEXT',scope=[path],snapshot=snapshot(REPO,BASE,[path]),issued='2026-12-01T00:00:00Z',expires='2026-12-07T00:00:00Z',closure='SYNTHETIC_REVIEWED')
  a=dict(mode='SYNTHETIC_LAB_ONLY',records={r['id']:sha(canonical(r))},revocation_status='CHECKED_SYNTHETIC',revoked=[])
  q=dict(candidate=LAB,policy=r['policy'],environment=r['environment'],perimeter=r['perimeter'],kind=r['kind'],scope=r['scope'],closure=r['closure'],as_of='2026-12-06T00:00:00Z',mandatory_exact_sha=False)
  return r,a,q
 def assert_state(self,r,a,q,status):
  x=evaluate(REPO,r,a,q);self.assertEqual(x['status'],status,x);self.assertEqual(x['qualification'],'HOLD');self.assertEqual(x['admission'],'HOLD');self.assertFalse(x['release_authorized'])
 def test_unchanged(self):self.assert_state(*self.setup_case(),'REUSE_CONTEXT')
 def test_changed(self):self.assert_state(*self.setup_case('src/utils.ts'),'REQUALIFY')
 def test_exact_gate(self):
  r,a,q=self.setup_case();q['mandatory_exact_sha']=True;self.assert_state(r,a,q,'REQUALIFY')
 def test_stale(self):
  r,a,q=self.setup_case();q['as_of']='2026-12-07T00:00:00Z';self.assert_state(r,a,q,'HOLD')
 def test_future(self):
  r,a,q=self.setup_case();q['as_of']='2026-11-30T00:00:00Z';self.assert_state(r,a,q,'HOLD')
 def test_revoked(self):
  r,a,q=self.setup_case();a['revoked']=[r['id']];self.assert_state(r,a,q,'HOLD')
 def test_revocation_unknown(self):
  r,a,q=self.setup_case();a['revocation_status']='UNKNOWN';self.assert_state(r,a,q,'HOLD')
 def test_tamper(self):
  r,a,q=self.setup_case();r['expires']='2027-01-01T00:00:00Z';self.assert_state(r,a,q,'HOLD')
 def test_unauthorized(self):
  r,a,q=self.setup_case();a['records']={};self.assert_state(r,a,q,'HOLD')
 def test_production_mode(self):
  r,a,q=self.setup_case();a['mode']='PRODUCTION';self.assert_state(r,a,q,'HOLD')
 def test_scope_environment_policy_perimeter(self):
  for field,value in [('scope',['src/utils.ts']),('environment','other'),('policy','other'),('perimeter','real')]:
   with self.subTest(field=field):
    r,a,q=self.setup_case();q[field]=value;self.assert_state(r,a,q,'REQUALIFY')
 def test_missing_closure(self):
  r,a,q=self.setup_case();q['closure']='UNKNOWN';self.assert_state(r,a,q,'HOLD')
 def test_wrong_snapshot_even_if_bound(self):
  r,a,q=self.setup_case();r['snapshot']={};a['records'][r['id']]=sha(canonical(r));self.assert_state(r,a,q,'HOLD')
 def test_nonpass(self):
  r,a,q=self.setup_case();r['status']='FAIL';a['records'][r['id']]=sha(canonical(r));self.assert_state(r,a,q,'HOLD')
 def test_missing(self):self.assert_state({}, {}, {},'HOLD')
if __name__=='__main__':unittest.main(verbosity=2)
