"""Cross-platform task runner: `python scripts/run.py` starts the app. Also behind `make dev`, `make test` and `make eval`.

Windows usually has no `make`, so the logic lives here and the Makefile only
calls it. Uses the standard library only, and runs on Python 3.8+ so it can go
and find the 3.11+ interpreter the backend needs.
"""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = BACKEND / ".venv"
WINDOWS = os.name == "nt"
APP = "http://localhost:5173"
VENV_PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")

# Where installers put Stockfish. A terminal that was open during the installation may not know the place yet.
STOCKFISH_PLACES = [
    "stockfish",
    "/usr/games/stockfish",
    "/usr/local/bin/stockfish",
    "/opt/homebrew/bin/stockfish",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "stockfish.exe"),
]
STOCKFISH_INSTALL = {"win32": "winget install Stockfish.Stockfish", "darwin": "brew install stockfish"}.get(
    sys.platform, "sudo apt install stockfish"
)


def find_python():
    """Return a command for Python 3.11 or newer."""
    candidates = [[sys.executable], ["python3.11"], ["python3.12"], ["python3.13"], ["python3"], ["python"]]
    if WINDOWS:
        # Try the py launcher first: it finds python.org installs, whose venvs use
        # Scripts\python.exe and which can install the prebuilt Windows wheels.
        # sys.executable may be an MSYS2/Cygwin Python, whose venvs use bin/ instead.
        candidates = [["py", "-3.13"], ["py", "-3.12"], ["py", "-3.11"]] + candidates
    check = "import os, sys, sysconfig; sys.exit(sys.version_info < (3, 11) or (os.name == 'nt' and sysconfig.get_platform().startswith('mingw')))"
    for command in candidates:
        if not shutil.which(command[0]):
            continue
        if subprocess.run(command + ["-c", check], stderr=subprocess.DEVNULL).returncode == 0:
            return command
    sys.exit("Python 3.11 or newer is required for the backend.")


def install_if_changed(stamp, sources, install):
    """Run `install` only when the dependency files changed since the last run."""
    digest = hashlib.sha256(b"".join(path.read_bytes() for path in sources)).hexdigest()
    if stamp.exists() and stamp.read_text() == digest:
        return
    install()
    stamp.write_text(digest)


def setting(name, env_file):
    """The value of a setting, from the environment or from .env."""
    value = os.environ.get(name)
    if value is None:
        lines = env_file.read_text(encoding="utf-8").splitlines()
        values = [line.split("=", 1)[1] for line in lines if line.startswith(name + "=")]
        value = values[-1] if values else ""
    return value.split(" #")[0].strip().strip("'\"")


def maia_enabled(env_file):
    return setting("MAIA_ENABLED", env_file).lower() in ("true", "1", "yes", "on")


def find_stockfish(env_file):
    """The Stockfish from .env, or else one that is installed on this computer."""
    configured = setting("STOCKFISH_PATH", env_file)
    # The backend runs in its own folder, so a relative path starts there.
    if configured and (shutil.which(configured) or (BACKEND / configured).is_file()):
        return configured
    return next(filter(None, map(shutil.which, STOCKFISH_PLACES)), None)


def prepare_model(env_file):
    """Download the local language model if it is in use and Ollama does not have it yet."""
    if setting("LLM_PROVIDER", env_file) != "ollama":
        return
    url = (setting("OLLAMA_URL", env_file) or "http://localhost:11434").rstrip("/")
    model = setting("OLLAMA_MODEL", env_file) or "qwen3:4b-instruct"
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=10) as response:
            installed = {entry["name"] for entry in json.load(response)["models"]}
    except (OSError, ValueError, KeyError):
        print(
            f"\nThe local language model needs Ollama, and it does not answer at {url}.\n"
            "Install it from https://ollama.com/download or start it, then run this again.\n"
            f"An API key is easier: enter one at {APP}/coaches. Everything except the coach works without both.",
            flush=True,
        )
        return
    if model in installed or model + ":latest" in installed:
        return

    print(f"Downloading the local language model {model}. This happens once and can take a while.", flush=True)
    request = urllib.request.Request(url + "/api/pull", json.dumps({"model": model}).encode(), method="POST")
    shown = -1
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            for line in response:
                progress = json.loads(line)
                if "error" in progress:
                    raise ValueError(progress["error"])
                # The model itself is the only large file.
                if progress.get("total", 0) > 100_000_000:
                    percent = 100 * progress.get("completed", 0) // progress["total"]
                    if percent >= shown + 5:
                        shown = percent
                        print(f"  {percent}% of {progress['total'] / 1e9:.1f} GB", flush=True)
    except (OSError, ValueError) as error:
        print(f"The download failed ({error}). Run this again to continue it; the rest of the app works.", flush=True)


