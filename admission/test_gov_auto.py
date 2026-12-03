import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import gov_auto as a

PERMS={'actions':'read','checks':'write','contents':'read','metadata':'read','pull_requests':'read'}
PROOF={'state':'AUTH_SCOPE_PASS','app_id':a.APP,'installation_id':a.INSTALLATION,'repository_count':1,'token_revoked':True,'check_published':False,'release_authorized':False}
ENV={'GITHUB_REPOSITORY':a.GOV,'GITHUB_REF':'refs/heads/main','GITHUB_REF_PROTECTED':'true','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_ACTOR_ID':a.OWNER,'GITHUB_TRIGGERING_ACTOR':'antoniocorsano-boop','GITHUB_WORKFLOW_REF':a.GOV+'/'+a.WORKFLOW+'@refs/heads/main','GITHUB_SHA':'a'*40,'GITHUB_WORKFLOW_SHA':'a'*40,'GITHUB_RUN_ID':'1234'}

def historical_manifest():
    # The migration/equivalence evidence is tied to the qualified #416 fixture,
    # never to the operational candidate.json selected for this workflow run.
    return {'schema':1,'policy':a.POLICY,'pr':416,'head':a.old.HEAD,'base':a.old.BASE,
            'parent':a.old.PARENT,'tree':a.old.TREE,'branch':a.old.BRANCH}

def future_manifest():
    return {'schema':1,'policy':a.POLICY,'pr':500,'head':'b'*40,'base':'c'*40,
            'parent':'d'*40,'tree':'e'*40,'branch':'candidate/next'}

def fixture(m):
    p={'number':m['pr'],'state':'open','merged':False,'head':{'sha':m['head'],'ref':m['branch'],'repo':{'id':a.old.RID,'full_name':a.old.REPO}},'base':{'sha':m['base'],'ref':'main','repo':{'id':a.old.RID,'full_name':a.old.REPO}}}
    data={'pulls/'+str(m['pr']):p,'branches/main':{'name':'main','commit':{'sha':m['base']},'protected':True},'git/commits/'+m['head']:{'sha':m['head'],'parents':[{'sha':m['parent']}],'tree':{'sha':m['tree']}},'git/trees/'+m['tree']+'?recursive=1':{'sha':m['tree'],'truncated':False,'tree':[{'path':k,'sha':v,'mode':'100644','type':'blob'} for k,v in a.ENTRIES.items()]}}
    runs=[]; checks=[]
    for rid,(wid,names) in a.old.RUNS.items():
        w={'id':rid,'workflow_id':wid,'path':'.github/workflows/'+a.PATHS[wid][0],'head_sha':m['head'],'head_branch':m['branch'],'event':'pull_request','run_attempt':1,'status':'completed','conclusion':'success','repository':{'id':a.old.RID},'head_repository':{'id':a.old.RID},'check_suite_id':rid+1,'pull_requests':[copy.deepcopy(p)]}
        data['actions/runs/'+str(rid)]=w; runs.append(copy.deepcopy(w)); jobs=[]
        for name in names:
            ident=len(checks)+1
            jobs.append({'id':ident,'name':name,'run_id':rid,'head_sha':m['head'],'status':'completed','conclusion':'success'})
            checks.append({'id':ident,'name':name,'app':{'id':a.old.APP},'head_sha':m['head'],'status':'completed','conclusion':'success','check_suite':{'id':rid+1}})
        data['actions/runs/'+str(rid)+'/jobs?per_page=100']={'total_count':len(jobs),'jobs':jobs}
    data['actions/runs?head_sha='+m['head']+'&event=pull_request&per_page=100']={'total_count':len(runs),'workflow_runs':runs}
    for f in ('latest','all'):
        data['commits/'+m['head']+'/check-runs?per_page=100&filter='+f]={'total_count':len(checks),'check_runs':copy.deepcopy(checks)}
    return data

class FakeTransport:
    def __init__(self,test): self.test=test
    def fetch(self,p): return self.test.data[p]
    def scope(self): return self.test.scope
    def post(self,body):
        self.test.posts.append(body)
        if self.test.post_error: raise OSError('synthetic timeout')
        c=dict(body,id=12345,app={'id':a.APP})
        if not self.test.readback_missing: self.test.add_check(c)
        if self.test.reply_wrong: return dict(c,head_sha='wrong')
        return c

