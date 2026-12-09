import copy,hashlib,json,os,unittest
from pathlib import Path
from composed_lab import *
from test_gov_auto import ENV,historical_manifest,v2_fixture,v3_fixture,v4_fixture,v6_fixture
REPO=os.environ['QSYS_REPO']
LABELS=('historical_416','local_rc5')
def mutate(m,d,kind):
    run=next(iter(v6.old.RUNS));w=d['actions/runs/'+str(run)];j=d['actions/runs/'+str(run)+'/jobs?per_page=100'];ck=d['commits/'+m['head']+'/check-runs?per_page=100&filter=latest'];runs=d['actions/runs?head_sha='+m['head']+'&event=pull_request&per_page=100'];tree=d['git/trees/'+m['tree']+'?recursive=1'];co=d['git/commits/'+m['head']];pin=next(x for x in tree['tree'] if x['path']==POLICY['pin_baseline'][0]['path'])
    if kind=='wrong-parent':co['parents'][0]['sha']='0'*40
    elif kind=='wrong-tree':co['tree']['sha']='0'*40
    elif kind=='pin-drift':pin['sha']='0'*40
    elif kind=='unprotected-main':d['branches/main']['protected']=False
    elif kind=='foreign-repo':w['head_repository']['id']=0
    elif kind=='wrong-event':w['event']='push'
    elif kind=='repeat-attempt':w['run_attempt']=2
    elif kind=='missing-pr-binding':w['pull_requests']=[]
    elif kind=='missing-job':j['jobs'].pop();j['total_count']-=1
    elif kind=='skipped-job':j['jobs'][0]['conclusion']='skipped'
    elif kind=='wrong-app':ck['check_runs'][0]['app']['id']=0
    elif kind=='wrong-suite':ck['check_runs'][0]['check_suite']['id']=0
    elif kind=='incomplete-api-page':ck['total_count']+=1
    elif kind=='missing-run':runs['workflow_runs'].pop();runs['total_count']-=1
    elif kind=='truncated-tree':tree['truncated']=True
    elif kind=='duplicate-check':ck['check_runs'].append(copy.deepcopy(ck['check_runs'][0]));ck['total_count']+=1
    elif kind=='conflicting-attestation':
        allck=d['commits/'+m['head']+'/check-runs?per_page=100&filter=all'];allck['check_runs'].append({'name':v6.CHECK,'app':{'id':0},'head_sha':m['head'],'status':'completed','conclusion':'success','id':123});allck['total_count']+=1
    else:raise AssertionError(kind)
NEG=['wrong-parent','wrong-tree','pin-drift','unprotected-main','foreign-repo','wrong-event','repeat-attempt','missing-pr-binding','missing-job','skipped-job','wrong-app','wrong-suite','incomplete-api-page','missing-run','truncated-tree','duplicate-check','conflicting-attestation']
class Composition(unittest.TestCase):
    def assert_hold(self,x):self.assertEqual(x['admission'],'HOLD');self.assertEqual(x['qualification'],'HOLD');self.assertIs(x['release_authorized'],False)
    def test_positive_both(self):
        for label in LABELS:
            m,d=fixture_for(REPO,label);r=composed(REPO,CASES[label],m,d,ENV);self.assertEqual(r['comparison'],'PASS_SYNTHETIC',r);self.assert_hold(r)
    def test_34_mutations(self):
        for label in LABELS:
            for k in NEG:
                with self.subTest(candidate=label,mutation=k):
                    m,d=fixture_for(REPO,label);mutate(m,d,k);r=composed(REPO,CASES[label],m,d,ENV);self.assertEqual(r['comparison'],'HOLD',r);self.assert_hold(r)
    def test_context_mutations(self):
        for label in LABELS:
            m,d=fixture_for(REPO,label)
            for k in ENV:
                with self.subTest(candidate=label,field=k):
                    env=dict(ENV,**{k:'invalid'});r=composed(REPO,CASES[label],m,d,env);self.assertEqual(r['comparison'],'HOLD',r);self.assert_hold(r)
    def test_identity_and_observation(self):
        for label in LABELS:
            m,d=fixture_for(REPO,label);case=copy.deepcopy(CASES[label]);case['observation']['tree']='0'*40
            self.assertEqual(composed(REPO,case,m,d,ENV)['comparison'],'HOLD')
            for k in ('base','head','parent','tree','branch','policy','pr'):
                with self.subTest(candidate=label,field=k):self.assertEqual(composed(REPO,CASES[label],dict(m,**{k:'invalid'}),d,ENV)['comparison'],'HOLD')
    def test_old_attestation_not_transferred(self):
        m,d=fixture_for(REPO,'local_rc5');c=v6.payload(v6.V6_MANIFEST,'777');c.update(id=88,app={'id':v6.APP},head_sha=m['head']);key='commits/'+m['head']+'/check-runs?per_page=100&filter=all';d[key]['check_runs'].append(c);d[key]['total_count']+=1
        self.assertEqual(composed(REPO,CASES['local_rc5'],m,d,ENV)['comparison'],'HOLD')
    def test_missing_source(self):
        for label in LABELS:
            m,d=fixture_for(REPO,label);d.pop('branches/main');self.assertEqual(composed(REPO,CASES[label],m,d,ENV)['comparison'],'HOLD')
    def test_historical_routes(self):
        for gen in (lambda:(historical_manifest(),fixture(historical_manifest())),v2_fixture,v3_fixture,v4_fixture,v6_fixture):
            m,d=gen();self.assertEqual(v6.plan(m,d.__getitem__)['decision'],'ready')
    def test_unapproved_third_candidate(self):
        m,d=fixture_for(REPO,'local_rc5');case=copy.deepcopy(CASES['local_rc5']);case['manifest']['head']='cfacf9680e049472f96c726b4e8f2e2999c6a7bc';case['observation']=p.observe(REPO,case['manifest']['head'],case['manifest']['base'],[r['path'] for r in POLICY['pin_baseline']]);case['manifest'].update({k:v for k,v in case['observation'].items() if k!='pins'});result=composed(REPO,case,m,d,ENV);self.assertEqual(result['comparison'],'HOLD');self.assertEqual(result['reason'],'unrecognized fixture manifest')