def setup():
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Node.js 22.12 or newer is required for the frontend.")

    env_file = ROOT / ".env"
    if not env_file.exists():
        shutil.copy(str(ROOT / ".env.example"), str(env_file))
        print("Created .env from .env.example", flush=True)

    if not VENV_PYTHON.exists():
        print("Creating backend/.venv", flush=True)
        subprocess.check_call(find_python() + ["-m", "venv", str(VENV)])

    def pip_install(*arguments):
        subprocess.check_call(
            [str(VENV_PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check", *map(str, arguments)]
        )

    def install_backend():
        print("Installing backend dependencies", flush=True)
        pip_install("-r", BACKEND / "requirements-dev.txt")

    maia, maia_no_deps = BACKEND / "requirements-maia.txt", BACKEND / "requirements-maia-no-deps.txt"

    def install_maia():
        print("Installing Maia (about 600 MB)", flush=True)
        pip_install("-r", maia)
        pip_install("--no-deps", "-r", maia_no_deps)
        subprocess.check_call([str(VENV_PYTHON), "-m", "app.analysis.maia"], cwd=str(BACKEND))

    def install_frontend():
        print("Installing frontend dependencies", flush=True)
        subprocess.check_call([npm, "ci", "--no-fund", "--no-audit"], cwd=str(FRONTEND))

    install_if_changed(
        VENV / ".deps-stamp",
        [BACKEND / "requirements.txt", BACKEND / "requirements-dev.txt"],
        install_backend,
    )
    if maia_enabled(env_file):
        install_if_changed(VENV / ".maia-stamp", [maia, maia_no_deps], install_maia)
    install_if_changed(
        FRONTEND / "node_modules" / ".deps-stamp",
        [FRONTEND / "package-lock.json"],
        install_frontend,
    )


def start(command, cwd, environment=None):
    # A separate process group on POSIX lets stop() end reloader children too.
    return subprocess.Popen(
        command, cwd=str(cwd), env={**os.environ, **(environment or {})}, start_new_session=not WINDOWS
    )


def stop(process):
    if process.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)
    process.wait()


def ask_for_key():
    """Once the app answers, open it in the browser if the coach still needs an API key. The page asks for it."""
    for _ in range(120):
        try:
            with urllib.request.urlopen(APP + "/api/features", timeout=5) as response:
                needs_key = not json.load(response)["language_model"]["is_ready"]
        except (OSError, ValueError):
            time.sleep(0.5)
            continue
        if needs_key:
            print(f"\nThe coach needs an API key. Enter it at {APP}, which opens now. Google has a free one.\n", flush=True)
            webbrowser.open(APP)
        return


def dev():
    setup()
    env_file = ROOT / ".env"
    stockfish = find_stockfish(env_file)
    if not stockfish:
        print(
            f"\nStockfish was not found, so games cannot be analyzed yet. Install it with: {STOCKFISH_INSTALL}\n"
            "Then run this again. If it is in an unusual place, set STOCKFISH_PATH in .env.",
            flush=True,
        )
    prepare_model(env_file)
    # watchfiles restarts the server on changes. uvicorn's own --reload sends its
    # worker a console Ctrl+C, which can hang on Windows and leave old code running.
    # The relative path keeps spaces in the project's location out of the command.
    server = f"{VENV_PYTHON.relative_to(BACKEND)} -m uvicorn app.main:app --port 8000"
    # Run Vite through node directly: the npm shim would outlive us on Windows.
    vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
    environment = {"KEY_FILE": str(env_file), **({"STOCKFISH_PATH": stockfish} if stockfish else {})}
    processes = [
        start([str(VENV_PYTHON), "-m", "watchfiles", "--filter", "python",
               "--target-type", "command", server, "app"], BACKEND, environment),
        start([shutil.which("node"), str(vite)], FRONTEND),
    ]
    print(f"\nApp: {APP}   API: http://localhost:8000/docs   Ctrl+C stops both\n", flush=True)
    threading.Thread(target=ask_for_key, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
        sys.exit("A service stopped; shutting down the other one.")
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            stop(process)


def test():
    setup()
    backend = subprocess.call([str(VENV_PYTHON), "-m", "pytest"], cwd=str(BACKEND))
    frontend = subprocess.call([shutil.which("npm"), "test"], cwd=str(FRONTEND))
    sys.exit(backend or frontend)


def evaluate():
    """Arguments after `eval` go to training/eval/run.py."""
    setup()
    script = ROOT / "training" / "eval" / "run.py"
    sys.exit(subprocess.call([str(VENV_PYTHON), "-X", "utf8", str(script), *sys.argv[2:]], cwd=str(ROOT)))


if __name__ == "__main__":
    commands = {"dev": dev, "test": test, "eval": evaluate}
    command, *arguments = sys.argv[1:] or ["dev"]
    if command not in commands or (arguments and command != "eval"):
        sys.exit("Usage: python scripts/run.py [dev|test|eval]")
    commands[command]()
