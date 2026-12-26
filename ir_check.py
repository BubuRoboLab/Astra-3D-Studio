from camera import Camera,P,I,ref,c,Frame
import numpy as np
from time import sleep

def ir():
    cam=Camera()
    a=cam.api
    cam.check(a.oniInitialize(2003),'OpenNI')
    try:
        cam.check(a.oniDeviceOpen(None,ref(cam.dev)),'open')
        for sensor in [3,1]:
            s=P()
            cam.check(a.oniDeviceCreateStream(cam.dev,sensor,ref(s)),'create')
            cam.streams.append(s)
            cam.check(a.oniStreamStart(s),'start')
        for i in range(50):
            j=I()
            cam.check(a.oniWaitForAnyStream((P*2)(*cam.streams),2,ref(j),2000),'timeout')
            ptr=c.POINTER(Frame)()
            cam.check(a.oniStreamReadFrame(cam.streams[j.value],ref(ptr)),'read')
            try:
                f=ptr.contents
                if i>42:
                    data=np.frombuffer(c.string_at(f.data,f.size),np.uint16 if f.mode[0]!=202 else np.uint8)
                    print(f.sensor,list(f.mode),np.percentile(data,[0,10,50,90,100]),np.count_nonzero(data)/data.size)
            finally:
                a.oniFrameRelease(ptr)
    finally:
        cam.__exit__()

if __name__=='__main__':
    ir()
