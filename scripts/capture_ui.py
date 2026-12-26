"""Generate the README screenshot using an isolated empty demo project."""
import os
import sys
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ['QT_QPA_PLATFORM']='offscreen'
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from PySide6.QtGui import QFontDatabase
from studio import Studio,Project,QApplication
import studio

parser=argparse.ArgumentParser()
parser.add_argument('--synthetic',type=Path,help='Path to a local tests/pipeline.py project')
args=parser.parse_args()
app=QApplication([])
app.setStyle('Fusion')
for name in ('msyh.ttc','msyhbd.ttc','segoeui.ttf','segoeuib.ttf'):
    QFontDatabase.addApplicationFont(str(Path(os.environ['WINDIR'])/'Fonts'/name))
(root/'work').mkdir(exist_ok=True)
with TemporaryDirectory(dir=root/'work') as tmp, patch.object(studio,'PROJECTS',Path(tmp)):
    p=Project(Path(tmp)/'Demo','Astra S  ·  Demo')
    if args.synthetic:
        test=Project(args.synthetic)
        if test.obj.get('name')!='Synthetic test' or not test.path.is_relative_to((root/'work').resolve()):
            raise ValueError('Only use a synthetic test project for public screenshots')
        p.obj['state']={key:test.state[key] for key in ('capture','prep','recon','data')}
    w=Studio(p)
    w.resize(1360,830)
    w.show()
    app.processEvents()
    w.location.setText('projects / Demo')
    w.status.setText('就绪')
    (root/'assets').mkdir(exist_ok=True)
    if args.synthetic:
        w.go(3)
        app.processEvents()
        w.location.setText('projects / Demo / 03_COLMAP')
        w.cloud.redraw()
        app.processEvents()
        filename='reconstruction.png'
    else:
        filename='workbench.png'
    if not w.grab().save(str(root/'assets'/filename)):
        raise IOError(filename)
    w.close()
