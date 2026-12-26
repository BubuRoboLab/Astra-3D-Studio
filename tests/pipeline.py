"""Opt-in end-to-end test. Uses only synthetic views. No camera or private data."""
import sys
import math
import json
import argparse
import subprocess
import base64
from pathlib import Path
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.core import Project,environment,uid,read

def scene(folder):
    # Several differently textured planes at different depths, viewed along an arc.
    rng=np.random.default_rng(19)
    planes=[]
    for x,y,z,w,h in [(0,0,5,9,7),(-.78,-.19,3.7,1.2,1.4),
                      (.75,.08,3.4,.97,1.58),(-.04,.5,2.8,.72,.51)]:
        tex=rng.integers(20,236,(100,120,3),dtype=np.uint8)
        tex=cv2.resize(tex,(480,400),interpolation=cv2.INTER_CUBIC)
        corners=np.float32([[x+w*a/2,y+h*b/2,z] for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]])
        planes.append((tex,corners))
    for i,t in enumerate(np.linspace(-.42,.42,18)):
        eye=np.array([3.4*math.sin(t),.15*math.sin(8*t),3.4-3.4*math.cos(t)])
        forward=np.array([0,0,3.4])-eye
        forward/=np.linalg.norm(forward)
        right=np.cross([0,1,0],forward)
        right/=np.linalg.norm(right)
        basis=np.array([right,np.cross(forward,right),forward])
        image=np.zeros((360,480,3),dtype=np.uint8)
        for tex,corners in planes:
            coords=(corners-eye)@basis.T
            points=np.float32(390*coords[:,:2]/coords[:,2:]+[240,180])
            H=cv2.getPerspectiveTransform(np.float32([[0,0],[479,0],[479,399],[0,399]]),points)
            cv2.warpPerspective(tex,H,(480,360),dst=image,borderMode=cv2.BORDER_TRANSPARENT)
        cv2.imencode('.png',image)[1].tofile(folder/f'{i:03}.png')

def run(p,stage,**options):
    job=p.job(stage,**options)
    exe,qenv=environment(stage)
    task=Path(job['task'])
    args=[exe,'-B','-X','utf8',str(ROOT/'app/worker.py'),str(task/'job.json')]
    with (task/'run.log').open('wb') as log:
        result=subprocess.run(args,cwd=ROOT,env={k:qenv.value(k) for k in qenv.keys()},
                              input=b'[0,10,1,0,0,true]\n' if stage=='view' else b'',
                              stdout=subprocess.PIPE,stderr=log,timeout=600)
    events=[json.loads(line[8:]) for line in result.stdout.decode('utf8','replace').splitlines()
            if line.startswith('@studio ')]
    if result.returncode or not any(e['kind']=='done' for e in events):
        raise RuntimeError(f"{stage} failed. See {task/'run.log'}")
    p.commit(job)
    if stage=='view':
        data=next(e['image'] for e in events if e['kind']=='frame')
        image=cv2.imdecode(np.frombuffer(base64.b64decode(data),np.uint8),1)
        assert image.shape==(600,800,3) and image.std()>2
    print('PASS',stage,flush=True)
    return Path(job['dest'])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--gpu',action='store_true',help='Run 50 training iterations and render a frame')
    parser.add_argument('--evaluate',action='store_true',help='Also evaluate using verified local weights')
    args=parser.parse_args()
    if args.evaluate:
        from scripts.weights import prepare
        prepare()
    p=Project(ROOT/'work'/('测试 '+uid()),'Synthetic test')
    print(p.path,flush=True)
    scene(p.folder('capture'))
    p.change('Synthetic images',capture=str(p.folder('capture')))
    run(p,'prepare',stride=1)
    dest=run(p,'sfm')
    info=read(dest/'summary.json')
    print(info,flush=True)
    assert info['registered']>=15 and info['points']>50
    if args.gpu or args.evaluate:
        model=run(p,'train',iterations=50)
        assert (model/'point_cloud/iteration_50/point_cloud.ply').is_file()
        run(p,'view',iteration=50)
        if args.evaluate:
            score=run(p,'eval',iteration=50)
            print(read(score/'results.json'))
