---
name: visos-auto-pipeline
description: 部署 VisOS-CN-Kit 中文整合版，按需求执行本地视频抽帧、图片去重、YOLO 四向或开放词表预标注、人工审核、普通框或旋转框训练及评测。适用于 VisOS、无人机目标检测和 YOLO 数据集制作。
---

# VisOS 本地标注与训练

先确认用户给出的视频、识别对象和任务类型。默认在本机处理，保留原视频与已有数据集。已存在的服务先运行 doctor 检查，避免重复启动。不要把用户的图片、权重或标注提交到 Git。

## 部署

已有完整仓库时直接使用。首次部署只需以下命令。

```bash
git clone https://github.com/melba818/VisOS-CN-Kit.git
cd VisOS-CN-Kit
python run.py start --no-browser
```

另开终端，在仓库根目录执行 `python scripts/visos_pipeline.py doctor`。常规 CLI 仅依赖 Python 标准库。四向预标与旋转框训练请使用仓库的后端 Python，Windows 为 `backend/venv/Scripts/python.exe`，Linux 或 macOS 为 `backend/venv/bin/python`。

## 旋转框任务

航拍小目标需要四向预标时，先用检测模型找候选，再按四角格式写入全新单类数据集。以下以 sheep 为例，根据用户提供的视频和可信权重调整路径。

```bash
python scripts/visos_pipeline.py prep --video flight.mp4 --name flock --mode interval --interval 30 --max-frames 6 --skip-annotate
python scripts/prelabel_fourway.py flock --weights yolo26s.pt --label sheep --apply
```

后一个命令在后端虚拟环境里执行，使用上一步实际返回的 ID。初始四角框仍水平，必须在图像标注中检查漏框、重框、类别和方向。按 O 画框，黄点旋转，拖角调大小，Del 删除。完成预标后停下，把数据集 ID、图片数、候选框数和审核入口交给用户。用户明确确认审核完成再训练。

```bash
python scripts/train_obb.py backend/workspace/datasets/flock
python scripts/train_obb.py backend/workspace/datasets/flock --val backend/workspace/datasets/other_flight --weights yolo26n-obb.pt --out backend/runs/sheep01 --train
```

只在已审核后执行带 --train 的命令，使用独立验证集和新输出目录。已审背景图保留空的 .txt。不要把旋转框交给普通检测训练，避免损失角度。演示模式 --demo 复用训练图，只能检查管线。下面各节适用于普通检测框。

## Step 1：AI 接管抽帧、去重与预标注（`prep`）

### 预标注模型选型指南
| 场景 | 推荐 `--model` | 是否需要 `--prompt` | 说明 |
|---|---|---|---|
| **自定义新目标**（如羊、光伏板、安全帽、施工机械、特种车辆） | `yoloworld_s`（快）或 `groundingdino_t`（准） | **必填英文词**（逗号分隔，如 `"sheep"`、`"solar panel, crack"`） | 零样本开放词表，无需任何历史训练数据 |
| **常见 COCO 目标**（人、车、卡车、船、鸟、狗等 80 类） | `yolo11s` 或 `rfdetr_base` | 留空即可 | 速度快、常规目标召回高 |
| **高空航拍小目标** | `rfdetr_base` 或 `groundingdino_t` | GroundingDINO 必填英文词 | 建议先在少量样本上实测召回和误检 |

### 执行命令
```bash
python scripts/visos_pipeline.py prep \
  --video "<视频路径.mp4>" \
  --name "<数据集名称，如 drone_sheep_v1>" \
  --mode uniform --count 80 \
  --dedup --dedup-method perceptual --dedup-threshold 8 \
  --model yoloworld_s \
  --prompt "sheep" \
  --conf 0.25
```
- 若后端部署在远端机器（非本机路径），加 `--upload` 走 HTTP 上传视频。
- 完成后，CLI 会把 `dataset_id` 写入当前目录的 `.visos_last_prep.json`。

### Step 1 完成后的汇报模板（必须给用户）
把以下 4 项清晰交给人，然后**停止等待用户审核**：
1. 数据集名称与 `dataset_id`；
2. 抽帧数、去重清理数、预标出框总数；
3. 审核入口：`http://localhost:3000/annotate`（提示在「数据集」页点选目标数据集后进入「图像标注」，用 `Alt + ←/→` 翻图、`B` 补框、`Del` 删错框，若想回退整批预标注可到「批量任务」点「撤销本批标注」）；
4. 明确提示：“**检查完错漏并补好漏框后，直接回复我「标好了，去训练」，我就接管后面的切分和训练。**”

---

## Step 2 → Step 3：人工审核完成后的自动训练与评测（`review-status` → `train`）

用户回复“标好了 / 去训练”后：
1. 先核查审核后的真实标注统计（确认标注数合理、类别名无拼写分裂）：
   ```bash
   python scripts/visos_pipeline.py review-status --dataset <dataset_id>
   ```
   - 若发现未标注图像极多（例如 >30%）或类别名重复，先简短告知用户确认是否加 `--remove-unannotated`。
2. 硬件显存自检（参考 `doctor` 输出）：
   - **纯 CPU / 显存 <4GB**：明确提醒用户本地训练会很慢或易 OOM，可先用 `--arch yolo11n --epochs 10 --batch-size 4 --imgsz 320` 做烟雾测试。
   - **显存 ≥8GB GPU**：直接跑实战配置：
     ```bash
     python scripts/visos_pipeline.py train \
       --dataset <dataset_id> \
       --arch yolo11s \
       --epochs 60 \
       --batch-size 16 \
       --imgsz 640 \
       --split 0.8,0.15,0.05 \
       --eval
     ```
   - 高空航拍小目标建议把 `--imgsz` 设为 `1280`（并酌情下调 `--batch-size` 到 `8` 防止 OOM）。
   - 该命令会自动完成：**创建安全快照 → 切分训练/验证/测试集 → 启动训练并轮询进度 → 在验证集评测输出 mAP@50 / mAP@50-95 / Precision / Recall / FPS**。

---

## Step 4：用训好的模型回推源视频验收（`infer`）

训练产出 `best.pt` 后，用它回推原始视频（带 ByteTrack 多目标跟踪，顺手可当演示视频素材）：
```bash
python scripts/visos_pipeline.py infer \
  --model "<训练输出的 best.pt 路径>" \
  --video "<原始视频.mp4>" \
  --task track \
  --tracker bytetrack \
  --conf 0.25 \
  --output "<输出演示视频.mp4>"
```

汇报最终交付物：`best.pt` 路径、验证集 `mAP@50` / `FPS`、回推演示视频路径，并提示可在 VisOS 的「模型评测」页把新模型和原始预训练模型做同场 PK。
