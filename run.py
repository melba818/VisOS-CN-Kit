#!/usr/bin/env python3
"""
CV Dataset Manager - Process Manager

Commands
--------
  python run.py start          Start both servers (default)
  python run.py stop           Kill both servers cleanly
  python run.py restart        Stop then start
  python run.py restart-back   Restart only the backend
  python run.py restart-front  Restart only the frontend
  python run.py status         Show what is running
  python run.py logs           Tail live logs from both processes
"""

import os
import sys
import shutil
import socket
import subprocess
import time
import threading
import json
import webbrowser
import urllib.request
import urllib.error
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT        = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
PID_FILE    = ROOT / ".pids.json"       # tracks { "backend": PID, "frontend": PID }
LOG_DIR     = ROOT / ".logs"
BACK_LOG    = LOG_DIR / "backend.log"
FRONT_LOG   = LOG_DIR / "frontend.log"
FIRST_RUN_MARKER = ROOT / ".first_run_complete"

NEXT_CLI = ROOT / "node_modules" / "next" / "dist" / "bin" / "next"
HOST = "127.0.0.1"

IS_WIN = sys.platform == "win32"


# ── Colour helpers ─────────────────────────────────────────────────────────────
R  = "\033[91m"
G  = "\033[92m"
Y  = "\033[93m"
C  = "\033[96m"
B  = "\033[94m"
W  = "\033[0m"
BOLD = "\033[1m"

def ok(msg):    print(f"  {G}✓{W}  {msg}")
def info(msg):  print(f"  {C}→{W}  {msg}")
def warn(msg):  print(f"  {Y}!{W}  {msg}")
def err(msg):   print(f"  {R}✗{W}  {msg}")
def head(msg):  print(f"\n{BOLD}{C}{msg}{W}")


# ── Live spinner ───────────────────────────────────────────────────────────────
class _Spinner:
    """Animated terminal spinner with a live-updating status line.

    Usage::

        spinner = _Spinner("Downloading packages…").start()
        spinner.update("Installing torch…")
        spinner.stop("Packages installed.")   # clears the line, then prints ✓
    """

    _FRAMES = ("|", "/", "-", "\\")   # ASCII — safe on every platform/encoding

    def __init__(self, initial_msg: str = ""):
        self._msg = initial_msg
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._spin, daemon=True)

    def _spin(self):
        i = 0
        while not self._stop_event.is_set():
            frame = self._FRAMES[i % len(self._FRAMES)]
            line = f"\r  {C}{frame}{W}  {self._msg}   "
            try:
                sys.stdout.write(line)
                sys.stdout.flush()
            except Exception:
                pass
            time.sleep(0.1)
            i += 1

    def update(self, msg: str):
        """Replace the status text shown beside the spinner."""
        self._msg = msg

    def start(self) -> "_Spinner":
        self._thread.start()
        return self

    def stop(self, final_msg: str = ""):
        """Stop the spinner and optionally print a success line."""
        self._stop_event.set()
        self._thread.join(timeout=0.5)
        # Erase the spinner line completely before printing the final status
        try:
            sys.stdout.write(f"\r{' ' * 72}\r")
            sys.stdout.flush()
        except Exception:
            pass
        if final_msg:
            ok(final_msg)


# ── PID file helpers ───────────────────────────────────────────────────────────
def read_pids() -> dict:
    try:
        pids = json.loads(PID_FILE.read_text())
        return {name: pid for name, pid in pids.items()
                if name in ("frontend", "backend") and type(pid) is int and pid > 0}
    except Exception:
        return {}


def write_pids(pids: dict):
    PID_FILE.write_text(json.dumps(pids, indent=2))


def clear_pids():
    PID_FILE.unlink(missing_ok=True)


def _service_tag(name):
    return f"{ROOT}:{name}"


