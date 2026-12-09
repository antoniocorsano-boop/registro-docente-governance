"""Offline, non-emitting comparison only. No live credentials or transport.
The original V6 module is unmodified. Its read-only plan code object is reused
with two deliberately isolated fixture adapters; this is not an operational patch.
"""
import copy,json,sys,types,subprocess
from pathlib import Path
D=Path(__file__).resolve().parent
B=D/'input/RD-QSYS-01B'
sys.path[:0]=[str(B/'original-v6'),str(B),str(D/'input/RD-QSYS-01C')]
import gov_auto as v6
import prototype as p
import evidence_preflight as e
from test_gov_auto import fixture
POLICY=json.loads((B/'policy.json').read_text())
AUTH=json.loads((B/'synthetic-authority.json').read_text())
CASES=json.loads((B/'cases.json').read_text())
def exact_json(left,right):
    """Type-preserving equality for parsed JSON, including nested values."""
    if type(left) is not type(right):return False
    if type(left) is dict:
        return left.keys()==right.keys() and all(exact_json(left[k],right[k]) for k in left)
    if type(left) is list:
        return len(left)==len(right) and all(exact_json(a,b) for a,b in zip(left,right))
    return left==right

def strict_authority_json(raw):
    """Reject duplicate object keys before checking the synthetic authority."""
    def unique_pairs(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('duplicate authority key')
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=unique_pairs)

# Deliberately limited to the exact original workflow/check matrix and pins.
def inventory(repo,ref):
    out={}
    for row in subprocess.check_output(['git','--git-dir',str(repo),'ls-tree','-rz',ref]).split(b'\0'):
        if row:
            meta,path=row.split(b'\t',1); mode,kind,oid=meta.decode().split(); out[path.decode()]={'sha':oid,'mode':mode,'type':kind}
    return out

def expected(repo,case):
    m=case['manifest']; obs=p.observe(repo,m['head'],m['base'],[r['path'] for r in POLICY['pin_baseline']])
    if not exact_json(obs,case['observation']):raise v6.Hold('local Git/fixture mismatch')
    q=p.check(POLICY,m,obs,AUTH)
    if q['preflight']!='PASS_SYNTHETIC':raise v6.Hold(q['reason'])
    # Binding to the actual original matrix rather than merely the counts.
    matrix=[{'id':i,'path':v6.PATHS[i][0],'jobs':list(v6.JOBS[i])} for i in sorted(v6.JOBS)]
    if not exact_json(POLICY['workflows'],matrix):raise v6.Hold('matrix drift')
    historical=m['head']==v6.V6_MANIFEST['head']
    vm={k:m[k] for k in ('pr','head','base','parent','tree','branch')}
    vm.update(schema=1,policy=v6.V6_POLICY if historical else 'QSYS-SYNTHETIC-'+p.digest(m))
    pins={r['path']:(r['sha'],r['mode'],r['type']) for r in obs['pins']}
    if historical and (not exact_json(vm,v6.V6_MANIFEST) or pins!=v6.policy_entries(vm)):raise v6.Hold('historical drift')
    return vm,pins,historical

def fixture_for(repo,label):
    vm,pins,hist=expected(repo,CASES[label]); data=fixture(vm)
    data['git/trees/'+vm['tree']+'?recursive=1']['tree']=[dict(path=k,**val) for k,val in sorted(inventory(repo,vm['head']).items())]
    return vm,data

def _composed(expected_fn,vm,data,env):
    out={'qualification':'HOLD','admission':'HOLD','release_authorized':False,'mode':'SYNTHETIC_LAB_ONLY'}
    try:
        em,pins,hist=expected_fn()
        if not exact_json(vm,em) or type(data) is not dict or type(env) is not dict:raise v6.Hold('fixture identity')
        v6.context(env)
        calls=[]
        def read(path):
            calls.append(path); return copy.deepcopy(data[path])
        if hist:
            result=v6.plan(vm,read)
        else:
            def exact(m):
                v6.need(type(m) is dict and exact_json(m,em),'synthetic manifest mismatch');return m.copy()
            def pinned(m):
                exact(m);return pins.copy()
            # Exact original read-only plan bytecode, isolated globals; no emission.
            ns={k:getattr(v6,k) for k in ('final_candidate','need','complete','JOBS','number','PATHS','old','attestation')}
            ns.update(manifest=exact,policy_entries=pinned)
            plan=types.FunctionType(v6.plan.__code__,ns,'synthetic_read_only_plan')
            result=plan(vm,read)
        return dict(out,comparison='PASS_SYNTHETIC',original_plan_decision=result['decision'],reads=len(calls))
    except (v6.Hold,p.Hold,KeyError,ValueError,TypeError,AttributeError,IndexError,subprocess.CalledProcessError) as ex:
        return dict(out,comparison='HOLD',reason=str(ex) if isinstance(ex,(v6.Hold,p.Hold)) else 'missing/invalid fixture')