class Tests(unittest.TestCase):
    def setUp(self):
        self.m=historical_manifest(); self.env=ENV.copy(); self.data=fixture(self.m); self.calls=[]; self.posts=[]; self.revoked=[]
        self.scope={'total_count':1,'repositories':[{'id':a.old.RID,'full_name':a.old.REPO}]}; self.proof=PROOF.copy(); self.perms=PERMS.copy()
        self.post_error=False; self.reply_wrong=False; self.readback_missing=False; self.issue_error=False; self.revoke_error=False; self.gov_count=0; self.gov_race=False
    def key(self,f): return 'commits/'+self.m['head']+'/check-runs?per_page=100&filter='+f
    def add_check(self,c):
        for f in ('latest','all'):
            self.data[self.key(f)]['check_runs'].append(copy.deepcopy(c)); self.data[self.key(f)]['total_count']+=1
    def existing(self):
        p=a.payload(self.m,'46044433279'); p['external_id']='GOV-ADMISSION-04:'+self.m['head']+':46044433279'; return dict(p,id=140661146635,app={'id':a.APP})
    def plan(self): return a.plan(self.m,self.data.__getitem__)
    def auth(self,c): self.calls.append('auth'); return self.proof
    def issue(self,c):
        self.calls.append('issue')
        if self.issue_error: raise OSError('synthetic')
        return {'token':'synthetic','permissions':self.perms}
    def revoke(self,t):
        self.revoked.append(t)
        if self.revoke_error: raise OSError('synthetic')
    def governance(self,env):
        self.gov_count+=1
        if self.gov_race and self.gov_count>1: raise a.Hold('governance changed')
    def live(self): return a.execute_live(self.env,self.m,'synthetic',self.auth,self.issue,lambda t:FakeTransport(self),self.revoke,self.governance,PERMS)
    def test_equivalent_to_qualified_verifier(self):
        original=a.old.verify(self.data.__getitem__); new=self.plan(); self.assertEqual((new['candidate'],new['workflows'],new['jobs']),(original['candidate'],original['workflows'],original['jobs'])); self.assertEqual(new['decision'],'ready')
    def test_future_candidate_not_frozen(self):
        self.m=future_manifest(); self.data=fixture(self.m); self.assertEqual(self.plan()['candidate'],'b'*40)
    def test_fixture_independence_without_operational_loader(self):
        with patch.object(a,'load_manifest',side_effect=AssertionError('operational manifest must not be used by fixtures')):
            probe=Tests(); probe.setUp()
            probe.test_equivalent_to_qualified_verifier()
            probe.test_existing_attestation_no_second_emission()
            probe.setUp(); probe.test_future_candidate_not_frozen()
    def test_operational_manifest_loader_is_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); candidate=root/'candidate.json'
            with patch.object(a,'ROOT',root):
                for expected in (historical_manifest(),future_manifest()):
                    candidate.write_text(json.dumps(expected),encoding='utf-8')
                    self.assertEqual(a.load_manifest(),expected)
                    self.assertEqual(historical_manifest()['head'],a.old.HEAD)
                    self.assertEqual(future_manifest()['head'],'b'*40)
                candidate.write_text('{"schema":1,"schema":1}',encoding='utf-8')
                with self.assertRaisesRegex(a.Hold,'duplicate manifest key'):a.load_manifest()
    def test_context_fail_closed(self):
        for k in ENV:
            with self.subTest(k=k):
                env=ENV.copy();env[k]='invalid'
                with self.assertRaises(a.Hold):a.context(env)
    def test_manifest_fail_closed(self):
        for mutation in [lambda m:m.update(schema=True),lambda m:m.update(policy='wrong'),lambda m:m.update(pr=True),lambda m:m.update(head='bad'),lambda m:m.update(branch='main'),lambda m:m.update(branch='candidate/../bad'),lambda m:m.update(runs=[]),lambda m:m.pop('base')]:
            m=self.m.copy();mutation(m)
            with self.assertRaises(a.Hold):a.manifest(m)
    def test_existing_attestation_no_second_emission(self):
        self.add_check(self.existing()); self.assertEqual(self.plan()['decision'],'already'); self.assertEqual(self.live()['state'],'ALREADY_ATTESTED'); self.assertEqual(self.posts,[]); self.assertEqual(self.revoked,['synthetic'])
    def test_future_attestation_bound_to_policy(self):
        self.m=future_manifest(); self.data=fixture(self.m)
        self.add_check(dict(a.payload(self.m,'777'),id=88,app={'id':a.APP})); self.assertEqual(self.plan()['decision'],'already')
        self.data=fixture(self.m); self.add_check(self.existing())
        with self.assertRaises(a.Hold):self.plan()
    def test_wrong_policy_attestation(self):
        c=dict(a.payload(self.m,'777'),id=88,app={'id':a.APP});c['external_id']=c['external_id'].replace(a.POLICY,'unknown');self.add_check(c)
        with self.assertRaises(a.Hold):self.plan()
    def test_conflicting_attestation(self):
        c=self.existing(); c['app']['id']=0; self.add_check(c)
        with self.assertRaises(a.Hold):self.plan()
    def test_duplicate_attestation(self):
        self.add_check(self.existing());self.add_check(dict(self.existing(),id=89))
        with self.assertRaises(a.Hold):self.plan()
    def test_wrong_attestation_provenance(self):
        c=self.existing(); c['details_url']='https://example.invalid'; self.add_check(c)
        with self.assertRaises(a.Hold):self.plan()
    def test_wrong_attestation_evidence(self):
        c=self.existing(); c['output']['summary']='different'; self.add_check(c)
        with self.assertRaises(a.Hold):self.plan()
    def test_plan_negative_cases(self):
        m=self.m; c='git/commits/'+m['head']; t='git/trees/'+m['tree']+'?recursive=1'; r='actions/runs?head_sha='+m['head']+'&event=pull_request&per_page=100'; w='actions/runs/45937846094'; j=w+'/jobs?per_page=100'; k=self.key('latest'); p='pulls/'+str(m['pr'])
        variants=[lambda d:d[p]['head'].update(sha='wrong'),lambda d:d[p]['base'].update(sha='wrong'),lambda d:d[p]['head']['repo'].update(id=0),lambda d:d['branches/main'].update(protected=False),lambda d:d[c]['parents'].append({'sha':'other'}),lambda d:d[t].update(truncated=True),lambda d:d[t]['tree'][0].update(sha='bad'),lambda d:d[r].update(total_count=100),lambda d:d[r]['workflow_runs'].pop(),lambda d:(d[r]['workflow_runs'].append(copy.deepcopy(d[r]['workflow_runs'][0])),d[r].update(total_count=13)),lambda d:d[w].update(path='wrong'),lambda d:d[w].update(run_attempt=2),lambda d:d[w].update(conclusion='failure'),lambda d:d[w].update(pull_requests=[]),lambda d:d[j]['jobs'][0].update(conclusion='skipped'),lambda d:d[j]['jobs'][0].update(name='wrong'),lambda d:d[k]['check_runs'][0]['app'].update(id=0),lambda d:d[k]['check_runs'][0]['check_suite'].update(id=0)]
        for n,mut in enumerate(variants):
            with self.subTest(n=n):
                self.data=fixture(m);mut(self.data)
                with self.assertRaises(a.Hold):self.plan()
    def test_candidate_race(self):
        n=0
        def get(p):
            nonlocal n
            if p=='pulls/'+str(self.m['pr']):
                n+=1
                if n==2:self.data[p]['head']['sha']='wrong'
            return self.data[p]
        with self.assertRaises(a.Hold):a.plan(self.m,get)
    def test_live_exact_emission_and_revocation(self):
        x=self.live(); self.assertEqual(x,{'state':'CHECK_EMITTED','candidate':self.m['head'],'check_id':12345,'release_authorized':False,'token_revoked':True}); self.assertEqual(self.posts,[a.payload(self.m,ENV['GITHUB_RUN_ID'])]); self.assertEqual(self.revoked,['synthetic'])
    def test_live_wrong_context_no_auth(self):
        self.env['GITHUB_EVENT_NAME']='pull_request'
        with self.assertRaises(a.Hold):self.live()
        self.assertEqual(self.calls,[])
    def test_live_wrong_identity_no_issue(self):
        self.proof['app_id']=0
        with self.assertRaises(a.Hold):self.live()
        self.assertEqual(self.calls,['auth']); self.assertEqual(self.posts,[])
    def test_live_excess_permission_revoked(self):
        self.perms['statuses']='write'
        with self.assertRaises(a.Hold):self.live()
        self.assertEqual(self.revoked,['synthetic']);self.assertEqual(self.posts,[])
    def test_live_wrong_scope_revoked(self):
        self.scope['total_count']=2
        with self.assertRaises(a.Hold):self.live()
        self.assertEqual(self.revoked,['synthetic']);self.assertEqual(self.posts,[])
    def test_live_governance_race_revoked(self):
        self.gov_race=True
        with self.assertRaises(a.Hold):self.live()
        self.assertEqual(self.revoked,['synthetic']);self.assertEqual(self.posts,[])
    def test_live_post_timeout_no_retry(self):
        self.post_error=True
        with self.assertRaises(OSError):self.live()
        self.assertEqual(len(self.posts),1);self.assertEqual(self.revoked,['synthetic'])
    def test_live_wrong_reply(self):
        self.reply_wrong=True
        with self.assertRaises(a.Hold):self.live()
        self.assertEqual(len(self.posts),1);self.assertEqual(self.revoked,['synthetic'])
    def test_live_missing_readback(self):
        self.readback_missing=True
        with self.assertRaises(a.Hold):self.live()
        self.assertEqual(len(self.posts),1);self.assertEqual(self.revoked,['synthetic'])
    def test_live_revocation_uncertain(self):
        self.revoke_error=True
        with self.assertRaisesRegex(a.Hold,'CHECK_EMITTED; WRITE_TOKEN_REVOCATION_UNATTESTED'):self.live()
        self.assertEqual(len(self.posts),1)
    def test_live_issuance_uncertain_no_retry(self):
        self.issue_error=True
        with self.assertRaisesRegex(a.Hold,'WRITE_TOKEN_ISSUANCE_UNCERTAIN'):self.live()
        self.assertEqual(self.calls,['auth','issue']);self.assertEqual(self.posts,[])
    def test_bound_transport(self):
        class T:
            def _request(self,method,path,body):return method,path,body
        t=a.bound_transport(T,self.m,'1234')(); body=a.payload(self.m,'1234')
        self.assertEqual(t.post(body),('POST','/repos/'+a.old.REPO+'/check-runs',body))
        for k in body:
            with self.subTest(k=k),self.assertRaises(a.Hold):t.post(dict(body,**{k:'wrong'}))


