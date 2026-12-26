# Astra 3D Studio

**简体中文** · [English](README_EN.md)　|　[安装](docs/INSTALL.md) · [第一次扫描](docs/GUIDE.md) · [排错](docs/TROUBLESHOOTING.md) · [许可](LICENSE)

用一台奥比中光 **Astra S**，在 Windows 上手持扫描桌面物体，再离线训练并浏览 **3D Gaussian Splatting（3DGS）** 模型。采集、选帧、相机位姿估计和训练都在同一个桌面应用里完成。想换一组训练参数时，可以直接复用上一次重建的相机位姿和稀疏点云。

Windows x64 · Astra S · NVIDIA CUDA · [非商业研究许可 1.0](LICENSE)

**[▶ 查看 30 秒无声演示（MP4，约 13.4 MB）](assets/demo/astra-3d-studio.mp4)**

| [01　从相机到模型](assets/demo/cover.png) | [02　采集与重建](assets/demo/workflow.png) | [03　训练过程](assets/demo/training.png) |
| :---: | :---: | :---: |
| [![Astra S、相机轨迹与玩偶的 7,000 步渲染预览](assets/demo/cover.png)](assets/demo/astra-3d-studio.mp4) | [![采集、关键帧、COLMAP 与高斯训练的四个软件界面](assets/demo/workflow.png)](assets/demo/workflow.png) | [![固定视角下 1,000、7,000、15,000 和 30,000 步的玩偶渲染](assets/demo/training.png)](assets/demo/training.png) |

点击左侧封面打开视频文件，点击表头查看三张原图。如页面没有播放控件，可下载 MP4 后播放。

## 实拍实验 · 毛绒玩偶

把玩偶固定在凳子上，手持相机绕行。第三张图固定了虚拟相机的位置和焦距，便于观察不同训练阶段玩偶的眼睛、绒毛边缘和背景如何变化。

| 阶段 | 本次实验记录 |
| --- | --- |
| RGB-D 采集 | 1,538 组彩色图和深度图，彩色图分辨率为 640 × 480 |
| 关键帧筛选 | 沿采集顺序分段，按清晰度选出 144 张 |
| PyCOLMAP 重建 | 144 张全部注册，7,514 个稀疏点，平均重投影误差 0.674 像素 |
| 3DGS 训练 | 126 张用于训练，18 张留作评估。训练到 30,000 步时有 690,795 个高斯 |

封面选用第 7,000 步的预览。四张对比图来自同一次训练，部分视角仍可见绒毛细节模糊和背景伪影。表中数值仅描述这次实验，重投影误差不能直接换算成实物尺寸误差。

## 工作台

![新建空白项目后的工作台](assets/workbench.png)

| 工作区 | 可以检查什么 |
|---|---|
| 数据采集 | RGB 与深度预览、配对时间差、有效深度、缓存、回放与只读标定参数 |
| 数据与关键帧 | 原始帧、清晰度曲线、固定间隔、手动选择和区间优选 |
| 三维重建 | 已注册视角、相机轨迹、重投影误差与稀疏点云 |
| 高斯训练 | 损失、迭代速度、显存、检查点和留出视角评估 |
| 模型浏览 | 迭代版本、自由视角、留出图对比、截图、PLY 和视频 |

## 数据怎样进入模型

```mermaid
flowchart LR
  A[Astra S] --> B[RGB 图像]
  A --> C[16 位深度与时间戳]
  C --> D[保存、回放与检查]
  B --> E[筛选关键帧]
  E --> F[PyCOLMAP 稀疏重建]
  F --> G[去畸变图像与位姿]
  G --> H[GraphDeco 3DGS]
  H --> I[浏览、评估、导出]
```

**当前训练使用 RGB。** 深度图用于存档和检查，尚未参与优化。COLMAP 重建的尺度未经测量校准。关于弱纹理、遮挡和丢帧的限制见[排错指南](docs/TROUBLESHOOTING.md)。

## 合成场景验证

![合成场景的稀疏点云与相机轨迹](assets/reconstruction.png)

用 18 个合成视角可测试筛选、位姿估计、50 步训练、交互渲染和留出评估。见[复现步骤](docs/TESTING.md)。配图仅展示软件流程，不能代表相机实拍精度。

## 从这里开始

1. 阅读[第三方许可说明](THIRD_PARTY_NOTICES.md)，使用 Git 克隆本仓库。完整训练需要固定版本的上游子模块。
2. 按[环境安装指南](docs/INSTALL.md)准备 Windows x64、Astra S 驱动和 OpenNI 2、Conda、C++ 构建工具、NVIDIA GPU 及 CUDA Toolkit。
3. 打开能找到 Conda 的 x64 Native Tools 命令提示符，依次克隆仓库、配置运行库并安装依赖。离线 LPIPS 评估需要 `Weights`，不做该项评估可跳过此步。

```bat
git clone https://github.com/BubuRoboLab/Astra-3D-Studio.git
cd Astra-3D-Studio
```

将厂商运行库放入新克隆目录的 `sdk/libs` 后，在该目录的项目根路径运行下列命令。

```bat
Setup.cmd -Plan
Setup.cmd -Stage GUI
Setup.cmd -Stage COLMAP
Setup.cmd -Stage Sources
Setup.cmd -Stage GS -Toolkit "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v11.8"
Setup.cmd -Stage Weights
Setup.cmd -Stage Check
"Astra 3D Studio.cmd"
```

若 simple-knn 下载失败，参见[安装指南中的备用来源与版本检查](docs/INSTALL.md)。

启动后选择「新建」，按[第一次扫描](docs/GUIDE.md)操作。先确认相机轨迹覆盖物体，再开始训练。

## 复现与贡献

- [测试与验证](docs/TESTING.md) · [变更记录](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md)
- 仓库仅提供选定的实验展示素材，不附带原始扫描序列、训练模型、权重、SDK 或虚拟环境。安装依赖和获取评估权重需要网络，准备好后可在本机处理。
- 仅打开来源可信的项目和训练检查点。反馈问题前请清除绝对路径、室内影像和设备标识。

## 作者与致谢

[BubuRoboLab](https://github.com/BubuRoboLab) 独立开发了 Astra S 采集接口、Windows 桌面工作台、项目管理和任务调度，并集成了相机位姿估计、高斯训练与渲染。感谢 COLMAP 和 GraphDeco 项目作者及贡献者。

技术反馈和自主代码授权咨询可在本仓库的 Issues 中提出。请勿公开上传私人扫描或敏感信息。

## 许可与引用

自主代码采用[非商业研究许可 1.0](LICENSE)。允许在许可范围内修改和免费分享源码。商业使用或对外分发二进制版本须另行取得许可。第三方代码按各自许可使用。请特别核对 [GraphDeco 使用限制](licenses/GraphDeco.md)。

算法依据包括 [COLMAP](https://colmap.github.io/) 和 Kerbl 等人的 [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/)。Astra 3D Studio 是面向该设备的独立集成项目。
