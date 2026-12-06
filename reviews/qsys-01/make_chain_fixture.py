"""Fixed synthetic inputs for the chain pilot; never a real authorization."""
import json,sys
from composed_lab import *
repo=sys.argv[1];anchor=CASES['historical_416'];pm=anchor['manifest'];_,old,_=expected(repo,anchor)
records=[]
# Only this fixture generator selects the historical objects. The validator does not.
for head in ('100edc3bcd878827cabcd2df65ad5fd3b79d34fb','cfacf9680e049472f96c726b4e8f2e2999c6a7bc'):
    o=p.observe(repo,head,pm['base'],old)
    m=dict(schema=1,policy_digest=p.digest(POLICY),repository=pm['repository'],pr=pm['pr'],branch=pm['branch'],scope='synthetic_only',**{k:v for k,v in o.items() if k!='pins'})
    m['predecessor_manifest_digest']=p.digest(pm);m['purpose']='SOURCE_ONLY_DIAGNOSTIC'
    new={r['path']:(r['sha'],r['mode'],r['type']) for r in o['pins']}
    trans=[dict(path=k,before=list(old[k]),after=list(new[k])) for k in sorted(old) if old[k]!=new[k]]
    assert m['parent']==pm['head']
    records.append({'manifest':m,'observation':o,'pin_transitions':trans});pm=m;old=new
assert len(records[0]['pin_transitions'])==1 and not records[1]['pin_transitions']
fixture={'anchor':anchor,'records':records}
auth={'kind':'SYNTHETIC_SUCCESSOR_FIXTURE_ONLY','policy_digest':p.digest(POLICY),'anchor_manifest_digest':p.digest(anchor['manifest']),'record_digests':[p.digest(c) for c in records]}
for n,obj in [('chain-fixture.json',fixture),('chain-authority.json',auth)]: (D/n).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
