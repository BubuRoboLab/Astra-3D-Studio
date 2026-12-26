"""Smoke tests using only local, synthetic input. No camera, network or GPU."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
from types import SimpleNamespace
os.environ["QT_QPA_PLATFORM"]="offscreen"
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
import cv2
from PySide6.QtWidgets import QApplication
from app import core, worker, recordings
from studio import Studio

class ReleaseTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt=QApplication.instance() or QApplication([])

    def setUp(self):
        (ROOT/'work').mkdir(exist_ok=True)
        tmp=TemporaryDirectory(dir=ROOT/'work')
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.p=core.Project(core.project_path(self.base,'示例 01'),'示例 01')

    def test_gui(self):
        window=Studio(self.p)
        try:
            self.assertEqual(window.pages.count(),7)
            for i in range(7):
                window.go(i)
                self.qt.processEvents()
                self.assertEqual(window.pages.currentIndex(),i)
            self.assertEqual(window.images,[])
            self.assertTrue(window.cap.clean.isEnabled())
        finally:
            window.close()

    def test_no_overwrite(self):
        for name in ('示例 01','../x','AUX','a?','trailing.'):
            with self.assertRaises(ValueError):
                core.project_path(self.base,name)
        self.assertEqual(core.Project(self.p.path).state,{})
        self.assertTrue(all(self.p.folder(k).is_dir() for k in core.FOLDERS))

    def test_keyframes(self):
        folder=self.p.folder('capture')
        for i in range(6):
            image=np.full((48,64,3),i*20,dtype=np.uint8)
            cv2.imencode('.png',image)[1].tofile(folder/f'{i}.png')
        self.p.change('input',capture=str(folder))
        job=self.p.job('prepare',method=1,stride=2)
        dest=Path(job['dest'])
        with patch.object(worker,'job',job,create=True),patch.object(worker,'dest',dest,create=True):
            worker.prepare()
        self.p.commit(job)
        self.assertEqual(sorted(f.name for f in (dest/'images').iterdir()),
                         ['000001.png','000003.png','000005.png'])
        self.assertEqual(core.Project(self.p.path).state['prep'],str(dest))
        self.assertNotEqual(job['dest'],self.p.job('prepare')['dest'])

    def test_external_files_protected(self):
        with self.assertRaises(ValueError):
            recordings.validate(self.p,self.base)
        folder=self.p.folder('capture')/('scan_'+'0'*8+'_'+'0'*6+'_'+'0'*6)
        folder.mkdir()
        core.write(folder/'metadata.json',dict(device='Astra S',state='recording'))
        with self.assertRaises(ValueError):
            recordings.validate(self.p,folder)
        self.p.change('result',capture=str(folder),model='kept')
        self.assertEqual(recordings.detach(self.p.obj,folder)['state'],{'model':'kept'})
        self.assertIn('capture',self.p.state)

    def test_choose_disk_model(self):
        for name in ('1','0'):(self.base/name).mkdir()
        def load(path):
            return SimpleNamespace(num_reg_images=lambda:27 if path.name=='0' else 3,
                                   num_points3D=lambda:100)
        selected,_=worker.largest_model(SimpleNamespace(Reconstruction=load),self.base)
        self.assertEqual(selected.name,'0')

if __name__=='__main__':main()