def _managed(pid: int, name: str, *, stop=False) -> bool:
    """Use psutil from the installed venv. A PID alone never proves ownership."""
    if not pid:
        return False
    python_bin = _venv_paths()[1]
    try:
        result = subprocess.run(
            [str(python_bin), "-I", str(ROOT / "run.py"), "_service",
             str(pid), name, "stop" if stop else "status"],
            capture_output=True, timeout=12,
        )
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr.decode(errors="replace"))
        return result.returncode == 0
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        warn(f"无法确认本目录下的 {name} 进程，已跳过。{exc}")
        return False


def _service(pid, name, action):
    """psutil also checks for PID reuse before signalling the process."""
    import psutil
    try:
        service = psutil.Process(int(pid))
        if service.environ().get("VISOS_MANAGED_SERVICE") != _service_tag(name):
            return 1
        if action == "stop":
            family = [service, *service.children(recursive=True)]
            for proc in family:
                try:
                    proc.terminate()
                except psutil.NoSuchProcess:
                    pass
            _, alive = psutil.wait_procs(family, timeout=5)
            for proc in alive:
                try:
                    proc.kill()
                except psutil.NoSuchProcess:
                    pass
        return 0
    except psutil.NoSuchProcess:
        return 1


def require_ports(*ports):
    for port in ports:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                if IS_WIN:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((HOST, port))
        except OSError as exc:
            err(f"无法使用本机端口 {port}。请先关闭占用端口的服务。{exc}")
            raise SystemExit(1)


# ── Venv / dependency helpers ─────────────────────────────────────────────────
def _venv_paths():
    venv = BACKEND_DIR / "venv"
    if IS_WIN:
        return venv, venv / "Scripts" / "python.exe"
    return venv, venv / "bin" / "python"


def check_runtime():
    if sys.version_info < (3, 10):
        raise SystemExit("请使用 Python 3.10 或更高版本运行启动器。")
    try:
        version = subprocess.check_output(
            ["node", "-p", "process.versions.node"], text=True, timeout=10
        ).strip()
        if tuple(map(int, version.split(".")[:2])) < (20, 9):
            raise ValueError(version)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise SystemExit("请安装 Node.js 20.9 或更高版本，并确认 node 在 PATH 中。")
    if not shutil.which("npm.cmd" if IS_WIN else "npm"):
        raise SystemExit("找不到 npm，请安装包含 npm 的 Node.js。")


def _venv_healthy(python_bin: Path) -> bool:
    """Return True if the venv Python binary exists AND actually runs."""
    if not python_bin.exists():
        return False
    try:
        result = subprocess.run(
            [str(python_bin), "-c", "import sys, pip; sys.exit(sys.version_info < (3, 10) or sys.prefix == sys.base_prefix)"],
            capture_output=True, text=True, timeout=10,
        )
        return result.returncode == 0
    except Exception:
        return False


