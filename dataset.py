import json
import queue
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
import cv2
import numpy as np
import yaml

def save_image(path, image):
    ok, buf=cv2.imencode('.png',image,[cv2.IMWRITE_PNG_COMPRESSION,1])
    if not ok:
        raise IOError('PNG 编码失败')
    with path.open('xb') as f:
        f.write(buf)
    return buf.size

def stamp(us):
    return f'{us//1000000}.{us%1000000:06d}'

class Recording:
    def __init__(self,base,cal,kind='scan'):
        self.path=Path(base)/(kind+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        self.path.mkdir(parents=True)
        for name in ('rgb','depth'):
            (self.path/name).mkdir()
        self.meta=dict(device='Astra S',width=640,height=480,fps=30,depth_unit_m=0.001,
            registered=cal['registered'],clock='OpenNI seconds',sync='software 20ms',state='recording',
            calibration=cal['source'],started=datetime.now().isoformat())
        (self.path/'camera.yaml').write_text(yaml.safe_dump(cal),encoding='utf8')
        self.update()
        self.q=queue.Queue(60)
        self.count=self.full=self.size=self.empty=self.weak=0
        self.error=None
        self.files=[(self.path/name).open('w',encoding='utf8',buffering=1) for name in
                    ('rgb.txt','depth.txt','associations.txt','capture.log')]
        self.log('start '+str(self.meta))
        self.worker=threading.Thread(target=self.write)
        self.worker.start()

    def log(self,s):
        print(datetime.now().isoformat(),s,file=self.files[-1])

    def update(self):
        tmp=self.path/'metadata.tmp'
        tmp.write_text(json.dumps(self.meta,indent=2),encoding='utf8')
        tmp.replace(self.path/'metadata.json')

    def put(self,pair):
        if self.error:
            raise IOError(self.error)
        try:
            self.q.put_nowait(pair)
        except queue.Full:
            self.full+=1

    def write(self):
        last=(-1,-1)
        try:
            while True:
                pair=self.q.get()
                if pair is None:
                    return
                r,d,rgb,z=pair
                if r<=last[0] or d<=last[1] or abs(r-d)>20000:
                    raise ValueError('时间戳异常')
                last=r,d
                if self.count%30==0 and shutil.disk_usage(self.path).free<256*1024**2:
                    raise IOError('磁盘剩余空间不足 256 MB')
                rows=[]
                for label,t,img in [('rgb',r,rgb[:,:,::-1]),('depth',d,z)]:
                    ts=stamp(t)
                    rel=f'{label}/{ts}.png'
                    self.size+=save_image(self.path/rel,img)
                    rows.append(ts+' '+rel)
                for f,row in zip(self.files,rows+[' '.join(rows)]):
                    print(row,file=f)
                valid=np.count_nonzero(z)/z.size
                self.empty+=int(valid==0)
                self.weak+=int(valid<.05)
                self.count+=1
                if self.count%30==1:
                    self.log(f'n={self.count} dt_us={r-d} valid={valid:.3%} backlog={self.q.qsize()} dropped={self.full}')
        except Exception as e:
            self.error=str(e)
            self.log('ERROR '+str(e))

    def finish(self,seconds,lost=(0,0),error=None):
        while self.worker.is_alive():
            try:
                self.q.put(None,timeout=.2)
                break
            except queue.Full:
                pass
        self.worker.join()
        error=self.error or error
        self.meta.update(frames=self.count,duration_s=seconds,lost_rgb_depth=list(lost),
            queue_drops=self.full,empty_depth=self.empty,below_5_percent=self.weak,
            state='error' if error else 'closed',error=error,bytes_png=self.size)
        try:
            self.log(str(self.meta))
            self.update()
        finally:
            for f in self.files:
                f.close()
        if self.error:
            raise IOError(self.error)

class Playback:
    def __init__(self,path):
        self.path=Path(path)
        self.cal=yaml.safe_load((self.path/'camera.yaml').read_text(encoding='utf8'))
        self.meta=json.loads((self.path/'metadata.json').read_text(encoding='utf8'))
        def lines(name):
            return [s.split() for s in (self.path/name).read_text(encoding='utf8').splitlines()
                    if s.strip() and not s.startswith('#')]
        self.rows=lines('associations.txt')
        if not self.rows or self.meta.get('frames')!=len(self.rows) or self.meta['state']!='closed':
            raise ValueError('数据集为空、异常中止或尚未关闭')
        if self.meta['depth_unit_m']!=.001:
            raise ValueError('仅支持毫米深度')
        for i,label in enumerate(('rgb','depth')):
            index=lines(label+'.txt')
            if index!=[row[i*2:i*2+2] for row in self.rows]:
                raise ValueError(label+' 索引不一致')
            prev=-1
            for ts,file in index:
                t=round(float(ts)*1e6)
                if t<=prev or file!=f'{label}/{stamp(t)}.png':
                    raise ValueError('文件名或时间戳异常')
                prev=t

    def read(self,i):
        rt,rp,dt,dp=self.rows[i]
        r,d=[round(float(t)*1e6) for t in (rt,dt)]
        if abs(r-d)>20000:
            raise ValueError('配对超限')
        rgb,z=[cv2.imdecode(np.fromfile(self.path/p,np.uint8),-1) for p in (rp,dp)]
        if rgb is None or z is None or rgb.shape!=(480,640,3) or rgb.dtype!=np.uint8 or z.shape!=(480,640) or z.dtype!=np.uint16:
            raise ValueError(f'第 {i+1} 帧格式有误')
        return r,d,cv2.cvtColor(rgb,cv2.COLOR_BGR2RGB),z

    def check(self):
        valid=[]
        diffs=[]
        for i in range(len(self.rows)):
            r,d,rgb,z=self.read(i)
            valid.append(np.count_nonzero(z)/z.size)
            diffs.append(abs(r-d))
        return dict(decoded=len(valid),median_valid=float(np.median(valid)),empty=valid.count(0),
                    max_delta_ms=max(diffs)/1000,mean_delta_ms=float(np.mean(diffs)/1000))

def snapshot(base,pair,cal):
    rec=Recording(base,cal,'frame')
    rec.put(pair)
    rec.finish(0)
    import open3d as o3d
    r,d,rgb,z=pair
    fx,fy,cx,cy=cal['rgb' if cal['registered'] else 'depth']
    y,x=np.nonzero(z)
    if not len(x):
        raise ValueError(f'已保存图像，深度为空，无法生成点云。{rec.path}')
    m=z[y,x]*.001
    cloud=o3d.geometry.PointCloud()
    cloud.points=o3d.utility.Vector3dVector(np.column_stack(((x-cx)*m/fx,(y-cy)*m/fy,m)))
    if cal['registered']:
        cloud.colors=o3d.utility.Vector3dVector(rgb[y,x]/255.)
    if not o3d.io.write_point_cloud(str(rec.path/'points.ply'),cloud):
        raise IOError('PLY 写入失败')
    return rec.path