class Successor(unittest.TestCase):
    def setup_fixture(self):
        case=json.loads((D/'chain-fixture.json').read_text());m,pins,hist=expected_successor(REPO,case);data=fixture(m);data['git/trees/'+m['tree']+'?recursive=1']['tree']=[dict(path=k,**val) for k,val in sorted(inventory(REPO,m['head']).items())];return case,m,data
    def test_inherited_pin_chain(self):
        case,m,d=self.setup_fixture();self.assertEqual(len(case['records'][0]['pin_transitions']),1);self.assertEqual(case['records'][-1]['pin_transitions'],[]);self.assertEqual(case['records'][-1]['manifest']['policy_digest'],p.digest(POLICY));r=composed_successor(REPO,case,m,d,ENV);self.assertEqual(r['comparison'],'PASS_SYNTHETIC',r);self.assertEqual(r['admission'],'HOLD');self.assertFalse(r['release_authorized'])
    def test_successor_17_negative_cases(self):
        for k in NEG:
            with self.subTest(mutation=k):
                case,m,d=self.setup_fixture();mutate(m,d,k);r=composed_successor(REPO,case,m,d,ENV);self.assertEqual(r['comparison'],'HOLD',r);self.assertEqual(r['admission'],'HOLD')
    def test_successor_chain_changes_rejected(self):
        for field in ('predecessor_manifest_digest','parent','base','head','policy_digest','purpose'):
            with self.subTest(field=field):
                case,m,d=self.setup_fixture();case['records'][-1]['manifest'][field]='invalid';self.assertEqual(composed_successor(REPO,case,m,d,ENV)['comparison'],'HOLD')
    def test_inherited_pin_not_self_declared(self):
        case,m,d=self.setup_fixture();case['records'][-1]['pin_transitions']=[{'path':POLICY['pin_baseline'][0]['path'],'before':['bad'],'after':['bad']}];self.assertEqual(composed_successor(REPO,case,m,d,ENV)['comparison'],'HOLD')
    def test_chain_order_missing_duplicate(self):
        for variant in ('reverse','missing','duplicate','empty'):
            with self.subTest(variant=variant):
                chain,m,d=self.setup_fixture();records=chain['records']
                chain['records']={'reverse':records[::-1],'missing':records[1:],'duplicate':records+[records[-1]],'empty':[]}[variant]
                self.assertEqual(composed_successor(REPO,chain,m,d,ENV)['comparison'],'HOLD')
