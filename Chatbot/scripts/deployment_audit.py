"""Run from Chatbot with Python. Disposable source copies only. No inherited app settings."""
import os, sys, subprocess, shutil, tempfile, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def stage(base):
    for pattern in ('src/*.py','scripts/*.py','static/*','tests/*.py','tests/*.cjs','tests/e2e/*.*','tests/*.json',
                    'eval/*.py','eval/*.json','raw/docs/app_help/*','playwright*.js','package.json','docs/*.md','*.md'):
        for source in ROOT.glob(pattern):
            if source.is_file():
                dest = base/source.relative_to(ROOT)
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,dest)
    (base/'.env').touch()
    env={k:v for k,v in os.environ.items() if k.upper() in
         'PATH SYSTEMROOT WINDIR COMSPEC PATHEXT USERPROFILE LOCALAPPDATA APPDATA PROGRAMFILES PROGRAMFILES(X86) HOME SYSTEMDRIVE'.split()}
    env.update(TEMP=str(base),TMP=str(base),TMPDIR=str(base),PYTHONUTF8='1',HF_HUB_OFFLINE='1',
               ANONYMIZED_TELEMETRY='False',OLLAMA_BASE_URL='http://127.0.0.1:1',OMP_NUM_THREADS='2',
               ARSHA_AUDIT_COPY=str(base),PYTHONUNBUFFERED='1',NO_PROXY='127.0.0.1,localhost')
    return env

def run(mode):
    with tempfile.TemporaryDirectory(dir=ROOT,prefix='.audit-') as name:
        base=Path(name)
        env=stage(base)
        py=sys.executable
        if mode=='unit':
            for doc in ['NMC_Nashik_Health_Dept_Mosquito_Control.txt','WHO_Factsheet_Dengue.txt']:
                shutil.copyfile(ROOT/'raw/docs'/doc,base/'raw/docs'/doc)
            subprocess.run([py,'-c','from scripts.bootstrap import prepare_structured; prepare_structured(False)'],
                           cwd=base,env=env,check=True,stdout=subprocess.DEVNULL)
        commands={'unit':[py,'-m','pytest','tests','-q','--tb=no','--disable-warnings'],
                  'check':[py,'scripts/bootstrap.py','--check'],
                  'browser':['node',str(ROOT/'node_modules/@playwright/test/cli.js'),'test'],
                  'fixture':[py,'-m','scripts.audit_probe','fixture'],
                  'edges':[py,'-m','tests.deployment_edges'],
                  'live':[py,'-m','scripts.audit_probe','live'],
                  'probe':[py,'-m','scripts.audit_probe']}
        with subprocess.Popen(commands[mode],cwd=base,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              encoding='utf8',errors='replace') as child:
            for line in child.stdout:
                show(mode,line.strip())
        print(mode,child.returncode,flush=True)
        return child.returncode

def show(mode,line):
    if mode in ('probe','fixture','live','edges') and line.startswith('AUDIT '):
        print(line,flush=True)
    elif re.search(r'\d+ (passed|failed|skipped|errors? |warnings? )',line):
        print(re.findall(r'\d+ (?:passed|failed|skipped|errors?|warnings?)',line))
    elif mode=='check' and re.match(r'^\[(OK|FAIL|WARN)',line):
        print(line.split(':')[0][:70])
    elif match:=re.search(r'(?:FAILED |ERROR |collecting )(tests[/\\]\w+\.py)|(\w+Error):',line):
        print(match.group(1) or match.group(2))
if __name__=='__main__':
    sys.exit(max(run(mode) for mode in (sys.argv[1:] or ['unit','browser','probe'])))
