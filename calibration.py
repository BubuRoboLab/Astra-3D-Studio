"""Read-only calibration inspection for live capture and existing datasets."""
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPlainTextEdit, QPushButton
from PySide6.QtCore import Qt

SOURCES = {'factory': '出厂参数', 'estimated_from_fov': '视场角估算',
           'openni_depth_to_world': 'OpenNI 深度投影模型'}

def describe(cal):
    if not cal:
        return '连接 Astra S 或打开历史数据集后可查看参数。'
    def values(key):
        data = cal.get(key)
        return '未提供' if data is None else '   '.join(f'{v:.6g}' for v in data)
    mode = 'SDK 已对齐至 RGB' if cal.get('registered') else '原始深度'
    lines = [mode, '内参顺序   fx   fy   cx   cy   （像素）']
    for key, name in [('rgb','RGB'),('depth','深度')]:
        src = cal.get(key+'_source',cal.get('source'))
        lines.extend(['', name+'    '+SOURCES.get(src,'来源未记录'),
                      values(key), '畸变    '+values(key+'_dist')])
    lines.extend(['','旋转 r2l_r    '+values('r2l_r'),'平移 r2l_t    '+values('r2l_t')])
    if cal.get('factory_all_ff'):
        lines.append('出厂参数读取结果全为 0xFF，未采用。')
    if cal.get('registered'):
        lines.append('配准深度位于 RGB 图像坐标系。')
    return '\n'.join(lines)

class CalibrationDialog(QDialog):
    def __init__(self,parent,cal,label):
        super().__init__(parent)
        self.setWindowTitle('相机标定 · 参数查看')
        self.resize(600,465)
        box=QVBoxLayout(self)
        title=QLabel(label)
        title.setTextFormat(Qt.PlainText)
        box.addWidget(title)
        self.details=QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlainText(describe(cal))
        box.addWidget(self.details)
        box.addWidget(QLabel('当前仅供查看，人工标定与外部参数导入暂未启用。'))
        close=QPushButton('关闭')
        close.clicked.connect(self.accept)
        box.addWidget(close)