# Full report digest independently regenerated from the original bounded AST pilot,
# Git objects at the pinned base/lab and TypeScript 5.8.3. This is diagnostic
# integrity only: the report contains path/edge observations, not blob snapshots
# or a proof of complete runtime/externals closure. See D5 evidence and replay.
STATIC_REPORT_SHA256='cf0f60b99779f38ae7944da7d3038dcad2d8c7851460d98991f853c02977eecb'
class Closure(unittest.TestCase):
    def load_report(self):
        raw=(D/'dependency-recomputed.json').read_bytes()
        # Accept only a uniform Git CRLF checkout of the original LF report.
        # Mixed endings, bare CR and all other byte changes retain the pinned check.
        if b'\r\n' in raw and raw.count(b'\n')==raw.count(b'\r\n') and raw.count(b'\r')==raw.count(b'\r\n'):
            raw=raw.replace(b'\r\n',b'\n')
        self.assertEqual(hashlib.sha256(raw).hexdigest(),STATIC_REPORT_SHA256,'bounded static report integrity')
        doc=json.loads(raw)
        self.assertEqual((doc['typescript'],doc['base'],doc['lab']),('5.8.3','7f84daacc54df09cbbdc232188bf352648129639','cfacf9680e049472f96c726b4e8f2e2999c6a7bc'),'report metadata')
        entries={'src/security/vaultGate.test.ts','src/security/backupRestore.test.ts','src/security/planningPersistence.test.ts','src/security/secureVault.test.ts'}
        self.assertEqual(len(doc['reports']),len(entries),'report count')
        self.assertEqual({item['entry'] for item in doc['reports']},entries,'report entries')
        self.assertEqual({item['entry'] for item in doc['reports'] if not item['changed']},{'src/security/secureVault.test.ts'},'report changed classification')
        return doc
    def record(self,entry,doc):
        r=dict(id='synthetic-only',status='PASS',commit=doc['base'],policy='synthetic-policy',environment='synthetic-env',perimeter='synthetic',kind='COMPONENT_CONTEXT',scope=[entry],snapshot=e.snapshot(REPO,doc['base'],[entry]),issued='2026-12-01T00:00:00Z',expires='2026-12-07T00:00:00Z',closure='SYNTHETIC_REVIEWED');a=dict(mode='SYNTHETIC_LAB_ONLY',records={r['id']:e.sha(e.canonical(r))},revocation_status='CHECKED_SYNTHETIC',revoked=[]);q=dict(candidate=doc['lab'],policy=r['policy'],environment=r['environment'],perimeter=r['perimeter'],kind=r['kind'],scope=r['scope'],closure='SYNTHETIC_REVIEWED',as_of='2026-12-06T00:00:00Z',mandatory_exact_sha=False);return r,a,q
    def test_recomputed_transitive_context(self):
        doc=self.load_report();out=[]
        for item in doc['reports']:
            r,a,q=self.record(item['entry'],doc);scope=set(item['before']['paths'])|set(item['after']['paths']);base=e.evaluate(REPO,r,a,q);self.assertEqual(base['status'],'REUSE_CONTEXT');x=contextual_decision(REPO,r,a,q,scope);self.assertEqual(x['status'],'REQUALIFY' if item['changed'] else 'HOLD');self.assertEqual(x['changed_dependencies'],item['changed']);self.assertFalse(x['release_authorized']);self.assertEqual(contextual_decision(REPO,r,a,q,[item['entry']])['status'],'HOLD');out.append(dict(entry=item['entry'],old_status=base['status'],**x))
        (D/'closure-results.json').write_text(json.dumps(out,indent=2)+'\n')
    def test_revocation_and_exact_sha(self):
        doc=self.load_report();item=doc['reports'][0];r,a,q=self.record(item['entry'],doc);a['revoked']=[r['id']];self.assertEqual(contextual_decision(REPO,r,a,q,item['after']['paths'])['status'],'HOLD');a['revoked']=[];q['mandatory_exact_sha']=True;self.assertEqual(contextual_decision(REPO,r,a,q,item['after']['paths'])['status'],'REQUALIFY')
    def test_identical_git_tree_does_not_prove_environment(self):
        doc=self.load_report();item=doc['reports'][0];r,a,q=self.record(item['entry'],doc);q['candidate']=r['commit'];x=contextual_decision(REPO,r,a,q,item['before']['paths']);self.assertEqual(x['status'],'HOLD');self.assertEqual(x['tracked_changed'],0)
if __name__=='__main__':unittest.main(verbosity=2)