def ensure_backend_deps():
    """Create venv if missing or broken, then install requirements with a live progress spinner."""
    venv, python_bin = _venv_paths()

    if not _venv_healthy(python_bin):
        # venv can repair a partial installation without deleting the directory.
        spinner = _Spinner("Creating Python virtual environment…").start()
        result = subprocess.run(
            [sys.executable, "-m", "venv", str(venv)],
            capture_output=True,
        )
        spinner.stop()
        if result.returncode != 0:
            err("Failed to create virtual environment.")
            sys.stderr.buffer.write(result.stderr)
            sys.exit(1)
        ok("Virtual environment created.")

    spinner = _Spinner("Checking Python packages…").start()

    proc = subprocess.Popen(
        [
            str(python_bin), "-m", "pip", "install", "-r", "requirements.txt",
            "--disable-pip-version-check", "--progress-bar", "off",
        ],
        cwd=BACKEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    output_lines = []
    for raw in iter(proc.stdout.readline, ""):
        line = raw.strip()
        if not line:
            continue
        output_lines.append(line)
        # Surface the most meaningful pip progress lines as status updates
        if line.startswith("Collecting "):
            pkg = line[len("Collecting "):].split()[0]
            spinner.update(f"Collecting {pkg}…")
        elif line.startswith("Downloading "):
            parts = line[len("Downloading "):].split()
            pkg = parts[0] if parts else "package"
            spinner.update(f"Downloading {pkg}…")
        elif line.startswith("Installing collected packages:"):
            pkgs = line[len("Installing collected packages:"):].strip()
            # Truncate long lists so the line stays readable
            display = pkgs if len(pkgs) <= 48 else pkgs[:45] + "…"
            spinner.update(f"Installing {display}…")
        elif line.startswith("Successfully installed"):
            spinner.update("Finalizing…")

    proc.wait()
    spinner.stop()

    if proc.returncode != 0:
        err("Failed to install Python dependencies. Last output:")
        for line in output_lines[-20:]:
            print(f"    {line}")
        sys.exit(1)

    ok("Python dependencies ready.")
    return python_bin


def ensure_frontend_deps():
    """Install from package-lock.json if the Next.js executable is missing."""
    if NEXT_CLI.is_file():
        return

    npm = shutil.which("npm.cmd" if IS_WIN else "npm")
    spinner = _Spinner("安装前端依赖（npm ci）…").start()
    proc = subprocess.Popen(
        [npm, "ci", "--no-audit", "--no-fund", "--prefer-offline"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    output_lines = []
    for raw in iter(proc.stdout.readline, ""):
        line = raw.strip()
        if not line:
            continue
        output_lines.append(line)
        if any(kw in line.lower() for kw in ("added", "packages", "resolved", "fetching")):
            display = line if len(line) <= 55 else line[:52] + "…"
            spinner.update(display)

    proc.wait()
    spinner.stop()

    if proc.returncode != 0:
        err("npm ci 安装失败。以下是最后的输出。")
        for line in output_lines[-20:]:
            print(f"    {line}")
        sys.exit(1)

    ok("Node.js dependencies installed.")


# ── Tee helper: forward a stream to both terminal and log file ────────────────
def _tee_stream(stream, log_file, prefix: str, colour: str):
    """Read lines from *stream* and write them to both stdout and *log_file*."""
    for raw in iter(stream.readline, b""):
        try:
            line = raw.decode("utf-8", errors="replace")
            log_file.write(line)
            log_file.flush()
        except Exception:
            pass
        try:
            # Encode for the Windows console (cp1252 etc.) — replace unencodable chars
            text = f"{colour}[{prefix}]{W} {line}"
            sys.stdout.buffer.write(text.encode(sys.stdout.encoding or "utf-8", errors="replace"))
            sys.stdout.buffer.flush()
        except Exception:
            pass
    log_file.close()


# ── Process launchers ──────────────────────────────────────────────────────────
def launch(name, cmd, cwd, log_path, *, detached=False):
    """Track direct server PIDs; a shell wrapper would hide the real server."""
    LOG_DIR.mkdir(exist_ok=True)
    log = open(log_path, "a", encoding="utf-8")
    env = dict(os.environ, VISOS_MANAGED_SERVICE=_service_tag(name), PYTHONUTF8="1")
    # Uvicorn reloads on Windows send a console-wide Ctrl+C. Isolate the
    # server from the supervisor and the user's terminal during reloads.
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if IS_WIN else {"start_new_session": True}
    try:
        proc = subprocess.Popen(
            cmd, cwd=cwd, env=env, stdout=log if detached else subprocess.PIPE,
            stderr=subprocess.STDOUT, **group
        )
    except BaseException:
        log.close()
        raise
    if detached:
        log.close()
    else:
        threading.Thread(
            target=_tee_stream,
            args=(proc.stdout, log, name, C if name == "backend" else B),
            daemon=True,
        ).start()
    return proc


def start_backend(python_bin, *, detached=False):
    cmd = [
        str(python_bin), str(BACKEND_DIR / "_start.py"), "main:app",
        "--reload", "--host", HOST, "--port", "8000", "--log-level", "info",
    ]
    return launch("backend", cmd, BACKEND_DIR, BACK_LOG, detached=detached)


def start_frontend(*, detached=False):
    cmd = ["node", str(NEXT_CLI), "dev", "--hostname", HOST, "--port", "3000"]
    return launch("frontend", cmd, ROOT, FRONT_LOG, detached=detached)


def wait_ready(name, proc, timeout=120):
    url = f"http://{HOST}:" + ("8000/api/health" if name == "backend" else "3000")
    # Local checks must never go through a configured network proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and proc.poll() is None:
        try:
            with opener.open(url, timeout=3):
                ok(f"{name} 已启动  {url}")
                return
        except OSError:
            time.sleep(0.5)
    raise SystemExit(f"{name} 未能启动，请查看 .logs/{name}.log。")


# ── Commands ───────────────────────────────────────────────────────────────────
def cmd_status():
    head("Process Status")
    pids = read_pids()

    back_pid  = pids.get("backend", 0)
    front_pid = pids.get("frontend", 0)

    if _managed(back_pid, "backend"):
        ok(f"Backend  running  (PID {back_pid})  →  http://localhost:8000")
    else:
        err(f"Backend  stopped  (last PID {back_pid or '—'})")

    if _managed(front_pid, "frontend"):
        ok(f"Frontend running  (PID {front_pid})  →  http://localhost:3000")
    else:
        err(f"Frontend stopped  (last PID {front_pid or '—'})")

    print()
    info(f"Backend log:   {BACK_LOG}")
    info(f"Frontend log:  {FRONT_LOG}")
    print()


def cmd_stop(verbose=True):
    if verbose:
        head("Stopping Servers")
    pids = read_pids()
    clear_pids()

    for name, pid in pids.items():
        if _managed(pid, name, stop=True):
            ok(f"已关闭 {name} (PID {pid})")
        else:
            warn(f"进程已退出或不属于本目录，跳过 {name} (PID {pid})。")


def cmd_start(open_browser_flag=True):
    head("启动 VisOS")
    check_runtime()
    require_ports(8000, 3000)
    if not FIRST_RUN_MARKER.exists():
        info("首次启动将创建独立的 Python 环境，并联网安装前后端依赖。")
    python_bin = ensure_backend_deps()
    ensure_frontend_deps()
    require_ports(8000, 3000)

    started = {}
    registered = False
    try:
        started["backend"] = start_backend(python_bin)
        started["frontend"] = start_frontend()
        write_pids({name: proc.pid for name, proc in started.items()})
        registered = True
        for name, proc in started.items():
            wait_ready(name, proc)
        FIRST_RUN_MARKER.touch()
        monitor(started, open_browser_flag)
    except KeyboardInterrupt:
        info("收到 Ctrl+C，正在关闭本次启动的服务。")
        if registered:
            cmd_stop(verbose=False)
    finally:
        before = read_pids()
        current = before.copy()
        for name, proc in started.items():
            # Another terminal may have stopped or replaced this service.
            if registered and current.get(name) != proc.pid:
                continue
            if proc.poll() is None:
                _managed(proc.pid, name, stop=True)
            if registered:
                current.pop(name)
        if current != before and read_pids() == before:
            if current:
                write_pids(current)
            else:
                clear_pids()


def monitor(started, open_browser_flag):
    print(f"""
{G}{BOLD}
╔══════════════════════════════════════════════════════╗
║               ALL SYSTEMS RUNNING                    ║
╠══════════════════════════════════════════════════════╣
║                                                      ║
║   Frontend UI:  http://localhost:3000                ║
║   Backend API:  http://localhost:8000                ║
║   API Docs:     http://localhost:8000/docs           ║
║                                                      ║
║   Logs:  .logs/backend.log  /  .logs/frontend.log    ║
║                                                      ║
║   Controls:                                          ║
║     python run.py stop            — stop everything  ║
║     python run.py restart         — full restart     ║
║     python run.py restart-back    — backend only     ║
║     python run.py restart-front   — frontend only    ║
║     python run.py status          — check PIDs       ║
║     python run.py logs            — tail live logs   ║
║                                                      ║
║   Press Ctrl+C here to stop both servers cleanly.    ║
║                                                      ║
╚══════════════════════════════════════════════════════╝
{W}""")

    if open_browser_flag:
        threading.Thread(target=lambda: (time.sleep(1),
                                         webbrowser.open("http://localhost:3000")),
                         daemon=True).start()

    while True:
        time.sleep(2)
        # A separate restart-back/front command may have replaced one server.
        pids = read_pids()
        if not pids:
            return
        for name, proc in started.items():
            if pids.get(name) == proc.pid and proc.poll() is not None:
                raise SystemExit(f"{name} 已退出，请查看 .logs/{name}.log。")


def cmd_restart(open_browser_flag=True):
    check_runtime()
    cmd_stop(verbose=False)
    time.sleep(1)
    cmd_start(open_browser_flag)


def restart_one(name):
    check_runtime()
    pids = read_pids()
    previous = pids.pop(name, None)
    if previous:
        # Tell the other terminal that this exit is intentional before stopping it.
        write_pids(pids)
        if _managed(previous, name, stop=True):
            time.sleep(1)
    if name == "backend":
        require_ports(8000)
        proc = start_backend(ensure_backend_deps(), detached=True)
    else:
        require_ports(3000)
        ensure_frontend_deps()
        proc = start_frontend(detached=True)
    pids[name] = proc.pid
    write_pids(pids)
    try:
        wait_ready(name, proc)
    except BaseException:
        _managed(proc.pid, name, stop=True)
        raise


def cmd_logs():
    """Tail both log files in parallel threads."""
    LOG_DIR.mkdir(exist_ok=True)
    head("Live Logs  (Ctrl+C to stop)")
    print(f"  Backend  → {BACK_LOG}")
    print(f"  Frontend → {FRONT_LOG}\n")

    stop_event = threading.Event()

    def tail(path: Path, prefix: str, colour: str):
        BACK_LOG.touch(exist_ok=True)
        FRONT_LOG.touch(exist_ok=True)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            f.seek(0, 2)   # seek to end
            while not stop_event.is_set():
                line = f.readline()
                if line:
                    print(f"{colour}[{prefix}]{W} {line}", end="", flush=True)
                else:
                    time.sleep(0.1)

    threads = [
        threading.Thread(target=tail, args=(BACK_LOG,  "BACK ", C), daemon=True),
        threading.Thread(target=tail, args=(FRONT_LOG, "FRONT", B), daemon=True),
    ]
    for t in threads:
        t.start()
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop_event.set()
        print(f"\n{Y}Stopped log tail.{W}")


# ── Entry point ────────────────────────────────────────────────────────────────
USAGE = f"""
{BOLD}CV Dataset Manager — Process Manager{W}

  {C}python run.py{W}                  Start both servers (default)
  {C}python run.py start{W}            Start both servers (add --no-browser to skip opening a tab)
  {C}python run.py stop{W}             Stop both servers cleanly
  {C}python run.py restart{W}          Full stop → start cycle
  {C}python run.py restart-back{W}     Restart backend only   (after Python changes)
  {C}python run.py restart-front{W}    Restart frontend only  (rarely needed — HMR handles it)
  {C}python run.py status{W}           Show running PIDs and ports
  {C}python run.py logs{W}             Tail live output from both servers
"""

COMMANDS = {
    "start":         cmd_start,
    "stop":          cmd_stop,
    "restart":       cmd_restart,
    "restart-back":  lambda: restart_one("backend"),
    "restart-front": lambda: restart_one("frontend"),
    "status":        cmd_status,
    "logs":          cmd_logs,
    "--help":        lambda: print(USAGE),
    "-h":            lambda: print(USAGE),
}

if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "_service":
        sys.exit(_service(*sys.argv[2:]))
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = [a for a in sys.argv[1:] if a != "--no-browser"]
    if len(args) > 1:
        sys.exit(USAGE)
    arg = args[0] if args else "start"
    fn  = COMMANDS.get(arg)
    if fn is None:
        err(f"Unknown command: {arg}")
        print(USAGE)
        sys.exit(1)
    if arg in ("start", "restart"):
        fn(open_browser_flag="--no-browser" not in sys.argv)
    else:
        fn()
