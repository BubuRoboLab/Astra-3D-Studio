"""One isolated process per pipeline step. Stdout contains framed Studio events."""
import sys, os, json, csv, shutil, time, argparse, traceback, re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np

def event(kind,**payload):
    sys.__stdout__.write('\n@studio '+json.dumps(dict(kind=kind,**payload),ensure_ascii=False)+'\n')
    sys.__stdout__.flush()

def progress(percent,msg):
    event('progress',value=int(percent),text=msg)

def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))

def write(path,data):
    tmp=path.with_suffix('.part')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(path)

def prepare():
    import cv2
    from concurrent.futures import ThreadPoolExecutor
    from dataset import Playback
    cv2.setNumThreads(1)
    src=Path(job['capture'])
    play=Playback(src) if (src/'associations.txt').exists() else None
    if play:
        paths=[src/row[1] for row in play.rows]
    else:
        paths=sorted(f for f in src.iterdir() if f.suffix.lower() in {'.png','.jpg','.jpeg','.bmp','.tif','.tiff'})
    def measure(i):
        if play:
            r,d,rgb,z=play.read(i)
            gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
            coverage=np.count_nonzero(z)/z.size
        else:
            gray=cv2.imdecode(np.fromfile(paths[i],np.uint8),0)
            if gray is None:raise ValueError(str(paths[i]))
            r=d=coverage=None
        h,w=gray.shape
        mid=gray[h//6:h-h//8,w*5//32:w-w*5//32]
        sharp=float(cv2.Laplacian(cv2.GaussianBlur(mid,(3,3),0),cv2.CV_32F).var())
        return [i+1,r,d,coverage,sharp,float(mid.mean()),w,h]
    metrics=[]
    with ThreadPoolExecutor(4) as pool:
        for i,row in enumerate(pool.map(measure,range(len(paths)))):
            metrics.append(row)
            if i%50==0:progress(85*i/len(paths),f'校验与清晰度分析  {i+1} / {len(paths)}')
    if len({tuple(row[-2:]) for row in metrics})!=1:
        raise ValueError('请只使用同一相机、相同尺寸的图像')
    with (dest/'quality.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['frame','rgb_us','depth_us','valid_depth','sharpness','brightness','width','height'])
        w.writerows(metrics)
    a=job['first']-1
    b=min(len(paths),job['last'] or len(paths))
    every=job['stride']
    ids=[]
    if job['method']==2:
        ids=sorted(set(job['selected']))
    else:
        for i in range(a,b,every):
            ids.append(i if job['method']==1 else max(range(i,min(b,i+every)),key=lambda k:metrics[k][4]))
    if len(ids)<3:raise ValueError('至少需要 3 张关键帧，请减小间隔或调整范围')
    imgs=dest/'images'
    imgs.mkdir()
    with (dest/'keyframes.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['frame','file','source','sharpness','depth'])
        for i in ids:
            name=f'{i+1:06d}.png'
            rgb=cv2.imdecode(np.fromfile(paths[i],np.uint8),1)
            cv2.imencode('.png',rgb)[1].tofile(imgs/name)
            w.writerow([i+1,name,str(paths[i]),metrics[i][4],play.rows[i][3] if play else ''])
    write(dest/'summary.json',dict(total=len(paths),selected=len(ids),empty=sum(r[3]==0 for r in metrics)))
    progress(100,f'{len(paths)} 张已校验，保留 {len(ids)} 张关键帧')

def largest_model(pc,sparse):
    # PyCOLMAP's returned keys can differ from the exported folder numbers.
    # Keep each reconstruction paired with its actual on-disk input.
    candidates=[]
    for folder in sorted(sparse.iterdir()):
        if folder.is_dir() and folder.name.isdigit():
            model=pc.Reconstruction(folder)
            if model.num_reg_images():
                candidates.append((folder,model))
    if not candidates:raise RuntimeError('未找到有效的稀疏重建模型')
    return max(candidates,key=lambda pair:(pair[1].num_reg_images(),pair[1].num_points3D()))

def sfm():
    import pycolmap as pc
    imgs=Path(job['prep'])/'images'
    # Windows PyCOLMAP uses narrow filenames. Keep its arguments ASCII
    # inside this isolated process even for a Unicode project root.
    out=dest
    if not str(dest).isascii():
        base=dest.parent.parent
        os.chdir(base)
        out=dest.relative_to(base)
        if imgs.is_relative_to(base):imgs=imgs.relative_to(base)
    db=out/'database.db'
    stage=job['stage']
    if stage in ['features','sfm']:
        progress(5,'SIFT 特征提取')
        opt=pc.SiftExtractionOptions()
        opt.num_threads=6
        opt.peak_threshold=0.004
        pc.extract_features(db,imgs,camera_mode=pc.CameraMode.SINGLE,camera_model=job['camera'],
                            sift_options=opt,device=pc.Device.cpu)
        if stage=='features':return
    else:
        shutil.copyfile(Path(job['previous'])/'database.db',db)
    if stage in ['match','sfm']:
        progress(24,'顺序特征匹配与几何验证')
        opt=pc.SiftMatchingOptions()
        opt.num_threads=6
        seq=pc.SequentialMatchingOptions()
        seq.overlap=job['overlap']
        seq.quadratic_overlap=False
        pc.match_sequential(db,sift_options=opt,matching_options=seq,device=pc.Device.cpu)
        if stage=='match':return
    progress(49,'增量 SfM 与光束法平差')
    sparse=out/'sparse'
    sparse.mkdir()
    opt=pc.IncrementalPipelineOptions()
    opt.num_threads=6
    models=pc.incremental_mapping(db,imgs,sparse,options=opt)
    if not models:raise RuntimeError('未能初始化 SfM。检查清晰度、视差和重叠率')
    folder,m=largest_model(pc,sparse)
    total=len(list(imgs.iterdir()))
    progress(88,f'最大模型注册 {m.num_reg_images()}/{total} 张，正在去畸变')
    m.export_PLY(out/'sparse.ply')
    data=out/'gs_input'
    pc.undistort_images(output_path=data,input_path=folder,image_path=imgs)
    s=data/'sparse'
    if (s/'cameras.bin').exists():
        (s/'0').mkdir(exist_ok=True)
        for f in s.glob('*.bin'):shutil.move(f,s/'0'/f.name)
    check=pc.Reconstruction(s/'0')
    expected={im.name for im in m.images.values()}
    actual={im.name for im in check.images.values()}
    missing=[name for name in expected if not (data/'images'/name).is_file()]
    if actual!=expected or missing:
        raise RuntimeError(f'去畸变模型校验失败，源模型 {folder.name} 有 {len(expected)} 张，输出 {len(actual)} 张，缺图 {len(missing)} 张')
    write(dest/'summary.json',dict(registered=m.num_reg_images(),total=total,source_model=folder.name,
            points=m.num_points3D(),error=m.compute_mean_reprojection_error(),models=len(models),
            camera=str(m.cameras[next(iter(m.cameras))])))
    progress(100,'重建与去畸变完成')

def train():
    import train as gs
    import torch
    from torchvision.utils import save_image
    parser=argparse.ArgumentParser()
    lp,op,pp=gs.ModelParams(parser),gs.OptimizationParams(parser),gs.PipelineParams(parser)
    total=job['iterations']
    data=Path(job['data'])
    # Only the writable staging copy receives GraphDeco's points3D.ply cache.
    source=dest/'source'
    if not source.exists():
        (source/'sparse').mkdir(parents=True)
        shutil.copytree(data/'sparse'/'0',source/'sparse'/'0')
    args=parser.parse_args(['-s',str(source),'-i',str(data/'images'),'-m',str(dest),'--eval',
            '--data_device','cpu','--iterations',str(total),'--densification_interval',str(job['interval']),
            '--densify_until_iter',str(job['densify']),'--position_lr_init',str(job['lr'])])
    gs.safe_state(False)
    gs.network_gui.try_connect=lambda:None
    original=gs.training_report
    saves=sorted({k for k in [1000,7000,15000,total] if k<=total})
    checkpoint=job.get('resume')
    old=0
    if checkpoint:
        ck=Path(checkpoint)
        old=int(ck.stem[6:])
        if old>=total:raise ValueError('恢复目标步数必须大于检查点步数')
    start=time.time()
    def report(writer,i,l1,loss,fn,ms,tests,scene,render,params):
        original(writer,i,l1,loss,fn,ms,tests,scene,render,params)
        if i%10 and i!=total:return
        if not torch.isfinite(loss).item():raise ValueError('损失异常，请检查输入相机和点云')
        row=dict(step=i,total=total,loss=float(loss),count=len(scene.gaussians.get_xyz),
                 speed=(i-old)/max(.01,time.time()-start),memory=torch.cuda.memory_allocated()//1048576)
        if i%250==0 or i==total or i==10:
            cam=scene.getTestCameras()[0]
            img=render(cam,scene.gaussians,*params)['render'].clamp(0,1)
            save_image(torch.stack([img,cam.original_image[:3].cuda()]),dest/'preview_tmp.png',nrow=2,padding=0)
            (dest/'preview_tmp.png').replace(dest/'preview.png')
            row['preview']=True
        with (dest/'history.jsonl').open('a',encoding='utf8') as f:
            f.write(json.dumps(row)+'\n')
        event('train',**row)
    gs.training_report=report
    # GraphDeco tests checkpoint membership after its optimizer step.
    class Checkpoints:
        def __contains__(self,i):
            return i in (7000,total) or (dest/'stop.flag').exists()
    save=torch.save
    def atomic_save(obj,path,*args,**kwargs):
        if isinstance(path,(str,Path)) and str(path).endswith('.pth'):
            tmp=Path(path).with_suffix('.partial')
            save(obj,tmp,*args,**kwargs)
            tmp.replace(path)
            if (dest/'stop.flag').exists() and obj[1]<total:
                event('paused',checkpoint=str(path))
                raise SystemExit(20)
        else:save(obj,path,*args,**kwargs)
    torch.save=atomic_save
    progress(0,'载入图像与初始点云')
    gs.training(lp.extract(args),op.extract(args),pp.extract(args),saves,saves,Checkpoints(),checkpoint,-1)
    progress(100,'训练完成')

def evaluate():
    # Avoid implicit network requests from the upstream LPIPS evaluation.
    from scripts.weights import prepare as check_weights
    check_weights()
    from arguments import ModelParams,PipelineParams
    from render import render_sets
    from metrics import evaluate as run_metrics
    import torch
    model=Path(job['model'])
    data=Path(job['data'])
    i=job['iteration']
    # Evaluate a staged copy, never replace previous metrics or imported files.
    ply=Path('point_cloud')/f'iteration_{i}'/'point_cloud.ply'
    (dest/ply.parent).mkdir(parents=True)
    shutil.copyfile(model/ply,dest/ply)
    source=dest/'source'
    shutil.copytree(data/'sparse'/'0',source/'sparse'/'0')
    parser=argparse.ArgumentParser()
    lp,pp=ModelParams(parser),PipelineParams(parser)
    args=parser.parse_args(['-s',str(source),'-i',str(data/'images'),'-m',str(dest),'--eval','--data_device','cpu'])
    progress(5,'渲染留出视角')
    render_sets(lp.extract(args),i,pp.extract(args),True,False)
    torch.cuda.empty_cache()
    progress(40,'计算 PSNR、SSIM 和 LPIPS')
    run_metrics([str(dest)])
    result=read(dest/'results.json')[f'ours_{i}']
    if not all(np.isfinite(list(result.values()))):raise ValueError('评估结果异常')
    progress(100,str(result))

def viewer():
    from gs_preview import Preview
    import base64
    from PIL import Image
    from io import BytesIO
    v=Preview(Path(job['model']),job['iteration'])
    if job['stage']=='video':
        v.folder=dest
        v.export('video')
        return
    event('ready',count=len(v.gaussians.get_xyz))
    shift=np.zeros(3)
    for line in sys.stdin:
        a,e,d,x,y,reset=json.loads(line)
        if reset:shift[:]=0
        if (x or y) and hasattr(v,'right'):
            shift-=(x*v.right+y*v.down)*v.radius*d/640
        buf=BytesIO()
        Image.fromarray(v.frame(a,e,d,shift)).save(buf,format='JPEG',quality=93)
        event('frame',image=base64.b64encode(buf.getvalue()).decode('ascii'))

if __name__=='__main__':
    job=read(sys.argv[1])
    dest=Path(job['dest'])
    try:
        {'prepare':prepare,'features':sfm,'match':sfm,'map':sfm,'sfm':sfm,
         'train':train,'eval':evaluate,'video':viewer,'view':viewer}[job['stage']]()
        event('done')
    except Exception as e:
        traceback.print_exc()
        event('error',text=str(e))
        sys.exit(1)
