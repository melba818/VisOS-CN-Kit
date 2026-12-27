"""校验 VisOS 的 YOLO 四角标注。仅在指定 --train 时用独立副本训练。"""
import argparse
import math
import os
import shutil
from pathlib import Path

import yaml
from PIL import Image


def check_box(line, size, classes):
    fields = line.split()
    if len(fields) != 9:
        raise ValueError("应为类别编号和四对坐标，共 9 列")
    if not fields[0].isdecimal() or int(fields[0]) >= classes:
        raise ValueError("类别编号超出 data.yaml 范围")
    xy = list(map(float, fields[1:]))
    if not all(math.isfinite(x) and 0 <= x <= 1 for x in xy):
        raise ValueError("坐标应为 0 到 1 之间的有限数值")

    # 归一化在两个轴上的缩放不同。还原像素后，矩形两条对角线等长且互相平分。
    w, h = size
    a, b, c, d = [(x*w, y*h) for x, y in zip(xy[::2], xy[1::2])]
    short = min(math.dist(a, b), math.dist(b, c), math.dist(c, d), math.dist(d, a))
    tol = min(4e-6 * math.hypot(w, h), short * 0.05)  # 六位小数的舍入误差
    delta = math.hypot(a[0]+c[0]-b[0]-d[0], a[1]+c[1]-b[1]-d[1])
    if short <= 0 or delta > tol or abs(math.dist(a, c)-math.dist(b, d)) > tol:
        raise ValueError("四个点必须依次围成非退化矩形")


def inspect(root):
    meta = yaml.safe_load((root / "data.yaml").read_text(encoding="utf-8-sig"))
    names = meta.get("names") if isinstance(meta, dict) else None
    if isinstance(names, dict):
        names = [names.get(i, names.get(str(i))) for i in range(len(names))]
    if (not isinstance(names, list) or not names or meta.get("nc", len(names)) != len(names)
            or not all(isinstance(n, str) and n.strip() for n in names)):
        raise ValueError(f"{root}/data.yaml 需要从 0 开始的连续类别名称，数量与 nc 相符")
    images = root / "images"
    labels = root / "labels"
    extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff", ".tif"}
    files = sorted(f for f in images.iterdir() if f.is_file() and f.suffix.lower() in extensions)
    stems = {f.stem for f in files}
    if not files or len(stems) != len(files):
        raise ValueError(f"{images} 需要平铺的图片，主文件名不能重复")
    if {f.stem for f in labels.glob("*.txt")} != stems:
        raise ValueError(f"{labels} 中的 .txt 必须和图片一一对应，已审背景图请保留空文件")
    count = 0
    for image in files:
        label = labels / (image.stem + ".txt")
        with Image.open(image) as pic:
            size = pic.size
            pic.verify()
        for number, line in enumerate(label.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            try:
                check_box(line, size, len(names))
            except ValueError as err:
                raise ValueError(f"{label}:{number} {err}") from err
            count += 1
    print(f"{root}  图片 {len(files)} 张，旋转框 {count} 个")
    return names, files, count


def snapshot(out, names, splits):
    out.mkdir(parents=True, exist_ok=False)
    for split, files in splits.items():
        for folder in ("images", "labels"):
            (out / folder / split).mkdir(parents=True)
        for image in files:
            label = image.parent.parent / "labels" / (image.stem + ".txt")
            shutil.copyfile(image, out / "images" / split / image.name)
            (out / "labels" / split / label.name).write_text(
                label.read_text(encoding="utf-8-sig"), encoding="utf-8")
    cfg = dict(path=out.as_posix(), names=names, train="images/train",
               val="images/val" if "val" in splits else "images/train")
    data = out / "data.yaml"
    data.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="含 data.yaml、images/、labels/ 的数据集")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--val", type=Path, help="来源独立、类别相同的验证集")
    group.add_argument("--demo", action="store_true", help="仅供演示，复用训练图自检")
    parser.add_argument("--train", action="store_true", help="确认已复核标注并启动训练")
    parser.add_argument("--weights", type=Path, help="本地可信 OBB 权重 .pt")
    parser.add_argument("--out", type=Path, help="数据集之外的新目录")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--batch", type=int, default=3)
    parser.add_argument("--imgsz", type=int, default=512)
    args = parser.parse_args(argv)
    sources = [args.dataset.resolve()]
    names, files, count = inspect(sources[0])
    splits = {"train": files}
    if args.val:
        sources.append(args.val.resolve())
        if sources[1] == sources[0]:
            parser.error("验证集必须独立，教学自检请明确指定 --demo")
        val_names, splits["val"], _ = inspect(sources[1])
        if names != val_names:
            parser.error("训练集和验证集的类别及其顺序必须一致")
    if args.demo:
        print("警告：演示模式复用训练图，不能用自检分数估算泛化能力。")
    if not args.train:
        print("已完成检查。人工复核标注后才能加 --train 开始训练。")
        return
    if not count or min(args.epochs, args.batch, args.imgsz) <= 0:
        parser.error("训练框数、轮次、批大小和输入尺寸必须为正")
    if not args.out or not (args.val or args.demo):
        parser.error("训练必须指定 --out，并选择 --val 或 --demo")
    out = args.out.resolve()
    if out.exists() or any(out.is_relative_to(source) for source in sources):
        parser.error("--out 应为数据集之外的新目录")
    if not args.weights or args.weights.suffix != ".pt" or not args.weights.is_file():
        parser.error("请用 --weights 指定已有的本地 OBB .pt 文件")

    os.environ["YOLO_OFFLINE"] = "true"
    from ultralytics import YOLO
    model = YOLO(str(args.weights.resolve()))
    if model.task != "obb":
        parser.error("需要旋转框模型，普通检测模型会丢失角度")
    data = snapshot(out, names, splits)
    model.train(data=str(data), project=str(out), name="model", device=args.device,
                epochs=args.epochs, batch=args.batch, imgsz=args.imgsz, workers=0,
                seed=42, optimizer="AdamW", lr0=.002, degrees=75, flipud=.5,
                amp=False, val=not args.demo)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise SystemExit(str(error)) from error
