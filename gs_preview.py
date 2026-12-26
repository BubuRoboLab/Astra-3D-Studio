"""Local orbit preview for a GraphDeco 2023 model."""
import argparse
import json
import math
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
import torch
from gaussian_renderer import render
from scene import GaussianModel
from scene.cameras import MiniCam
from utils.graphics_utils import getProjectionMatrix, focal2fov

def unit(a):
    return a / np.linalg.norm(a)

class Preview:
    def __init__(self, directory, iteration):
        self.folder = directory
        self.iteration = iteration
        ply = directory / 'point_cloud' / f'iteration_{iteration}' / 'point_cloud.ply'
        self.gaussians = GaussianModel(3)
        self.gaussians.load_ply(str(ply))
        print('Gaussians', self.gaussians.get_xyz.shape[0])
        cams = sorted(json.loads((directory/'cameras.json').read_text()), key=lambda a:a['img_name'])
        r = np.array([c['rotation'] for c in cams])
        centers = np.array([c['position'] for c in cams])
        # Least-squares intersection of the recorded optical axes.
        z = r[:,:,2]
        p = np.eye(3) - z[:,:,None]*z[:,None,:]
        self.focus = np.linalg.lstsq(p.sum(0),np.einsum('kij,kj->i',p,centers),rcond=None)[0]
        self.up = unit(-r[:,:,1].mean(0))
        d = centers[0]-self.focus
        self.east = unit(d-self.up*(self.up@d))
        self.north = unit(np.cross(self.up,self.east))
        if (centers[min(15,len(centers)-1)]-self.focus) @ self.north < 0:
            self.north *= -1
        self.radius = np.median(np.linalg.norm(centers-self.focus,axis=1))
        self.focus -= .097*self.radius*self.up
        self.pipe = SimpleNamespace(debug=False,convert_SHs_python=False,compute_cov3D_python=False)
        self.bg = torch.zeros(3, device='cuda')
        self.width,self.height = 800,600
        self.fovx = focal2fov(cams[0]['fx'],cams[0]['width'])
        self.fovy = focal2fov(cams[0]['fy'],cams[0]['height'])
        self.proj = getProjectionMatrix(.01,100.,self.fovx,self.fovy).T.cuda()

    @torch.no_grad()
    def frame(self, angle, elevation=39, distance=.97, offset=None):
        theta,phi = np.deg2rad([angle,elevation])
        direction = (math.cos(theta)*self.east + math.sin(theta)*self.north)*math.cos(phi)+self.up*math.sin(phi)
        forward = -direction
        self.right = unit(np.cross(forward,self.up))
        self.down = unit(np.cross(forward,self.right))
        center = self.focus + self.radius*distance*direction
        if offset is not None:
            center += offset
        view = np.eye(4,dtype=np.float32)
        view[:3,:3] = np.stack([self.right,self.down,forward])
        view[:3,3] = -view[:3,:3]@center
        v = torch.from_numpy(view).T.cuda()
        cam = MiniCam(self.width,self.height,self.fovy,self.fovx,.01,100.,v,v@self.proj)
        rgb = render(cam,self.gaussians,self.pipe,self.bg)['render']
        return (rgb.clamp(0,1)*255+.5).byte().permute(1,2,0).contiguous().cpu().numpy()

    def export(self, mode):
        if mode=='sample':
            for i in (0,90,180,270):
                Image.fromarray(self.frame(i)).save(self.folder/f'view_{self.iteration}_{i}.png')
            return
        import imageio_ffmpeg
        file = self.folder/f'orbit_{self.iteration}.mp4'
        writer=imageio_ffmpeg.write_frames(str(file),(self.width,self.height),fps=30,codec='libx264',
                quality=9,macro_block_size=1,output_params=['-movflags','+faststart','-threads','3'])
        writer.send(None)
        try:
            for i in range(360):
                writer.send(self.frame(i))
        finally:
            writer.close()
        reader = imageio_ffmpeg.read_frames(str(file))
        info = next(reader)
        count = sum(1 for _ in reader)
        assert count==360 and info['size']==(self.width,self.height)
        print(file,info['size'],count)

    def interactive(self):
        import tkinter as tk
        from PIL import ImageTk
        root=tk.Tk()
        root.title(f'Astra  |  GraphDeco 3DGS   ·   {self.iteration:,} iterations')
        root.configure(bg='#121b25')
        display=tk.Label(root,bg='#101720',bd=0)
        display.pack()
        status=tk.StringVar()
        tk.Label(root,textvariable=status,bg='#121b25',fg='#95dcc9',font=('Segoe UI',10)).pack(pady=(7,0))
        tk.Label(root,text='左键旋转     右键平移     滚轮缩放     空格自动环绕     R 复位     Esc 退出',
                 bg='#121b25',fg='white',font=('Microsoft YaHei UI',11)).pack(pady=(4,10))
        def reset(event=None):
            self.angle,self.pitch,self.distance=270.,39.,.97
            self.pan=np.zeros(3)
            self.auto=False
            self.dirty=True
        reset()
        def press(e):
            self.prev=e.x,e.y
            self.auto=False
        def move(e,pan):
            if not hasattr(self,'prev'):
                return
            dx,dy=e.x-self.prev[0],e.y-self.prev[1]
            self.prev=e.x,e.y
            if pan:
                self.pan -= (self.right*dx+self.down*dy)*self.radius*self.distance/640
            else:
                self.angle = (self.angle - dx*.43)%360
                self.pitch = np.clip(self.pitch+dy*.25,-75,85)
            self.dirty=True
        def wheel(e):
            self.distance=np.clip(self.distance*1.10**(-e.delta/120),.3,2)
            self.dirty=True
        def toggle(e):
            self.auto=not self.auto
        def update():
            if self.auto:
                self.angle=(self.angle+1)%360
                self.dirty=True
            if self.dirty:
                frame=self.frame(self.angle,self.pitch,self.distance,self.pan)
                display.image=ImageTk.PhotoImage(Image.fromarray(frame))
                display.configure(image=display.image)
                status.set(f'{self.angle:.0f}°    /    {self.pitch:.0f}°       {1/self.distance:.2f}×       {len(self.gaussians.get_xyz):,} Gaussians')
                self.dirty=False
            root.after(24,update)
        for button in [1,3]:
            display.bind(f'<ButtonPress-{button}>',press)
        display.bind('<B1-Motion>',lambda e:move(e,False))
        display.bind('<B3-Motion>',lambda e:move(e,True))
        root.bind('<MouseWheel>',wheel)
        root.bind('<space>',toggle)
        root.bind('<r>',reset)
        root.bind('<Escape>',lambda e:root.destroy())
        update()
        root.mainloop()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('model',type=Path)
    parser.add_argument('--iteration',type=int,default=30000)
    parser.add_argument('--mode',choices=['sample','video','live'],default='live')
    a=parser.parse_args()
    viewer=Preview(a.model,a.iteration)
    if a.mode=='live':
        viewer.interactive()
    else:
        viewer.export(a.mode)
