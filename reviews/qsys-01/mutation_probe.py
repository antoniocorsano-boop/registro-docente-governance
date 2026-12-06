"""Remove a single diagnostic guard at a time; each exact-reason test must fail."""
from pathlib import Path
import subprocess,os
p=Path('composed_lab.py'); good=p.read_text()
checks=[('predecessor',"v6.need(m['predecessor_manifest_digest']==p.digest(pm) and m['parent']==pm['head'] and m['head'] not in seen,'exact predecessor chain')",'test_rebound_structure'),('stable',"v6.need(all(exact_json(m[k],pm[k]) for k in ('schema','policy_digest','repository','pr','branch','scope','base','applicationId')),'stable policy/scope binding')",'test_rebound_structure'),('observation',"v6.need(exact_json(obs,case['observation']) and all(exact_json(m[k],obs[k]) for k in p.OBS-{'pins'}),'local successor observation')",'test_rebound_structure'),('inherited-pins',"v6.need(changes==case['pin_transitions'],'exact successor pin transitions')",'test_rebound_pins')]
try:
 for name,old,method in checks:
  assert good.count(old)==1,name
  p.write_text(good.replace(old,'pass')); r=subprocess.run(['python','-m','unittest','-v','test_copilot_delta.CopilotDelta.'+method],env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),capture_output=True,text=True)
  print(name,'KILLED' if r.returncode==1 and 'FAIL:' in r.stderr and 'ERROR:' not in r.stderr else 'UNEXPECTED',r.returncode,flush=True); print(r.stderr,flush=True)
  assert r.returncode==1 and 'FAIL:' in r.stderr and 'ERROR:' not in r.stderr
finally:p.write_text(good)
