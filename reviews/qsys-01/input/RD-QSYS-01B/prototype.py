"""QSYS-01B diagnostic-only data model. No real admission, no transport, no credentials.
All authority records in this module's test harness are simulated, not authentic approvals.
"""
import hashlib,json,re,subprocess
from pathlib import Path
class Hold(Exception): pass
def need(ok,why):
    if not ok: raise Hold(why)
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def sha(x): return isinstance(x,str) and re.fullmatch('[0-9a-f]{40}',x) is not None
def unique(rows):
    need(type(rows) is list,'invalid pin inventory')
    out={}
    for r in rows:
        need(type(r) is dict and set(r)=={'path','sha','mode','type'},'pin fields')
        need(isinstance(r['path'],str) and r['path'] not in out,'duplicate pin')
        need(sha(r['sha']) and r['mode'] in ('100644','100755') and r['type']=='blob','pin identity')
        out[r['path']]={k:r[k] for k in ('sha','mode','type')}
    return out

def observe(repo,head,base,paths):
    """Read immutable local Git objects only. No checkout or modification."""
    def git(*args): return subprocess.check_output(['git','--git-dir',str(repo),*args],stderr=subprocess.DEVNULL)
    need(sha(head) and sha(base),'invalid observed ref')
    need(git('cat-file','-t',head).strip()==b'commit','candidate is not a commit')
    need(git('cat-file','-t',base).strip()==b'commit','base is not a commit')
    meta=git('show','-s','--format=%H %P %T',head).decode().split()
    need(len(meta)==3 and meta[0]==head,'single parent required')
    parent,tree=meta[1:]
    need(subprocess.run(['git','--git-dir',str(repo),'merge-base','--is-ancestor',base,head],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0,'base not ancestor')
    def inventory(ref):
        out={}
        for row in git('ls-tree','-rz',ref).split(b'\0'):
            if row:
                m,p=row.split(b'\t',1); mode,kind,h=m.decode().split(); out[p.decode()]={'sha':h,'mode':mode,'type':kind}
        return out
    old,new=inventory(parent),inventory(head)
    delta=[{'path':p,'before':old.get(p),'after':new.get(p)} for p in sorted(old.keys()|new.keys()) if old.get(p)!=new.get(p)]
    identity=json.loads(git('show',head+':mobile/android-probe/beta-identity.json'))
    prev=json.loads(git('show',parent+':mobile/android-probe/beta-identity.json'))
    return {'head':head,'base':base,'parent':parent,'tree':tree,'delta':delta,'applicationId':identity['applicationId'],'versionCode':identity['versionCode'],'versionName':identity['versionName'],'predecessorVersion':prev['versionCode'],'pins':[dict(path=p,**new[p]) for p in sorted(paths) if p in new]}

KEYS={'schema','policy_digest','repository','pr','branch','scope','head','base','parent','tree','delta','applicationId','versionCode','versionName','predecessorVersion'}
OBS={'head','base','parent','tree','delta','applicationId','versionCode','versionName','predecessorVersion','pins'}

def check(policy,manifest,observed,fixture_authority):
    """Returns a diagnostic only; even exact synthetic matches remain HOLD for release."""
    try:
        need(type(policy) is dict and set(policy)=={'schema','name','repository','applicationId','scope','pin_baseline','workflows','required'},'policy fields')
        need(fixture_authority.get('kind')=='SYNTHETIC_FIXTURE_ONLY','not a synthetic authority fixture')
        need(policy['schema']==1 and digest(policy)==fixture_authority['policy_digest'],'unrecognized policy digest')
        need(type(manifest) is dict and set(manifest)==KEYS and type(manifest['schema']) is int and manifest['schema']==1,'manifest fields')
        need(manifest['policy_digest']==digest(policy),'policy binding')
        need(manifest['repository']==policy['repository'] and manifest['applicationId']==policy['applicationId'] and manifest['scope']==policy['scope']=='synthetic_only','scope binding')
        need(type(manifest['pr']) is int and manifest['pr']>0 and isinstance(manifest['branch'],str) and re.fullmatch(r'candidate/[A-Za-z0-9][A-Za-z0-9_-]{0,79}',manifest['branch']),'PR/ref format')
        need(all(sha(manifest[k]) for k in ('head','base','parent','tree')) and manifest['head']!=manifest['base'],'candidate identity')
        need(type(observed) is dict and set(observed)==OBS,'observation fields')
        need(all(manifest[k]==observed[k] for k in OBS-{'pins'}),'Git observation mismatch')
        need(type(manifest['versionCode']) is int and type(manifest['predecessorVersion']) is int and manifest['versionCode']>=manifest['predecessorVersion']>0,'version history')
        # Equality is permitted in historical source-only comparison, never authorization to upgrade.
        need(isinstance(manifest['versionName'],str) and bool(manifest['versionName']),'version name')
        approval=fixture_authority['manifests'].get(digest(manifest))
        need(approval is not None,'unrecognized fixture manifest')
        need(approval['head']==manifest['head'] and approval['parent']==manifest['parent'],'fixture predecessor binding')
        pins=unique(policy['pin_baseline']); need(len(pins)==39,'pin baseline')
        workflows=policy['workflows']; need(len(workflows)==12 and sum(len(x['jobs']) for x in workflows)==23,'mandatory matrix')
        need(len({x['id'] for x in workflows})==12 and len({j for x in workflows for j in x['jobs']})==23,'matrix uniqueness')
        need(set(policy['required'])=={'P','C','T_12_23','G','F_BC','R1','R2','SCA','A','R3','RELEASE_CONSENT'},'mandatory gates')
        changes=approval['pin_transitions']; need(type(changes) is list,'fixture transitions')
        seen=set(); expected=dict(pins)
        for ch in changes:
            p=ch['path']; need(p in pins and p not in seen and ch['before']==pins[p] and ch['after']!=pins[p],'transition binding')
            new=unique([dict(path=p,**ch['after'])])[p]
            need({'path':p,'before':ch['before'],'after':new} in observed['delta'],'transition not observed in Git delta')
            expected[p]=new; seen.add(p)
        need(unique(observed['pins'])==expected,'pin drift / omission / addition')
        return {'preflight':'PASS_SYNTHETIC','reason':'identity and pin model match','pins':len(expected),'workflows_required':12,'jobs_required':23,'admission':'HOLD','release_authorized':False}
    except (Hold,KeyError,TypeError,ValueError,AttributeError) as e:
        return {'preflight':'HOLD','reason':str(e) if isinstance(e,Hold) else 'invalid input','admission':'HOLD','release_authorized':False}
