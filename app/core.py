from pathlib import Path
import json,os,re,time,sys,uuid,shutil
from datetime import datetime
from PySide6.QtCore import QObject,QProcess,QProcessEnvironment,Signal

ROOT=Path(__file__).resolve().parents[1]
PROJECTS=ROOT/'projects'
PROJECTS.mkdir(exist_ok=True)
SRC=ROOT/'gaussian-splatting'
NAMES=dict(prepare='筛选关键帧',features='提取特征',match='匹配特征',map='位姿估计与去畸变',sfm='COLMAP 重建',
          train='高斯训练',eval='留出视角评估',view='高斯渲染',video='环绕视频')
DEFAULT=dict(method=0,stride=10,first=1,last=0,selected=[],overlap=8,camera='SIMPLE_RADIAL',
             iterations=1000,lr=0.00016,interval=100,densify=15000)
def uid():
    return datetime.now().strftime('%Y%m%d_%H%M%S_')+uuid.uuid4().hex[:6]
def read(path,default=None):
    if not Path(path).is_file():return default
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path,obj):
    path=Path(path)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(path)
def versions(model):
    if not model:return []
    return sorted([int(f.parent.name[10:]) for f in (Path(model)/'point_cloud').glob('iteration_*/point_cloud.ply')
                   if f.parent.name[10:].isdigit() and f.stat().st_size>0],reverse=True)

FOLDERS=dict(capture='01_Capture',prepare='02_Keyframes',sfm='03_COLMAP',
             train='04_3DGS',exports='05_Export',logs='06_Logs')

def project_path(base,name):
    if not name.strip() or name!=name.strip() or name.endswith('.') or re.search(r'[<>:"/\\|?*\x00-\x1f]',name):
        raise ValueError('请填写有效的项目名称，避免路径符号、末尾句点及首尾空格')
    if Path(name).is_reserved() or name.split('.')[0].rstrip().upper() in ('CONIN$','CONOUT$'):
        raise ValueError('该名称为 Windows 保留名称')
    if not base or not Path(base).is_absolute() or not Path(base).is_dir():
        raise ValueError('请选择已有的保存目录')
    path=Path(base).resolve()/name
    if path.exists() or path.is_symlink():raise ValueError('该目录已存在，请更换名称或打开已有项目')
    return path

class Project:
    def folder(self,key):
        if self.obj.get('layout')==2:return self.path/FOLDERS[key]
        return self.path/dict(capture='01_capture',exports='exports',logs='tasks').get(key,'runs')
    def local_training(self,path):
        return Path(path).resolve().is_relative_to(self.folder('train').resolve())

    def __init__(self,path,name=None):
        self.path=Path(path).resolve()
        self.file=self.path/'project.json'
        if name:
            self.path.mkdir(parents=True,exist_ok=False)
            self.obj=dict(version=1,layout=2,name=name,settings=DEFAULT.copy(),state={},history=[])
            for folder in FOLDERS.values():(self.path/folder).mkdir()
            self.save()
        else:
            self.obj=read(self.file)
            if not isinstance(self.obj,dict) or self.obj.get('version')!=1 or 'state' not in self.obj:
                raise ValueError('请选择 Studio 项目文件 project.json')
    @property
    def state(self):return self.obj['state']
    def save(self):
        write(self.file,self.obj)
    def change(self,label,**state):
        self.obj['state']=state
        self.obj['history'].append(dict(label=label,time=datetime.now().strftime('%m-%d %H:%M:%S'),
                                        state=state.copy(),settings=self.obj['settings'].copy()))
        self.save()
    def commit(self,job):
        stage=job['stage']
        if stage in ('video','view'):return
        s=self.state.copy()
        dest=job['dest']
        if stage=='prepare':
            s=dict(capture=s['capture'],prep=dest)
        elif stage in ['features','match']:
            s=dict(capture=s.get('capture'),prep=s['prep'],previous=dest,step=stage)
        elif stage in ['map','sfm']:
            s=dict(capture=s.get('capture'),prep=s['prep'],recon=dest,data=str(Path(dest)/'gs_input'))
        elif stage=='train':
            s.update(model=dest)
            s.pop('resume',None)
            s.pop('scores',None)
        elif stage=='eval':
            s['scores']={**s.get('scores',{}),str(job['iteration']):dest}
        self.change(NAMES[stage],**s)
    def job(self,stage,**options):
        task=self.folder('logs')/(stage+'_'+uid())
        task.mkdir(parents=True)
        group={'prepare':'prepare','train':'train','eval':'train','video':'exports'}.get(stage,'sfm')
        dest=self.folder(group)/(stage+'_'+uid())
        s=self.state
        need={'prepare':'capture','features':'prep','match':'previous','map':'previous','sfm':'prep','train':'data',
              'view':'model','eval':'model','video':'model'}
        if not s.get(need[stage]):raise ValueError('请先完成前置步骤或导入相应数据')
        if stage=='match' and s.get('step')!='features':raise ValueError('请先提取特征')
        if stage=='map' and s.get('step')!='match':raise ValueError('请先匹配特征')
        if stage=='eval' and not s.get('data'):raise ValueError('需要关联对应的 COLMAP 数据')
        cfg={**DEFAULT,**self.obj['settings'],**s,**options}
        if stage=='train' and cfg.get('resume'):
            ck=Path(cfg['resume']).resolve()
            if not self.local_training(ck) or not re.fullmatch(r'chkpnt\d+\.pth',ck.name):
                raise ValueError('仅能恢复本项目的本地检查点')
            dest=ck.parent
            (dest/'stop.flag').unlink(missing_ok=True)
        elif stage=='view':dest=task
        else:dest.mkdir(parents=True)
        cfg.update(stage=stage,dest=str(dest),task=str(task))
        write(task/'job.json',cfg)
        return cfg

