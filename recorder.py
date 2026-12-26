import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtWidgets import (QApplication,QWidget,QHBoxLayout,QVBoxLayout,QLabel,
    QPushButton,QFileDialog,QLineEdit,QCheckBox,QSlider,QMessageBox)
from camera import Camera
from dataset import Recording,Playback,snapshot

ROOT=Path(__file__).resolve().parent

class Live(threading.Thread):
    def __init__(self,registered):
        super().__init__()
        self.cam=Camera(registered)
        self.lock=threading.Lock()
        self.stop_event=threading.Event()
        self.latest=self.error=self.rec=None
        self.paused=False
        self.fps=0
        self.drops=[0,0]

    def run(self):
        try:
            with self.cam as cam:
                t=time.monotonic()
                n=0
                while not self.stop_event.is_set():
                    pair=cam.pair()
                    n+=1
                    dt=time.monotonic()-t
                    if dt>=1:
                        self.fps=n/dt
                        t=time.monotonic()
                        n=0
                    with self.lock:
                        self.latest=pair
                        if self.rec and not self.paused:
                            self.rec.put(pair)
                            for i in range(2):
                                self.drops[i]+=cam.lost[i]-self.previous[i]
                        self.previous=cam.lost.copy()
        except Exception as e:
            self.error=str(e)

    def begin(self,base):
        rec=Recording(base,self.cam.cal)
        with self.lock:
            self.rec=rec
            self.drops=[0,0]
            self.elapsed=0
            self.paused=False
            self.start_time=time.monotonic()

    def duration(self):
        return self.elapsed+(0 if self.paused else time.monotonic()-self.start_time)

    def pause(self):
        with self.lock:
            self.elapsed=self.duration()
            self.start_time=time.monotonic()
            self.paused=not self.paused
            self.rec.log('pause' if self.paused else 'resume')

    def finish(self):
        with self.lock:
            rec,self.rec=self.rec,None
            duration=self.duration()
        rec.finish(duration,self.drops,self.error)
        return rec.path

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Astra Recorder  ·  RGB-D 数据采集')
        self.resize(1200,700)
        self.pool=ThreadPoolExecutor(1)
        self.live=self.play=self.shown=self.job=None
        self.playing=False
        self.setStyleSheet("""
        QWidget {background:#101722;color:#e3edf7;font:14px 'Microsoft YaHei UI'}
        QPushButton,QLineEdit {background:#203043;border:1px solid #334961;border-radius:6px;padding:8px 13px}
        QPushButton:hover {background:#30516b}
        QPushButton:disabled {color:#718094;background:#192331}
        QPushButton#primary:enabled {background:#45dfbb;color:#092725;font-weight:bold}
        QLabel#head {font:bold 24px 'Segoe UI'}
        QLabel#screen {background:#080e16;color:#8399ad;border-radius:8px}
        QCheckBox {padding:5px}
        """)
        box=QVBoxLayout(self)
        box.setContentsMargins(22,18,22,18)
        box.setSpacing(12)
        def row():
            line=QHBoxLayout()
            box.addLayout(line)
            return line
        def button(line,label,fn):
            b=QPushButton(label)
            line.addWidget(b)
            b.clicked.connect(lambda:self.guard(fn))
            return b
        bar=row()
        title=QLabel('Astra Recorder')
        title.setObjectName('head')
        bar.addWidget(title)
        bar.addStretch()
        self.align=QCheckBox('SDK 深度对齐至 RGB')
        self.color=QCheckBox('伪彩色')
        self.color.setChecked(True)
        bar.addWidget(self.align)
        bar.addWidget(self.color)
        self.link=button(bar,'连接 Astra S',self.connect_camera)
        self.open=button(bar,'打开数据集',self.load)
        self.calibration_btn=button(bar,'相机标定',self.show_calibration)
        self.info=QLabel('未连接    ·    640 × 480    /    30 FPS    /    深度单位 mm')
        self.info.setStyleSheet('color:#87c6ff')
        box.addWidget(self.info)
        panels=row()
        self.views=[]
        for label in ('RGB   /   彩色','DEPTH   /   深度'):
            col=QVBoxLayout()
            panels.addLayout(col,1)
            col.addWidget(QLabel(label))
            view=QLabel('等待图像')
            view.setMinimumSize(320,240)
            view.setAlignment(Qt.AlignCenter)
            view.setObjectName('screen')
            from PySide6.QtWidgets import QSizePolicy
            view.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
            col.addWidget(view,1)
            self.views.append(view)
        self.views[1].mousePressEvent=self.measure
        self.metrics=QLabel('单击深度图查看该点的 Z 深度')
        box.addWidget(self.metrics)
        seek=row()
        self.playbtn=button(seek,'播放',self.toggle)
        self.slider=QSlider(Qt.Horizontal)
        self.slider.sliderMoved.connect(lambda i:self.guard(lambda:self.seek(i)))
        seek.addWidget(self.slider)
        self.checkbtn=button(seek,'完整校验',self.verify)
        line=row()
        line.addWidget(QLabel('保存到'))
        self.path=QLineEdit(str(ROOT/'captures'))
        line.addWidget(self.path,1)
        button(line,'选择目录',self.folder)
        self.snap=button(line,'单帧 + PLY',self.save)
        controls=row()
        self.record=button(controls,'开始录制',self.begin)
        self.record.setObjectName('primary')
        self.pausebtn=button(controls,'暂停',self.pause)
        self.stopbtn=button(controls,'停止录制',self.finish)
        self.stats=QLabel('就绪')
        controls.addWidget(self.stats,1)
        self.note=QLabel('原始模式保存未配准的 16 位深度。SDK 对齐模式保存配准后的毫米深度。')
        self.note.setStyleSheet('color:#ffc879')
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        self.timer=QTimer(self)
        self.timer.timeout.connect(lambda:self.guard(self.tick))
        self.timer.start(25)
        self.buttons()

    def guard(self,fn):
        try:
            fn()
        except Exception as e:
            self.playing=False
            self.note.setText('操作失败  '+str(e))
        self.buttons()

    def buttons(self):
        rec=bool(self.live and self.live.rec)
        self.align.setEnabled(not self.live)
        self.link.setText('断开相机' if self.live else '连接 Astra S')
        self.open.setEnabled(not self.live)
        self.record.setEnabled(bool(self.live and self.live.latest and not rec))
        self.pausebtn.setEnabled(rec)
        self.pausebtn.setText('继续' if rec and self.live.paused else '暂停')
        self.stopbtn.setEnabled(rec)
        self.snap.setEnabled(self.shown is not None and self.job is None)
        self.checkbtn.setEnabled(bool(self.play and not self.job))
        self.playbtn.setEnabled(bool(self.play))
        self.playbtn.setText('暂停回放' if self.playing else '播放')
        self.slider.setEnabled(bool(self.play))

    def show_calibration(self):
        from calibration import CalibrationDialog
        if self.live and self.live.latest is not None:
            cal, label = self.live.cam.cal, '实时相机'
        elif self.play:
            cal, label = self.play.cal, self.play.path.name
        else:
            cal, label = None, '未连接'
        CalibrationDialog(self, cal, label).exec()

    def folder(self):
        path=QFileDialog.getExistingDirectory(self,'选择保存目录',self.path.text())
        if path:
            self.path.setText(path)

    def connect_camera(self):
        if self.live:
            self.disconnect()
            return
        self.play=self.shown=None
        self.playing=False
        self.live=Live(self.align.isChecked())
        self.live.start()
        self.info.setText('正在启动双流…')
        self.stats.setText('预览中')

    def disconnect(self):
        live=self.live
        live.stop_event.set()
        live.join()
        self.live=None
        self.shown=None
        self.info.setText('已断开')
        for v in self.views:
            v.setText('等待图像')
        if live.rec:
            self.note.setText('数据集  '+str(live.finish()))
        if live.error:
            self.note.setText(live.error)

    def base(self):
        if not self.path.text().strip():
            raise ValueError('请选择目录')
        return Path(self.path.text())

    def begin(self):
        self.live.begin(self.base())
        self.note.setText('正在写入  '+str(self.live.rec.path))

    def pause(self):
        self.live.pause()

    def finish(self):
        self.note.setText('已保存  '+str(self.live.finish()))
        self.stats.setText('录制结束')

    def save(self):
        self.job=self.pool.submit(snapshot,self.base(),self.shown,self.cal)
        self.note.setText('正在保存单帧和点云…')

    def verify(self):
        self.job=self.pool.submit(self.play.check)
        self.note.setText('正在逐帧解码检查…')

    def load(self):
        path=QFileDialog.getExistingDirectory(self,'打开数据集',self.path.text())
        if path:
            self.load_path(path)

    def load_path(self,path):
        play=Playback(path)
        first=play.read(0)
        self.play=play
        self.playing=False
        self.slider.setRange(0,len(play.rows)-1)
        self.slider.setValue(0)
        self.shown=first
        self.cal=play.cal
        self.note.setText(str(path))
        self.stats.setText('历史数据')

    def seek(self,i):
        self.playing=False
        self.shown=self.play.read(i)
        self.slider.setValue(i)

    def toggle(self):
        if self.playing:
            self.playing=False
        else:
            if self.slider.value()==self.slider.maximum():
                self.seek(0)
            self.playing=True
            self.due=time.monotonic()

    def tick(self):
        if self.job and self.job.done():
            job,self.job=self.job,None
            self.note.setText('完成  '+str(job.result()))
        if self.live:
            live=self.live
            if live.error:
                self.disconnect()
                return
            if live.latest is None:
                return
            self.shown=live.latest
            self.cal=live.cam.cal
            src=f'实时   {live.fps:.1f} FPS'
            rec=live.rec
            if rec:
                sec=live.duration()
                loss=max(live.drops)+rec.full
                rate=loss/max(1,loss+rec.count+rec.q.qsize())
                self.stats.setText(f'{"暂停" if live.paused else "录制"}  {sec:.1f} s    {rec.count} 对    估计丢帧 {rate:.2%}    缓冲 {rec.q.qsize()}/60    {rec.size/1e6/max(sec,.1):.1f} MB/s')
        elif self.play:
            i=self.slider.value()
            if self.playing and time.monotonic()>=self.due:
                if i==self.slider.maximum():
                    self.playing=False
                else:
                    i+=1
                    old=self.shown[0]
                    self.shown=self.play.read(i)
                    self.due+=min(.5,(self.shown[0]-old)/1e6)
                    self.slider.setValue(i)
            src=f'回放   {i+1} / {len(self.play.rows)}'
        else:
            return
        r,d,rgb,z=self.shown
        pct=np.count_nonzero(z)/z.size
        cal='出厂标定' if self.cal['source']=='factory' else '视场角估算内参 · 缺外参及畸变'
        if self.cal.get('depth_source')=='openni_depth_to_world':
            cal='SDK 深度投影 · RGB 估算 · 缺外参及畸变'
        align='SDK 配准' if self.cal['registered'] else '原始深度'
        self.info.setText(f'{src}    |    {align}    |    {cal}    |    Δt {abs(r-d)/1000:.2f} ms    |    有效深度 {pct:.1%}  '+('⚠ 覆盖过低' if pct<.05 else ''))
        grey=cv2.convertScaleAbs(z,alpha=255/2500)
        depth=cv2.applyColorMap(255-grey,cv2.COLORMAP_TURBO)[:,:,::-1].copy() if self.color.isChecked() else cv2.cvtColor(grey,cv2.COLOR_GRAY2RGB)
        depth[z==0]=0
        for v,a in zip(self.views,(rgb,depth)):
            image=QImage(a.data,640,480,1920,QImage.Format_RGB888)
            v.setPixmap(QPixmap.fromImage(image).scaled(v.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def measure(self,event):
        if self.shown is None:
            return
        v=self.views[1]
        s=min(v.width()/640,v.height()/480)
        x=int((event.position().x()-v.width()/2)/s+320)
        y=int((event.position().y()-v.height()/2)/s+240)
        if 0<=x<640 and 0<=y<480:
            z=self.shown[3][y,x]
            self.metrics.setText(f'选点 ({x}, {y})    Z = '+(f'{z} mm' if z else '无有效深度'))

    def closeEvent(self,event):
        self.timer.stop()
        if self.live:
            try:
                self.disconnect()
            except Exception as e:
                QMessageBox.warning(self,'写入失败',str(e))
        self.pool.shutdown()

if __name__=='__main__':
    app=QApplication(sys.argv)
    w=Window()
    w.show()
    sys.exit(app.exec())
