"""Manage individual Recorder sessions without deleting derived project files."""
from copy import deepcopy
from pathlib import Path
import re,stat
from PySide6.QtCore import QFile,Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,
                               QPushButton,QMessageBox,QLineEdit)
from app.core import read,write,PROJECTS

def sessions(project):
    root=project.folder('capture')
    paths=set(root.glob('scan_*')) if root.is_dir() else set()
    paths.update(Path(x) for x in project.obj.get('recordings',[]))
    return sorted(paths,key=lambda p:p.name,reverse=True)

def inspect(project,path):
    if path not in sessions(project) or not re.fullmatch(r'scan_\d{8}_\d{6}_\d{6}',path.name):
        raise ValueError('只能清理本项目自己的录制')
    if not path.is_dir() or path.resolve()!=path or not path.is_absolute():
        raise ValueError('录制目录已失效或指向其他位置')
    meta=read(path/'metadata.json',{})
    if not isinstance(meta,dict) or meta.get('device')!='Astra S' or meta.get('state') not in ('closed','error'):
        raise ValueError('仅可清理已结束的 Astra S 录制')
    return meta

def linked(state,path):
    return bool(state.get('capture') and Path(state['capture']).resolve()==path)

def states(obj):
    return [obj['state']]+[h['state'] for h in obj['history']]

def validate(project,path):
    inspect(project,path)
    expected={'rgb','depth','camera.yaml','metadata.json','associations.txt','capture.log','rgb.txt','depth.txt'}
    def redirected(p):
        return getattr(p.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT
    for entry in path.iterdir():
        if entry.name not in expected or redirected(entry):
            raise ValueError('录制目录含额外文件或链接，请先检查目录')
        if entry.name in ('rgb','depth'):
            for f in entry.iterdir():
                if not re.fullmatch(r'\d+\.\d+\.png',f.name) or not f.is_file() or redirected(f):
                    raise ValueError('图像目录含其他文件或链接，已停止清理')
        elif not entry.is_file():raise ValueError('录制目录结构异常')
    known=read(PROJECTS/'recent.json',{})
    files=set(PROJECTS.glob('*/project.json'))
    files.update(Path(x)/'project.json' for x in known.get('paths',[]))
    for file in files:
        if not file.is_file() or file.resolve()==project.file:continue
        obj=read(file)
        if obj.get('version')!=1:continue
        for s in states(obj):
            if s.get('capture') and Path(s['capture']).resolve().is_relative_to(path):
                raise ValueError('其他项目正在引用此录制，已保护  '+obj['name'])

def detach(obj,path):
    updated=deepcopy(obj)
    for s in states(updated):
        if linked(s,path):
            s.pop('capture')
    updated['history']=[h for h in updated['history'] if h['state']]
    if linked(obj['state'],path):
        updated['settings'].update(first=1,last=0,selected=[],method=0)
    if 'recordings' in updated:
        updated['recordings']=[x for x in updated['recordings'] if Path(x)!=path]
    return updated

def recycle(project,path):
    validate(project,path)
    if read(project.file)!=project.obj:raise ValueError('项目已被修改，请重新打开后再试')
    updated=detach(project.obj,path)
    # Commit the new index before recycling. Roll back on a shell refusal.
    write(project.file,updated)
    try:
        item=QFile(str(path))
        ok=item.moveToTrash()
        if not ok or path.exists():raise OSError('移入回收站失败，请检查磁盘和文件占用  '+item.errorString())
    except Exception:
        if path.exists():write(project.file,project.obj)
        else:project.obj=updated
        raise
    project.obj=updated

class Cleanup(QDialog):
    def __init__(self,studio):
        super().__init__(studio)
        self.studio=studio
        self.p=studio.p
        self.setWindowTitle('清理录制')
        self.setMinimumWidth(600)
        box=QVBoxLayout(self)
        box.setContentsMargins(20,18,20,18)
        box.setSpacing(10)
        box.addWidget(QLabel('选择要移入回收站的录制'))
        self.list=QComboBox()
        box.addWidget(self.list)
        self.preview=QLabel()
        self.preview.setFixedHeight(204)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setObjectName('preview')
        box.addWidget(self.preview)
        self.details=QLabel()
        self.details.setWordWrap(True)
        box.addWidget(self.details)
        self.folder=QLineEdit()
        self.folder.setReadOnly(True)
        box.addWidget(self.folder)
        line=QHBoxLayout()
        box.addLayout(line)
        self.browse_btn=QPushButton('打开目录')
        line.addWidget(self.browse_btn)
        line.addStretch()
        cancel=QPushButton('取消')
        cancel.clicked.connect(self.reject)
        cancel.setDefault(True)
        line.addWidget(cancel)
        self.remove=QPushButton('移入回收站')
        self.remove.setObjectName('stop')
        self.remove.setAutoDefault(False)
        line.addWidget(self.remove)
        self.remove.clicked.connect(lambda:studio.guard(self.confirm))
        self.entries=[]
        active=0
        for path in sessions(self.p):
            try:m=inspect(self.p,path)
            except (ValueError,OSError):continue
            current=linked(self.p.state,path)
            if current:active=len(self.entries)
            self.entries.append((path,m))
            self.list.addItem(f"{m.get('started',path.name)[:19].replace('T',' ')}    ·    {m.get('frames',0):,} 帧"+('    ·    当前录制' if current else ''))
        self.list.setCurrentIndex(active)
        self.list.currentIndexChanged.connect(self.select)
        self.browse_btn.clicked.connect(self.browse)
        self.select(self.list.currentIndex())

    def browse(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.target)))

    def select(self,i):
        self.remove.setEnabled(i>=0)
        self.browse_btn.setEnabled(i>=0)
        self.preview.setText('暂无预览')
        if i<0:
            self.preview.setText('暂无可清理的录制')
            self.details.setText('仅列出本项目已结束的录制。外部导入的数据不会被清理。')
            return
        self.target,m=self.entries[i]
        self.folder.setText(str(self.target))
        self.folder.setToolTip(str(self.target))
        frames=sorted((self.target/'rgb').glob('*.png'))
        if frames:
            pic=QPixmap(str(frames[len(frames)//2]))
            if not pic.isNull():self.preview.setPixmap(pic.scaledToHeight(202,Qt.SmoothTransformation))
        result=[s for s in states(self.p.obj) if linked(s,self.target)]
        labels=[name for key,name in [('prep','关键帧'),('recon','COLMAP 重建'),('model','3DGS 模型')] if any(s.get(key) for s in result)]
        self.impact=('已关联 '+ '、'.join(labels)+'，将保留这些成果。' if labels else '未关联处理成果。')
        self.details.setText(f"{m.get('duration_s',0):.1f} 秒    ·    图像约 {m.get('bytes_png',0)/1048576:.1f} MB    ·    "+self.impact)

    def confirm(self):
        path=self.target
        text=f'将整组 RGB、深度图、标定文件和录制日志移入 Windows 回收站。\n\n{path}\n\n{self.impact}\n项目将解除这组原图的关联。确认清理吗？'
        if QMessageBox.question(self,'确认清理这次录制',text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.studio.clean_session(path)
        self.accept()