# R1-BUILD-01a: exact manifest and expected remote tree entries.
V2_EXPECTED = {'schema': 1,
 'policy': 'RD-12-23-V2-R1-BUILD-01A',
 'pr': 416,
 'head': '2e53609d1e627d008e745f043b4e8909b8ed02c3',
 'base': '1e9bcd0eb8bd5c7e72ea059b3f90f72805f9cdd1',
 'parent': 'c05702fdbd85f3c8bc89dfedfb43df8aee3a85ec',
 'tree': '9c1b8205d68ca26fd1b5a3f86dc2b2e8c2c11d71',
 'branch': 'candidate/cand-prod-01'}
V2_EXPECTED_DELTA = {'.github/workflows/ap02-f2-native-device.yml': '5378b84cf48d537dff105c181a037dc7f0293590',
 '.github/workflows/mobile-01-android-probe.yml': 'f799960ac848a7dc711a83a75a5f11f21aa6576a',
 '.github/workflows/qa-appium-replacement-pilot.yml': 'aea9cc43b1f86530f7eecad921a241597e5c0e23',
 '.github/workflows/val01-native-evidence.yml': '6564f1eae2838d23e2e18502b7fe35a8ceeaf08e',
 'mobile/android-probe/.gitignore': '60ff708259ae686b99baa2bde8625465f2ae74fe',
 'mobile/android-probe/build-contract.py': '834f29d61c4c5b8b3d7ab49ae77de7409087d116',
 'mobile/android-probe/build-inventory.init.gradle': '633ccf85fd94ea2b63f8fe6599e23c31a7e818f3',
 'mobile/android-probe/gradle-8.14.8/.gitattributes': '3cec56724bc7eb7b519330c29c44a369cb8e90be',
 'mobile/android-probe/gradle-8.14.8/gradle-wrapper.jar': '02f06ab2a396743f0052e4328b0e5ac2cdd8b3d2',
 'mobile/android-probe/gradle-8.14.8/gradlew': '23d15a9367071145e9c79bb4ddf879d1fbe78b5d',
 'mobile/android-probe/gradle-8.14.8/gradlew.bat': '5eed7ee8452842305a18a4eb967442683808226a',
 'mobile/android-probe/package-lock.json': 'e6d10b0004fcf98fd5abdb15c3e50fab6efac042',
 'mobile/android-probe/probe-npm.sh': '2cee04e14a14b1375e4a773910bce85988b531fa',
 'mobile/android-probe/test_native_inventory.py': '6ad00aeb84cbdfd91ba39690d3f5eff2f63aa107',
 'mobile/android-probe/verification-metadata.xml': '171aff841a11b8307f5ef1ccdece58a47615cda4',
 'mobile/android-probe/verify-build-inventory.py': '018b89b6ec0c407634858164fbf84a642a861a22',
 'scripts/diagnostics/android-r3-admission.sh': '365666236452a36ba1c54c8eb951835f8c686791',
 'scripts/diagnostics/appium-pilot/contract.test.mjs': 'bf198e13fe028a689769dbfe3ba0cf6dadf12ac5'}
V2_EXECUTABLE = 'mobile/android-probe/gradle-8.14.8/gradlew'

def v2_fixture():
    m = V2_EXPECTED.copy()
    data = fixture(m)
    pins = dict(a.ENTRIES)
    pins.update(V2_EXPECTED_DELTA)
    data['git/trees/'+m['tree']+'?recursive=1']['tree'] = [
        {'path':path,'sha':digest,'mode':'100755' if path == V2_EXECUTABLE else '100644','type':'blob'}
        for path,digest in pins.items()]
    return m, data