def default_project():
    path=PROJECTS/'Default'
    if (path/'project.json').is_file():return Project(path)
    if path.exists():path=PROJECTS/('Default_'+uid())
    return Project(path,'默认项目')

def environment(stage):
    name='.sfm' if stage in ('sfm','features','match','map') else '.env' if stage=='prepare' else '.gs'
    prefix=ROOT/name
    env=QProcessEnvironment.systemEnvironment()
    pieces=[prefix,prefix/'Scripts',prefix/'Library/bin']
    env.insert('PATH',os.pathsep.join(map(str,pieces))+os.pathsep+os.environ.get('PATH',''))
    env.insert('PYTHONPATH',os.pathsep.join(map(str,[ROOT,SRC,SRC/'submodules/simple-knn',SRC/'submodules/diff-gaussian-rasterization'])) if name=='.gs' else str(ROOT))
    env.insert('PYTHONNOUSERSITE','1')
    env.insert('TORCH_HOME',str(ROOT/'work/gs/torch'))
    env.insert('OMP_NUM_THREADS','4')
    return str(prefix/'python.exe'),env

class Runner(QObject):
    message=Signal(dict)
    ended=Signal(bool,dict)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.proc=None
        self.current={}
    def start(self,job):
        if self.proc:raise ValueError('已有任务运行中')
        self.current=job
        self.last=''
        self.partial=b''
        self.done=False
        self.cancelled=False
        self.paused=None
        self.reason=''
        exe,env=environment(job['stage'])
        proc=self.proc=QProcess(self)
        proc.setProcessEnvironment(env)
        proc.setWorkingDirectory(str(ROOT))
        self.log=Path(job['task'])/'run.log'
        proc.setStandardErrorFile(str(self.log))
        proc.readyReadStandardOutput.connect(self.drain)
        proc.finished.connect(self.finish)
        proc.errorOccurred.connect(self.failed)
        proc.start(exe,['-B','-u','-X','utf8',str(ROOT/'app/worker.py'),str(Path(job['task'])/'job.json')])
    def failed(self,err):
        if err==QProcess.FailedToStart:
            self.reason=self.proc.errorString()
            self.finish(-1)
    def drain(self):
        if not self.proc:return
        lines=(self.partial+bytes(self.proc.readAllStandardOutput())).split(b'\n')
        self.partial=lines.pop()
        for b in lines:
            line=b.decode('utf8',errors='replace').strip()
            if not line:continue
            if line.startswith('@studio '):
                event=json.loads(line[8:])
                if event['kind']=='done':self.done=True
                if event['kind']=='paused':self.paused=event['checkpoint']
                if event['kind']=='error':self.reason=event['text']
                self.message.emit(event)
            elif self.current['stage']!='view':
                with (self.log.parent/'stdout.log').open('a',encoding='utf8') as f:f.write(line+'\n')
                if 'Evaluating test' in line:
                    self.message.emit(dict(kind='metric',text=line))
    def finish(self,code,*args):
        if not self.proc:return
        self.drain()
        self.proc.deleteLater()
        self.proc=None
        if code!=0 and not self.paused and not self.reason and self.log.exists():
            self.reason=self.log.read_bytes()[-500:].decode('utf8','replace').strip().split('\n')[-1]
        self.ended.emit(self.done and code==0 and not self.cancelled,self.current)
    def stop(self):
        if not self.proc:return
        if self.current['stage']=='train':
            (Path(self.current['dest'])/'stop.flag').touch()
        else:
            self.cancelled=True
            self.proc.kill()
