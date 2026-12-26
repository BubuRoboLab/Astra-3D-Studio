import base64,json,struct,math
import cv2
import numpy as np
from pathlib import Path
from PySide6.QtWidgets import QWidget,QLabel,QSizePolicy
from PySide6.QtCore import Qt,Signal,QPointF,QRectF,QTimer
from PySide6.QtGui import QImage,QPixmap,QPainter,QPen,QColor,QPainterPath

class Picture(QLabel):
    def __init__(self,text='暂无图像'):
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.setObjectName('preview')
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        self.setMinimumSize(120,110)
        self.source=None
    def setImage(self,pm):
        self.source=pm
        if pm and not pm.isNull():
            self.setPixmap(pm.scaled(self.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        else:self.setText('暂无图像')
    def resizeEvent(self,e):
        if self.source:self.setImage(self.source)
        super().resizeEvent(e)

class Plot(QWidget):
    def __init__(self,title,color='#56ddc3'):
        super().__init__()
        self.title=title
        self.color=color
        self.series=[]
        self.setMinimumSize(130,92)
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor('#101b29'))
        p.setPen(QColor('#9db4cb'))
        p.drawText(12,21,self.title)
        w,h=self.width(),self.height()
        for y in np.linspace(34,h-16,4):
            p.setPen(QColor('#213245'))
            p.drawLine(12,int(y),w-12,int(y))
        if self.series:
            data=np.array(self.series,dtype=float)
            data=data[np.isfinite(data).all(1)]
            if not len(data):return
            p.setPen(QColor(self.color))
            p.drawText(QRectF(0,3,w-12,25),Qt.AlignRight|Qt.AlignVCenter,f'{data[-1,1]:.4g}')
            a=(data-data.min(0))/np.maximum(np.ptp(data,axis=0),1e-9)
            path=QPainterPath()
            for i,(x,y) in enumerate(a):
                (path.lineTo if i else path.moveTo)(12+x*(w-24),h-16-y*(h-51))
            p.setPen(QPen(QColor(self.color),1.7))
            p.drawPath(path)
        p.end()

class Orbit(Picture):
    def __init__(self):
        super().__init__('选择项目后加载视图')
        self.tick=QTimer(self)
        self.tick.timeout.connect(self.advance)
        self.prev=None
        self.reset()
    def advance(self):
        self.yaw=(self.yaw+1)%360
        self.redraw()
    def reset(self):
        self.yaw,self.pitch,self.distance=270.,39.,.97
        self.dx=self.dy=0
        self.home=True
        self.redraw()
    def mousePressEvent(self,e):
        self.prev=e.position()
        self.tick.stop()
    def mouseMoveEvent(self,e):
        if self.prev is None:return
        d=e.position()-self.prev
        self.prev=e.position()
        if e.buttons()&Qt.LeftButton:
            self.yaw=(self.yaw-d.x()*.45)%360
            self.pitch=max(-78,min(84,self.pitch+d.y()*.3))
        else:
            self.dx+=d.x()
            self.dy+=d.y()
        self.redraw()
    def wheelEvent(self,e):
        self.distance=max(.2,min(6,self.distance*1.11**(-e.angleDelta().y()/120)))
        self.redraw()
    def mouseDoubleClickEvent(self,e):
        self.dx+=self.width()/2-e.position().x()
        self.dy+=self.height()/2-e.position().y()
        self.redraw()
    def keyPressEvent(self,e):
        k=e.text().lower()
        if k=='r':self.reset()
        if k==' ':self.tick.stop() if self.tick.isActive() else self.tick.start(35)
        if k in ('w','a','s','d'):
            self.dx+=32*((k=='a')-(k=='d'))
            self.dy+=32*((k=='w')-(k=='s'))
            self.redraw()
    def redraw(self):pass

class Surface(Orbit):
    def __init__(self,runner):
        self.runner=runner
        self.ready=False
        self.waiting=False
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
    def redraw(self):
        self.dirty=True
        if self.ready and not self.waiting and self.runner.proc:
            self.waiting=True
            self.dirty=False
            self.runner.proc.write((json.dumps([self.yaw,self.pitch,self.distance,self.dx,self.dy,self.home])+'\n').encode())
            self.dx=self.dy=0
            self.home=False
    def accept(self,d):
        if d['kind']=='ready':
            self.ready=True
            self.waiting=False
            self.reset()
        elif d['kind']=='frame':
            pm=QPixmap()
            if pm.loadFromData(base64.b64decode(d['image'])):self.setImage(pm)
            self.waiting=False
            if self.dirty:self.redraw()

def geometry(data):
    s=Path(data)/'sparse'/'0'
    cams=[]
    with (s/'images.bin').open('rb') as f:
        for _ in range(struct.unpack('<Q',f.read(8))[0]):
            row=struct.unpack('<i7di',f.read(64))
            name=bytearray()
            while True:
                c=f.read(1)
                if not c:raise EOFError('images.bin 损坏')
                if c==b'\0':break
                name+=c
            f.seek(24*struct.unpack('<Q',f.read(8))[0],1)
            q=np.array(row[2:5])
            R=cv2.Rodrigues(q*2*np.arccos(np.clip(row[1],-1,1))/max(1e-10,np.linalg.norm(q)))[0].T
            cams.append((name.decode(),-R@np.array(row[5:8]),R))
    cams.sort(key=lambda c:c[0])
    pts=[]
    with (s/'points3D.bin').open('rb') as f:
        count=struct.unpack('<Q',f.read(8))[0]
        for i in range(count):
            r=struct.unpack('<QdddBBBdQ',f.read(51))
            if i%max(1,(count+99999)//100000)==0:pts.append(r[1:8])
            f.seek(8*r[-1],1)
    if not pts or not cams:raise ValueError('空重建')
    return cams,np.array(pts),count

class Cloud(Orbit):
    def __init__(self):
        self.xyz=None
        self.route=self.frustums=True
        self.dots=True
        self.pan=np.zeros(2)
        super().__init__()
    def load(self,data):
        self.cams,pts,self.count=geometry(data)
        c=np.array([x[1] for x in self.cams])
        center=np.median(c,0)
        _,_,basis=np.linalg.svd(c-center,full_matrices=False)
        if basis.shape!=(3,3):basis=np.eye(3)
        self.size3=max(np.max(np.linalg.norm(c-center,axis=1)),1e-7)
        self.xyz=(pts[:,:3]-center)@basis.T/self.size3
        self.colors=pts[:,3:6].astype('uint8')
        self.err=pts[:,6].mean()
        self.track=(c-center)@basis.T/self.size3
        shape=np.array([[0,0,0],[-.04,-.03,.067],[.04,-.03,.067],[.04,.03,.067],[-.04,.03,.067]])
        self.wire=np.array([shape@r.T@basis.T+t for t,(_,_,r) in zip(self.track,self.cams)])
        self.reset()
    def redraw(self):
        if self.xyz is None:return
        if self.home:
            # A short camera arc can be far from the reconstructed subject.
            # Include the trajectory and central 98% of points in the reset view.
            rotation=cv2.Rodrigues(np.array([np.deg2rad(self.pitch-15),0.,0.]))[0]
            scene=(self.xyz@rotation.T)[:,:2]
            route=(self.track@rotation.T)[:,:2]
            lo,hi=np.percentile(scene,[1,99],axis=0)
            lo=np.minimum(lo,route.min(axis=0)-.1)
            hi=np.maximum(hi,route.max(axis=0)+.1)
            self.distance=max(.25,float(np.max((hi-lo)*282/[900,590])))
            self.pan[:]=-(hi+lo)*141/self.distance
        self.home=False
        self.pan+=np.array([self.dx,self.dy])*1.5
        self.dx=self.dy=0
        w,h=1000,680
        img=np.zeros((h,w,3),np.uint8)
        img[:]=[10,18,29]
        a,b=np.deg2rad([self.yaw-270,self.pitch-15])
        rot=cv2.Rodrigues(np.array([b,0.,0.]))[0]@cv2.Rodrigues(np.array([0.,0.,a]))[0]
        def project(x):
            return np.clip((x@rot.T)[...,:2]*282/self.distance+[w/2,h/2]+self.pan,-10000,10000).astype(np.int32)
        if self.dots:
            xy=project(self.xyz)
            ok=(xy[:,0]>0)&(xy[:,0]<w-2)&(xy[:,1]>0)&(xy[:,1]<h-2)
            x,y=xy[ok].T
            for i,j in ((0,0),(0,1),(1,0),(1,1)):img[y+i,x+j]=self.colors[ok]
        if self.route:cv2.polylines(img,[project(self.track)],False,(70,224,194),2,cv2.LINE_AA)
        if self.frustums:
            for frame in project(self.wire)[::max(1,len(self.cams)//36)]:
                cv2.polylines(img,[frame[[1,2,3,4,1,0,2,3,0,4]]],False,(255,180,84),1,cv2.LINE_AA)
        for v,color,label in zip(rot.T,[(255,106,98),(102,225,139),(100,162,255)],'XYZ'):
            end=tuple((v[:2]*38+[63,h-63]).astype(int))
            cv2.line(img,(63,h-63),end,color,2)
            cv2.putText(img,label,end,0,.48,color,1,cv2.LINE_AA)
        self.setImage(QPixmap.fromImage(QImage(img.data,w,h,w*3,QImage.Format_RGB888)))
