#!/usr/bin/env python3
"""Install or remove the VisOS OBB editor. Only Python's standard library is needed."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "obb"
MANIFEST = ".visos-cn-kit-obb.json"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_patches(items):
    if not isinstance(items, list) or not items:
        raise ValueError("补丁必须是非空数组")
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) for k in ("find", "replace")):
            raise ValueError(f"补丁 {index} 缺少 find 或 replace 字符串")
        if not item["find"]:
            raise ValueError(f"补丁 {index} 的锚点为空")
        yield tuple(item[k].replace("\r\n", "\n") for k in ("find", "replace"))


def patch(text, patches):
    recorded = []
    for index, (old, new) in enumerate(load_patches(patches), 1):
        pos = text.find(old)
        if pos == -1 or text.find(old, pos + 1) != -1:
            raise ValueError(f"补丁 {index} 的锚点缺失或不唯一，请核对 VisOS 版本和本地修改。锚点为 {old[:80]!r}")
        recorded.append({"find": old, "replace": new, "pos": pos})
        text = text[:pos] + new + text[pos + len(old):]
    return text, recorded


def unpatch(text, manifest):
    # In reverse order the recorded offsets are valid again, including for
    # overlapping patches. Unrelated local changes may have shifted offsets.
    unchanged = digest(text.encode()) == manifest["patched"]
    edits = manifest["edits"]
    entries = list(load_patches(edits))
    for i in reversed(range(len(entries))):
        old, new = entries[i]
        if unchanged:
            pos = edits[i]["pos"]
            if not isinstance(pos, int) or pos < 0 or not text.startswith(new, pos):
                raise ValueError("旋转框安装记录与源码不一致")
        else:
            pos = text.find(new)
            if not new or pos == -1 or text.find(new, pos + 1) != -1:
                raise ValueError(f"补丁 {i+1} 附近有本地修改，无法安全移除。已保留现有文件")
        text = text[:pos] + old + text[pos + len(new):]
    if unchanged and digest(text.encode()) != manifest["original"]:
        raise ValueError("还原后的源码校验失败")
    return text


def bundle():
    files = {}
    for path in sorted(SOURCE.iterdir()):
        if path.suffix not in (".ts", ".tsx") or not path.is_file():
            continue
        if {"test", "spec", "tests", "__tests__"}.intersection(path.stem.lower().split(".")):
            continue
        if path.stem.startswith(("test_", "test-")) or path.stem.endswith(("_test", "-test")):
            continue
        files[path.name] = path.read_bytes()
    if not files:
        raise ValueError("未找到 obb 组件源文件")
    return files


def plan(target: Path, uninstall: bool):
    components = target.resolve(strict=True) / "components"
    view = components / "annotation-view.tsx"
    plugin = components / "visos-obb"
    for path in (components, view, plugin):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError(f"拒绝修改链接路径 {path}")
    original = view.read_bytes()
    raw = original.decode("utf-8")
    eol = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    if text.replace("\n", eol) != raw:
        raise ValueError("标注页包含混合换行符，请先统一为 LF 或 CRLF")
    existing = {}
    if plugin.exists():
        if not plugin.is_dir():
            raise ValueError(f"目标不是目录 {plugin}")
        for child in plugin.iterdir():
            if child.is_symlink() or not child.is_file():
                raise ValueError(f"检测到非套件文件 {child}")
            existing[child.name] = child.read_bytes()
        if MANIFEST not in existing:
            raise ValueError("已有 visos-obb 目录无套件安装记录，拒绝覆盖")
        state = json.loads(existing[MANIFEST])
        hashes = {k: digest(v) for k, v in existing.items() if k != MANIFEST}
        if state.get("version") != 1 or state.get("files") != hashes:
            raise ValueError("组件目录存在新增、缺失或被修改的文件，已保留本地改动")
        text = unpatch(text, state)
    elif "visos-obb/" in text or "visos-obb'" in text or 'visos-obb"' in text:
        raise ValueError("标注页仍引用 visos-obb，但安装记录缺失")

    desired = {}
    if not uninstall:
        desired = bundle()
        spec = json.loads((SOURCE / "patches.json").read_text(encoding="utf-8-sig"))
        before = digest(text.encode())
        text, edits = patch(text, spec)
        state = {"version": 1, "files": {k: digest(v) for k, v in desired.items()},
                 "original": before, "patched": digest(text.encode()), "edits": edits}
        desired[MANIFEST] = json.dumps(state, ensure_ascii=False, indent=2).encode()

    changes = {}
    for name in sorted(existing.keys() | desired.keys()):
        if existing.get(name) != desired.get(name):
            changes[plugin / name] = (existing.get(name), desired.get(name))
    result = text.replace("\n", eol).encode()
    if original != result:
        changes[view] = (original, result)
    return plugin, changes


def atomic_write(path, content):
    if content is None:
        path.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        stage = Path(tmp.name)
        tmp.write(content)
    try:
        if path.exists():
            stage.chmod(path.stat().st_mode)
        os.replace(stage, path)
    finally:
        stage.unlink(missing_ok=True)


def apply_changes(plugin, changes, uninstall):
    made = not plugin.exists()
    if made:
        plugin.mkdir()
    done = []
    try:
        for path, (old, new) in changes.items():
            if path.is_symlink() or (path.read_bytes() if path.exists() else None) != old:
                raise ValueError(f"检测到并发修改，已中止 {path}")
            atomic_write(path, new)
            done.append(path)
        if uninstall:
            plugin.rmdir()
    except BaseException:
        for path in reversed(done):
            atomic_write(path, changes[path][0])
        if made and not any(plugin.iterdir()):
            plugin.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description="安装 VisOS 旋转框编辑器")
    parser.add_argument("target", type=Path, help="VisOS 工程目录")
    parser.add_argument("--uninstall", action="store_true", help="卸载并还原原始锚点")
    parser.add_argument("--check", action="store_true", help="仅检查兼容性及待修改文件")
    args = parser.parse_args()
    if args.target.resolve() == Path(__file__).resolve().parent or (args.target / "zh-plugin").is_dir():
        parser.error("整合版已有旋转框，请直接启动。此安装器用于另一份上游 VisOS。")
    try:
        plugin, changes = plan(args.target, args.uninstall)
        if not changes:
            print("无须修改")
            return 0
        if not args.check:
            apply_changes(plugin, changes, args.uninstall)
        label = "卸载" if args.uninstall else "安装"
        print(f"{'检查通过，待' if args.check else '已'}{label}旋转框工具，涉及 {len(changes)} 个文件")
        if not args.check:
            print("生产模式请重新构建前端并重启，开发模式刷新标注页即可。")
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"旋转框工具操作失败，{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