class R1Build01aTests(unittest.TestCase):
    def setUp(self):
        self.m, self.data = v2_fixture()

    def plan(self):
        return a.plan(self.m,self.data.__getitem__)

    def tree(self):
        return self.data['git/trees/'+self.m['tree']+'?recursive=1']['tree']

    def check_key(self, f):
        return 'commits/'+self.m['head']+'/check-runs?per_page=100&filter='+f

    def test_exact_v2_plan(self):
        self.assertEqual(len(self.tree()),28)
        self.assertEqual(self.plan(),{'decision':'ready','candidate':self.m['head'],'workflows':12,'jobs':23,'check_id':None,'release_authorized':False})

    def test_v2_manifest_exact(self):
        self.assertEqual(a.manifest(self.m),self.m)
        for field in ('pr','head','base','parent','tree','branch','schema','policy'):
            changed=dict(self.m,**{field:{'pr':417,'schema':2,'branch':'candidate/other','policy':a.POLICY}.get(field,'f'*40)})
            with self.subTest(field=field), self.assertRaises(a.Hold):
                a.manifest(changed)

    def test_v2_pin_missing_wrong_mode_type_duplicate(self):
        for path in [x['path'] for x in self.tree()]:
            for kind in ('missing','digest','mode','type','duplicate'):
                self.m,self.data=v2_fixture(); rows=self.tree(); row=next(x for x in rows if x['path']==path)
                if kind=='missing':rows.remove(row)
                elif kind=='digest':row['sha']='0'*40
                elif kind=='mode':row['mode']='100644' if row['mode']=='100755' else '100755'
                elif kind=='type':row['type']='tree'
                else:rows.append(copy.deepcopy(row))
                with self.subTest(path=path,kind=kind),self.assertRaisesRegex(a.Hold,'policy blob drift'):
                    self.plan()

    def test_v1_not_accepted_for_v2(self):
        self.m['policy']=a.POLICY
        with self.assertRaises(a.Hold):self.plan()

    def test_v2_rejects_v1_tree(self):
        self.tree()[:]=fixture(self.m)['git/trees/'+self.m['tree']+'?recursive=1']['tree']
        with self.assertRaisesRegex(a.Hold,'policy blob drift'):self.plan()

    def test_v2_check_policy_binding(self):
        result=a.payload(self.m,'777')
        self.assertEqual(result['external_id'],'GOV-AUTO-01:'+self.m['policy']+':'+self.m['head']+':777')
        self.assertEqual(result['output'],a.OUTPUT)
        result.update(id=88,app={'id':a.APP})
        for f in ('latest','all'):
            row=self.data[self.check_key(f)];row['check_runs'].append(copy.deepcopy(result));row['total_count']+=1
        self.assertEqual(self.plan()['decision'],'already')
        self.data[self.check_key('all')]['check_runs'][-1]['external_id']=result['external_id'].replace(self.m['policy'],a.POLICY)
        with self.assertRaises(a.Hold):self.plan()

    def test_v2_does_not_inherit_historical_check(self):
        p=a.payload(historical_manifest(),'46044433279'); p.update(external_id='GOV-ADMISSION-04:'+a.old.HEAD+':46044433279',id=140661146635,app={'id':a.APP},head_sha=self.m['head'])
        key=self.check_key('all');self.data[key]['check_runs'].append(p);self.data[key]['total_count']+=1
        with self.assertRaises(a.Hold):self.plan()

    def test_v2_job_and_check_fail_closed(self):
        job_key='actions/runs/45937846094/jobs?per_page=100'
        for kind in ('job_missing','job_skipped','check_missing','check_duplicate','wrong_base','wrong_parent','wrong_tree','unprotected'):
            self.m,self.data=v2_fixture();checks=self.data[self.check_key('latest')]
            if kind=='job_missing':self.data[job_key]['jobs'].clear();self.data[job_key]['total_count']=0
            elif kind=='job_skipped':self.data[job_key]['jobs'][0]['conclusion']='skipped'
            elif kind=='check_missing':checks['check_runs'].pop(0);checks['total_count']-=1
            elif kind=='check_duplicate':checks['check_runs'].append(copy.deepcopy(checks['check_runs'][0]));checks['total_count']+=1
            elif kind=='wrong_base':self.data['branches/main']['commit']['sha']='f'*40
            elif kind=='wrong_parent':self.data['git/commits/'+self.m['head']]['parents'][0]['sha']='f'*40
            elif kind=='wrong_tree':self.data['git/commits/'+self.m['head']]['tree']['sha']='f'*40
            else:self.data['branches/main']['protected']=False
            with self.subTest(kind=kind),self.assertRaises(a.Hold):self.plan()

    def test_v2_live_synthetic_revocation_and_dedup(self):
        probe=Tests();probe.setUp();probe.m=self.m;probe.data=self.data
        out=probe.live()
        self.assertEqual(out['state'],'CHECK_EMITTED');self.assertTrue(out['token_revoked']);self.assertFalse(out['release_authorized'])
        self.assertEqual(probe.posts,[a.payload(self.m,ENV['GITHUB_RUN_ID'])]);self.assertEqual(probe.revoked,['synthetic'])
        out=probe.live();self.assertEqual(out['state'],'ALREADY_ATTESTED');self.assertEqual(len(probe.posts),1);self.assertEqual(probe.revoked,['synthetic','synthetic'])

    def test_v2_live_mutated_tree_never_posts(self):
        probe=Tests();probe.setUp();probe.m=self.m;probe.data=self.data
        self.tree()[0]['sha']='0'*40
        with self.assertRaisesRegex(a.Hold,'policy blob drift'):probe.live()
        self.assertEqual(probe.posts,[]);self.assertEqual(probe.revoked,['synthetic'])

    def test_v2_no_fallback_on_policy_mismatch(self):
        self.tree()[0]['mode']='120000'
        with self.assertRaisesRegex(a.Hold,'policy blob drift'):a.public_plan(self.m,self.data.__getitem__)

    def test_shipped_manifest_selected_policy(self):
        # Validate the operational file; never freeze ordinary V1 registration.
        m = a.load_manifest()
        if m['policy'] == a.V2_POLICY:
            self.assertEqual(m, V2_EXPECTED)
            _, data = v2_fixture()
        elif m['policy'] == a.V3_POLICY:
            self.assertEqual(m, V3_EXPECTED)
            _, data = v3_fixture()
        elif m['policy'] == 'RD-12-23-V4-OBS54':
            self.assertEqual(m, V4_EXPECTED)
            _, data = v4_fixture()
        elif m['policy'] == 'RD-12-23-V6-RD-SCA43':
            self.assertEqual(m, V6_EXPECTED)
            _, data = v6_fixture()
        else:
            self.assertEqual(m['policy'], a.POLICY)
            data = fixture(m)
        self.assertEqual(a.plan(m, data.__getitem__),
                         {'decision':'ready','candidate':m['head'],'workflows':12,
                          'jobs':23,'check_id':None,'release_authorized':False})

    def test_operational_manifest_accepts_v1_replacement(self):
        # Exercise the same operational-file test with each supported policy.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = root/'candidate.json'
            with patch.object(a,'ROOT',root):
                for expected in (V6_EXPECTED, V4_EXPECTED, V3_EXPECTED, V2_EXPECTED, historical_manifest(), future_manifest()):
                    with self.subTest(policy=expected['policy'], pr=expected['pr']):
                        candidate.write_text(json.dumps(expected), encoding='utf-8')
                        self.test_shipped_manifest_selected_policy()
                for invalid in (dict(V2_EXPECTED, policy=a.POLICY),
                                dict(V2_EXPECTED, head='f'*40),
                                dict(future_manifest(), policy='unknown')):
                    candidate.write_text(json.dumps(invalid), encoding='utf-8')
                    with self.subTest(invalid=invalid), self.assertRaises(a.Hold):
                        self.test_shipped_manifest_selected_policy()

    def test_v2_manifest_loader_independent_of_v1(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);candidate=root/'candidate.json'
            candidate.write_text(json.dumps(self.m),encoding='utf-8')
            with patch.object(a,'ROOT',root):
                self.assertEqual(a.load_manifest(),self.m)
                m=historical_manifest();self.assertEqual(a.plan(m,fixture(m).__getitem__)['decision'],'ready')

