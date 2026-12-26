"""Audit the index and optionally bundle exactly the staged files for local review."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PIN = '2eee0e26d2d5fd00ec462df47752223952f6bf4e'
# Match reviewed bytes. This does not establish rights or consent.
UPSTREAM = {
    'licenses/GraphDeco.md': 'cd5c95b3cfff3acc1bd412420c770f88809331c3db6872df11a970147aa8e81f',
    'licenses/Rasterizer.md': 'cd5c95b3cfff3acc1bd412420c770f88809331c3db6872df11a970147aa8e81f',
    'licenses/GLM.md': '62d2d642c7d054d4fb4c9b42faad617d6c88fcd91e317f8035aa9f277cc159c3',
}
DEMO = {
    'assets/workbench.png': 'eb0fa3b7fffef748605341700114a528d249989b14f55064861263adec6c80ce',
    'assets/reconstruction.png': 'f05d33c3c501cf990407faba03dcdec5a97ac1fe8b87a1199b219add0df57de9',
    'assets/demo/cover.png': '620434dc81594db10f8409072e32fa32f803fe797fc4e0ff33e7c6ec9a2be611',
    'assets/demo/workflow.png': '65161509255f03d3b97030532f7c280351f7951e433f594ad13201984f40af9c',
    'assets/demo/training.png': '312ffa4706fd3501941aa5298639fa5d6848e772c16d92093233cd25fd13b0b1',
    'assets/demo/astra-3d-studio.mp4': 'f8416a5135150beacdf6098636c3ed847b0a6aca9bdd8cf9754dcc0c66a196d8',
}
TOP = {'.gitmodules','.gitignore','.gitattributes','LICENSE','Astra 3D Studio.cmd',
       'Astra Recorder.cmd','Setup.cmd','README.md','README_EN.md','CHANGELOG.md',
       'CONTRIBUTING.md','THIRD_PARTY_NOTICES.md','studio.py','camera.py','recorder.py',
       'gs_preview.py','verify.py','ir_check.py','dataset.py','calibration.py'}
GROUPS = {'app':{'.py'},'docs':{'.md'},'licenses':{'.md'},'requirements':{'.txt'},
          'scripts':{'.py','.ps1'},'tests':{'.py'}}
PATTERNS = [r'(?i)[a-z]:[\\/]users[\\/]',r'(?i)[a-z]:[\\/]3dgs_astras',
            r'(?i)scan_20\d{6}_\d{6}_\d{6}',r'gh[pousr]_[a-zA-Z0-9]{30,}',
            r'github_pat_[A-Za-z0-9_]{30,}',r'-----BEGIN [A-Z ]*PRIVATE KEY-----']

PATTERNS += [
    r'(?i)\b(?:github_pat_|gh[pousr]_|sk-proj-|sk-live-|AKIA|ASIA)[a-z0-9_-]{16,}',
    r'(?i)https?://[^/\s]+:[^/\s]+@',
    r'(?i)/(?:home|Users)/[^/\s]+/',
    r'(?i)\b(?:password|api[_-]?key|client[_-]?secret|access[_-]?token)\s*[:=]\s*["\x27][^"\x27\n]{8,}',
    r'(?i)\b[A-Z0-9._%+-]+@(?:gmail|qq|outlook|hotmail|163|126|icloud)\.com\b',
]

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)

def audit():
    files={}
    modules={}
    for item in git('ls-files','--stage','-z').split(b'\0'):
        if not item:continue
        meta,name=item.decode().split('\t',1)
        mode,oid,stage=meta.split()
        if stage!='0':raise ValueError('Conflict: '+name)
        if mode=='160000':
            modules[name]=oid
            continue
        p=PurePosixPath(name)
        allowed=name in DEMO or name in TOP or (
            len(p.parts)==2 and p.suffix in GROUPS.get(p.parts[0],set()))
        if mode not in ('100644','100755') or not allowed:
            raise ValueError('Review unexpected file: '+name)
        data=git('cat-file','blob',oid)
        if name in DEMO:
            if hashlib.sha256(data).hexdigest()!=DEMO[name]:
                raise ValueError('Demo file changed, review before publishing: '+name)
            files[name]=data
            continue
        if len(data)>2_000_000:raise ValueError('Oversize: '+name)
        if name in UPSTREAM and hashlib.sha256(data).hexdigest()!=UPSTREAM[name]:
            raise ValueError('Upstream license changed: '+name)
        text=data.decode('utf-8-sig')
        for rx in PATTERNS:
            if re.search(rx,text):raise ValueError('Review private content: '+name)
        if name.endswith('.py'):compile(text,name,'exec')
        files[name]=data
    if hashlib.sha256(files.get('.gitmodules',b'')).hexdigest()!='4d6e46f5f4750f33673c4569f5fb0216790f45bdad9bd59cd741cfa14f3a2784':
        raise ValueError('Check upstream URL and path in .gitmodules')
    if modules!={'gaussian-splatting':PIN}:raise ValueError('Unexpected submodule revision')
    required=TOP|set(DEMO)|set(UPSTREAM)|{'assets/workbench.png','app/core.py','app/worker.py','app/recordings.py',
                  'app/canvas.py','scripts/setup.ps1','scripts/weights.py','scripts/check_environment.py',
                  'tests/test_release.py','tests/pipeline.py','assets/reconstruction.png','licenses/GraphDeco.md','licenses/Rasterizer.md'}
    if required-files.keys():raise ValueError('Missing '+str(required-files.keys()))
    for name,data in files.items():
        if name.endswith('.md'):
            for link in re.findall(r'\]\(([^)\s]+)\)',data.decode('utf-8-sig')):
                if '://' in link or link.startswith('#'):continue
                ref=(ROOT/name).parent/link.split('#')[0]
                if ref.resolve().relative_to(ROOT).as_posix() not in files:
                    raise ValueError(f'Bad link in {name}: {link}')
    print(f'{len(files)} staged files, 1 pinned submodule. Pattern checks passed; manual review still required.')
    return files

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--bundle',action='store_true')
    files=audit()
    if args.parse_args().bundle:
        output=ROOT/'work/Astra-3D-Studio-source-review.zip'
        output.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
            for name,data in sorted(files.items()):
                z.writestr('Astra-3D-Studio/'+name,data)
        with zipfile.ZipFile(output) as z:
            if z.testzip() is not None:raise ValueError('Corrupt archive')
        print(output,hashlib.sha256(output.read_bytes()).hexdigest())
