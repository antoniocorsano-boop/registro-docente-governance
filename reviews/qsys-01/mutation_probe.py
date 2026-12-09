"""Causal mutation tests in disposable copies; no write to reviewed sources."""
from pathlib import Path
import subprocess,os,sys,shutil,tempfile,re,ast
CHECKS=[('predecessor',"v6.need(m['predecessor_manifest_digest']==p.digest(pm) and m['parent']==pm['head'] and m['head'] not in seen,'exact predecessor chain')",'test_copilot_delta.CopilotDelta.test_rebound_structure'),('stable',"v6.need(all(exact_json(m[k],pm[k]) for k in ('schema','policy_digest','repository','pr','branch','scope','base','applicationId')),'stable policy/scope binding')",'test_copilot_delta.CopilotDelta.test_rebound_structure'),('observation',"v6.need(exact_json(obs,case['observation']) and all(exact_json(m[k],obs[k]) for k in p.OBS-{'pins'}),'local successor observation')",'test_copilot_delta.CopilotDelta.test_rebound_structure'),('inherited-pins',"v6.need(changes==case['pin_transitions'],'exact successor pin transitions')",'test_copilot_delta.CopilotDelta.test_rebound_pins')]
def validate_selector(root,method):
    # Deliberately support only local module.Class.test_method declarations.
    # Static inspection does not import test modules or promise runtime success.
    if type(method) is not str or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*){2}',method) is None:
        raise ValueError('invalid test selector')
    module,cls,test=method.split('.')
    path=root/(module+'.py')
    try:
        if not path.is_file() or path.is_symlink() or path.resolve().parent!=root:
            raise ValueError('unknown test selector')
        tree=ast.parse(path.read_bytes(),filename=str(path))
    except (OSError,SyntaxError,UnicodeError,ValueError) as exc:
        raise ValueError('unknown test selector') from exc
    classes=[node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==cls]
    if len(classes)!=1 or not test.startswith('test_') or sum(isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==test for node in classes[0].body)!=1:
        raise ValueError('unknown test selector')

def run_probe(root,checks=CHECKS):
    # root and explicit alternate checks are trusted local test-harness inputs,
    # never loaded from candidate manifests, API responses or CLI arguments.
    checks=tuple(checks)
    root=Path(root).resolve()
    for _,_,method in checks:
        validate_selector(root,method)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    if 'QSYS_REPO' in env:env['QSYS_REPO']=str(Path(env['QSYS_REPO']).resolve())
    good=(root/'composed_lab.py').read_text()
    def run(cwd,method):
        return subprocess.run([sys.executable,'-m','unittest','-v',method],cwd=cwd,env=env,capture_output=True,text=True,shell=False)
    results=[]
    for name,old,method in checks:
        if good.count(old)!=1:raise RuntimeError('invalid mutation target: '+name)
        with tempfile.TemporaryDirectory(prefix='qsys-mutation-') as tmp:
            base=Path(tmp)/'baseline'; mutant=Path(tmp)/'mutant'
            for dest in (base,mutant):shutil.copytree(root,dest,ignore=shutil.ignore_patterns('__pycache__','.git'))
            baseline=run(base,method)
            if baseline.returncode!=0 or 'FAIL:' in baseline.stderr or 'ERROR:' in baseline.stderr:
                raise RuntimeError('baseline failed: '+name+'\n'+baseline.stderr)
            (mutant/'composed_lab.py').write_text(good.replace(old,'pass'))
            r=run(mutant,method)
            if r.returncode!=1 or 'FAIL:' not in r.stderr or 'ERROR:' in r.stderr:
                raise RuntimeError('mutant did not fail as expected: '+name+'\n'+r.stderr)
            print(name,'KILLED',r.returncode,flush=True);print(r.stderr,flush=True)
            results.append(name)
    return results
if __name__=='__main__':run_probe(Path(__file__).resolve().parent)