V3_EXPECTED = {'schema': 1, 'policy': 'RD-12-23-V3-BETA-CLOSE', 'pr': 416, 'head': '4b5215b488d5d9eaff4e8948cb550bc65718bd6c', 'base': '1e9bcd0eb8bd5c7e72ea059b3f90f72805f9cdd1', 'parent': '5aea3c6e9deeb9b32fd8d3cff05ea613658af052', 'tree': '7426d9751454944dbb738cb8f7ae0ed1dcaaa640', 'branch': 'candidate/cand-prod-01'}
V3_EXPECTED_DELTA = {'scripts/diagnostics/android-r3-admission.sh': 'e0ca8bae2c34eabccd785059b811674b4430fe60', '.github/workflows/browser-qualification.yml': 'ad3d06e7bb3527ea79b4bea90fd0f5cf6579cb84', '.github/workflows/ap02-f2-native-device.yml': '7f2943ed316c334bcfa2ed4dc0ddcb45ef1404bd', '.github/workflows/qa-appium-replacement-pilot.yml': '8aee8c56e37927e1340bbc3e6ee7ddbdd92b51f6', 'mobile/android-probe/probe-npm.sh': '4942ec167e5e0af1cb57509049d846bdddb563e1', 'mobile/android-probe/test_native_inventory.py': '0d6dbe98fa5d2801117972b58c923f2153ec3bc4', 'mobile/android-probe/verify-build-inventory.py': '198b3137099c0bd67238678ab3b8e004d32b6285', 'scripts/diagnostics/appium-pilot/contract.test.mjs': '4cad00641f18798f2e6ac5490c1456912e721fdf'}

def v3_fixture():
    m=V3_EXPECTED.copy(); data=fixture(m)
    pins=dict(a.ENTRIES); pins.update(V2_EXPECTED_DELTA); pins.update(V3_EXPECTED_DELTA)
    data['git/trees/'+m['tree']+'?recursive=1']['tree']=[dict(path=k,sha=v,mode='100755' if k==V2_EXECUTABLE else '100644',type='blob') for k,v in pins.items()]
    return m,data

class V3Tests(unittest.TestCase):
    def test_exact(self):
        m,data=v3_fixture(); self.assertEqual(len(a.policy_entries(m)),28); self.assertEqual(a.plan(m,data.__getitem__)['decision'],'ready')
    def test_downgrade(self):
        for policy in (a.POLICY,a.V2_POLICY):
            with self.assertRaises(a.Hold): a.manifest(dict(V3_EXPECTED,policy=policy))
    def test_all_pins(self):
        for path in a.policy_entries(V3_EXPECTED):
            for kind in ('digest','mode','type','missing','duplicate'):
                m,data=v3_fixture(); rows=data['git/trees/'+m['tree']+'?recursive=1']['tree']; row=next(r for r in rows if r['path']==path)
                if kind=='digest': row['sha']='0'*40
                elif kind=='mode': row['mode']='120000'
                elif kind=='type': row['type']='tree'
                elif kind=='missing': rows.remove(row)
                else: rows.append(copy.deepcopy(row))
                with self.subTest(path=path,kind=kind), self.assertRaisesRegex(a.Hold,'policy blob drift'): a.plan(m,data.__getitem__)
    def test_incomplete(self):
        m,data=v3_fixture(); data['actions/runs?head_sha='+m['head']+'&event=pull_request&per_page=100']['workflow_runs'].pop()
        with self.assertRaises(a.Hold): a.plan(m,data.__getitem__)
    def test_live(self):
        probe=Tests(); probe.setUp(); probe.m,probe.data=v3_fixture(); out=probe.live(); self.assertFalse(out['release_authorized']); self.assertTrue(out['token_revoked']); self.assertEqual(probe.live()['state'],'ALREADY_ATTESTED'); self.assertEqual(len(probe.posts),1)


V4_EXPECTED = {'schema': 1, 'policy': 'RD-12-23-V4-OBS54', 'pr': 416, 'head': 'ceee221a74e22e2030a46b467e172d8b26454bf3', 'base': '1e9bcd0eb8bd5c7e72ea059b3f90f72805f9cdd1', 'parent': '021d52c5e93dfdf59c46c4a8195f934fb097b74b', 'tree': '1f02eb588d952b61ca46bd3baa563f6385ba0b72', 'branch': 'candidate/cand-prod-01'}
V4_EXPECTED_DELTA = {'scripts/diagnostics/android-r3-admission.sh': '1dc8deb5841a378a13d863e3437ce05a1ed7134d'}

def v4_fixture():
    m=V4_EXPECTED.copy(); data=fixture(m)
    pins=dict(a.ENTRIES); pins.update(V2_EXPECTED_DELTA); pins.update(V3_EXPECTED_DELTA); pins.update(V4_EXPECTED_DELTA)
    data['git/trees/'+m['tree']+'?recursive=1']['tree']=[dict(path=k,sha=v,mode='100755' if k==V2_EXECUTABLE else '100644',type='blob') for k,v in pins.items()]
    return m,data

