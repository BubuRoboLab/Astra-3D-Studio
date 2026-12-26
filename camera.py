"""Orbbec OpenNI 2.3 Windows x64 C API."""
import ctypes as c
import math
from pathlib import Path
from time import monotonic

I, P = c.c_int, c.c_void_p
ref = c.byref

class Frame(c.Structure):
    _fields_ = [('size', I), ('data', P), ('sensor', I), ('us', c.c_uint64),
                ('index', I), ('width', I), ('height', I), ('mode', I*4),
                ('crop', I*3), ('stride', I)]

class Camera:
    def __init__(self, registered=False):
        self.registered=registered
        self.api = c.CDLL(str(Path(__file__).resolve().parent/'sdk/libs/OpenNI2.dll'))
        self.api.oniGetExtendedError.restype = c.c_char_p
        self.dev = P()
        self.streams = []
        self.lost = [0,0]
        self.last = [None,None]
        self.pending = [None,None]

    def check(self, status, name):
        if status:
            reason = self.api.oniGetExtendedError() or b''
            raise RuntimeError(f'{name} ({status}) {reason.decode(errors="replace")}')

    def depth_projection(self):
        # Recover the SDK pinhole model only, not a physical stereo calibration.
        def project(u,v):
            F=c.c_float
            x,y,z=F(),F(),F()
            rc=self.api.oniCoordinateConverterDepthToWorld(
                self.streams[1],F(u),F(v),F(1000),ref(x),ref(y),ref(z))
            if rc or not 999 < z.value < 1001:
                return None
            return x.value/z.value, -y.value/z.value
        center=project(320,240)
        test=project(420,340)
        if not center or not test:
            return None
        dx,dy=test[0]-center[0],test[1]-center[1]
        if not (0.05<dx<1 and 0.05<dy<1):
            return None
        fx,fy=100/dx,100/dy
        cx,cy=320-center[0]*fx,240-center[1]*fy
        for u,v in [(20,20),(600,450),(120,380)]:
            point=project(u,v)
            if not point or not (abs(point[0]*fx+cx-u)<0.1 and abs(point[1]*fy+cy-v)<0.1):
                return None
        return [fx,fy,cx,cy]

    def __enter__(self):
        a = self.api
        self.check(a.oniInitialize(2003), 'OpenNI 初始化')
        try:
            self.check(a.oniDeviceOpen(None,ref(self.dev)), '无法连接 Astra S，请检查 USB、驱动及占用')
            info = c.create_string_buffer(1028)
            self.check(a.oniDeviceGetInfo(self.dev, info),'设备信息')
            if info.raw[1024:] != bytes.fromhex('c52b0204'):
                raise RuntimeError('首台 OpenNI 设备并非 Astra S (2BC5:0402)')
            self.name = info.raw[512:768].split(b'\0')[0].decode(errors='replace')
            for sensor,fmt in [(2,200),(3,100)]:
                s=P()
                self.check(a.oniDeviceCreateStream(self.dev,sensor,ref(s)),f'创建流 {sensor}')
                self.streams.append(s)
                self.check(a.oniStreamSetProperty(s,3,(I*4)(fmt,640,480,30),16),'设置 VGA 30 FPS')
                self.check(a.oniStreamSetProperty(s,7,ref(I(0)),4),'关闭镜像')
            if self.registered:
                self.check(a.oniDeviceSetProperty(self.dev,5,ref(I(1)),4),'深度配准')
                mode=I()
                self.check(a.oniDeviceGetProperty(self.dev,5,ref(mode),ref(I(4))),'检查配准')
                if mode.value!=1:
                    raise RuntimeError('设备未启用配准')
            for s in self.streams:
                self.check(a.oniStreamStart(s),'启动流')
            self.sync = False
            params=(c.c_float*30)()
            length=I(120)
            status=a.oniDeviceGetProperty(self.dev,14,params,ref(length))
            self.cal = dict(depth=params[:4], rgb=params[4:8], r2l_r=params[8:17],
                            r2l_t=params[17:20], depth_dist=params[20:25], rgb_dist=params[25:])
            valid=not status and length.value==120 and all(map(math.isfinite,params)) and min(params[0],params[1],params[4],params[5])>0
            if not valid:
                self.cal=dict.fromkeys(self.cal)
                for name,s in zip(('rgb','depth'),self.streams):
                    focal=[]
                    for key,dim in [(1,640),(2,480)]:
                        angle=c.c_float()
                        self.check(a.oniStreamGetProperty(s,key,ref(angle),ref(I(4))),'读取视场角')
                        focal.append(dim/2/math.tan(angle.value/2))
                    self.cal[name]=focal+[319.5,239.5]
            self.cal.update(source='factory' if valid else 'estimated_from_fov',registered=self.registered,
                            intrinsics_order='fx fy cx cy',distortion_order='k1 k2 p1 p2 k3')
            self.cal.update(factory_read_status=status, factory_bytes=length.value,
                            factory_all_ff=bytes(params)==bytes([255])*120,
                            depth_source=self.cal['source'],rgb_source=self.cal['source'])
            if not valid and not self.registered:
                model=self.depth_projection()
                if model:
                    self.cal.update(depth=model,depth_source='openni_depth_to_world')
            self.handles=(P*2)(*self.streams)
            for _ in range(20):
                self.read()
            return self
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self,*args):
        a=self.api
        for s in self.streams:
            a.oniStreamStop(s)
            a.oniStreamDestroy(s)
        if self.dev:
            a.oniDeviceClose(self.dev)
        a.oniShutdown()

    def read(self):
        i=I()
        a=self.api
        self.check(a.oniWaitForAnyStream(self.handles,2,ref(i),2000),'等帧超时')
        k=i.value
        ptr=c.POINTER(Frame)()
        self.check(a.oniStreamReadFrame(self.streams[k],ref(ptr)),'读取图像')
        try:
            f=ptr.contents
            pitch=(1920,1280)[k]
            if (f.width,f.height,f.mode[0])!=(640,480,(200,100)[k]) or f.stride<pitch or f.size<f.stride*480:
                raise RuntimeError('帧格式异常')
            data=c.string_at(f.data,f.size)
            if f.stride!=pitch:
                data=b''.join(data[j:j+pitch] for j in range(0,480*f.stride,f.stride))
            return k,f.us,f.index,data
        finally:
            a.oniFrameRelease(ptr)

    def pair(self):
        import numpy as np
        start=monotonic()
        while monotonic()-start<4:
            k,t,n,b=self.read()
            if self.last[k] is not None:
                self.lost[k]+=max(0,n-self.last[k]-1)
            self.last[k]=n
            if self.pending[k]:
                self.lost[k]+=1
            self.pending[k]=(t,b)
            if all(self.pending):
                (r,rgb),(d,z)=self.pending
                if abs(r-d)>20000:
                    older=int(d<r)
                    self.pending[older]=None
                    self.lost[older]+=1
                    continue
                self.pending=[None,None]
                return r,d,np.frombuffer(rgb,np.uint8).reshape(480,640,3),np.frombuffer(z,np.uint16).reshape(480,640)
        raise RuntimeError('双流时间差持续超过 20 ms')

if __name__=='__main__':
    with Camera() as cam:
        print(cam.name,cam.sync,cam.cal,flush=True)
        for _ in range(16):
            print(cam.read()[:3])
