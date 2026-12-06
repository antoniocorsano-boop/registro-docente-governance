"""QSYS-01C laboratory only. Never emits admission, proof or release authorization."""
import hashlib,json,re,subprocess
from datetime import datetime,timezone
from pathlib import Path
OID=re.compile(r'^[0-9a-f]{40}$'); SHA=re.compile(r'^[0-9a-f]{64}$')
REG='qualification/invariants.v1.json'
def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def sha(data):return hashlib.sha256(data).hexdigest()
def git(repo,*args):return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL)
def object_file(repo,obj,path):
    if not OID.fullmatch(obj):raise ValueError('invalid object')
    return git(repo,'show',obj+':'+path)
def safe_path(p):return isinstance(p,str) and re.fullmatch(r'[A-Za-z0-9_./-]+',p) and all(x not in ('','.','..') for x in p.split('/'))
def snapshot(repo,obj,paths):
    if not OID.fullmatch(obj) or not paths or len(set(paths))!=len(paths):raise ValueError('invalid scope')
    result={}
    for p in sorted(paths):
        if not safe_path(p):raise ValueError('invalid path')
        raw=git(repo,'ls-tree','-z',obj,'--',p).split(b'\0'); entries=[x for x in raw if x];
        if len(entries)!=1:raise ValueError('missing or ambiguous path '+p)
        meta,name=entries[0].split(b'\t',1); mode,kind,oid=meta.decode().split()
        if name.decode()!=p or kind!='blob' or mode not in ('100644','100755') or not OID.fullmatch(oid):raise ValueError('invalid object '+p)
        result[p]={'mode':mode,'blob':oid}
    return result

def validate_extension(original,proposal):
    # Strict append-only rule for this prototype. Historical transitions require separate ratification.
    if set(original)!=set(proposal) or proposal.get('schemaVersion')!=original.get('schemaVersion'):raise ValueError('schema changed')
    if proposal['guardedRoots'][:len(original['guardedRoots'])]!=original['guardedRoots'] or len(set(proposal['guardedRoots']))!=len(proposal['guardedRoots']):raise ValueError('root coverage changed')
    a=original['invariants']; b=proposal['invariants']
    if b[:len(a)]!=a:raise ValueError('published invariant changed')
    ids=[i['id'] for i in b];
    if len(set(ids))!=len(ids):raise ValueError('duplicate invariant')
    for i in b[len(a):]:
        if not i['impactPaths'] or not i['tests'] or not all(safe_path(p) for p in i['impactPaths']+i['tests']+i.get('browserSmoke',[])):raise ValueError('new invariant missing exact scope')
    return len(b)-len(a)

def check_bound_registry(repo,base,candidate,expected_digest,checkout=None):
    old=object_file(repo,base,REG); new=object_file(repo,candidate,REG)
    if not SHA.fullmatch(expected_digest) or sha(new)!=expected_digest:raise ValueError('registry not bound to approved fixture')
    if checkout is not None and Path(checkout).read_bytes()!=new:raise ValueError('checkout mismatch')
    previous=json.loads(old); proposal=json.loads(new); added=validate_extension(previous,proposal)
    for inv in proposal['invariants'][len(previous['invariants']):]:snapshot(repo,candidate,list(dict.fromkeys(inv['impactPaths']+inv['tests']+inv.get('browserSmoke',[]))))
    return added

def date(x):
    d=datetime.fromisoformat(x.replace('Z','+00:00'))
    if d.tzinfo is None:raise ValueError('timezone required')
    return d.astimezone(timezone.utc)

def evaluate(repo,record,authority,request):
    """Authority is a synthetic independently supplied fixture, not a real trusted issuer.
    Records never earn qualification. Cross-candidate use is contextual only."""
    def out(status,reason):return {'status':status,'reason':reason,'qualification':'HOLD','admission':'HOLD','release_authorized':False}
    try:
        if authority.get('mode')!='SYNTHETIC_LAB_ONLY':return out('HOLD','unsupported authority')
        if record['id'] not in authority['records'] or authority['records'][record['id']]!=sha(canonical(record)):return out('HOLD','receipt not independently bound')
        if authority['revocation_status']!='CHECKED_SYNTHETIC' or record['id'] in authority['revoked']:return out('HOLD','revocation unknown or revoked')
        if record['status']!='PASS' or date(record['issued'])>date(request['as_of']) or date(record['expires'])<=date(request['as_of']):return out('HOLD','receipt stale, future or non-PASS')
        if not OID.fullmatch(record['commit']) or not OID.fullmatch(request['candidate']):return out('HOLD','invalid identity')
        if record['policy']!=request['policy'] or record['environment']!=request['environment'] or record['perimeter']!=request['perimeter']:return out('REQUALIFY','policy, environment or perimeter changed')
        if record['kind']!=request['kind'] or record['scope']!=request['scope']:return out('REQUALIFY','scope changed')
        if record['snapshot']!=snapshot(repo,record['commit'],record['scope']):return out('HOLD','historical receipt does not match Git')
        if snapshot(repo,request['candidate'],request['scope'])!=record['snapshot']:return out('REQUALIFY','input or file mode changed')
        if request['kind']!='COMPONENT_CONTEXT' or request['mandatory_exact_sha'] is not False:return out('REQUALIFY','exact candidate gate remains mandatory')
        if record['closure']!='SYNTHETIC_REVIEWED' or request['closure']!='SYNTHETIC_REVIEWED':return out('HOLD','dependency closure unverified')
        return out('REUSE_CONTEXT','unchanged inputs under synthetic scope; not a new PASS')
    except (KeyError,ValueError,TypeError,AttributeError,subprocess.CalledProcessError):return out('HOLD','missing or invalid evidence')