class V4Tests(unittest.TestCase):
    def test_exact(self):
        m,data=v4_fixture()
        self.assertEqual(a.manifest(m),m)
        self.assertEqual(len(a.policy_entries(m)),28)
        self.assertEqual(a.plan(m,data.__getitem__),{'decision':'ready','candidate':m['head'],'workflows':12,'jobs':23,'check_id':None,'release_authorized':False})
    def test_exact_manifest_and_no_downgrade(self):
        for field in ('pr','head','base','parent','tree','branch','schema'):
            with self.subTest(field=field),self.assertRaises(a.Hold):
                a.manifest(dict(V4_EXPECTED,**{field:{'pr':417,'schema':2,'branch':'candidate/other'}.get(field,'f'*40)}))
        for policy in (a.POLICY,a.V2_POLICY,a.V3_POLICY):
            with self.subTest(policy=policy),self.assertRaises(a.Hold): a.manifest(dict(V4_EXPECTED,policy=policy))
    def test_all_pins(self):
        for path in [x['path'] for x in v4_fixture()[1]['git/trees/'+V4_EXPECTED['tree']+'?recursive=1']['tree']]:
            for kind in ('digest','mode','type','missing','duplicate'):
                m,data=v4_fixture(); rows=data['git/trees/'+m['tree']+'?recursive=1']['tree']; row=next(r for r in rows if r['path']==path)
                if kind=='digest': row['sha']='0'*40
                elif kind=='mode': row['mode']='120000'
                elif kind=='type': row['type']='tree'
                elif kind=='missing': rows.remove(row)
                else: rows.append(copy.deepcopy(row))
                with self.subTest(path=path,kind=kind), self.assertRaisesRegex(a.Hold,'policy blob drift'): a.plan(m,data.__getitem__)
    def test_old_v3_pin_refused(self):
        m,data=v4_fixture(); row=next(r for r in data['git/trees/'+m['tree']+'?recursive=1']['tree'] if r['path']=='scripts/diagnostics/android-r3-admission.sh'); row['sha']=V3_EXPECTED_DELTA[row['path']]
        with self.assertRaisesRegex(a.Hold,'policy blob drift'): a.public_plan(m,data.__getitem__)
    def test_superseded_obs44_manifest_and_pin_refused(self):
        previous=dict(V4_EXPECTED,policy='RD-12-23-V4-OBS44',head='d3cadb5088673a36ceed0c399b19f8887e944689',parent='8c28e74d7c2fbbcf1f156e0fe985af5cdc843f2c',tree='43e18d0b8282565e454764acaab8a8edf9822ea6')
        for policy in (previous['policy'], a.V4_POLICY):
            with self.assertRaises(a.Hold): a.manifest(dict(previous,policy=policy))
        m,data=v4_fixture(); row=next(r for r in data['git/trees/'+m['tree']+'?recursive=1']['tree'] if r['path']=='scripts/diagnostics/android-r3-admission.sh'); row['sha']='3e3bed9b36298a35eba7735043f9f538045d5e48'
        with self.assertRaisesRegex(a.Hold,'policy blob drift'): a.public_plan(m,data.__getitem__)
    def test_superseded_obs50_manifest_and_pin_refused(self):
        previous={'schema': 1, 'policy': 'RD-12-23-V4-OBS50', 'pr': 416, 'head': '3a00415af0c703b5d22a8ae4beb36ae987a4d873', 'base': '1e9bcd0eb8bd5c7e72ea059b3f90f72805f9cdd1', 'parent': 'd3cadb5088673a36ceed0c399b19f8887e944689', 'tree': '1cf4427adbf350fa00e436429c673ee35c04ef89', 'branch': 'candidate/cand-prod-01'}
        for policy in (previous['policy'], a.V4_POLICY):
            with self.assertRaises(a.Hold): a.manifest(dict(previous,policy=policy))
        m,data=v4_fixture(); row=next(r for r in data['git/trees/'+m['tree']+'?recursive=1']['tree'] if r['path']=='scripts/diagnostics/android-r3-admission.sh'); row['sha']='3f2621b48f0a2f81c1f01656cb139497ea010597'
        with self.assertRaisesRegex(a.Hold,'policy blob drift'): a.public_plan(m,data.__getitem__)
    def test_superseded_obs52_manifest_and_pin_refused(self):
        previous={'schema': 1, 'policy': 'RD-12-23-V4-OBS52', 'pr': 416, 'head': '021d52c5e93dfdf59c46c4a8195f934fb097b74b', 'base': '1e9bcd0eb8bd5c7e72ea059b3f90f72805f9cdd1', 'parent': '3a00415af0c703b5d22a8ae4beb36ae987a4d873', 'tree': 'b84199f5a9e55631fb90a6c0acde5831972fc838', 'branch': 'candidate/cand-prod-01'}
        for policy in (previous['policy'], a.V4_POLICY, a.POLICY):
            with self.assertRaises(a.Hold): a.manifest(dict(previous,policy=policy))
        m,data=v4_fixture(); row=next(r for r in data['git/trees/'+m['tree']+'?recursive=1']['tree'] if r['path']=='scripts/diagnostics/android-r3-admission.sh'); row['sha']='592086068e5e6a26b066849754e8e7d15afecb84'
        with self.assertRaisesRegex(a.Hold,'policy blob drift'): a.public_plan(m,data.__getitem__)
    def test_job_check_provenance(self):
        for kind in ('missing','duplicate','skipped','wrong_app','wrong_head','wrong_suite','unprotected','wrong_parent','wrong_tree','wrong_repo','repeat','wrong_pr'):
            m,data=v4_fixture(); j=data['actions/runs/45937846094/jobs?per_page=100']; c=data['commits/'+m['head']+'/check-runs?per_page=100&filter=latest']; w=data['actions/runs/45937846094']; co=data['git/commits/'+m['head']]
            if kind=='missing': j['jobs'].clear();j['total_count']=0
            elif kind=='duplicate': c['check_runs'].append(copy.deepcopy(c['check_runs'][0]));c['total_count']+=1
            elif kind=='skipped': j['jobs'][0]['conclusion']='skipped'
            elif kind=='wrong_app': c['check_runs'][0]['app']['id']=0
            elif kind=='wrong_head': c['check_runs'][0]['head_sha']='0'*40
            elif kind=='wrong_suite': c['check_runs'][0]['check_suite']['id']=0
            elif kind=='unprotected': data['branches/main']['protected']=False
            elif kind=='wrong_parent': co['parents'][0]['sha']='0'*40
            elif kind=='wrong_tree': co['tree']['sha']='0'*40
            elif kind=='wrong_repo': w['head_repository']['id']=0
            elif kind=='repeat': w['run_attempt']=2
            else: w['pull_requests']=[]
            with self.subTest(kind=kind),self.assertRaises(a.Hold): a.plan(m,data.__getitem__)
    def test_live_revocation_idempotence_and_no_release(self):
        probe=Tests();probe.setUp();probe.m,probe.data=v4_fixture()
        out=probe.live();self.assertEqual(out['state'],'CHECK_EMITTED');self.assertTrue(out['token_revoked']);self.assertFalse(out['release_authorized'])
        self.assertEqual(probe.posts,[a.payload(probe.m,ENV['GITHUB_RUN_ID'])]);self.assertEqual(probe.revoked,['synthetic'])
        self.assertEqual(probe.live()['state'],'ALREADY_ATTESTED');self.assertEqual(len(probe.posts),1);self.assertEqual(probe.revoked,['synthetic','synthetic'])
    def test_wrong_attestation_no_emission(self):
        for kind in ('app','external_id','details_url','head_sha'):
            probe=Tests();probe.setUp();probe.m,probe.data=v4_fixture(); c=dict(a.payload(probe.m,'777'),id=88,app={'id':a.APP})
            c[kind]={'id':0} if kind=='app' else 'wrong';probe.add_check(c)
            with self.subTest(kind=kind),self.assertRaises(a.Hold): probe.live()
            self.assertEqual(probe.posts,[]);self.assertEqual(probe.revoked,['synthetic'])
    def test_live_pin_drift_no_emission(self):
        probe=Tests();probe.setUp();probe.m,probe.data=v4_fixture();probe.data['git/trees/'+probe.m['tree']+'?recursive=1']['tree'][0]['sha']='0'*40
        with self.assertRaisesRegex(a.Hold,'policy blob drift'):probe.live()
        self.assertEqual(probe.posts,[]);self.assertEqual(probe.revoked,['synthetic'])


