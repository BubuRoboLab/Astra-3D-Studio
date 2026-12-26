"""Local-only diagnostics. No device connection or model loading."""
from pathlib import Path
import os
import subprocess
import sys
from weights import prepare

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'gaussian-splatting'
CHECKS = {
    '.env': 'import PySide6.QtWidgets, cv2, yaml, open3d, numpy, studio',
    '.sfm': 'import numpy, pycolmap; print(pycolmap.__version__); pycolmap.IncrementalPipelineOptions()',
    '.gs': ('import torch, torchvision, imageio_ffmpeg; assert torch.cuda.is_available(); '
            'print(torch.__version__,torch.cuda.get_device_name()); '
            'import simple_knn._C, diff_gaussian_rasterization._C, train, metrics, render, gs_preview'),
}

def main():
    errors = 0
    for folder, code in CHECKS.items():
        base = ROOT / folder
        env = dict(os.environ, PYTHONNOUSERSITE='1')
        env['PATH'] = os.pathsep.join(map(str,[base,base/'Library/bin',base/'Scripts',env['PATH']]))
        paths = [ROOT]
        if folder == '.gs':
            paths += [SRC, SRC/'submodules/simple-knn', SRC/'submodules/diff-gaussian-rasterization']
        env['PYTHONPATH'] = os.pathsep.join(map(str, paths))
        try:
            subprocess.run([str(base/'python.exe'), '-B','-X','utf8','-c',code],
                           env=env, cwd=ROOT, check=True, timeout=100)
            print('[OK]', folder, flush=True)
        except (OSError,subprocess.SubprocessError) as exc:
            print('[FAIL]', folder, exc, flush=True)
            errors += 1
    for file in ('sdk/libs/OpenNI2.dll','sdk/libs/OpenNI2/Drivers/orbbec.dll'):
        ok = (ROOT/file).is_file()
        print('[OK]' if ok else '[MISSING]',file)
        errors += int(not ok)
    try:
        prepare()
    except (OSError,ValueError) as exc:
        print('[Optional for evaluation]',exc)
    return int(errors > 0)

if __name__ == '__main__':
    sys.exit(main())
