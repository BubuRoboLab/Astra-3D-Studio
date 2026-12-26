"""Astra 3D Studio desktop shell."""
import os,sys,json,shutil,time,math,csv,re,traceback
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QUrl,QSize,QSignalBlocker,QProcess,Signal,QLockFile
from PySide6.QtGui import QPixmap,QColor,QDesktopServices,QKeySequence,QShortcut,QIcon,QFont
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
    QPushButton,QToolButton,QComboBox,QListWidget,QListWidgetItem,QStackedWidget,QFrame,QSpinBox,
    QDoubleSpinBox,QFormLayout,QCheckBox,QSlider,QFileDialog,QLineEdit,QInputDialog,QMessageBox,
    QProgressBar,QPlainTextEdit,QSizePolicy,QScrollArea,QDialog,QDialogButtonBox,QSplitter,QStyle)
from recorder import Window as Recorder
from dataset import Playback
from app.core import ROOT,PROJECTS,Project,Runner,uid,read,write,versions,default_project,DEFAULT,NAMES,project_path
from app.recordings import Cleanup,recycle,linked
from app.canvas import Picture,Plot,Cloud,Surface

STYLE="""
QWidget{background:#101722;color:#e6eff9;font-family:'Microsoft YaHei UI';font-size:13px}
QFrame#side,QFrame#panel,QFrame#header,QFrame#tile{background:#172231;border:1px solid #28364a;border-radius:9px}
QFrame#side{border:none;border-radius:0;background:#121d2b}
QLabel,QCheckBox{background:transparent}
QLabel#logo{font:bold 22px 'Segoe UI';color:#62e2ca}
QLabel#title{font-size:20px;font-weight:600}
QLabel#muted{color:#96abc3;font-size:12px}
QLabel#accent{color:#5fe4c6;font-weight:600}
QLabel#big{font:bold 23px 'Segoe UI';color:#eff6fe}
QLabel#preview{background:#080f19;border:1px solid #26384c;border-radius:8px;color:#839ab5}
QPushButton,QToolButton,QComboBox,QSpinBox,QDoubleSpinBox,QLineEdit{border:1px solid #32475e;border-radius:6px;padding:7px 10px;background:#203249}
QPushButton:hover,QToolButton:hover{background:#2a4561;border:1px solid #5684a2}
QPushButton#go{background:#52ddc0;color:#082e2a;border:none;font-weight:600;padding:9px 14px}
QPushButton#go:hover{background:#83efda}
QPushButton:disabled,QPushButton#go:disabled{background:#182334;color:#6d8298;border:1px solid #27364a}
QPushButton#nav{border:0;background:transparent;text-align:left;padding:11px 14px;color:#acbfd5;font-size:14px}
QPushButton#nav:hover{background:#203447;color:white}
QPushButton#nav:checked{background:#1c403f;color:#64edd1;font-weight:600}
QPushButton#stop:enabled{background:#522d39;color:#ffb6ae}
QProgressBar{border:none;background:#2a3d50;border-radius:3px;height:6px;max-height:6px}
QProgressBar::chunk{background:#53e0bf;border-radius:3px}
QScrollArea,QListWidget,QPlainTextEdit{border:0;background:#101a28}
QListWidget::item{padding:8px;border-bottom:1px solid #223245}
QListWidget::item:selected{background:#214452;color:#76edd7}
QSlider::groove:horizontal{height:5px;background:#30465d}
QSlider::handle:horizontal{background:#5bdfc1;width:12px;margin:-4px 0;border-radius:6px}
QToolTip{background:#1e324b;color:white;padding:5px}
QSplitter::handle{background:#203043}
"""
def panel(parent,style='panel',stretch=0,horizontal=False,margin=14):
    f=QFrame()
    f.setObjectName(style)
    layout=(QHBoxLayout if horizontal else QVBoxLayout)(f)
    layout.setContentsMargins(margin,margin,margin,margin)
    layout.setSpacing(10)
    parent.addWidget(f,stretch)
    return layout
def row(parent):
    r=QHBoxLayout()
    r.setSpacing(9)
    parent.addLayout(r)
    return r
def label(layout,text='',style='',stretch=0,wrap=False):
    w=QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    w.setWordWrap(wrap)
    layout.addWidget(w,stretch)
    return w
def spin(lo,hi,val):
    w=QSpinBox()
    w.setRange(lo,hi)
    w.setValue(val)
    return w
def combo(items):
    w=QComboBox()
    w.addItems(items)
    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(6)
    return w
def check(layout,text,enabled=True):
    w=QCheckBox(text)
    w.setChecked(enabled)
    layout.addWidget(w)
    return w
def open_dir(p):
    if not p or not Path(p).exists():raise ValueError('文件尚未生成')
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).resolve())))
def current_file(p):
    if not p:return None
    return Path(p)
def photo_files(path):
    if not path:return []
    p=Path(path)
    if (p/'rgb.txt').exists():
        return [p/l.split()[1] for l in (p/'rgb.txt').read_text(encoding='utf8').splitlines() if l.strip() and not l.startswith('#')]
    return sorted(f for f in p.iterdir() if f.suffix.lower() in {'.png','.jpg','.jpeg','.bmp','.tif','.tiff'}) if p.is_dir() else []

class Capture(Recorder):
    saved=Signal(str)
    recorded=Signal(str)
    def __init__(self):
        super().__init__()
        self.findChild(QLabel,'head').hide()
        self.layout().setContentsMargins(0,8,0,0)
        self.setStyleSheet('QLabel#screen{background:#080f19;border-radius:8px;color:#8ca8c3} QPushButton#primary:enabled{background:#52ddc0;color:#082e2a}')
        self.stats.setWordWrap(True)
        self.info.setWordWrap(True)
        self.note.setMaximumHeight(54)
        self.clean=QPushButton('清理录制')
        self.clean.setToolTip('选择一次已停止的录制，移入 Windows 回收站')
        self.layout().itemAt(0).layout().addWidget(self.clean)
        self.project_details=''
        self.buttons()
    def buttons(self):
        super().buttons()
        if hasattr(self,'clean'):
            self.clean.setEnabled(not (self.live and self.live.rec) and not self.job)
    def show_calibration(self):
        from calibration import CalibrationDialog
        if self.live or self.play:
            source=self.live.cam.cal if self.live and self.live.latest is not None else (self.play.cal if self.play else None)
            label='实时相机' if self.live else self.play.path.name
            dialog=CalibrationDialog(self,source,label)
            if self.project_details:
                from PySide6.QtWidgets import QTabWidget
                tabs=QTabWidget()
                dialog.layout().removeWidget(dialog.details)
                tabs.addTab(dialog.details,label)
                saved=QPlainTextEdit()
                saved.setReadOnly(True)
                saved.setPlainText(self.project_details)
                tabs.addTab(saved,'当前项目')
                dialog.layout().insertWidget(1,tabs,1)
        else:
            dialog=CalibrationDialog(self,None,'当前项目')
            dialog.details.setPlainText(self.project_details)
        try:dialog.exec()
        finally:dialog.deleteLater()

    def finish(self):
        folder=self.live.finish()
        self.note.setText('已保存 '+str(folder))
        self.stats.setText('录制结束')
        self.recorded.emit(str(folder.resolve()))
    def disconnect(self):
        path=self.live.rec.path if self.live and self.live.rec else None
        super().disconnect()
        if path and read(path/'metadata.json',{}).get('state')=='closed':self.recorded.emit(str(path.resolve()))
    def load_path(self,path):
        super().load_path(path)
        self.saved.emit(str(path))