# RD-SCA-43: independent exact manifest and expected tree entries.
V6_EXPECTED = {'schema': 1, 'policy': 'RD-12-23-V6-RD-SCA43', 'pr': 416, 'head': '7f84daacc54df09cbbdc232188bf352648129639', 'base': '1e9bcd0eb8bd5c7e72ea059b3f90f72805f9cdd1', 'parent': '2fb2fe5864a736edf5a6d5fe424e80b69e439fc9', 'tree': '600fda4e6c1b34be0a0a202b949de5be8752b8bd', 'branch': 'candidate/cand-prod-01'}
V6_EXPECTED_PINS = {
    '.github/workflows/ap02-f2-native-device.yml': ('cdcd7cfc6da99f40d5824d943c778067042b95e1', '100644', 'blob'),
    '.github/workflows/behavior-integrity-qualification.yml': ('d0205c714ef623348cf398c411f81d0f5c387461', '100644', 'blob'),
    '.github/workflows/beta2-archive-compatibility.yml': ('e4b8b92adb988c715950f0d0417f4b93fac18d71', '100644', 'blob'),
    '.github/workflows/beta2-reference-qualification.yml': ('f0f710669a3c1ebc5ce3b1d6632cdf707d0dd5d7', '100644', 'blob'),
    '.github/workflows/browser-qualification.yml': ('ad3d06e7bb3527ea79b4bea90fd0f5cf6579cb84', '100644', 'blob'),
    '.github/workflows/flow-03-contract-qualification.yml': ('c7d899776f00cab27dedcd95cbd1247bf1cb04d9', '100644', 'blob'),
    '.github/workflows/header-01-isolated-qualification.yml': ('63a702f1cb45888efb8f7c33a44cb100344bc51c', '100644', 'blob'),
    '.github/workflows/mobile-01-android-probe.yml': ('da30a634c59b9334e4abf5c9fe30db412a3fe210', '100644', 'blob'),
    '.github/workflows/mobile-density-02-qualification.yml': ('8443ac7dcd15e2703812051cfe34bcbcf4e74ce6', '100644', 'blob'),
    '.github/workflows/nav-context-01-isolated-qualification.yml': ('eb366d463f3ab62bf1ad81c80820ab6680d5e1a0', '100644', 'blob'),
    '.github/workflows/predeploy-security-qualification.yml': ('a46b6a9a4a0c846312ae794b1c246dd4d4eaa76f', '100644', 'blob'),
    '.github/workflows/qa-appium-replacement-pilot.yml': ('c536f1dfd1339f92cab4d00a79711f177a3c9960', '100644', 'blob'),
    '.github/workflows/qualification-invariants.yml': ('e95265520a314b44b2b43bf3e9fe7fd0a9caf90e', '100644', 'blob'),
    '.github/workflows/val01-native-evidence.yml': ('0d37649f0447569285f3faf363fa5d4fa7ed2728', '100644', 'blob'),
    'mobile/android-probe/.gitignore': ('d1629c13011e469a0393248e4a0bccb176db27d2', '100644', 'blob'),
    'mobile/android-probe/README.md': ('ff5a59df5046b305ab969037821534986b74f815', '100644', 'blob'),
    'mobile/android-probe/acquire-lint-sca.sh': ('2100972524370b21daa0f7efe452496f6b2b7ee8', '100644', 'blob'),
    'mobile/android-probe/build-contract.py': ('7c8c6910a52551c686706e2f6f80b7a836d51ea8', '100644', 'blob'),
    'mobile/android-probe/build-inventory.init.gradle': ('633ccf85fd94ea2b63f8fe6599e23c31a7e818f3', '100644', 'blob'),
    'mobile/android-probe/gradle-8.14.8/.gitattributes': ('3cec56724bc7eb7b519330c29c44a369cb8e90be', '100644', 'blob'),
    'mobile/android-probe/gradle-8.14.8/gradle-wrapper.jar': ('02f06ab2a396743f0052e4328b0e5ac2cdd8b3d2', '100644', 'blob'),
    'mobile/android-probe/gradle-8.14.8/gradlew': ('23d15a9367071145e9c79bb4ddf879d1fbe78b5d', '100755', 'blob'),
    'mobile/android-probe/gradle-8.14.8/gradlew.bat': ('5eed7ee8452842305a18a4eb967442683808226a', '100644', 'blob'),
    'mobile/android-probe/lint-graph-fixture.json': ('d5a83ec4c5bdaa8dc7d749d37cdb3ac28b76a885', '100644', 'blob'),
    'mobile/android-probe/lint-graph-reference.json': ('5923d18122abaf0abc74b3ea82b53906a98f6e06', '100644', 'blob'),
    'mobile/android-probe/lint-inventory.init.gradle': ('12d1f2f16cb58102edc99de0c27c923800abb06a', '100644', 'blob'),
    'mobile/android-probe/lint-security.init.gradle': ('e10394de13c7a3bad4c10cc89e6123799ef75881', '100644', 'blob'),
    'mobile/android-probe/package-lock.json': ('835612fdb24bac607569d591b415366a6c1f916d', '100644', 'blob'),
    'mobile/android-probe/package.json': ('c0866446654b8661ef89667ef3bd107691b19c7f', '100644', 'blob'),
    'mobile/android-probe/probe-npm.sh': ('4942ec167e5e0af1cb57509049d846bdddb563e1', '100644', 'blob'),
    'mobile/android-probe/test_lint_inventory.py': ('06a9cec575cca2a4f66892cd2717d2c0e5c168ad', '100644', 'blob'),
    'mobile/android-probe/test_native_inventory.py': ('0d6dbe98fa5d2801117972b58c923f2153ec3bc4', '100644', 'blob'),
    'mobile/android-probe/verification-metadata.xml': ('4c8396185b717457b5b3bfd8aa51b8c6f110604f', '100644', 'blob'),
    'mobile/android-probe/verify-build-inventory.py': ('198b3137099c0bd67238678ab3b8e004d32b6285', '100644', 'blob'),
    'mobile/android-probe/verify-lint-inventory.py': ('1825f28f288c2227833699b68d3d44a8b7033709', '100644', 'blob'),
    'scripts/diagnostics/android-r3-admission.sh': ('f27c9aec4c8b2c256975498053daaacbcba6000d', '100644', 'blob'),
    'scripts/diagnostics/appium-pilot/contract.test.mjs': ('5b49b04dcb5221a29c46f9dfa66ae9531008c8fb', '100644', 'blob'),
    'src/security/mobile01AndroidProbeContract.test.ts': ('a14317754a530058298d804943e632f2fbd51b4a', '100644', 'blob'),
    'src/security/mobile01AndroidVisualContract.test.ts': ('494680f00ec9ca287c49d16ae558e830acce686d', '100644', 'blob'),
}

