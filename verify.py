import argparse
import time
from dataset import Playback,Recording,snapshot
from camera import Camera

def run():
    p=argparse.ArgumentParser()
    p.add_argument('path',nargs='?')
    p.add_argument('--seconds',type=float,default=60)
    p.add_argument('--registered',action='store_true')
    args=p.parse_args()
    path=args.path
    if not path:
        with Camera(args.registered) as cam:
            rec=Recording('captures',cam.cal,'test')
            print(rec.path,flush=True)
            start=time.monotonic()
            try:
                while time.monotonic()-start<args.seconds:
                    pair=cam.pair()
                    rec.put(pair)
            except BaseException as e:
                rec.finish(time.monotonic()-start,cam.lost,str(e) or 'interrupted')
                raise
            rec.finish(time.monotonic()-start,cam.lost)
            path=rec.path
    play=Playback(path)
    print(play.meta,flush=True)
    print(play.check(),flush=True)
    if not args.path:
        print(snapshot('captures',play.read(len(play.rows)//2),play.cal))

if __name__=='__main__':
    run()
