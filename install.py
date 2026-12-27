#!/usr/bin/env python3
"""
VisOS-CN-Kit Installer & Uninstaller

Non-invasive Chinese localization plugin + AI Agent Auto-Pipeline Skill for Dan04ggg/VisOS.

Usage:
  python install.py <path-to-VisOS>                     Install Chinese UI plugin into VisOS
  python install.py <path-to-VisOS> --uninstall         Remove Chinese UI plugin cleanly
  python install.py <path-to-VisOS> --low-vram-guard    Also skip 2.5GB CUDA auto-download on <3.5GB GPUs
  python install.py --install-skill all                 Install AI Agent Skill (claude/codex/antigravity/all)
  python install.py --install-skill <custom-dir>        Install AI Agent Skill into custom skills directory
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).parent.resolve()
PLUGIN_SRC = KIT_ROOT / "zh-plugin" / "visos-zh"
SKILL_SRC = KIT_ROOT / "skills" / "visos-auto-pipeline"
PIPELINE_CLI_SRC = KIT_ROOT / "scripts" / "visos_pipeline.py"

IMPORT_MARKER_START = "// visos-cn-kit:import:start"
IMPORT_MARKER_END = "// visos-cn-kit:import:end"
IMPORT_BLOCK = (
    f"{IMPORT_MARKER_START}\n"
    "import { VisosZhProvider } from '@/components/visos-zh/VisosZhProvider'\n"
    f"{IMPORT_MARKER_END}"
)

JSX_MARKER_START = "{/* visos-cn-kit:provider:start */}"
JSX_MARKER_END = "{/* visos-cn-kit:provider:end */}"
JSX_BLOCK = (
    f"            {JSX_MARKER_START}\n"
    "            <VisosZhProvider />\n"
    f"            {JSX_MARKER_END}"
)

LOW_VRAM_START = "# visos-cn-kit:low-vram:start"
LOW_VRAM_END = "# visos-cn-kit:low-vram:end"
LOW_VRAM_BLOCK = f"""    {LOW_VRAM_START}
    if os.environ.get("VISOS_SKIP_AUTO_CUDA") == "1":
        settings._gpu_status.update({{"state": "ready", "message": "已按环境变量跳过自动下载 CUDA PyTorch（CPU 模式）。"}})
        return
    try:
        mem_r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5
        )
        vram_mb = int(mem_r.stdout.strip().splitlines()[0]) if mem_r.returncode == 0 else 0
        if 0 < vram_mb < 3500:
            msg = f"检测到轻量显卡 ({{gpu_line}}，显存 {{vram_mb}} MiB)，已跳过自动下载 2.5GB CUDA PyTorch，默认以 CPU 稳定运行。"
            print(f"[GPU] {{msg}}")
            settings._gpu_status.update({{"state": "ready", "message": msg, "gpu_name": gpu_line}})
            return
    except Exception:
        pass
    {LOW_VRAM_END}"""


def info(msg: str) -> None:
    print(f"[VisOS-CN-Kit] {msg}")


def err(msg: str) -> None:
    print(f"[VisOS-CN-Kit][ERROR] {msg}", file=sys.stderr)


def validate_visos_dir(visos_dir: Path) -> None:
    layout = visos_dir / "app" / "layout.tsx"
    pkg = visos_dir / "package.json"
    if not layout.exists() or not pkg.exists():
        err(f"目标目录看起来不是有效的 VisOS 仓库：{visos_dir}")
        err("请确认目录内包含 app/layout.tsx 与 package.json。")
        sys.exit(1)


def strip_marked_block(text: str, start_marker: str, end_marker: str) -> str:
    pattern = re.compile(
        rf"[ \t]*{re.escape(start_marker)}[\s\S]*?{re.escape(end_marker)}[ \t]*\r?\n?",
        re.MULTILINE,
    )
    return pattern.sub("", text)


def install_zh_plugin(visos_dir: Path) -> None:
    validate_visos_dir(visos_dir)

    # 1. Copy visos-zh component folder
    dst_plugin = visos_dir / "components" / "visos-zh"
    if dst_plugin.exists():
        shutil.rmtree(dst_plugin)
    shutil.copytree(PLUGIN_SRC, dst_plugin)
    info(f"已复制外挂汉化组件到：{dst_plugin}")

    # 2. Inject minimal 2-line hook into app/layout.tsx (idempotent)
    layout_path = visos_dir / "app" / "layout.tsx"
    content = layout_path.read_text(encoding="utf-8")
    newline = "\r\n" if "\r\n" in content else "\n"

    # Remove any previous injection first for clean idempotent reinstall
    content = strip_marked_block(content, IMPORT_MARKER_START, IMPORT_MARKER_END)
    content = strip_marked_block(content, JSX_MARKER_START, JSX_MARKER_END)

    # Insert import after `./globals.css` import (or top of file fallback)
    imp_block = IMPORT_BLOCK.replace("\n", newline)
    if re.search(r"import\s+['\"]\./globals\.css['\"][ \t]*\r?\n?", content):
        content = re.sub(
            r"(import\s+['\"]\./globals\.css['\"][ \t]*\r?\n)",
            rf"\1{imp_block}{newline}",
            content,
            count=1,
        )
    else:
        content = imp_block + newline + content

    # Insert <VisosZhProvider /> inside SettingsProvider (or before </body> fallback)
    jsx_block = JSX_BLOCK.replace("\n", newline)
    if "</SettingsProvider>" in content:
        content = content.replace(
            "</SettingsProvider>",
            f"{jsx_block}{newline}          </SettingsProvider>",
            1,
        )
    elif "</body>" in content:
        content = content.replace("</body>", f"{jsx_block}{newline}      </body>", 1)
    else:
        err("未能定位 app/layout.tsx 中的挂载点（</SettingsProvider> 或 </body>）。")
        sys.exit(1)

    layout_path.write_text(content, encoding="utf-8")
    info(f"已完成非侵入注入：{layout_path}（仅注入 1 行组件挂载，支持随时 --uninstall 还原）")


def uninstall_zh_plugin(visos_dir: Path) -> None:
    validate_visos_dir(visos_dir)

    dst_plugin = visos_dir / "components" / "visos-zh"
    if dst_plugin.exists():
        shutil.rmtree(dst_plugin)
        info(f"已移除汉化组件目录：{dst_plugin}")

    layout_path = visos_dir / "app" / "layout.tsx"
    content = layout_path.read_text(encoding="utf-8")
    cleaned = strip_marked_block(content, IMPORT_MARKER_START, IMPORT_MARKER_END)
    cleaned = strip_marked_block(cleaned, JSX_MARKER_START, JSX_MARKER_END)
    if cleaned != content:
        layout_path.write_text(cleaned, encoding="utf-8")
        info(f"已清理注入标记，还原：{layout_path}")
    else:
        info("app/layout.tsx 未发现注入标记，无需还原。")

    # Also remove low-vram guard if present
    startup_path = visos_dir / "backend" / "core" / "startup.py"
    if startup_path.exists():
        sc = startup_path.read_text(encoding="utf-8")
        sc_clean = strip_marked_block(sc, LOW_VRAM_START, LOW_VRAM_END)
        if sc_clean != sc:
            startup_path.write_text(sc_clean, encoding="utf-8")
            info(f"已移除低显存 CUDA 保护补丁：{startup_path}")


def install_low_vram_guard(visos_dir: Path) -> None:
    startup_path = visos_dir / "backend" / "core" / "startup.py"
    if not startup_path.exists():
        info("未找到 backend/core/startup.py，跳过低显存保护补丁。")
        return

    content = startup_path.read_text(encoding="utf-8")
    newline = "\r\n" if "\r\n" in content else "\n"
    content = strip_marked_block(content, LOW_VRAM_START, LOW_VRAM_END)

    anchor = "    # 3. Auto-install CUDA-enabled PyTorch"
    if anchor not in content:
        info("startup.py 结构与预期不符，跳过低显存保护补丁。")
        return

    block = LOW_VRAM_BLOCK.replace("\n", newline)
    content = content.replace(anchor, f"{block}{newline}{newline}{anchor}", 1)
    startup_path.write_text(content, encoding="utf-8")
    info(f"已写入轻量显卡（<3.5GB）自动保护：{startup_path}")


def install_skill(target: str) -> None:
    home = Path.home()
    presets = {
        "claude": [home / ".claude" / "skills"],
        "codex": [home / ".codex" / "skills"],
        "antigravity": [home / ".gemini" / "config" / "skills"],
        "all": [
            home / ".claude" / "skills",
            home / ".codex" / "skills",
            home / ".gemini" / "config" / "skills",
        ],
    }
    dest_roots = presets.get(target.lower(), [Path(target).expanduser().resolve()])

    for root in dest_roots:
        skill_dest = root / "visos-auto-pipeline"
        skill_dest.parent.mkdir(parents=True, exist_ok=True)
        if skill_dest.resolve() == SKILL_SRC.resolve():
            info("已是仓库中的技能目录，无需再次安装。")
            continue
        shutil.copytree(SKILL_SRC, skill_dest, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        # Ensure self-contained bundled CLI script inside the skill folder
        scripts_dir = skill_dest / "scripts"
        scripts_dir.mkdir(exist_ok=True)
        shutil.copy2(PIPELINE_CLI_SRC, scripts_dir / "visos_pipeline.py")
        info(f"已安装 AI Agent Skill 到：{skill_dest}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="VisOS-CN-Kit — 非侵入式中文汉化插件与 AI 全自动标注训练 Skill 安装器"
    )
    parser.add_argument(
        "visos_dir",
        nargs="?",
        help="原版 Dan04ggg/VisOS 本地仓库路径（例如 ../VisOS）",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="卸载汉化组件并干净还原 app/layout.tsx",
    )
    parser.add_argument(
        "--low-vram-guard",
        action="store_true",
        help="为显存 <3.5GB 的轻薄本跳过后端自动下载 2.5GB CUDA PyTorch",
    )
    parser.add_argument(
        "--install-skill",
        metavar="TARGET",
        help="安装 AI Agent Skill：可选 claude / codex / antigravity / all 或自定义目录路径",
    )

    args = parser.parse_args()

    if not args.visos_dir and not args.install_skill:
        parser.print_help()
        sys.exit(1)

    if args.visos_dir:
        visos_path = Path(args.visos_dir).expanduser().resolve()
        if visos_path == KIT_ROOT or (visos_path / "zh-plugin").is_dir():
            parser.error("此整合版已带中文界面。请直接运行 python run.py start。")
        if args.uninstall:
            uninstall_zh_plugin(visos_path)
        else:
            install_zh_plugin(visos_path)
            if args.low_vram_guard:
                install_low_vram_guard(visos_path)
            info("完成！现在启动 VisOS 后即默认显示中文界面，按 Alt+L 或点击右下角「中 / EN」可随时切换。")

    if args.install_skill:
        install_skill(args.install_skill)


if __name__ == "__main__":
    main()