def v6_fixture():
    m=V6_EXPECTED.copy(); data=fixture(m)
    data['git/trees/'+m['tree']+'?recursive=1']['tree']=[dict(path=k,sha=v[0],mode=v[1],type=v[2]) for k,v in V6_EXPECTED_PINS.items()]
    return m,data

class V6Tests(unittest.TestCase):
    def test_exact(self):
        m,data=v6_fixture(); self.assertEqual(a.manifest(m),m)
        self.assertEqual(len(V6_EXPECTED_PINS),39)
        self.assertEqual(a.policy_entries(m),V6_EXPECTED_PINS)
        self.assertEqual(a.plan(m,data.__getitem__),{'decision':'ready','candidate':m['head'],'workflows':12,'jobs':23,'check_id':None,'release_authorized':False})
    def test_identity_and_no_downgrade(self):
        for field in ('pr','head','base','parent','tree','branch','schema'):
            with self.subTest(field=field),self.assertRaises(a.Hold):
                a.manifest(dict(V6_EXPECTED,**{field:{'pr':417,'schema':2,'branch':'candidate/other'}.get(field,'f'*40)}))
        for policy in (a.POLICY,a.V2_POLICY,a.V3_POLICY,a.V4_POLICY,'RD-12-23-V5-OBS65'):
            with self.subTest(policy=policy),self.assertRaises(a.Hold):a.manifest(dict(V6_EXPECTED,policy=policy))
    def test_all_pins(self):
        for path in V6_EXPECTED_PINS:
            for kind in ('digest','mode','type','missing','duplicate'):
                m,data=v6_fixture(); rows=data['git/trees/'+m['tree']+'?recursive=1']['tree']; row=next(r for r in rows if r['path']==path)
                if kind=='digest': row['sha']='0'*40
                elif kind=='mode': row['mode']='120000'
                elif kind=='type': row['type']='tree'
                elif kind=='missing': rows.remove(row)
                else: rows.append(copy.deepcopy(row))
                with self.subTest(path=path,kind=kind),self.assertRaisesRegex(a.Hold,'policy blob drift'):a.plan(m,data.__getitem__)
    def test_job_check_provenance(self):
        for kind in ('missing','duplicate','skipped','wrong_app','wrong_head','wrong_suite','unprotected','wrong_parent','wrong_tree','wrong_repo','repeat','wrong_pr','no_runs'):
            m,data=v6_fixture(); j=data['actions/runs/45937846094/jobs?per_page=100']; c=data['commits/'+m['head']+'/check-runs?per_page=100&filter=latest']; w=data['actions/runs/45937846094']; co=data['git/commits/'+m['head']]
            if kind=='missing': j['jobs'].clear();j['total_count']=0
            elif kind=='duplicate': c['check_runs'].append(copy.deepcopy(c['check_runs'][0]));c['total_count']+=1
            elif kind=='skipped': j['jobs'][0]['conclusion']='skipped'
            elif kind=='wrong_app': c['check_runs'][0]['app']['id']=0
            elif kind=='wrong_head': c['check_runs'][0]['head_sha']='0'*40
            elif kind=='wrong_suite': c['check_runs'][0]['check_suite']['id']=0
            elif kind=='unprotected': data['branches/main']['protected']=False
            elif kind=='wrong_parent': co['parents'][0]['sha']='0'*40
            elif kind=='wrong_tree': co['tree']['sha']='0'*40
            elif kind=='wrong_repo': w['head_repository']['id']=0
            elif kind=='repeat': w['run_attempt']=2
            elif kind=='wrong_pr': w['pull_requests']=[]
            else: data['actions/runs?head_sha='+m['head']+'&event=pull_request&per_page=100']={'total_count':0,'workflow_runs':[]}
            with self.subTest(kind=kind),self.assertRaises(a.Hold):a.plan(m,data.__getitem__)
    def test_live_revocation_idempotence_and_no_release(self):
        probe=Tests();probe.setUp();probe.m,probe.data=v6_fixture()
        out=probe.live();self.assertEqual(out['state'],'CHECK_EMITTED');self.assertTrue(out['token_revoked']);self.assertFalse(out['release_authorized'])
        self.assertEqual(probe.posts,[a.payload(probe.m,ENV['GITHUB_RUN_ID'])]);self.assertEqual(probe.revoked,['synthetic'])
        self.assertEqual(probe.live()['state'],'ALREADY_ATTESTED');self.assertEqual(len(probe.posts),1);self.assertEqual(probe.revoked,['synthetic','synthetic'])
    def test_wrong_attestation_no_emission(self):
        for kind in ('app','external_id','details_url','head_sha'):
            probe=Tests();probe.setUp();probe.m,probe.data=v6_fixture(); c=dict(a.payload(probe.m,'777'),id=88,app={'id':a.APP})
            c[kind]={'id':0} if kind=='app' else 'wrong';probe.add_check(c)
            with self.subTest(kind=kind),self.assertRaises(a.Hold):probe.live()
            self.assertEqual(probe.posts,[]);self.assertEqual(probe.revoked,['synthetic'])
    def test_live_verifier_drift_no_emission(self):
        probe=Tests();probe.setUp();probe.m,probe.data=v6_fixture()
        row=next(r for r in probe.data['git/trees/'+probe.m['tree']+'?recursive=1']['tree'] if r['path']=='scripts/diagnostics/android-r3-admission.sh');row['sha']='0'*40
        with self.assertRaisesRegex(a.Hold,'policy blob drift'):probe.live()
        self.assertEqual(probe.posts,[]);self.assertEqual(probe.revoked,['synthetic'])

if __name__=='__main__':unittest.main(verbosity=2)
