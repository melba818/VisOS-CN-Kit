"""Single-class pre-labels for a fresh, local VisOS extraction. No training."""
import argparse
import os
from pathlib import Path
from urllib.parse import quote

import cv2
import numpy as np
import yaml

if __package__:
    from .visos_pipeline import ApiError, http_json
else:
    from visos_pipeline import ApiError, http_json


def restore(box, rotation, width, height):
    x, y, r, b = box
    return [(x, y, r, b), (width-b, x, width-y, r),
            (width-r, height-b, width-x, height-y), (y, height-r, b, height-x)][rotation]


def iou(a, b):
    x, y, r, v = a[:4]
    l, t, h, d = b[:4]
    overlap = max(0, min(r, h)-max(x, l)) * max(0, min(v, d)-max(t, y))
    return overlap / max(1e-9, (r-x)*(v-y)+(h-l)*(d-t)-overlap)


def proposals(model, frame, cls, size, conf, device):
    h, w = frame.shape[:2]
    all_boxes = []
    for rot in range(4):
        im = np.ascontiguousarray(np.rot90(frame, rot))
        res = model(im, imgsz=size, conf=conf, device=device, verbose=False)[0]
        for x, y, r, b, score, c in res.boxes.data.tolist():
            if int(c) == cls:
                all_boxes.append((*restore([x, y, r, b], rot, w, h), score))
    keep = []
    for box in sorted(all_boxes, key=lambda b: -b[-1]):
        if not any(iou(box, prev) > .42 for prev in keep):
            keep.append(box)
    return keep


def as_obb(box, w, h, label):
    x, y, r, b = box[:4]
    pts = [x/w, y/h, r/w, y/h, r/w, b/h, x/w, b/h]
    return dict(type='polygon', class_id=0, class_name=label, normalized=True, points=pts)


def main():
    parser = argparse.ArgumentParser(description="对本机 VisOS 新抽帧做四向预标，默认只预览框数")
    parser.add_argument('dataset', help="本机默认工作区中，刚抽帧、未标注的数据集 ID")
    parser.add_argument('--weights', type=Path, required=True, help="可信的本地 YOLO 检测权重")
    parser.add_argument('--label', default='sheep')
    parser.add_argument('--imgsz', type=int, default=1536)
    parser.add_argument('--conf', type=float, default=.25)
    parser.add_argument('--device', default='cpu')
    parser.add_argument('--apply', action='store_true', help="将候选框作为可旋转的四角框写入空数据集")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / 'backend/workspace/datasets'
    folder = (root / args.dataset).resolve()
    if folder.parent != root.resolve() or folder.name != args.dataset or not (folder/'data.yaml').is_file():
        parser.error("请提供刚抽帧的数据集 ID，使用本机默认工作区")
    if not args.weights.is_file() or args.weights.suffix != '.pt':
        parser.error("请提供本地 .pt 权重文件")
    if not (0 < args.conf <= 1 and args.imgsz > 0):
        parser.error("请检查 --imgsz 和 --conf")
    if not (folder/'labels').is_dir() or any((folder/'labels').rglob('*.txt')):
        parser.error("只支持新抽帧数据集，已有标签（含空标签）时停止")
    meta = yaml.safe_load((folder/'data.yaml').read_text(encoding='utf-8-sig'))
    names = meta.get('names')
    if names and names not in ({0: args.label}, [args.label]):
        parser.error("类别不一致，仅支持空数据集或同名单类")
    images = sorted(p for p in (folder/'images').iterdir() if p.suffix.lower() in ('.jpeg','.jpg','.png'))
    if not images or len({p.stem for p in images}) != len(images):
        parser.error("缺少图片或文件名冲突")
    base = '/api/datasets/' + quote(args.dataset, safe='')
    def api(method, endpoint, body=None):
        return http_json('http://127.0.0.1:8000', method, base+endpoint, body)
    if args.apply:
        current = api('GET', '/images?limit=999999&bust_cache=true')['images']
        if {i['id'] for i in current} != {p.stem for p in images} or any(i.get('annotations') for i in current):
            parser.error("后端图片不一致或已有标注，已停止")
    os.environ['YOLO_OFFLINE'] = 'true'
    from ultralytics import YOLO
    model = YOLO(str(args.weights.resolve()))
    if model.task != 'detect' or args.label not in model.names.values():
        parser.error("需要含该类别的 YOLO 普通检测模型，类别名区分大小写")
    cls = next(i for i, label in model.names.items() if label == args.label)
    result = {}
    for path in images:
        im = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            parser.error(f"无法读取 {path.name}")
        h, w = im.shape[:2]
        boxes = proposals(model, im, cls, args.imgsz, args.conf, args.device)
        result[path.stem] = [as_obb(b, w, h, args.label) for b in boxes]
        print(path.name, len(boxes), flush=True)
    print(f"{len(images)} 张，合计 {sum(map(len, result.values()))} 个候选框")
    if not args.apply:
        print("未写入。要导入可编辑的初始四角框，请加 --apply。")
        return
    if not names:
        api('POST', '/add-classes', dict(dataset_id=args.dataset, new_classes=[args.label], use_model=False))
    for key, anns in result.items():
        path = '/image/'+quote(key, safe='')
        if (folder/'labels'/f'{key}.txt').exists() or api('GET', path).get('annotations'):
            raise ApiError(f"检测到新标注，已停止写入 {key}。请检查已导入的图片。")
        if not api('PUT', path+'/annotations', dict(image_id=key, annotations=anns)).get('success'):
            raise ApiError(f"写入失败 {key}")
    stats = api('GET', '/stats?force_refresh=true')
    print("后端标注数", stats.get('total_annotations'), "请刷新图像标注页，按 O 修正方向、删除误框、补漏。")


if __name__ == '__main__':
    try:
        main()
    except (ApiError, OSError, ValueError, yaml.YAMLError) as ex:
        raise SystemExit(str(ex)) from ex

