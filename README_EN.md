# Astra 3D Studio

[简体中文](README.md) · **English**　|　[Installation](docs/INSTALL.md) · [First scan](docs/GUIDE.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [License](LICENSE)

Scan a tabletop object with a handheld **Orbbec Astra S**, then train and explore a **3D Gaussian Splatting (3DGS)** model offline on Windows. One desktop app handles capture, keyframe selection, camera pose estimation and training. When you change the training settings, you can reuse the camera poses and sparse point cloud from a previous reconstruction.

Windows x64 · Astra S · NVIDIA CUDA · [Non-commercial research license 1.0](LICENSE)

**[▶ Open the 30-second silent demo (MP4, 13.4 MB)](assets/demo/astra-3d-studio.mp4)**

| [01 · Camera to model](assets/demo/cover.png) | [02 · Capture and reconstruction](assets/demo/workflow.png) | [03 · Training progress](assets/demo/training.png) |
| :---: | :---: | :---: |
| [![Astra S, estimated camera path and plush toy rendered at 7,000 steps](assets/demo/cover.png)](assets/demo/astra-3d-studio.mp4) | [![Capture, keyframe selection, COLMAP and training panels](assets/demo/workflow.png)](assets/demo/workflow.png) | [![Same view at 1,000, 7,000, 15,000 and 30,000 steps](assets/demo/training.png)](assets/demo/training.png) |

Select the cover for the video or a column heading for a full-size poster. Download the MP4 if the page has no player. The posters and video use Chinese captions. The table below summarizes the experiment in English.

## Field test · A plush toy

The toy stayed on a stool while the operator moved around it. The third poster holds the virtual camera pose and focal length constant so you can compare the eyes, fur edges and background across checkpoints.

| Stage | Result from this scan |
| --- | --- |
| RGB-D capture | 1,538 color and depth pairs with 640 × 480 color images |
| Keyframe selection | 144 sharp frames selected across consecutive segments |
| PyCOLMAP | 144 of 144 views registered, 7,514 sparse points and 0.674 px mean reprojection error |
| 3DGS | 126 training views and 18 held out for evaluation. The model contained 690,795 Gaussians at 30,000 steps. |

The cover shows the 7,000-step preview. All four checkpoints come from one run. Some views still show blurry fur and background artifacts. Reprojection error measures image alignment and does not establish real-world dimensional accuracy.

## Desktop workflow

![Empty project on first launch](assets/workbench.png)

| Chinese UI | What to check |
| --- | --- |
| 数据采集 · Capture | RGB and depth previews, pairing timestamps, buffer status and playback |
| 数据与关键帧 · Keyframes | Sharpness curve, frame interval and manual selections |
| 三维重建 · Reconstruction | Registered views, camera trajectory and sparse points |
| 高斯训练 · Training | Loss, GPU memory, checkpoints and held-out views |
| 模型浏览 · Viewer | Free navigation, matched views, screenshots, PLY and video export |

## How the data flows

```mermaid
flowchart LR
  A[Astra S] --> B[RGB frames]
  A --> C[16-bit depth and timestamps]
  C --> D[Archive and playback]
  B --> E[Keyframes]
  E --> F[PyCOLMAP]
  F --> G[Undistorted views and poses]
  G --> H[GraphDeco 3DGS]
  H --> I[View, evaluate and export]
```

**Training uses RGB only.** Depth is recorded for playback and inspection. COLMAP scale is uncalibrated. For a first scan, choose a stationary object with visible texture and steady lighting. Check camera coverage before training.

## Synthetic integration test

![Sparse reconstruction from 18 synthetic views](assets/reconstruction.png)

The optional [pipeline test](tests/pipeline.py) generates 18 views locally. It exercises reconstruction, a short GPU training run, rendering and optional offline evaluation without sharing camera recordings.

## Setup

Use a Git checkout in a short writable path. Prepare the Orbbec driver and OpenNI 2 runtime, Conda, Git, an NVIDIA GPU, CUDA Toolkit 11.8 and the x64 Visual Studio C++ tools. Use an x64 developer command prompt with Conda available.

```bat
git clone https://github.com/BubuRoboLab/Astra-3D-Studio.git
cd Astra-3D-Studio
```

Place the vendor runtime in `sdk/libs` inside the clone, then run these commands from the repository root.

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

If the Inria simple-knn endpoint fails, you can explicitly opt into the [uoaf fork](https://gitlab.com/uoaf/simple-knn) with `Setup.cmd -Stage Sources -KnnMirror`. The installer still requires the pinned commit. Then resume at the GS stage.

The GS stage uses a pinned Git submodule and compiles two CUDA extensions. The optional Weights stage downloads and verifies the two files needed for offline LPIPS evaluation. See [installation notes](docs/INSTALL.md) for the tested development configuration and limitations. The repository includes the demo media above. Raw scans, trained models, drivers and environments are excluded.

The UI and detailed guides are in Chinese. Start with 新建 (New), 数据采集 (Capture), 数据与关键帧 (Keyframes), 三维重建 (Reconstruction), 高斯训练 (Training), then 模型浏览 (Viewer). Do not load untrusted projects or checkpoints.

## Testing and contributions

[Reproduction steps](docs/TESTING.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Third-party terms](THIRD_PARTY_NOTICES.md)

## Author and acknowledgements

[BubuRoboLab](https://github.com/BubuRoboLab) independently developed the Astra S capture interface, Windows desktop application, project management and task scheduling. The reconstruction and rendering workflow builds on [COLMAP](https://colmap.github.io/) and [GraphDeco Gaussian Splatting](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/). Thanks to their authors and contributors.

Use this repository's Issues for technical feedback or licensing enquiries about the author's own code. Keep private scans and sensitive information out of public reports.

The author's own code is available under the [Astra 3D Studio Non-Commercial Research License 1.0](LICENSE). You may modify and share source code free of charge under its conditions. Commercial use and binary redistribution require separate permission. Third-party components remain subject to their own terms, including the [GraphDeco license](licenses/GraphDeco.md).
