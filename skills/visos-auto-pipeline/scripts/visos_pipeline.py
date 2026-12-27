#!/usr/bin/env python3
"""
VisOS Auto-Pipeline CLI (Zero third-party dependencies — Python 3.9+ stdlib only)

Automates the human-in-the-loop CV workflow against a running VisOS FastAPI backend:
  1. doctor         — Check VisOS backend health, GPU/CPU status, models, datasets
  2. prep           — Stage 1: Video frame extraction -> optional dedup -> AI pre-annotation
                      Pauses cleanly at the Human Review Gate (http://localhost:3000/annotate)
  3. review-status  — Inspect annotation progress & class counts after human review
  4. train          — Stage 2: Safety snapshot -> optional remove unannotated -> train/val/test split
                      -> model training -> optional evaluation
  5. infer          — Stage 3: Run trained .pt model back on video (detect/track/segment) -> MP4
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_API = os.environ.get("VISOS_API_URL", "http://127.0.0.1:8000")
DEFAULT_UI = os.environ.get("VISOS_UI_URL", "http://localhost:3000")
STATE_FILE = Path.cwd() / ".visos_last_prep.json"

# Mirrors Dan04ggg/VisOS PRETRAINED_CATALOG so users only pass --model <id>
PRETRAINED_MODEL_TYPES: Dict[str, str] = {
    "yolov5n": "yolo", "yolov5s": "yolo",
    "yolov8n": "yolo", "yolov8s": "yolo", "yolov8m": "yolo", "yolov8l": "yolo", "yolov8x": "yolo",
    "yolov9n": "yolo", "yolov9s": "yolo", "yolov9m": "yolo", "yolov9c": "yolo", "yolov9e": "yolo",
    "yolov10n": "yolo", "yolov10s": "yolo", "yolov10m": "yolo", "yolov10b": "yolo", "yolov10l": "yolo", "yolov10x": "yolo",
    "yolo11n": "yolo", "yolo11s": "yolo", "yolo11m": "yolo", "yolo11l": "yolo", "yolo11x": "yolo",
    "yolo12n": "yolo", "yolo12s": "yolo", "yolo12m": "yolo", "yolo12l": "yolo", "yolo12x": "yolo",
    "rtdetr-l": "rtdetr", "rtdetr-x": "rtdetr",
    "rtdetrv2_r18vd": "rtdetrv2", "rtdetrv2_r34vd": "rtdetrv2", "rtdetrv2_r50vd": "rtdetrv2", "rtdetrv2_r101vd": "rtdetrv2",
    "rfdetr_base": "rfdetr", "rfdetr_large": "rfdetr",
    "yoloworld_s": "yoloworld", "yoloworld_m": "yoloworld", "yoloworld_l": "yoloworld",
    "groundingdino_t": "groundingdino", "groundingdino_b": "groundingdino",
    "owlvit_base_patch32": "owlvit", "owlvit_base_patch16": "owlvit", "owlvit_large_patch14": "owlvit",
    "sam_vit_b": "sam", "sam_vit_l": "sam",
    "sam2_tiny": "sam2", "sam2_small": "sam2", "sam2_base": "sam2", "sam2_large": "sam2",
    "sam21_tiny": "sam2", "sam21_small": "sam2", "sam21_base": "sam2", "sam21_large": "sam2",
    "sam3": "sam3",
}


class ApiError(RuntimeError):
    pass


def http_json(
    api_url: str,
    method: str,
    path: str,
    json_body: Optional[Dict[str, Any]] = None,
    query: Optional[Dict[str, Any]] = None,
    form_fields: Optional[Dict[str, Any]] = None,
    timeout: int = 120,
) -> Dict[str, Any]:
    base = api_url.rstrip("/")
    url = f"{base}{path}"
    if query:
        clean_q = {k: v for k, v in query.items() if v is not None}
        if clean_q:
            url += "?" + urllib.parse.urlencode(clean_q)

    headers: Dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form_fields is not None:
        clean_f = {k: str(v) for k, v in form_fields.items() if v is not None}
        data = urllib.parse.urlencode(clean_f).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ApiError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise ApiError(f"无法连接 VisOS 后端 ({api_url})：{exc.reason}。请先启动 VisOS。") from exc


def http_multipart(
    api_url: str,
    path: str,
    fields: Dict[str, Any],
    file_field: str,
    file_path: Path,
    timeout: int = 600,
) -> Dict[str, Any]:
    boundary = f"----VisOSBoundary{uuid.uuid4().hex}"
    chunks: List[bytes] = []

    for k, v in fields.items():
        if v is None:
            continue
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        chunks.append(f"{v}\r\n".encode("utf-8"))

    mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode("utf-8")
    )
    chunks.append(f"Content-Type: {mime}\r\n\r\n".encode("utf-8"))
    chunks.append(file_path.read_bytes())
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    body = b"".join(chunks)
    url = f"{api_url.rstrip('/')}{path}"
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ApiError(f"POST {path} -> HTTP {exc.code}: {detail}") from exc


def http_download(api_url: str, path: str, output_file: Path, timeout: int = 600) -> Path:
    url = f"{api_url.rstrip('/')}{path}"
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=timeout) as resp, open(output_file, "wb") as f:
        while True:
            buf = resp.read(1024 * 256)
            if not buf:
                break
            f.write(buf)
    return output_file


def infer_model_type(model_id: str, explicit_type: Optional[str] = None) -> str:
    if explicit_type:
        return explicit_type
    if model_id in PRETRAINED_MODEL_TYPES:
        return PRETRAINED_MODEL_TYPES[model_id]
    low = model_id.lower()
    if "world" in low:
        return "yoloworld"
    if "groundingdino" in low:
        return "groundingdino"
    if "owlvit" in low:
        return "owlvit"
    if "rfdetr" in low:
        return "rfdetr"
    if "rtdetrv2" in low:
        return "rtdetrv2"
    if "rtdetr" in low:
        return "rtdetr"
    if "sam3" in low:
        return "sam3"
    if "sam2" in low:
        return "sam2"
    if "sam" in low:
        return "sam"
    return "yolo"


def infer_train_model_type(arch: str, explicit_task: Optional[str] = None) -> str:
    if explicit_task:
        return explicit_task
    low = arch.lower()
    if low.startswith("rfdetr"):
        return "rfdetr"
    if low.startswith("rtdetrv2"):
        return "rtdetrv2"
    if low.startswith("rtdetr"):
        return "rtdetr"
    if "-seg" in low:
        return "segmentation"
    if "-cls" in low:
        return "classification"
    return "yolo"


def ensure_model_ready(
    api_url: str,
    model_id: str,
    model_type: str,
    hf_token: Optional[str] = None,
    poll_interval: float = 2.0,
) -> None:
    models_resp = http_json(api_url, "GET", "/api/models")
    models = models_resp.get("models", [])
    match = next((m for m in models if m.get("id") == model_id), None)

    if match and match.get("loaded"):
        print(f"  [模型] {model_id} 已加载就绪。")
        return

    print(f"  [模型] 正在下载/加载预标注模型：{model_id} ({model_type})…")
    http_json(
        api_url,
        "POST",
        "/api/models/download",
        form_fields={
            "model_type": model_type,
            "pretrained": model_id,
            "hf_token": hf_token,
        },
    )

    last_msg = ""
    while True:
        st = http_json(api_url, "GET", f"/api/models/download-status/{urllib.parse.quote(model_id)}")
        status = st.get("status", "idle")
        msg = st.get("message") or f"{status} ({st.get('progress', 0)}%)"
        if msg != last_msg:
            print(f"    -> {msg}")
            last_msg = msg
        if status == "done":
            break
        if status == "error":
            raise ApiError(f"模型 {model_id} 下载或加载失败：{st.get('error', 'unknown error')}")
        time.sleep(poll_interval)

    print(f"  [模型] {model_id} 已准备就绪。")


def cmd_doctor(args: argparse.Namespace) -> None:
    health = http_json(args.api_url, "GET", "/api/health")
    device = http_json(args.api_url, "GET", "/api/device-info")
    datasets = http_json(args.api_url, "GET", "/api/datasets").get("datasets", [])
    models = http_json(args.api_url, "GET", "/api/models").get("models", [])

    report = {
        "api_url": args.api_url,
        "ui_url": args.ui_url,
        "health": health,
        "device": device.get("device"),
        "cuda_available": device.get("cuda_available"),
        "gpu_status": device.get("gpu_status"),
        "dataset_count": len(datasets),
        "datasets": [{"id": d.get("id"), "name": d.get("name"), "images": d.get("num_images"), "annotations": d.get("num_annotations")} for d in datasets],
        "loaded_models": [m.get("id") for m in models if m.get("loaded")],
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    print("=== VisOS 服务自检 ===")
    print(f"  后端状态：{health.get('status')} (v{health.get('version')}) — {args.api_url}")
    print(f"  计算设备：{device.get('device')} | CUDA: {device.get('cuda_available')}")
    gpu_msg = (device.get("gpu_status") or {}).get("message")
    if gpu_msg:
        print(f"  显卡说明：{gpu_msg}")
    print(f"  已加载模型：{', '.join(report['loaded_models']) or '无'}")
    print(f"  现有数据集（{len(datasets)} 个）：")
    for d in report["datasets"]:
        print(f"    - {d['id']} | {d['name']} ({d['images']} 张图, {d['annotations']} 条标注)")


def cmd_prep(args: argparse.Namespace) -> None:
    video_path = Path(args.video).expanduser().resolve()
    if not video_path.exists():
        raise ApiError(f"视频文件不存在：{video_path}")

    dataset_name = args.name or f"{video_path.stem}_{datetime.now().strftime('%m%d_%H%M')}"
    print(f"=== 阶段 1/2：AI 自动化准备数据（{dataset_name}）===")

    # 1. Extract video frames (either upload for remote backend or local direct path)
    extract_payload: Dict[str, Any] = {
        "output_name": dataset_name,
        "mode": args.mode,
        "nth_frame": args.interval,
        "frame_interval": args.interval if args.mode == "interval" else None,
        "uniform_count": args.count if args.mode == "uniform" else None,
        "max_frames": args.count if args.mode == "uniform" else args.max_frames,
        "start_time": args.start_time,
        "end_time": args.end_time,
    }

    if args.upload:
        print(f"  [1/3 抽帧] 正在上传视频到远端 VisOS：{video_path.name}…")
        up = http_multipart(args.api_url, "/api/videos/upload", {}, "video", video_path)
        extract_payload["video_id"] = up["id"]
    else:
        extract_payload["video_path"] = str(video_path)

    print(f"  [1/3 抽帧] 模式={args.mode}，目标数据集={dataset_name}…")
    ex = http_json(args.api_url, "POST", "/api/video/extract", json_body=extract_payload)
    ex_job = ex["job_id"]

    dataset_id = ""
    extracted_frames = 0
    while True:
        st = http_json(args.api_url, "GET", f"/api/videos/extract/{ex_job}/status")
        status = st.get("status")
        if status == "done":
            dataset_id = st["dataset_id"]
            extracted_frames = st.get("extracted_frames", 0)
            break
        if status == "error":
            raise ApiError(f"视频抽帧失败：{st.get('error')}")
        time.sleep(1.0)
    print(f"  [1/3 抽帧] 完成！共抽取 {extracted_frames} 帧 -> dataset_id={dataset_id}")

    # 2. Optional deduplication (great for hovering drone footage)
    removed_dups = 0
    if args.dedup:
        print(f"  [2/3 去重] 正在使用 {args.dedup_method} (阈值={args.dedup_threshold}) 扫描相似/悬停废帧…")
        dup = http_json(
            args.api_url,
            "POST",
            f"/api/datasets/{dataset_id}/find-duplicates",
            json_body={
                "method": args.dedup_method,
                "threshold": args.dedup_threshold,
                "include_near_duplicates": True,
            },
            timeout=300,
        )
        groups = dup.get("groups") or []
        if groups:
            rm = http_json(
                args.api_url,
                "POST",
                f"/api/datasets/{dataset_id}/remove-duplicates",
                json_body={"groups": groups, "keep_strategy": "first"},
            )
            removed_dups = rm.get("removed_count", dup.get("total_duplicates", 0))
            print(f"  [2/3 去重] 已清理 {removed_dups} 张重复/悬停相似帧。")
        else:
            print("  [2/3 去重] 未发现高度重复帧。")
    else:
        print("  [2/3 去重] 已跳过（如需自动去悬停重复帧可加 --dedup）。")

    # 3. Auto pre-annotation
    pre_annotated = 0
    total_boxes = 0
    batch_job_id = None
    if not args.skip_annotate:
        model_id = args.model
        model_type = infer_model_type(model_id, args.model_type)
        ensure_model_ready(args.api_url, model_id, model_type, hf_token=args.hf_token)

        print(
            f"  [3/3 AI 预标注] 启动批量预标注：model={model_id}, prompt={args.prompt or '(模型默认类别)'}, conf={args.conf}…"
        )
        job = http_json(
            args.api_url,
            "POST",
            f"/api/auto-annotate/{dataset_id}/text-batch",
            query={
                "model_id": model_id,
                "text_prompt": args.prompt or None,
                "confidence_threshold": args.conf,
            },
        )
        batch_job_id = job["job_id"]
        last_pct = -1
        while True:
            st = http_json(args.api_url, "GET", f"/api/auto-annotate/text-batch/{batch_job_id}/status")
            status = st.get("status")
            pct = st.get("progress", 0)
            if pct != last_pct:
                print(
                    f"    -> 进度 {pct}% ({st.get('processed', 0)}/{st.get('total', 0)} 张，已标出 {st.get('total_annotations', 0)} 个目标)"
                )
                last_pct = pct
            if status == "done":
                pre_annotated = st.get("annotated", 0)
                total_boxes = st.get("total_annotations", 0)
                break
            if status in ("error", "cancelled"):
                raise ApiError(f"预标注任务异常结束 ({status})：{st.get('error', '')}")
            time.sleep(1.5)
    else:
        print("  [3/3 AI 预标注] 已跳过（--skip-annotate）。")

    state = {
        "dataset_id": dataset_id,
        "dataset_name": dataset_name,
        "source_video": str(video_path),
        "extracted_frames": extracted_frames,
        "removed_duplicates": removed_dups,
        "pre_annotated_images": pre_annotated,
        "total_annotations": total_boxes,
        "batch_job_id": batch_job_id,
        "model_id": args.model,
        "prompt": args.prompt,
        "created_at": datetime.now().isoformat(),
    }
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return

    print("\n" + "=" * 62)
    print("  抽帧完成，请检查标注结果并补漏。")
    print("=" * 62)
    print(f"  数据集 ID ：{dataset_id}  （名称：{dataset_name}）")
    print(f"  抽取帧数  ：{extracted_frames} 帧（去重移除 {removed_dups} 张）")
    print(f"  预标注结果：{pre_annotated} 张已出框，共 {total_boxes} 个标注框")
    print(f"  打开审核  ：{args.ui_url.rstrip('/')}/annotate")
    print("  操作建议  ：在「数据集」点选该数据集 -> 进入「图像标注」")
    print("              Alt + 左右键翻图 | B 水平框 | O 旋转框 | Del 删错框 | SAM 魔棒精准抠图")
    print("  若预标不理想可回退：在「批量任务」点击「撤销本批标注」换模型/阈值重跑。")
    print(f"  水平框审核后可用：python scripts/{Path(__file__).name} train --dataset {dataset_id} --arch yolo11s --epochs 60")
    print("=" * 62)


def resolve_dataset_id(explicit: Optional[str]) -> str:
    if explicit:
        return explicit
    if STATE_FILE.exists():
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if data.get("dataset_id"):
            return data["dataset_id"]
    raise ApiError("未指定 --dataset，且当前目录未找到 .visos_last_prep.json。请显式传入 --dataset <id>。")


def cmd_review_status(args: argparse.Namespace) -> None:
    dataset_id = resolve_dataset_id(args.dataset)
    stats = http_json(args.api_url, "GET", f"/api/datasets/{dataset_id}/stats", query={"force_refresh": "true"})
    unann = http_json(args.api_url, "GET", f"/api/datasets/{dataset_id}/unannotated-count")
    summary = {
        "dataset_id": dataset_id,
        "name": stats.get("name"),
        "total_images": unann.get("total", stats.get("total_images", 0)),
        "annotated_images": unann.get("annotated", 0),
        "unannotated_images": unann.get("unannotated", 0),
        "total_annotations": stats.get("total_annotations", 0),
        "class_distribution": stats.get("class_distribution", {}),
        "splits": stats.get("splits", {}),
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return
    print(f"=== 标注审核状态：{summary['name']} ({dataset_id}) ===")
    print(f"  图像进度：已标注 {summary['annotated_images']} / {summary['total_images']} 张（未标注 {summary['unannotated_images']} 张）")
    print(f"  总标注框：{summary['total_annotations']} 个")
    print(f"  类别分布：{summary['class_distribution']}")
    print(f"  当前划分：{summary['splits']}")


def cmd_train(args: argparse.Namespace) -> None:
    dataset_id = resolve_dataset_id(args.dataset)
    print(f"=== 阶段 2/2：审后自动准备与模型训练（dataset={dataset_id}）===")

    if "-obb" in args.arch.lower() or (args.task_type or "").lower() == "obb":
        raise ApiError("旋转框训练请使用仓库 scripts/train_obb.py，避免被普通检测流程转成水平框。")
    # 1. Safety snapshot
    if not args.no_snapshot:
        snap_name = f"pre_train_{datetime.now().strftime('%Y%m%d_%H%M')}"
        snap = http_json(
            args.api_url,
            "POST",
            f"/api/datasets/{dataset_id}/snapshot",
            json_body={"name": snap_name, "description": "Auto snapshot before AI training"},
        )
        print(f"  [1/4 快照] 已创建安全快照：{snap.get('name')} ({snap.get('size_mb')} MB)")

    # 2. Optional remove unannotated images
    if args.remove_unannotated:
        rm = http_json(args.api_url, "POST", f"/api/datasets/{dataset_id}/remove-unannotated")
        print(f"  [2/4 清理] 已移除 {rm.get('removed', 0)} 张未标注图像，剩余 {rm.get('remaining', 0)} 张。")
    else:
        print("  [2/4 清理] 保留未标注图像作为负样本（如需清理可加 --remove-unannotated）。")

    # 3. Split dataset unless disabled
    train_dataset_id = dataset_id
    if not args.no_split:
        parts = [float(x.strip()) for x in args.split.split(",")]
        if len(parts) != 3 or abs(sum(parts) - 1.0) > 0.02:
            raise ApiError("--split 必须是三个和为 1.0 的比例，例如 0.8,0.15,0.05")
        split_name = f"{dataset_id}_split"
        sp = http_json(
            args.api_url,
            "POST",
            f"/api/datasets/{dataset_id}/split",
            json_body={
                "train_ratio": parts[0],
                "val_ratio": parts[1],
                "test_ratio": parts[2],
                "output_name": split_name,
                "shuffle": True,
                "seed": args.seed,
            },
        )
        train_dataset_id = sp["new_dataset"]["id"]
        print(
            f"  [3/4 切分] 已生成切分数据集 {train_dataset_id}："
            f"train={sp.get('train_count')} / val={sp.get('val_count')} / test={sp.get('test_count')}"
        )
    else:
        print("  [3/4 切分] 已跳过（--no-split），直接使用当前数据集。")

    # 4. Launch training
    model_type = infer_train_model_type(args.arch, args.task_type)
    run_name = args.run_name or f"{train_dataset_id}_{args.arch}"
    payload = {
        "dataset_id": train_dataset_id,
        "name": run_name,
        "model_type": model_type,
        "model_arch": args.arch,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "image_size": args.imgsz,
        "pretrained": True,
        "device": args.device,
        "patience": args.patience,
    }
    print(f"  [4/4 训练] 启动训练：arch={args.arch} ({model_type}), epochs={args.epochs}, imgsz={args.imgsz}, batch={args.batch_size}…")
    tr = http_json(args.api_url, "POST", "/api/train", json_body=payload)
    training_id = tr["training_id"]

    if args.no_wait:
        print(f"  已后台启动训练任务：{training_id}。查看进度：{args.ui_url.rstrip('/')}/training")
        return

    last_epoch = -1
    final_status: Dict[str, Any] = {}
    while True:
        st = http_json(args.api_url, "GET", f"/api/train/{training_id}/status")
        status = st.get("status")
        cur_ep = st.get("current_epoch", 0)
        tot_ep = st.get("total_epochs", args.epochs)
        metrics = st.get("metrics") or {}
        if cur_ep != last_epoch:
            m50 = metrics.get("mAP50", metrics.get("metrics/mAP50(B)", "-"))
            loss = metrics.get("box_loss", metrics.get("loss", "-"))
            print(f"    -> Epoch {cur_ep}/{tot_ep} | status={status} | loss={loss} | mAP50={m50}")
            last_epoch = cur_ep
        if status in ("completed", "failed", "stopped", "error"):
            final_status = st
            break
        time.sleep(3.0)

    if final_status.get("status") != "completed":
        raise ApiError(f"训练未完成 ({final_status.get('status')})：{final_status.get('error', '')}")

    model_path = final_status.get("model_path", "")
    print(f"\n  训练完成！最佳权重路径：{model_path}")

    # Optional evaluation
    eval_results = None
    if args.eval and model_path:
        print("  [评测] 正在验证集上计算完整 mAP / 精确率 / 召回率 / FPS…")
        ev = http_json(
            args.api_url,
            "POST",
            "/api/evaluate",
            json_body={
                "model_paths": [model_path],
                "dataset_id": train_dataset_id,
                "split": "val",
                "imgsz": args.imgsz,
            },
        )
        ev_id = ev["job_id"]
        while True:
            est = http_json(args.api_url, "GET", f"/api/evaluate/{ev_id}/status")
            if est.get("status") == "completed":
                eval_results = est.get("results")
                break
            if est.get("status") == "failed":
                print(f"  [评测] 评测失败：{est.get('error')}")
                break
            time.sleep(2.0)

    out = {
        "training_id": training_id,
        "dataset_id": train_dataset_id,
        "model_path": model_path,
        "final_metrics": final_status.get("metrics"),
        "evaluation": eval_results,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif eval_results:
        for r in eval_results:
            print(
                f"  [评测结果] {r['model_name']} | mAP@50={r['mAP50']} | mAP@50-95={r['mAP50_95']} "
                f"| P={r['precision']} | R={r['recall']} | {r['avg_latency_ms']} ms ({r['fps']} FPS)"
            )


def cmd_infer(args: argparse.Namespace) -> None:
    video_path = Path(args.video).expanduser().resolve()
    if not video_path.exists():
        raise ApiError(f"视频文件不存在：{video_path}")
    out_path = Path(args.output).expanduser().resolve() if args.output else video_path.with_name(f"{video_path.stem}_infer.mp4")

    print(f"=== 阶段 3：视频回放推理（task={args.task}, tracker={args.tracker}）===")
    job = http_multipart(
        args.api_url,
        "/api/infer/video",
        {
            "model_path": args.model,
            "task": args.task,
            "confidence": args.conf,
            "iou": args.iou,
            "imgsz": args.imgsz,
            "tracker": args.tracker,
        },
        "video",
        video_path,
    )
    job_id = job["job_id"]
    last_pct = -1.0
    while True:
        st = http_json(args.api_url, "GET", f"/api/infer/video/{job_id}/status")
        pct = float(st.get("progress", 0))
        if int(pct // 10) != int(last_pct // 10):
            print(f"  -> 推理进度 {pct:.1f}% ({st.get('message', '')})")
            last_pct = pct
        if st.get("status") == "completed":
            break
        if st.get("status") == "failed":
            raise ApiError(f"视频推理失败：{st.get('error')}")
        time.sleep(1.5)

    http_download(args.api_url, f"/api/infer/video/{job_id}/result", out_path)
    print(f"  推理视频已导出：{out_path}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="VisOS 全自动抽帧/预标注/人审/训练 CLI")
    p.add_argument("--api-url", default=DEFAULT_API, help=f"VisOS 后端地址（默认 {DEFAULT_API}）")
    p.add_argument("--ui-url", default=DEFAULT_UI, help=f"VisOS 前端地址（默认 {DEFAULT_UI}）")
    p.add_argument("--json", action="store_true", help="以 JSON 格式输出结构化结果")

    sub = p.add_subparsers(dest="command", required=True)

    # doctor
    sub.add_parser("doctor", help="检查 VisOS 后端健康度、显卡与数据集列表")

    # prep
    pr = sub.add_parser("prep", help="阶段 1：视频抽帧 -> 可选去重 -> AI 预标注，停在人工审核关卡")
    pr.add_argument("--video", required=True, help="源视频文件路径（如航拍 MP4）")
    pr.add_argument("--name", help="新建数据集名称")
    pr.add_argument("--mode", choices=["interval", "uniform"], default="uniform", help="抽帧模式（默认 uniform 均匀抽帧）")
    pr.add_argument("--count", type=int, default=80, help="均匀抽帧数量（默认 80 帧）")
    pr.add_argument("--interval", type=int, default=30, help="interval 模式下每 N 帧抽 1 帧（默认 30）")
    pr.add_argument("--max-frames", type=int, default=None, help="最大抽帧上限")
    pr.add_argument("--start-time", type=float, default=0.0, help="起始秒数")
    pr.add_argument("--end-time", type=float, default=None, help="结束秒数")
    pr.add_argument("--upload", action="store_true", help="后端在远端服务器时启用 HTTP 上传视频")
    pr.add_argument("--dedup", action="store_true", help="抽帧后自动去重（推荐用于航拍悬停视频）")
    pr.add_argument("--dedup-method", choices=["perceptual", "average", "md5", "clip"], default="perceptual")
    pr.add_argument("--dedup-threshold", type=int, default=8, help="去重阈值（perceptual 默认 8，越小越严格）")
    pr.add_argument("--skip-annotate", action="store_true", help="只抽帧与去重，暂不跑 AI 预标注")
    pr.add_argument("--model", default="yoloworld_s", help="预标注模型 ID（如 yoloworld_s / groundingdino_t / yolo11s / rfdetr_base）")
    pr.add_argument("--model-type", default=None, help="可选覆盖模型类型（默认按 --model 自动推导）")
    pr.add_argument("--prompt", default="", help="零样本检测英文提示词，多个用逗号隔开（如 'sheep' 或 'car, truck'）")
    pr.add_argument("--conf", type=float, default=0.25, help="预标注置信度阈值（默认 0.25）")
    pr.add_argument("--hf-token", default=os.environ.get("HF_TOKEN"), help="可选 HuggingFace Token（如使用 SAM 3）")

    # review-status
    rs = sub.add_parser("review-status", help="查看人工审核后的标注覆盖率与类别分布")
    rs.add_argument("--dataset", help="数据集 ID（省略则读取最近一次 prep 记录）")

    # train
    tr = sub.add_parser("train", help="阶段 2：快照 -> 可选清未标 -> 切分 -> 自动训练与评测")
    tr.add_argument("--dataset", help="数据集 ID（省略则读取最近一次 prep 记录）")
    tr.add_argument("--arch", default="yolo11s", help="训练架构（如 yolo11n/yolo11s/yolo12s/rtdetr-l/rfdetr_base）")
    tr.add_argument("--task-type", default=None, help="显式任务类型（yolo/rtdetr/rfdetr/segmentation/classification）")
    tr.add_argument("--run-name", default=None, help="训练任务名称")
    tr.add_argument("--epochs", type=int, default=60, help="训练轮数（默认 60）")
    tr.add_argument("--batch-size", type=int, default=16, help="批大小 Batch Size（默认 16）")
    tr.add_argument("--imgsz", type=int, default=640, help="输入尺寸（默认 640，高空小目标建议 1280）")
    tr.add_argument("--device", default="auto", help="训练设备（auto / 0 / cpu）")
    tr.add_argument("--patience", type=int, default=30, help="早停耐心值（默认 30）")
    tr.add_argument("--split", default="0.8,0.15,0.05", help="训练/验证/测试切分比例（默认 0.8,0.15,0.05）")
    tr.add_argument("--seed", type=int, default=42, help="随机种子")
    tr.add_argument("--no-split", action="store_true", help="跳过自动切分")
    tr.add_argument("--no-snapshot", action="store_true", help="跳过训练前安全快照")
    tr.add_argument("--remove-unannotated", action="store_true", help="训练前自动移除未标注图像")
    tr.add_argument("--eval", action="store_true", help="训练完成后自动在验证集跑评测")
    tr.add_argument("--no-wait", action="store_true", help="提交训练后立即返回，不等待结束")

    # infer
    inf = sub.add_parser("infer", help="阶段 3：用训好的模型回推源视频，导出带框演示 MP4")
    inf.add_argument("--model", required=True, help="模型权重文件路径（如 best.pt）")
    inf.add_argument("--video", required=True, help="待推理视频路径")
    inf.add_argument("--output", help="输出视频路径（默认 <源视频>_infer.mp4）")
    inf.add_argument("--task", choices=["detect", "track", "segment", "pose"], default="track")
    inf.add_argument("--tracker", choices=["bytetrack", "botsort"], default="bytetrack")
    inf.add_argument("--conf", type=float, default=0.25)
    inf.add_argument("--iou", type=float, default=0.45)
    inf.add_argument("--imgsz", type=int, default=640)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            cmd_doctor(args)
        elif args.command == "prep":
            cmd_prep(args)
        elif args.command == "review-status":
            cmd_review_status(args)
        elif args.command == "train":
            cmd_train(args)
        elif args.command == "infer":
            cmd_infer(args)
    except ApiError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n已中止操作。", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