def composed(repo,case,vm,data,env):
    """Only in-memory synthetic data is accepted. No injected network callback."""
    return _composed(lambda:expected(repo,case),vm,data,env)

def expected_successor(repo,chain):
    # Generic ordered sequence of direct descendants, anchored to an already
    # qualified historical fixture. The authority input is synthetic and fixed.
    try:
        a=strict_authority_json((D/'chain-authority.json').read_text(encoding='utf-8',errors='strict'))
    except (OSError, ValueError, RecursionError) as exc:
        raise v6.Hold('successor authority unavailable') from exc
    anchor=chain['anchor'];records=chain['records'];pm=anchor['manifest'];_,old,hist=expected(repo,anchor)
    v6.need(hist,'historical anchor required')
    v6.need(type(records) is list and 0<len(records)<=100,'chain length')
    v6.need(exact_json(a,{'kind':'SYNTHETIC_SUCCESSOR_FIXTURE_ONLY','policy_digest':p.digest(POLICY),'anchor_manifest_digest':p.digest(pm),'record_digests':[p.digest(c) for c in records]}),'successor authority unavailable')
    seen={pm['head']}
    for case in records:
        m=case['manifest']
        v6.need(set(m)==p.KEYS|{'predecessor_manifest_digest','purpose'} and m['purpose']=='SOURCE_ONLY_DIAGNOSTIC','source-only successor fields')
        v6.need(m['predecessor_manifest_digest']==p.digest(pm) and m['parent']==pm['head'] and m['head'] not in seen,'exact predecessor chain')
        v6.need(all(exact_json(m[k],pm[k]) for k in ('schema','policy_digest','repository','pr','branch','scope','base','applicationId')),'stable policy/scope binding')
        obs=p.observe(repo,m['head'],m['base'],old)
        v6.need(exact_json(obs,case['observation']) and all(exact_json(m[k],obs[k]) for k in p.OBS-{'pins'}),'local successor observation')
        v6.need(type(m['versionCode']) is int and type(m['predecessorVersion']) is int and exact_json(m['predecessorVersion'],pm['versionCode']) and m['versionCode']>=m['predecessorVersion'],'version history')
        v6.need(isinstance(m['versionName'],str) and bool(m['versionName']),'version name')
        # Inherited effective pins come from the already validated preceding
        # fixture, not from a self-declared transition on the new manifest.
        new={k:(r['sha'],r['mode'],r['type']) for k,r in p.unique(obs['pins']).items()}
        v6.need(set(new)==set(old),'pin inventory changed')
        changes=[dict(path=k,before=list(old[k]),after=list(new[k])) for k in sorted(old) if old[k]!=new[k]]
        v6.need(changes==case['pin_transitions'],'exact successor pin transitions')
        for ch in changes:
            k=ch['path'];before=dict(zip(('sha','mode','type'),ch['before']));after=dict(zip(('sha','mode','type'),ch['after']))
            v6.need(dict(path=k,before=before,after=after) in obs['delta'],'transition not observed in Git')
        seen.add(m['head']);pm=m;old=new
    vm={k:pm[k] for k in ('pr','head','base','parent','tree','branch')};vm.update(schema=1,policy='QSYS-SYNTHETIC-'+p.digest(pm))
    return vm,old,False

def composed_successor(repo,case,vm,data,env):
    return _composed(lambda:expected_successor(repo,case),vm,data,env)

def contextual_decision(repo,record,authority,request,static_paths):
    """No reviewed label may establish closure. Tracked local inputs are
    re-read from Git; incomplete external/dynamic/runtime closure stays HOLD.
    static_paths is a diagnostic hint only: omission cannot yield reuse.
    """
    base=e.evaluate(repo,record,authority,request)
    if base['status']!='REUSE_CONTEXT':return base
    out={k:base[k] for k in ('qualification','admission','release_authorized')}
    try:
        a=inventory(repo,record['commit']);b=inventory(repo,request['candidate'])
        changed=sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
        if any(k not in a and k not in b for k in static_paths):raise ValueError('unknown static path')
        overlap=sorted(set(changed)&set(static_paths))
        if overlap:return dict(out,status='REQUALIFY',reason='observed changed local dependency',changed_dependencies=overlap,tracked_changed=len(changed))
        # Whole tracked tree is a conservative envelope; it cannot prove completeness.
        return dict(out,status='HOLD',reason='complete environment/dependency closure not proven',changed_dependencies=[],tracked_changed=len(changed))
    except (KeyError,ValueError,TypeError,AttributeError,subprocess.CalledProcessError):return dict(out,status='HOLD',reason='invalid context')
