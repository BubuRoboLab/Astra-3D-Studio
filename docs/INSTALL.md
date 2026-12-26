# Windows 安装

## 1. 准备硬件和工具

- Windows x64、奥比中光 Astra S、USB 接口。当前采集程序检查首个 OpenNI 设备标识 2BC5:0402。
- 从[奥比中光](https://www.orbbec.com/products/structured-light-camera/astra-series/)获取适配旧款 Astra S 的 Windows x64 驱动和 OpenNI 2 运行库。开发环境使用 OpenNI 2.3 接口。请按厂商条款安装，保留运行目录结构。
- 安装 [Git](https://git-scm.com/)、Conda 和 [Visual Studio C++ 构建工具](https://visualstudio.microsoft.com/visual-cpp-build-tools/)，包含 Windows SDK 和 x64 MSVC。训练需支持此版本 PyTorch 的 NVIDIA GPU、驱动和 [CUDA Toolkit](https://developer.nvidia.com/cuda-11-8-0-download-archive)。
- 建议使用短路径，例如 `D:\AstraStudio`。项目名称可含中文。编译第三方扩展时优先使用纯英文源码目录。
- 先阅读[第三方许可](../THIRD_PARTY_NOTICES.md)。从 Git 仓库克隆发布版本，保留 .git 目录。GitHub 自动生成的源码 ZIP 不含子模块内容。

开发机使用 Python 3.10.15、PySide6 Essentials 6.7.3、OpenCV 4.10.0.84、PyCOLMAP 3.12.6、NumPy 1.26.4。训练环境使用 [PyTorch 1.12.1 + cu113 和 torchvision 0.13.1](https://pytorch.org/get-started/previous-versions/)，开发机以 11.8 版 nvcc 编译扩展，另有 11.3 头文件路径。此组合需要匹配的工具链，不能保证所有显卡和 MSVC 版本适用。依赖文件锁定核心版本，未锁定全部间接依赖。

## 2. 放置厂商库

下列路径相对仓库根目录。复制厂商提供的完整运行库目录，包括 ini 和驱动依赖。仅复制主 DLL 无法完成驱动加载。

```text
sdk/libs/
  OpenNI2.dll
  OpenNI.ini
  OpenNI2/Drivers/
    orbbec.dll
    orbbec.ini
```

## 3. 分阶段安装

在 x64 Native Tools Command Prompt 中进入仓库根目录。确保同一终端可以找到 conda、git、cl 和 nvcc。默认操作会创建或更新项目下的专用 Conda 环境，请勿将同名目录用于其他工程。建议使用新克隆的工作目录。

```bat
where conda
where git
where cl
where nvcc
nvidia-smi
Setup.cmd -Plan
Setup.cmd -Stage GUI
Setup.cmd -Stage COLMAP
Setup.cmd -Stage Sources
Setup.cmd -Stage GS -Toolkit "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v11.8"
Setup.cmd -Stage Weights
Setup.cmd -Stage Check
```

默认在创建环境时使用 Anaconda 官方 main 源，仅对本次命令生效。可以用 -Channel 参数指定可用的 Conda 源。将示例 Toolkit 路径改为本机实际位置。GUI 创建 .env，COLMAP 创建 .sfm，GS 创建 .gs 并编译 simple-knn 和 diff-gaussian-rasterization。GS 只拉取需要的子模块，不构建 SIBR。安装中断后可重试相应阶段。不带参数运行 Setup.cmd 会依次安装这三个环境并检查，权重需单独获取。若组织策略禁止脚本，请联系管理员或按脚本逐条在批准的环境中安装。

### 训练依赖下载失败怎么办

`Sources` 仅准备和核验上游代码，无需 CUDA 或相机。只做采集与稀疏重建的用户可停在 COLMAP 阶段。GS 阶段会重复检查源码。使用 Git 克隆，勿将自动生成的源码 ZIP 当成完整仓库，也无需递归下载 SIBR。

若 `gitlab.inria.fr` 的 simple-knn 地址返回 `info/refs not valid`，先检查网络和原站可用性。愿意使用公开的 [uoaf/simple-knn 分支](https://gitlab.com/uoaf/simple-knn) 时，在同一仓库执行以下命令，然后继续执行上方的 GS 阶段。

```bat
Setup.cmd -Stage Sources -KnnMirror
```

选项仅在本次 Git 命令中改写 simple-knn 的下载地址，不改全局配置。它仍要求上游指定的 `44f764299fa305faf6ec5ebd99939e0508331503` 提交。获取代码不改变[原许可限制](../THIRD_PARTY_NOTICES.md)。若有不完整或改动过的源码，请先保留本地修改，再在新目录克隆测试。不要用其他提交的文件覆盖。

### CUDA 编译前检查

运行 `where nvcc` 和 `nvcc --version`。若同时安装了多个版本，显式传入完整 11.8 Toolkit 根目录。仅安装显卡驱动或 PyTorch 自带的运行库无法编译。确保能找到 `cl.exe`。本次 Windows x64 的 torch 安装包约 2.14 GB，下载及解压需要另留空间。安装失败时先查看日志中第一处错误，修正后重跑相应阶段。

## 4. 离线使用

Weights 阶段从 PyTorch 和 LPIPS 上游获取两个评估权重，约 528 MiB，校验与开发机样本一致的 SHA-256 后保存到 `work/gs/torch/hub/checkpoints`。也可以从可信离线介质复制这两个文件后运行 Check。缺失权重时分步训练仍可使用，完整评估会在读取模型前停止并提示准备权重。请勿加载未知来源的模型或检查点。

检查通过后双击 `Astra 3D Studio.cmd`。仅需独立采集时可在安装 GUI 和厂商运行库后使用 `Astra Recorder.cmd`。Check 检查模块加载、GPU 可用性和关键文件，不能替代真机双流测试。
