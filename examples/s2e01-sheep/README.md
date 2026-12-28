# 无人机实战 01 · 数羊

> 在 GitHub 找到 melba818/VisOS-CN-Kit，按 examples/s2e01-sheep 在本机复现数羊实验，自动下载素材、抽帧和预标，等我审核后再训练并对比整图和切片效果。

[教学成片和两段航拍素材](https://github.com/melba818/VisOS-CN-Kit/releases/tag/s2e01-sheep)

## 本地复现

按仓库首页部署 VisOS 中文版。进入 examples/s2e01-sheep，在独立 Python 环境中依次运行以下命令。首次下载两段视频约 104 MB，另需依赖和模型权重。已有视频会校验 SHA256。无需下载教学成片。

~~~sh
python -m pip install ultralytics==8.4.250 opencv-python numpy
python prepare.py
python -c "from ultralytics import YOLO; YOLO('yolo26s.pt'); YOLO('yolo26n-obb.pt')"
python measure.py
~~~

video3 从第 0 帧起每 30 帧抽一张，共 6 张。results.json 中 proposals 为四方向检测后去重的像素水平框，每行依次为 x1、y1、x2、y2、置信度、COCO 类别。抽帧脚本保护已有标注，若 training/visos_snapshot 已存在请先核对并复用。

## 在 VisOS 审核

请 AI 助手按以下步骤协助导入，保留两套标签。

1. 将 measure.py 自动生成的 training/prelabels 作为 YOLO 检测数据集导入。每个框均已转换为类别 0 和归一化中心点、宽高。
2. 将 training/visos_snapshot 作为单独的 YOLO OBB 数据集导入 VisOS，用 O 审核旋转框。这里的 114 个框由作者标注转换而来。若有修改，将审核后的 YOLO 四点标签导回 training/visos_snapshot/labels，保持原文件名。脚本按本期每图 19 框检查。

**此处暂停，收到用户明确确认才执行下一步。**

## 训练和评估

训练用 CPU，80 轮。训练目录已存在时先备份改名。不要用训练图上的分数代替测试。

~~~sh
python train.py
python evaluate.py base obb
~~~

查看 training/base.json 和 training/obb.json。video2 用第 0、30、60、89 帧。full 为整图，tiles 为六块重叠切片，tiles60 在去重后再筛选置信度至少 0.60 的框。按水平外接框 IoU ≥ 0.50 一对一匹配。分别统计 pred、matched、extra、missed 数组长度，给出逐帧预测、命中、误检和漏检。

片中首帧训练后整图命中 7/15，切片 17/36，提高门槛后 16/17，分母为预测框数。实际结果可能因依赖和硬件而异。两个视角可能拍到同一群羊。

## 素材署名

Oliver Doll、Alexander Loos，Fraunhofer IDMT，[AUTH-Sheep v1.0](https://doi.org/10.5281/zenodo.13843376)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。视频为原始片头节选，去音轨，教学片另有裁切、变速与叠框。水平标注仅保留所用帧的绵羊及必要字段，旋转标注转换为 YOLO 四点格式。再分发请保留署名、来源、许可及改动说明。
