# VisOS-CN-Kit

**VisOS 中文整合版** · 01赫兹｜AI无人机

把一段视频做成能训练的 YOLO 数据集。从本地抽帧、预标注，到人检查错漏、旋转框校正和训练，这个仓库包含完整前端、后端、启动器和 AI 技能。首次使用只需下载这一个仓库。

**[实战 01 · 用 YOLO 数羊](examples/s2e01-sheep/)** · [教学视频和航拍素材](https://github.com/melba818/VisOS-CN-Kit/releases/tag/s2e01-sheep)

复制以下提示词给能联网和运行本机命令的 AI 助手。

> 在 GitHub 找到 melba818/VisOS-CN-Kit，按 examples/s2e01-sheep 在本机复现数羊实验，自动下载素材、抽帧和预标，等我审核后再训练并对比整图和切片效果。

基于 [Dan04ggg/VisOS](https://github.com/Dan04ggg/VisOS) 的独立社区版本。感谢上游作者提供数据管理、标注和训练工作台。

## 启动

准备 Python 3.10+ 和 Node.js 20.9+（含 npm）。建议 Python 3.11，安装前确认终端可以运行 `python --version`、`node --version` 和 `npm --version`。首次安装要联网下载依赖，请留出数 GB 磁盘空间。

```bash
git clone https://github.com/melba818/VisOS-CN-Kit.git
cd VisOS-CN-Kit
python run.py start
```

也可以[下载 ZIP](https://github.com/melba818/VisOS-CN-Kit/archive/refs/heads/main.zip) 并解压。Windows 双击 `start.bat`，macOS / Linux 在解压目录运行 `bash start.sh`。系统使用 `python3` 命令时，把上面的 `python` 换成 `python3`。

启动器在本目录创建独立的 `backend/venv`、安装依赖并启动服务。浏览器打开 [中文工作台](http://127.0.0.1:3000)，后端在 [8000 端口](http://127.0.0.1:8000/api/health)。使用期间保持终端运行。端口已占用时，启动器会提示并退出。

| 操作 | 命令 |
| --- | --- |
| 启动且不自动打开浏览器 | `python run.py start --no-browser` |
| 检查进程 | `python run.py status` |
| 查看日志 | `python run.py logs` |
| 停止本目录启动的前后端 | `python run.py stop` |
| 检查后端、设备和数据集 | `python scripts/visos_pipeline.py doctor` |

本机工作区位于 `backend/workspace/`。首次启动没有示例标注和权重。请使用自己有权使用的素材与可信模型。服务面向本机使用，请勿直接暴露到公网。更换版本前先备份工作区。

## 在视频里看到的操作

1. 从「视频抽帧」创建数据集，也可以导入现成的 YOLO 数据集。
2. 进入「图像标注」，选择数据集和类别。按住 Alt，敲左右方向键翻图。
3. 按 **O**，在空白处拖出旋转框，拖框内移动，拖黄色圆点转向，拖白色角点缩放。按住 Shift 以 15° 为步长旋转。Del 删除选中框，Ctrl + Z 撤销。关闭自动保存后要按 S 保存。
4. **Alt + L** 或右下角的语言按钮可切换主要界面。默认中文，部分动态消息和后端提示仍为中文。

普通水平框使用 B 键。旋转框以 YOLO 四角格式保存，每行是类别 ID 和四对归一化坐标。**普通检测训练可能把四角标签转成水平框**，需要保留方向时使用下方的旋转框脚本。训练集内避免混用两种格式。

## 复现无人机数羊流程

启动工作台后，另开终端进入仓库根目录。先激活后端环境，Windows PowerShell 用 `.\backend\venv\Scripts\Activate.ps1`，macOS / Linux 用 `source backend/venv/bin/activate`。如果 PowerShell 限制激活脚本，可以直接把下面的 `python` 换成 `.\backend\venv\Scripts\python.exe`。

下面假设自备 `flight.mp4`、含 sheep 类的普通检测权重 `yolo26s.pt` 和旋转框权重 `yolo26n-obb.pt`。文件路径可改。首次使用请为数据集选一个新名字。

```bash
python scripts/visos_pipeline.py prep --video flight.mp4 --name flock --mode interval --interval 30 --max-frames 6 --skip-annotate
python scripts/prelabel_fourway.py flock --weights yolo26s.pt --label sheep --apply
python scripts/visos_pipeline.py review-status --dataset flock
```

第二行使用第一行返回的数据集 ID。四向预标对每张图旋转 0°、90°、180°、270° 后分别推理，把框映射回原图再去重。默认只统计，加 `--apply` 才写入本机默认工作区的新单类数据集。已有标注时停止。初始框是可旋转的水平矩形，方向需要人工调整。

现在进入[图像标注](http://127.0.0.1:3000/annotate)检查漏框、重框和角度。确认完成后，先检查标注，再用独立拍摄、类别相同的验证集开始训练。

```bash
python scripts/train_obb.py backend/workspace/datasets/flock
python scripts/train_obb.py backend/workspace/datasets/flock --val backend/workspace/datasets/other_flight --weights yolo26n-obb.pt --out backend/runs/flock01 --train
```

- 每个数据集包含 `data.yaml`、平铺的 `images/` 与 `labels/`，图片与标签文件一一对应。确认过的无目标图保留空的同名 txt。
- `--out` 指向新目录，训练会复制图像和标签。默认 CPU、80 轮、输入 512、批大小 3。可用 `--device`、`--epochs`、`--imgsz`、`--batch` 调整。
- 仅检查能否跑通时，可把 `--val backend/workspace/datasets/other_flight` 换成 `--demo --epochs 1`。演示模式复用训练图，其分数不能代表新镜头上的效果。
- 普通框的开放词表预标注、切分、评测和推理请查看 [工作流说明](skills/visos-auto-pipeline/SKILL.md) 与 `python scripts/visos_pipeline.py --help`。部分模型首次运行还需联网下载额外依赖和权重。

## 可选的 AI 技能

```bash
python install.py --install-skill codex
```

目标可选 `codex`、`claude`、`antigravity`、`all` 或自定义技能目录。更新会覆盖同名技能文件，已有自定义修改时请先备份。重新打开对应助手，在仓库内可以这样告诉它。

> 在本机用 visos-auto-pipeline 处理这段航拍。每隔 30 帧抽一张，先取 6 张。用我提供的检测权重只预标绵羊，生成可以旋转的四角框。完成后把图像标注入口和候选数给我，等我检查完再开始训练。

原版 VisOS 的已有用户可选用[独立插件安装说明](docs/Kit-original.md)。整合版已包含中文和旋转框，无需再次注入。

## 常见问题

- **安装很慢**　首次安装涉及 PyTorch。后端遇到低显存显卡会跳过 CUDA 版自动安装。可在启动前设置环境变量 `VISOS_SKIP_AUTO_CUDA=1` 关掉自动安装 CUDA 版，或设置 `VISOS_SKIP_OPTIONAL_INSTALL=1` 跳过启动时的可选包安装。
- **旋转框按钮不可用**　选择可写的 YOLO 数据集并选好类别，四角框不会写到不支持该格式的标注文件中。
- **视频里有羊，刚装完没有**　仓库只提供软件。视频使用了公开数据集的旋转框参考标注，预标结果需要自己复核。用户的视频、训练数据与权重均不随仓库分发。

## 来源和许可

[VisOS 上游源码](https://github.com/Dan04ggg/VisOS/tree/aaa7c4ecf18ffff8afd7eefa79c1e29eaa3999ef) · [原版说明](UPSTREAM.md) · [改动与署名](NOTICE.md) · [GNU AGPL v3](LICENSE)
