# 第三方组件与许可范围

Astra 3D Studio 的自主代码许可仅覆盖权利人有权授权的部分。第三方代码、模型、驱动和素材沿用各自条款。本文记录当前源码候选包、直接依赖和训练子模块。未包含安装后全部传递依赖。仓库只记录上游 Git 提交指针，不附上游实现、模型权重、驱动或编译产物。

## 训练、评估与渲染

| 组件 | 固定版本或来源 | 处理方式 |
|---|---|---|
| [GraphDeco Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting/tree/2eee0e26d2d5fd00ec462df47752223952f6bf4e) | 2eee0e26d2d5fd00ec462df47752223952f6bf4e | Git 子模块，保留[完整许可](licenses/GraphDeco.md) |
| [diff-gaussian-rasterization](https://github.com/graphdeco-inria/diff-gaussian-rasterization/tree/59f5f77e3ddbac3ed9db93ec2cfe99ed6c5d121d) | 59f5f77e3ddbac3ed9db93ec2cfe99ed6c5d121d | 由上游固定，[许可原文](licenses/Rasterizer.md)，另依赖 GLM |
| [simple-knn](https://gitlab.inria.fr/bkerbl/simple-knn) | 44f764299fa305faf6ec5ebd99939e0508331503 | 由上游固定，保留源文件中的 Inria 声明。显式指定 `-KnnMirror` 时从 [uoaf 分支](https://gitlab.com/uoaf/simple-knn) 获取同一提交。该提交中的 simple_knn.cu 等文件指向 LICENSE.md，但提交树缺少此文件。未确认独立再分发条款，勿自行镜像或打包该实现 |
| [GLM](https://github.com/g-truc/glm/tree/5c46b9c07008ae65cb81ab79cd677ecc1934b903) | 5c46b9c07008ae65cb81ab79cd677ecc1934b903 | 光栅器的嵌套依赖，见 [Happy Bunny 或 MIT 许可原文](licenses/GLM.md) |
| SIBR_viewers | 4ae964a267cd7a844d9766563cf9d0b500131a22 | 上游另有此指针，本项目安装脚本不拉取、不编译该查看器 |
| [LPIPS](https://github.com/richzhang/PerceptualSimilarity) 与 [Torchvision VGG16](https://pytorch.org/vision/stable/models/generated/torchvision.models.vgg16.html) | v0.1 VGG 与 ImageNet V1 | 权重由用户按条款单独获取 |

GraphDeco 的许可限定非商业研究和评估用途。分发受其约束的内容需附完整许可、保留权利声明并遵守衍生作品规定。app/worker.py 调用上游训练及评估代码，gs_preview.py 使用渲染器和相机接口。项目自主许可不能替代这些上游授权。商业授权需分别联系有权授权的主体。

### 集成边界

- 自主许可仅覆盖独立编写的部分。训练与评估入口在 `app/worker.py`，渲染适配在 `gs_preview.py`。涉及上游受保护表达的部分继续适用原许可。使用 GraphDeco 及其光栅器时限于非商业研究和评估，不能仅依据本项目的教学或分享条款扩大用途。
- GraphDeco 的 `scene/dataset_readers.py` 和 `scene/gaussian_model.py` 导入 [plyfile 1.1.2](https://pypi.org/project/plyfile/1.1.2/)（GPL-3.0-or-later）。本项目仅列安装要求。拟一起分发环境、源码合集或可执行文件时，先评估 GPL 与上游用途限制的兼容性。当前审核不覆盖此类组合分发。
- 评估通过上游 `lpipsPyTorch` 实现。用户可选运行 [权重准备脚本](scripts/weights.py)，脚本核对两个文件的 SHA-256。下载地址和完整性校验不能代替模型授权。

## 运行环境

- 奥比中光 Astra S 和 OpenNI 2 运行文件由使用者从厂商获取。未确认再分发许可，不随仓库附送。
以下为本次开发机检查的直接依赖版本及主要许可标识。安装范围以各环境的清单为准，范围依赖的实际版本可能变化。发行包中的第三方库、编解码器和 GPU 运行库有各自的条款。

| 安装清单 | 已核对的版本与许可 |
| --- | --- |
| [GUI](requirements/gui.txt) | [PySide6-Essentials](https://doc.qt.io/qtforpython-6/licenses.html) 6.7.3（本机包标注 LGPL，逐模块核对 Qt 条款），opencv-python-headless 4.10.0.84（Apache-2.0），PyYAML 6.0.5 和 Open3D 0.19.0（MIT） |
| [COLMAP](requirements/colmap.txt) | PyCOLMAP 3.12.6（BSD-3-Clause），三个环境使用 NumPy 1.26.4（BSD-3-Clause，另含捆绑库声明） |
| [训练](requirements/gaussian.txt) | setuptools 69.5.1（MIT），Pillow 12.3.0（MIT-CMU），plyfile 1.1.2（见上文），tqdm 4.70.2（MPL-2.0 AND MIT），imageio-ffmpeg 0.6.0（BSD-2-Clause，所带 FFmpeg 另计），ninja 1.13.2 和 requests 2.34.2（Apache-2.0），typing-extensions 4.16.0（PSF-2.0） |
| [PyTorch](requirements/torch.txt) | torch 1.12.1+cu113 和 torchvision 0.13.1+cu113（BSD-3-Clause，CUDA 等随附组件另计） |

安装时另需确认 [Anaconda 默认源条款](https://www.anaconda.com/legal/terms/terms-of-service)、Python、Visual Studio、Windows SDK 和 NVIDIA CUDA 的适用条件。可按[安装指南](docs/INSTALL.md)指定组织允许使用的 Conda 源。只加载可信来源的项目和训练检查点。

## 展示素材

`assets/` 下的图片与视频仅作实验说明，未随自主软件许可授予素材再利用权。产品名称与商标归各自权利人。封面与视频中的相机产品图来自网络，转载授权尚未核实。详见[发布说明](docs/RELEASE.md)。

## 研究引用

- Kerbl, Kopanas, Leimkühler & Drettakis. [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/), 2023.
- Schönberger & Frahm. [Structure-from-Motion Revisited](https://openaccess.thecvf.com/content_cvpr_2016/html/Schonberger_Structure-From-Motion_Revisited_CVPR_2016_paper.html), 2016.