class NewProject(QDialog):
    def __init__(self,parent,base):
        super().__init__(parent)
        self.setWindowTitle('新建项目')
        self.setMinimumWidth(570)
        box=QVBoxLayout(self)
        box.setContentsMargins(22,20,22,20)
        box.setSpacing(10)
        label(box,'项目名称','title')
        self.name=QLineEdit()
        self.name.setPlaceholderText('例如  水杯扫描实验 01')
        self.name.setMaxLength(64)
        box.addWidget(self.name)
        label(box,'保存位置')
        line=row(box)
        self.base=QLineEdit(str(base))
        line.addWidget(self.base,1)
        browse=QPushButton('浏览…')
        browse.setAutoDefault(False)
        browse.clicked.connect(self.browse)
        line.addWidget(browse)
        label(box,'项目完整路径','muted')
        self.preview=QLineEdit()
        self.preview.setReadOnly(True)
        box.addWidget(self.preview)
        self.hint=label(box,'','accent',wrap=True)
        buttons=QDialogButtonBox()
        self.create=buttons.addButton('创建项目',QDialogButtonBox.AcceptRole)
        self.create.setObjectName('go')
        self.create.setDefault(True)
        buttons.addButton('取消',QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.name.textChanged.connect(self.validate)
        self.base.textChanged.connect(self.validate)
        self.validate()
    def browse(self):
        path=QFileDialog.getExistingDirectory(self,'选择项目保存位置',self.base.text())
        if path:self.base.setText(str(Path(path)))
    def validate(self):
        self.preview.setText(str(Path(self.base.text())/self.name.text()))
        self.preview.setToolTip(self.preview.text())
        try:
            project_path(self.base.text(),self.name.text())
            self.hint.setText('将创建独立的采集、关键帧、重建、训练、导出和日志目录')
            self.create.setEnabled(True)
        except (ValueError,OSError) as e:
            self.create.setEnabled(False)
            self.hint.setText(str(e) if self.name.text() else '请输入项目名称，已有目录不会被覆盖')

class Studio(QMainWindow):
    def __init__(self,project=None):
        super().__init__()
        self.setWindowTitle('Astra 3D Studio   /   V1.0')
        self.resize(1420,870)
        self.setStyleSheet(STYLE)
        self.runner=Runner(self)
        self.render=Runner(self)
        self.runner.message.connect(self.event_data)
        self.runner.ended.connect(self.ended)
        self.render.message.connect(self.view_event)
        self.render.ended.connect(self.view_end)
        self.queue=[]
        self.images=[]
        self.keys=[]
        self.selected=set()
        self.p=None
        self.nav=[]
        self.locked=[]
        self.fields={}
        self.cloud_source=None
        self.full=False
        self.view_target=None
        self.delay_view=False
        self.busy=False
        self.applying=False
        self.last_log=None
        self.watch=QProcess(self)
        self.watch.finished.connect(self.hardware)
        base=QWidget()
        self.setCentralWidget(base)
        h=QHBoxLayout(base)
        h.setContentsMargins(0,0,0,0)
        h.setSpacing(0)
        self.left=panel(h,'side',margin=12)
        self.left.parentWidget().setFixedWidth(183)
        label(self.left,'Astra  3D','logo')
        label(self.left,'STUDIO    /    V1.0','muted')
        self.left.addSpacing(14)
        self.pages=QStackedWidget()
        names=['工作台','数据采集','数据与关键帧','三维重建','高斯训练','模型浏览','系统与日志']
        self.names=names
        for i,name in enumerate(names):
            b=self.btn(self.left,f'{i+1:02d}    {name}',lambda n=i:self.go(n),'nav')
            b.setCheckable(True)
            self.nav.append(b)
        self.left.addStretch()
        label(self.left,'当前项目资源','muted')
        self.assets=label(self.left,'','accent',wrap=True)
        self.left.addSpacing(4)
        self.btn(self.left,'打开项目目录',lambda:open_dir(self.p.path))
        body=QVBoxLayout()
        body.setContentsMargins(16,13,16,11)
        body.setSpacing(12)
        h.addLayout(body,1)
        top=panel(body,'header',horizontal=True,margin=10)
        self.heading=label(top,'工作台','title')
        top.addStretch()
        self.projectBox=combo([])
        self.projectBox.setMinimumWidth(185)
        self.projectBox.activated.connect(lambda i:self.guard(lambda:self.switch(Project(self.projectBox.itemData(i)))))
        top.addWidget(self.projectBox)
        self.locked.append(self.projectBox)
        self.btn(top,'新建',self.new,lock=True)
        self.btn(top,'打开',self.open,lock=True)
        self.btn(top,'保存',self.save)
        self.btn(top,'一键处理',self.auto,'go',True)
        self.projectBox.setMaximumWidth(260)
        paths=row(body)
        self.locationTitle=label(paths,'','accent')
        self.location=QLineEdit()
        self.location.setReadOnly(True)
        self.location.setMinimumWidth(95)
        paths.addWidget(self.location,1)
        self.btn(paths,'复制路径',self.copy_location)
        self.links=[self.btn(paths,'',lambda i=i:open_dir(self.targets[i])) for i in range(3)]
        body.addWidget(self.pages,1)
        bottom=panel(body,'header',margin=9)
        line=row(bottom)
        self.status=label(line,'就绪','accent',1)
        self.status.setMinimumWidth(100)
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.gpu=label(line,'检测 GPU…','muted')
        self.stopbtn=self.btn(line,'停止任务',self.stop,'stop')
        self.stopbtn.setEnabled(False)
        self.btn(line,'运行日志',lambda:self.go(6))
        self.bar=QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0,100)
        self.bar.setValue(0)
        bottom.addWidget(self.bar)
        self.home_page()
        self.cap=Capture()
        self.pages.addWidget(self.cap)
        self.cap.clean.clicked.connect(lambda:self.guard(self.manage_recordings))
        self.cap.recorded.connect(lambda p:self.guard(lambda:self.capture_done(p,True)))
        self.cap.saved.connect(lambda p:self.guard(lambda:self.capture_done(p)))
        self.data_page()
        self.sfm_page()
        self.train_page()
        self.view_page()

        self.log_page()
        self.projects_recent=ROOT/'projects'/'recent.json'
        initial=project
        if not initial:
            recent=read(self.projects_recent,{})
            try:initial=Project(recent['path'])
            except Exception:initial=default_project()
        self.switch(initial,remember=False)
        self.version.currentIndexChanged.connect(self.locations)
        self.cap.path.textChanged.connect(self.locations)
        self.hw_timer=QTimer(self)
        self.hw_timer.timeout.connect(self.monitor)
        self.hw_timer.start(5000)
        self.monitor()
        QShortcut(QKeySequence('F11'),self,activated=self.fullscreen)
        QShortcut(QKeySequence('Esc'),self,activated=lambda:self.fullscreen() if self.full else None)
        QShortcut(QKeySequence('Ctrl+S'),self,activated=self.save)

    def guard(self,fn):
        try:return fn()
        except Exception as e:
            self.log(traceback.format_exc())
            self.notify('操作失败  '+str(e))
            QMessageBox.warning(self,'Astra 3D Studio',str(e))
    def btn(self,layout,text,fn,style='',lock=False):
        b=QPushButton(text)
        b.setObjectName(style)
        b.clicked.connect(lambda:self.guard(fn))
        layout.addWidget(b)
        if lock:self.locked.append(b)
        return b
    def page(self):
        w=QWidget()
        v=QVBoxLayout(w)
        v.setContentsMargins(0,0,0,0)
        v.setSpacing(10)
        self.pages.addWidget(w)
        return v
    def split(self):
        v=self.page()
        h=row(v)
        main=QVBoxLayout()
        h.addLayout(main,1)
        sc=QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFixedWidth(284)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box=QFrame()
        box.setObjectName('panel')
        side=QVBoxLayout(box)
        side.setContentsMargins(13,15,13,15)
        side.setSpacing(11)
        sc.setWidget(box)
        h.addWidget(sc)
        return main,side
    def field(self,layout,key,title,w):
        line=row(layout)
        label(line,title,'muted',1)
        w.setFixedWidth(144)
        line.addWidget(w)
        self.fields[key]=w
        self.locked.append(w)
        return w

    def home_page(self):
        layout=self.page()
        top=row(layout)
        self.tiles=[]
        for i,name in enumerate(['原始图像','关键帧','注册视角','高斯基元']):
            c=panel(top,'tile',1,margin=12)
            label(c,name,'muted')
            self.tiles.append(label(c,'—','big'))
        h=row(layout)
        center=panel(h,'panel',3)
        bar=row(center)
        self.home_title=label(bar,'','title',1)
        self.btn(bar,'查看模型  →',lambda:self.go(5),'go')
        self.cover=Picture()
        center.addWidget(self.cover,1)
        self.home_info=label(center,'','muted',wrap=True)
        actions=panel(h,'panel',2)
        label(actions,'工作流程','title')
        self.steps=[]
        for n,name in enumerate(['01    采集与回放','02    关键帧筛选','03    COLMAP 重建','04    3DGS 训练','05    高斯模型浏览']):
            self.steps.append(self.btn(actions,name,lambda i=n+1:self.go(i)))
        label(actions,'项目历史  /  选择可恢复该阶段','muted')
        self.history=combo([])
        actions.addWidget(self.history)
        self.history.activated.connect(lambda i:self.guard(lambda:self.restore(self.history.itemData(i))))
        self.locked.append(self.history)
        actions.addStretch()
        line=row(actions)
        self.btn(line,'导入图像',self.import_images,lock=True)
        self.btn(line,'导入 COLMAP',self.import_sfm,lock=True)
        self.btn(actions,'导入已有 3DGS 模型',self.import_model,lock=True)

    def data_page(self):
        main,side=self.split()
        b=row(main)
        self.btn(b,'导入录制 / 图片',self.import_images,lock=True)
        self.btn(b,'RGB-D 回放',self.play_capture,lock=True)
        self.source_mode=combo(['全部图像','已筛选关键帧'])
        self.source_mode.currentIndexChanged.connect(self.change_source)
        b.addWidget(self.source_mode,1)
        self.photo=Picture()
        main.addWidget(self.photo,1)
        self.photo_info=label(main,'','muted')
        b=row(main)
        self.btn(b,'上一张',lambda:self.frame.setValue(self.frame.value()-1))
        self.slide=QSlider(Qt.Horizontal)
        b.addWidget(self.slide,1)
        self.frame=spin(1,1,1)
        b.addWidget(self.frame)
        self.btn(b,'下一张',lambda:self.frame.setValue(self.frame.value()+1))
        self.slide.valueChanged.connect(self.frame.setValue)
        self.frame.valueChanged.connect(self.set_photo)
        self.quality=Plot('清晰度   /   Laplacian')
        self.quality.setMaximumHeight(120)
        main.addWidget(self.quality)
        label(side,'关键帧筛选','title')
        self.summary=label(side,'','muted',wrap=True)
        self.method=self.field(side,'method','筛选方式',combo(['清晰度优选','固定间隔','手动选择']))
        self.field(side,'stride','帧间隔',spin(1,10000,10))
        self.field(side,'first','起始帧',spin(1,10000000,1))
        self.field(side,'last','结束帧',spin(0,10000000,0))
        label(side,'结束帧为 0 时处理到末尾。手动模式只使用在全部图像中勾选的帧。','muted',wrap=True)
        self.choose=self.btn(side,'选中当前帧',self.choose_frame,lock=True)
        self.selection=label(side,'','accent')
        self.btn(side,'清除手动选择',self.clear_selection,lock=True)
        side.addStretch()
        self.btn(side,'校验并筛选',lambda:self.start(['prepare']),'go',True)
        self.btn(side,'下一步 · 三维重建',lambda:self.go(3))

    def sfm_page(self):
        main,side=self.split()
        line=row(main)
        self.layer=combo(['点云与相机轨迹','关键帧特征','相邻帧匹配'])
        line.addWidget(self.layer,1)
        self.layer.currentIndexChanged.connect(self.feature)
        self.pairid=spin(1,1,1)
        self.pairid.valueChanged.connect(self.feature)
        line.addWidget(self.pairid)
        self.cloud=Cloud()
        self.cloud.setFocusPolicy(Qt.StrongFocus)
        self.matches=Picture()
        main.addWidget(self.cloud,1)
        main.addWidget(self.matches,1)
        self.matches.hide()
        self.geometry_info=label(main,'','muted',wrap=True)
        line=row(main)
        for name,key in [('点云','dots'),('轨迹','route'),('视锥','frustums')]:
            check(line,name).toggled.connect(lambda on,k=key:self.layer_switch(k,on))
        self.btn(line,'视角复位',self.cloud.reset)
        self.btn(line,'导出点云',self.export_cloud)
        label(side,'COLMAP  /  SfM','title')
        label(side,'SIFT   ·   CPU   ·   共享相机内参','muted')
        self.field(side,'camera','相机模型',combo(['SIMPLE_RADIAL','PINHOLE','OPENCV']))
        self.field(side,'overlap','顺序匹配窗口',spin(2,100,8))
        self.sfm_stats=label(side,'','accent',wrap=True)
        self.btn(side,'完整重建',lambda:self.start(['sfm']),'go',True)
        label(side,'分步运行','muted')
        for s in ('features','match','map'):
            self.btn(side,NAMES[s],lambda k=s:self.start([k]),lock=True)
        self.btn(side,'导入 COLMAP 数据',self.import_sfm,lock=True)
        side.addStretch()
        self.btn(side,'下一步 · 高斯训练',lambda:self.go(4))

    def train_page(self):
        main,side=self.split()
        self.tr_info=label(main,'','accent',wrap=True)
        self.tr_img=Picture()
        main.addWidget(self.tr_img,1)
        self.tr_caption=label(main,'左侧为渲染结果   /   右侧为留出参考图','muted')
        charts=row(main)
        self.loss=Plot('Loss')
        self.psnr=Plot('PSNR   /   dB','#f7b563')
        for w in (self.loss,self.psnr):
            w.setMaximumHeight(160)
            charts.addWidget(w,1)
        self.metrics=label(main,'','muted',wrap=True)
        label(side,'原版 3DGS','title')
        label(side,'GraphDeco 2023   ·   RGB   ·   SH 3','muted')
        self.preset=combo(['快速预览 · 1,000','快速训练 · 7,000','标准训练 · 30,000','自定义'])
        side.addWidget(self.preset)
        self.locked.append(self.preset)
        self.field(side,'iterations','迭代步数',spin(10,200000,1000))
        self.preset.activated.connect(lambda i:self.fields['iterations'].setValue([1000,7000,30000][i]) if i<3 else None)
        self.fields['iterations'].valueChanged.connect(self.sync_preset)
        lr=QDoubleSpinBox()
        lr.setDecimals(7)
        lr.setRange(.0000001,.01)
        lr.setSingleStep(.00001)
        self.field(side,'lr','位置学习率',lr)
        self.field(side,'interval','增密间隔',spin(10,5000,100))
        self.field(side,'densify','停止增密',spin(0,100000,15000))
        label(side,'每 8 张留出 1 张。每次训练创建新目录，安全停止会写入可恢复检查点。','muted',wrap=True)
        self.btn(side,'开始新训练',lambda:self.start(['train']),'go',True)
        self.resume_btn=self.btn(side,'从检查点继续',self.resume,lock=True)
        self.eval_btn=self.btn(side,'评估当前模型',lambda:self.start(['eval']),lock=True)
        side.addStretch()
        self.btn(side,'下一步 · 模型浏览',lambda:self.go(5))

    def view_page(self):
        main,side=self.split()
        line=row(main)
        self.view_status=label(line,'','accent',1)
        self.btn(line,'全屏  F11',self.fullscreen)
        self.surface=Surface(self.render)
        self.compare=Picture()
        self.compare.hide()
        main.addWidget(self.surface,1)
        main.addWidget(self.compare,1)
        label(main,'左键旋转    右键平移    滚轮缩放    双击居中    WASD 平移    空格环绕    R 复位','muted',wrap=True)
        label(side,'模型浏览','title')
        self.version=combo([])
        side.addWidget(self.version)
        self.version.activated.connect(lambda i:self.guard(self.reload_view))
        self.vmode=combo(['自由视角','留出图对比'])
        self.vmode.activated.connect(lambda i:self.guard(self.reload_view))
        side.addWidget(self.vmode)
        self.compareid=spin(1,1,1)
        self.compareid.valueChanged.connect(self.compare_pair)
        side.addWidget(self.compareid)
        self.compareid.hide()
        self.vinfo=label(side,'','muted',wrap=True)
        self.btn(side,'视角复位',self.surface.reset)
        self.btn(side,'自动环绕 / 暂停',self.orbit)
        self.btn(side,'保存当前截图',self.shot)
        self.btn(side,'导出高斯 PLY',self.export_model)
        self.btn(side,'生成环绕视频',lambda:self.start(['video']),'go',True)
        self.btn(side,'打开模型目录',lambda:open_dir(self.p.state.get('model')))
        self.btn(side,'打开评估结果',lambda:open_dir(self.score_folder()/'results.json') if self.p.state.get('model') else self.notify('请先加载模型'))
        side.addStretch()
        self.btn(side,'导入已有模型',self.import_model,lock=True)
    def log_page(self):
        v=self.page()
        self.envinfo=label(v,'','accent',wrap=True)
        self.console=QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(1500)
        v.addWidget(self.console,1)
        b=row(v)
        self.btn(b,'环境检查',self.envcheck)
        self.btn(b,'任务目录',lambda:open_dir(self.p.folder('logs') if (self.p.folder('logs')).exists() else self.p.path))
        self.btn(b,'本次详细日志',lambda:open_dir(self.last_log))
        self.btn(b,'清空显示',self.console.clear)
        self.envcheck()


    def notify(self,msg):
        self.status.setText(msg)
        self.status.setToolTip(msg)
        self.log(msg)
    def log(self,msg):
        self.console.appendPlainText(time.strftime('%H:%M:%S')+'   '+str(msg))
    def envcheck(self):
        checks={'OpenNI2':'sdk/libs/OpenNI2.dll','OpenCV':'.env/Lib/site-packages/cv2',
               'PyCOLMAP':'.sfm/Lib/site-packages/pycolmap','PyTorch':'.gs/Lib/site-packages/torch',
               'Simple-KNN':'gaussian-splatting/submodules/simple-knn/simple_knn/*.pyd',
               '光栅化器':'gaussian-splatting/submodules/diff-gaussian-rasterization/diff_gaussian_rasterization/*.pyd',
               'VGG16':'work/gs/torch/hub/checkpoints/vgg16-397923af.pth',
               'LPIPS':'work/gs/torch/hub/checkpoints/vgg.pth'}
        text='组件文件检查   '+'    '.join(('已找到 ' if any(ROOT.glob(path)) else '缺少 ')+k for k,path in checks.items())
        self.envinfo.setText(text)
        self.log(text)
    def monitor(self):
        if self.watch.state()==QProcess.NotRunning:
            self.watch.start('nvidia-smi',['--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total','--format=csv,noheader,nounits'])
    def hardware(self,*_):
        try:
            util,temp,used,total=bytes(self.watch.readAllStandardOutput()).decode().splitlines()[0].split(',')
            self.gpu.setText(f'GPU {util}%   {temp} °C    显存 {int(used)/1024:.1f} / {int(total)/1024:.0f} GB     磁盘 {shutil.disk_usage(ROOT).free/1024**3:.0f} GB')
        except Exception:self.gpu.setText('GPU 监测不可用')
    def go(self,i):
        if self.pages.currentIndex()==5 and i!=5:self.drop_view()
        if i!=1:self.cap.playing=False
        self.pages.setCurrentIndex(i)
        self.heading.setText(self.names[i])
        self.locations()
        for n,b in enumerate(self.nav):b.setChecked(n==i)
        if i==5 and not self.busy:self.reload_view()
        if i==3:self.feature()
    def fullscreen(self):
        self.full=not self.full
        self.left.parentWidget().setVisible(not self.full)
        if self.full:self.showFullScreen()
        else:self.showMaximized()
    def save(self):
        if not self.p:return
        s=self.p.obj['settings']
        for k,w in self.fields.items():
            if k=='method':s[k]=w.currentIndex()
            elif k=='camera':s[k]=w.currentText()
            else:s[k]=w.value()
        s['selected']=sorted(self.selected)
        if self.p.obj!=read(self.p.file):self.p.save()
        self.notify('已保存  '+self.p.obj['name'])
    def sync_preset(self,*_):
        self.preset.setCurrentIndex({1000:0,7000:1,30000:2}.get(self.fields['iterations'].value(),3))
    def sync(self):
        cfg={**DEFAULT,**self.p.obj['settings']}
        self.selected=set(cfg['selected'])
        for k,w in self.fields.items():
            if k=='method':w.setCurrentIndex(cfg[k])
            elif k=='camera':w.setCurrentText(cfg[k])
            else:w.setValue(cfg[k])
        self.sync_preset()
    def copy_location(self):
        QApplication.clipboard().setText(self.location.text())
        self.notify('路径已复制  '+self.location.text())
    def locations(self,*_):
        p=self.p
        if not p:return
        s=p.state
        i=self.pages.currentIndex()
        root=p.path
        export=p.folder('exports')
        job=self.runner.current if self.runner.proc else {}
        stage=job.get('stage')
        title,path,items='项目',root,[('项目目录',root),('导出目录',export)]
        if i==1:
            cap=Path(s['capture']) if s.get('capture') else None
            path=cap or Path(self.cap.path.text() or p.folder('capture'))
            title='当前数据' if cap else '录制位置'
            items=[('打开 RGB',path/'rgb' if (path/'rgb').is_dir() else cap),
                   ('打开深度',path/'depth'),('录制目录',Path(self.cap.path.text()) if self.cap.path.text() else None)]
        elif i==2:
            title='关键帧'
            path=Path(s['prep']) if s.get('prep') else p.folder('prepare')
            if stage=='prepare':path=Path(job['dest'])
            items=[('筛选结果',path),('关键帧图片',path/'images'),('原图目录',s.get('capture'))]
        elif i==3:
            title='重建'
            path=Path(s.get('recon') or s.get('previous') or p.folder('sfm'))
            running=stage in ('features','match','map','sfm')
            if running:path=Path(job['dest'])
            items=[('重建结果',path),('训练输入',None if running else s.get('data'))]
        elif i==4:
            title='训练'
            path=Path(s['resume']).parent if s.get('resume') else Path(s.get('model') or p.folder('train'))
            if stage=='train':path=Path(job['dest'])
            items=[('训练目录',path),('检查点目录',path if next(path.glob('chkpnt*.pth'),None) else None),
                   ('训练输入',s.get('data'))]
        elif i==5:
            model=s.get('model')
            ply=self.model_file() if model and self.version.currentData() else None
            title='当前 PLY' if ply else '模型'
            path=ply or p.folder('train')
            items=[('PLY 所在目录',ply.parent if ply else None),('导出目录',export)]
        elif i==6:
            title,path='任务日志',p.folder('logs')
            items=[('日志目录',path)]
        self.locationTitle.setText(title)
        self.location.setText(str(path))
        self.location.setToolTip(str(path))
        self.targets=[v for _,v in items]
        for j,button in enumerate(self.links):
            button.setVisible(j<len(items))
            if j<len(items):
                text,value=items[j]
                button.setText(text)
                button.setEnabled(bool(value and Path(value).is_dir()))
                button.setToolTip(str(value) if value else '暂无对应数据')
    def new(self):
        self.idle()
        dialog=NewProject(self,PROJECTS)
        if dialog.exec():
            name=dialog.name.text()
            self.switch(Project(project_path(dialog.base.text(),name),name))
    def open(self):
        file,_=QFileDialog.getOpenFileName(self,'打开项目',str(PROJECTS),'Studio (project.json)')
        if file:self.switch(Project(Path(file).parent))
    def idle(self):
        if self.busy:raise ValueError('请等待任务结束')
        if self.cap.live:raise ValueError('请先停止录制并断开相机')
    def switch(self,p,remember=True):
        self.idle()
        if self.p and self.p.path!=p.path:self.save()
        self.drop_view()
        self.p=p
        self.last_log=None
        self.cap.playing=False
        self.cap.play=self.cap.shown=None
        for v in self.cap.views:v.setText('等待图像')
        self.cap.info.setText('请连接相机或打开录制数据')
        self.cap.note.setText('原始模式保留未配准深度。配准模式保存对齐至 RGB 的毫米深度。')
        self.cap.stats.setText('就绪')
        self.cap.path.setText(str(self.p.folder('capture')))
        self.projectBox.clear()
        self.projectBox.addItem(p.obj['name'],str(p.path))
        recent=read(self.projects_recent,{})
        known=[Path(x) for x in recent.get('paths',[])]
        if recent.get('path'):known.append(Path(recent['path']))
        paths=list(dict.fromkeys([p.path,*known,*(f.parent for f in sorted(PROJECTS.glob('*/project.json')))]))
        for folder in paths[1:]:
            f=folder/'project.json'
            try:self.projectBox.addItem(read(f)['name'],str(f.parent))
            except Exception:continue
        for n in range(self.projectBox.count()):
            self.projectBox.setItemData(n,self.projectBox.itemData(n),Qt.ToolTipRole)
        self.projectBox.setToolTip(str(p.path))
        self.sync()
        self.refresh()
        self.go(0)
        if remember:write(self.projects_recent,{'path':str(p.path),'paths':list(map(str,paths))})
        self.notify('已打开  '+p.obj['name'])
    def restore(self,i):
        self.idle()
        self.cap.playing=False
        self.cap.play=self.cap.shown=None
        for v in self.cap.views:v.setText('等待图像')
        self.cap.info.setText('请连接相机或打开录制数据')
        h=self.p.obj['history'][i]
        self.p.obj['state']=h['state'].copy()
        self.p.obj['settings']=h.get('settings',DEFAULT).copy()
        self.sync()
        self.p.save()
        self.refresh()
        self.notify('已切换到 '+h['label'])
    def check_cleanup(self):
        if self.busy or self.cap.job or (self.cap.live and self.cap.live.rec):
            raise ValueError('请先停止录制，并等待当前任务结束')
    def manage_recordings(self):
        self.check_cleanup()
        self.cap.playing=False
        dialog=Cleanup(self)
        try:dialog.exec()
        finally:dialog.deleteLater()
    def clean_session(self,path):
        self.check_cleanup()
        current=linked(self.p.state,path)
        if read(self.p.file)!=self.p.obj:raise ValueError('项目已更改，请重新打开后再试')
        self.save()
        recycle(self.p,path)
        if self.cap.play and self.cap.play.path.resolve()==path:
            self.cap.playing=False
            self.cap.play=self.cap.shown=None
            self.cap.slider.setRange(0,0)
            self.cap.info.setText('请连接相机或打开录制数据')
            self.cap.metrics.setText('单击深度图查看该点的 Z 深度')
            for view in self.cap.views:view.setText('等待图像')
        if current:
            self.sync()
            if not self.cap.live:self.cap.stats.setText('就绪')
        self.cap.buttons()
        self.refresh()
        self.cap.note.setText('已移入回收站  '+path.name)
        self.notify(self.cap.note.text())
    def capture_done(self,path,recorded=False):
        if self.busy:return
        if self.p.state.get('capture')==path:return
        self.save()
        self.selected=set()
        self.fields['first'].setValue(1)
        self.fields['last'].setValue(0)
        self.method.setCurrentIndex(0)
        self.p.obj['settings'].update(first=1,last=0,method=0,selected=[])
        if recorded and Path(path).parent!=self.p.folder('capture'):
            self.p.obj.setdefault('recordings',[]).append(path)
        self.p.change('采集' if recorded else '导入',capture=path)
        self.refresh()
        self.notify('当前数据集已更新，之前的结果可在工作台历史中恢复')
    def import_images(self):
        self.idle()
        path=QFileDialog.getExistingDirectory(self,'选择录制根目录或普通图像目录',str(ROOT/'captures'))
        if not path:return
        if not photo_files(path):raise ValueError('找不到可用图像')
        if (Path(path)/'associations.txt').exists():Playback(path)
        self.capture_done(path)
        self.go(2)
    def play_capture(self):
        self.idle()
        path=self.p.state.get('capture')
        if not path or not (Path(path)/'associations.txt').exists():raise ValueError('当前项目没有 RGB-D 录制')
        self.cap.load_path(path)
        self.go(1)
        self.cap.toggle()
    def import_sfm(self):
        self.idle()
        path=QFileDialog.getExistingDirectory(self,'选择包含 images 和 sparse/0 的去畸变数据',str(ROOT/'reconstruction'))
        if not path:return
        folder=Path(path)
        if (folder/'gs_input').is_dir():folder=folder/'gs_input'
        if not (folder/'images').exists() or not all((folder/'sparse/0'/f).is_file() for f in ('images.bin','cameras.bin','points3D.bin')):
            raise ValueError('需要去畸变的 gs_input 目录')
        self.p.change('导入 COLMAP',data=str(folder),recon=str(folder.parent))
        self.refresh()
        self.go(3)
    def import_model(self):
        self.idle()
        path=QFileDialog.getExistingDirectory(self,'选择含 cameras.json 和 point_cloud 的模型目录',str(ROOT/'models'))
        if not path:return
        if not versions(path) or not (Path(path)/'cameras.json').exists():raise ValueError('没有找到高斯模型及相机文件')
        self.p.change('导入高斯模型',model=path)
        self.refresh()
        self.go(5)
    def refresh(self):
        s=self.p.state
        c=s.get('capture')
        prep=s.get('prep')
        model=s.get('model')
        data=s.get('data')
        self.cap.buttons()
        self.history.clear()
        for i,h in enumerate(self.p.obj['history']):
            previous=h['state']
            if previous.get('capture') and len(previous)==1 and not Path(previous['capture']).is_dir():continue
            self.history.addItem(h['time']+'   '+h['label'],i)
            if previous==s:self.history.setCurrentIndex(self.history.count()-1)
        if not s:self.history.setCurrentIndex(-1)
        self.images=photo_files(c)
        self.keys=photo_files(Path(prep)/'images') if prep else []
        self.source_mode.setCurrentIndex(int(bool(self.keys)))
        self.change_source()
        self.pairid.setMaximum(max(1,len(self.keys)-1))
        self.pairid.setEnabled(len(self.keys)>1)
        meta=read(Path(c)/'metadata.json',{}) if c else {}
        self.summary.setText(f'共 {len(self.images):,} 张   ·   已选 {len(self.keys):,} 张'+
            (f"\n{meta.get('duration_s',0):.1f} 秒    空深度 {meta.get('empty_depth',0)} 帧\n"+('已配准' if meta.get('registered') else '原始深度，未配准') if meta else ''))
        self.quality.series=[]
        if prep:
            q=Path(prep)/'quality.csv'
            if not q.exists():q=Path(prep).parent/'metrics.csv'
            if q.is_file():
                with q.open(encoding='utf-8-sig') as f:
                    rows=csv.reader(f)
                    header=[k.strip() for k in next(rows)]
                    if 'sharpness' in header:
                        self.quality.series=[(i,float(r[header.index('sharpness')])) for i,r in enumerate(rows)]
        self.quality.update()
        self.version.clear()
        ver=versions(model)
        for n in ver:self.version.addItem(f'{n:,} 步',n)
        count=None
        if ver:
            with self.model_file().open('rb') as f:
                m=re.search(rb'element vertex (\d+)',f.read(512))
                if m:count=int(m[1])
        if self.cloud_source!=data:
            self.cloud.xyz=None
            self.cloud.setImage(None)
            self.cloud_source=None
            if data:
                try:
                    self.cloud.load(data)
                    self.cloud_source=data
                except Exception as e:self.log('点云未加载 '+str(e))
        self.cloud.tick.stop()
        nc=len(self.cloud.cams) if self.cloud_source else 0
        if nc:
            self.geometry_info.setText(f'已注册 {nc} 张   ·   稀疏点 {self.cloud.count:,}   ·   平均重投影误差 {self.cloud.err:.3f} px   ·   拖动旋转，滚轮缩放')
        else:self.geometry_info.setText('请先筛选关键帧或导入 COLMAP 重建')
        self.sfm_stats.setText(f'输入 {len(self.keys)} 张    已注册 {nc} 张\n'+
            (NAMES[s['step']]+'完成' if s.get('step') else ('去畸变完成' if nc else '等待重建')))
        self.feature()
        self.locations()
        self.home_title.setText(self.p.obj['name'][:22])
        for w,v in zip(self.tiles,[len(self.images),len(self.keys),nc,count]):w.setText(f'{v:,}' if v else '—')
        stages=[bool(c),bool(prep),bool(nc),bool(ver),bool(ver)]
        for w,done in zip(self.steps,stages):
            w.setText(w.text().split('    ·')[0]+('    ·  已就绪' if done else ''))
        self.assets.setText(f'图像     {len(self.images):,}\n关键帧  {len(self.keys):,}\n相机     {nc:,}\n模型     {len(ver)} 个版本')
        self.home_info.setText('  /  '.join(filter(None,[Path(c).name if c else '',f'第 {ver[0]:,} 步' if ver else '等待处理'])))
        self.eval_btn.setText(f'评估第 {ver[0]:,} 步' if ver else '评估当前模型')
        self.cover.setImage(None)
        self.tr_img.setImage(None)
        self.tr_info.setText('模型训练   /   RGB + COLMAP   ·   留出比例 1/8')
        self.metrics.setText('完整评估结果将显示在这里')
        self.loss.series=[]
        self.psnr.series=[]
        if ver:
            folder=Path(model)
            img=folder/f'view_{ver[0]}_270.png'
            if not img.exists():img=self.score_folder()/f'test/ours_{ver[0]}/renders/00000.png'
            if img.exists():self.cover.setImage(QPixmap(str(img)))
            self.tr_info.setText(f'已保存   {ver[0]:,} 步    /    {count or 0:,} 个高斯')
            if (folder/'history.jsonl').is_file():
                self.loss.series=[(r['step'],r['loss']) for r in map(json.loads,(folder/'history.jsonl').read_text().splitlines())]
            elif (folder/'train.log').is_file():
                self.loss.series=[(int(k),float(v)) for k,v in re.findall(r'(\d+)/30000 .*?Loss=([\d.]+)',(folder/'train.log').read_text(encoding='utf8',errors='replace'))][::12]
            scores=read(folder/'results.json',{})
            for path in s.get('scores',{}).values():
                scores.update(read(Path(path)/'results.json',{}))
            self.psnr.series=sorted((int(k.split('_')[-1]),v['PSNR']) for k,v in scores.items() if k.startswith('ours_'))
            self.metrics.setText(self.metric_text())
            preview=folder/'preview.png'
            if preview.exists():self.tr_img.setImage(QPixmap(str(preview)))
            else:self.pair_image(self.tr_img,12)
        if self.cover.source is None:
            files=self.keys or self.images
            if files:self.cover.setImage(QPixmap(str(files[len(files)//2])))
        if not self.cover.source:self.cover.setText('连接相机或导入第一组图片')
        self.loss.update()
        self.psnr.update()
        from calibration import describe
        import yaml
        y=Path(c)/'camera.yaml' if c else None
        cal=yaml.safe_load(y.read_text(encoding='utf8')) if y and y.is_file() else None
        content=describe(cal)+'\n\n人工标定与参数写入已预留。'
        if data:
            from struct import unpack
            with (Path(data)/'sparse/0/cameras.bin').open('rb') as f:
                n,cid,typ,w,h=unpack('<QiiQQ',f.read(32))
                if typ in (0,1):
                    values=unpack('<4d',f.read(32)) if typ==1 else unpack('<3d',f.read(24))
                    content+=f'\n\nCOLMAP 去畸变模型   {w} × {h}    首台相机\n'+str(values)
        self.cap.project_details=(Path(c).name+'\n\n' if c else '')+content

    def change_source(self,*_):
        files=self.keys if self.source_mode.currentIndex() else self.images
        self.slide.setRange(1,max(1,len(files)))
        self.frame.setRange(1,max(1,len(files)))
        self.frame.setValue(1)
        self.set_photo(1)
    def set_photo(self,i):
        self.slide.setValue(i)
        files=self.keys if self.source_mode.currentIndex() else self.images
        self.selection.setText(f'手动选择   {len(self.selected)} 张')
        self.choose.setText('取消选中' if i-1 in self.selected else '选中当前帧')
        if not files or i>len(files):
            self.photo.setImage(None)
            self.photo_info.setText('没有图像')
            return
        self.photo.setImage(QPixmap(str(files[i-1])))
        self.photo_info.setText(f'{i} / {len(files)}     {files[i-1].name}')
    def choose_frame(self):
        if self.source_mode.currentIndex() or not self.images:raise ValueError('请在全部图像中选帧')
        self.selected.symmetric_difference_update({self.frame.value()-1})
        self.method.setCurrentIndex(2)
        self.set_photo(self.frame.value())
    def clear_selection(self):
        self.selected.clear()
        self.set_photo(self.frame.value())
    def feature(self,*_):
        import cv2,numpy as np
        k=self.layer.currentIndex()
        self.cloud.setVisible(k==0)
        self.matches.setVisible(k>0)
        if not k:return
        self.matches.setImage(None)
        i=self.pairid.value()-1
        if len(self.keys)<i+2:return
        from PySide6.QtGui import QImage
        a,b=[cv2.imdecode(np.fromfile(f,np.uint8),1) for f in self.keys[i:i+2]]
        sift=cv2.SIFT_create(nfeatures=650)
        kp,des=sift.detectAndCompute(a,None)
        if k==1:
            out=cv2.drawKeypoints(a,kp,None,(115,244,92))
        else:
            kp2,des2=sift.detectAndCompute(b,None)
            if des is None or des2 is None:return
            ms=cv2.BFMatcher().knnMatch(des,des2,k=2)
            good=[x[0] for x in ms if len(x)==2 and x[0].distance<.75*x[1].distance]
            out=cv2.drawMatches(a,kp,b,kp2,good[:70],None,matchColor=(122,248,85),flags=2)
        cv2.putText(out,'OpenCV SIFT preview',(9,23),0,.57,(0,220,255),2)
        self.matches.setImage(QPixmap.fromImage(QImage(out.data,out.shape[1],out.shape[0],out.strides[0],QImage.Format_BGR888)))
    def layer_switch(self,k,on):
        setattr(self.cloud,k,on)
        self.cloud.redraw()

    def auto(self):
        self.idle()
        if not self.p.state.get('capture'):raise ValueError('请先采集或导入图像')
        n=self.fields['iterations'].value()
        if QMessageBox.question(self,'一键处理',f'按当前选帧配置重新构建，训练 {n:,} 步并评估。旧结果保留在历史中。继续吗？')==QMessageBox.Yes:
            self.start(['prepare','sfm','train','eval'])
    def lock(self,on):
        self.busy=on
        for w in self.locked:w.setDisabled(on)
        self.cap.setDisabled(on)
        self.stopbtn.setEnabled(on)
        self.version.setDisabled(on)
        if not on:self.locations()
    def resume(self):
        self.idle()
        ck=self.p.state.get('resume')
        if not ck:
            model=self.p.state.get('model')
            if model and self.p.local_training(model):
                candidates=list(Path(model).glob('chkpnt*.pth'))
                if candidates:ck=str(max(candidates,key=lambda f:f.stat().st_mtime))
        if not ck or not Path(ck).is_file():raise ValueError('当前没有可用的本项目检查点')
        if self.fields['iterations'].value()<=int(Path(ck).stem[6:]):
            raise ValueError('请将目标总步数调高至超过该检查点')
        self.start(['train'],ck)
    def start(self,stages,resume=None):
        self.idle()
        self.save()
        self.queue=stages.copy()
        self.resume_path=resume
        self.autorun=len(stages)>1
        self.lock(True)
        self.bar.setValue(0)
        self.drop_view()
        if self.render.proc:
            self.notify('等待渲染进程退出')
            self.delay_view=True
        else:self.launch()
    def launch(self):
        if not self.queue:
            self.lock(False)
            return
        try:
            k=self.queue.pop(0)
            options=dict(resume=self.resume_path if k=='train' else None,iteration=self.version.currentData())
            cfg=self.p.job(k,**options)
            if k=='train':
                self.loss.series=[]
                self.psnr.series=[]
                self.tr_img.setImage(None)
                self.tr_info.setText('正在载入初始点云…')
                self.metrics.setText('实时 PSNR 为训练日志的逐通道均值，完整评估按整图计算。')
            self.go({'prepare':2,'features':3,'match':3,'sfm':3,'map':3,'train':4,'eval':4,'video':5}[k])
            if k in ('sfm','map'):self.layer.setCurrentIndex(0)
            self.notify('启动任务   '+NAMES[k])
            self.stopbtn.setText('安全停止' if k=='train' else '停止任务')
            self.bar.setValue(0)
            self.last_log=Path(cfg['task'])/'run.log'
            self.runner.start(cfg)
            self.locations()
        except Exception as e:
            self.queue=[]
            self.lock(False)
            self.log(traceback.format_exc())
            self.notify('无法启动  '+str(e))
    def event_data(self,d):
        k=d['kind']
        if k=='progress':
            self.bar.setValue(d['value'])
            self.notify(d['text'])
        if k=='metric':
            self.log(d['text'])
            match=re.search(r'ITER (\d+).*PSNR ([\d.]+)',d['text'])
            if match:
                self.psnr.series.append((int(match[1]),float(match[2])))
                self.psnr.update()
        if k=='train':
            i,n=d['step'],d['total']
            self.loss.series.append((i,d['loss']))
            self.loss.update()
            self.bar.setValue(int(i*100/n))
            self.status.setText(f'高斯训练   {i:,} / {n:,}    {d["speed"]:.1f} 步/秒    剩余约 {(n-i)/max(.01,d["speed"]):.0f} 秒')
            self.tr_info.setText(f'第 {i:,} 步    ·    {d["count"]:,} 个高斯    ·    Loss {d["loss"]:.5f}')
            if d.get('preview'):self.tr_img.setImage(QPixmap(str(Path(self.runner.current['dest'])/'preview.png')))
    def stop(self):
        self.queue=[]
        self.stopbtn.setEnabled(False)
        self.runner.stop()
        self.notify('正在停止，请等待当前步骤收尾')
    def ended(self,ok,cfg):
        try:
            k=cfg['stage']
            if self.runner.paused:
                state={**self.p.state,'resume':self.runner.paused}
                self.p.change('训练已暂停',**state)
                self.refresh()
                self.notify('已写入检查点   '+Path(self.runner.paused).name)
                self.queue=[]
            elif not ok:
                self.queue=[]
                self.notify('任务已取消' if self.runner.cancelled else '任务失败  '+(self.runner.reason or '请查看运行日志'))
                self.log(str(self.last_log))
            else:
                self.p.commit(cfg)
                self.refresh()
                self.bar.setValue(100)
                self.notify(NAMES[k]+'完成')
                if k=='video':
                    f=Path(cfg['dest'])/f"orbit_{cfg['iteration']}.mp4"
                    self.notify('已保存  '+str(f))
                    self.last_video=f
                    open_dir(f.parent)
            if self.queue:
                QTimer.singleShot(0,self.launch)
            else:
                self.lock(False)
                if ok and self.autorun:
                    self.vmode.setCurrentIndex(0)
                    self.go(5)
                elif self.pages.currentIndex()==5 and self.p.state.get('model'):self.reload_view()
        except Exception as e:
            self.lock(False)
            self.queue=[]
            self.log(traceback.format_exc())
            self.notify('结果读取失败  '+str(e))
    def model_file(self):
        if not self.p.state.get('model') or not self.version.currentData():
            raise ValueError('尚无模型')
        return Path(self.p.state['model'])/'point_cloud'/f'iteration_{self.version.currentData()}'/'point_cloud.ply'
    def score_folder(self):
        s=self.p.state
        return Path(s.get('scores',{}).get(str(self.version.currentData()),s['model']))
    def metric_text(self):
        model=self.p.state.get('model')
        if not model:return '没有模型'
        d=read(self.score_folder()/'results.json',{}).get(f'ours_{self.version.currentData()}')
        return f"PSNR {d['PSNR']:.2f} dB    SSIM {d['SSIM']:.4f}    LPIPS {d['LPIPS']:.4f}" if d else '本版本尚未评估'
    def pair_image(self,view,i):
        if not self.p.state.get('model'):return
        from PySide6.QtGui import QPainter
        folder=self.score_folder()/f'test/ours_{self.version.currentData()}'
        names=sorted((folder/'renders').glob('*.png'))
        self.compareid.setMaximum(max(1,len(names)))
        if not names:
            view.setImage(None)
            view.setText('请先评估当前模型')
            return
        f=names[min(i,len(names)-1)]
        a,b=QPixmap(str(f)),QPixmap(str(folder/'gt'/f.name))
        if a.isNull() or b.isNull():return
        pm=QPixmap(a.width()+b.width()+3,a.height())
        pm.fill(QColor('#60e6ca'))
        painter=QPainter(pm)
        painter.drawPixmap(0,0,a)
        painter.drawPixmap(a.width()+3,0,b)
        painter.end()
        view.setImage(pm)
    def compare_pair(self,*_):
        self.pair_image(self.compare,self.compareid.value()-1)
    def drop_view(self):
        self.view_target=None
        self.surface.tick.stop()
        self.surface.ready=False
        if self.render.proc:self.render.stop()
    def reload_view(self):
        self.drop_view()
        live=self.vmode.currentIndex()==0
        self.surface.setVisible(live)
        self.compare.setVisible(not live)
        self.compareid.setVisible(not live)
        self.surface.setImage(None)
        self.compare.setImage(None)
        self.vinfo.setText(self.metric_text())
        if self.version.currentData():
            self.eval_btn.setText(f'评估第 {self.version.currentData():,} 步')
            self.metrics.setText(self.metric_text())
        if not self.version.currentData():
            self.view_status.setText('请先训练或导入模型')
            return
        if not live:
            self.view_status.setText('左侧 · 模型渲染     /     右侧 · 留出参考图')
            self.compare_pair()
            return
        if self.busy:
            self.view_status.setText('处理完成后可浏览')
            return
        self.view_status.setText('正在加载 CUDA 模型…')
        self.view_target=self.p.job('view',iteration=self.version.currentData())
        if not self.render.proc:self.render.start(self.view_target)
    def view_event(self,d):
        if self.render.cancelled:return
        if d['kind']=='ready':
            self.view_status.setText(f"{d['count']:,} 个高斯    /    CUDA 实时渲染")
            self.surface.setFocus()
        self.surface.accept(d)
    def view_end(self,ok,job):
        self.surface.ready=False
        self.surface.tick.stop()
        if self.delay_view:
            self.delay_view=False
            self.launch()
        elif self.view_target and self.view_target is not job:self.render.start(self.view_target)
        elif not self.render.cancelled:
            self.view_status.setText('加载失败  '+self.render.reason)
            self.log(str(self.render.log))
    def orbit(self):
        if self.surface.tick.isActive():self.surface.tick.stop()
        elif self.surface.ready:self.surface.tick.start(35)
    def export(self,path):
        if not path or not path.is_file():raise ValueError('没有可导出的文件')
        folder=self.p.folder('exports')
        folder.mkdir(exist_ok=True)
        name=path.parent.name+'.ply' if path.name=='point_cloud.ply' else path.name
        f,_=QFileDialog.getSaveFileName(self,'另存为',str(folder/name),'PLY (*.ply)')
        if f:
            shutil.copyfile(path,f)
            self.notify('已导出 '+f)
    def export_model(self):self.export(self.model_file())
    def export_cloud(self):
        folder=self.p.state.get('recon')
        if not folder or not self.cloud_source:raise ValueError('需要先重建')
        path=Path(folder)/'sparse.ply'
        if not path.exists():
            import open3d as o3d
            from app.canvas import geometry
            _,pts,_=geometry(self.p.state['data'])
            cloud=o3d.geometry.PointCloud()
            cloud.points=o3d.utility.Vector3dVector(pts[:,:3])
            cloud.colors=o3d.utility.Vector3dVector(pts[:,3:6]/255.)
            path=self.p.folder('logs')/(uid()+'.ply')
            path.parent.mkdir(exist_ok=True)
            if not o3d.io.write_point_cloud(str(path),cloud):raise IOError('写入失败')
        self.export(path)
    def shot(self):
        pic=self.compare if self.vmode.currentIndex() else self.surface
        if not pic.source:raise ValueError('请等待画面载入')
        folder=self.p.folder('exports')
        folder.mkdir(exist_ok=True)
        path=folder/(uid()+'.png')
        if not pic.source.save(str(path)):raise IOError('截图失败')
        self.locations()
        self.notify('截图已保存  '+str(path))
    def closeEvent(self,e):
        if self.busy:
            self.notify('请先停止当前任务，等待结束后再关闭')
            e.ignore()
            return
        self.hw_timer.stop()
        self.drop_view()
        for proc in (self.render.proc,self.watch):
            if proc and proc.state()!=QProcess.NotRunning:
                proc.kill()
                proc.waitForFinished(3000)
        self.cap.close()
        self.save()
        e.accept()

if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    lock=QLockFile(str(PROJECTS/'studio.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None,'Astra 3D Studio','已有 Studio 窗口正在运行。')
        sys.exit(0)
    window=Studio()
    window.showMaximized()
    sys.exit(app.exec())
