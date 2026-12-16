"""Cross-platform task runner: `python scripts/run.py` starts the app. Also behind `make dev`, `make test` and `make eval`.

Windows usually has no `make`, so the logic lives here and the Makefile only
calls it. Uses the standard library only, and runs on Python 3.8+ so it can go
and find the 3.11+ interpreter the backend needs.
"""

import hashlib
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = BACKEND / ".venv"
WINDOWS = os.name == "nt"
APP = "http://localhost:5173"
VENV_PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")

# Programs that are missing, or too old, are downloaded here once. Git ignores the folder.
TOOLS = ROOT / ".tools"
LOCAL_NODE = TOOLS / "node"
LOCAL_STOCKFISH = TOOLS / "stockfish" / ("stockfish.exe" if WINDOWS else "stockfish")
NODE_MINIMUM = (22, 12)
BACKEND_PYTHON = "3.12"
STOCKFISH_RELEASE = "sf_19"

# Where installers put Stockfish. A terminal that was open during the installation may not know the place yet.
STOCKFISH_PLACES = [
    "stockfish",
    "/usr/games/stockfish",
    "/usr/local/bin/stockfish",
    "/opt/homebrew/bin/stockfish",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "stockfish.exe"),
    str(LOCAL_STOCKFISH),
]
STOCKFISH_INSTALL = {"win32": "winget install Stockfish.Stockfish", "darwin": "brew install stockfish"}.get(
    sys.platform, "sudo apt install stockfish"
)
DOWNLOAD_ERRORS = (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile, subprocess.SubprocessError)


def processor():
    """x64 or arm64, the two processors that the downloads exist for."""
    machine = platform.machine().lower()
    if machine in ("amd64", "x86_64", "x64"):
        return "x64"
    if machine in ("arm64", "aarch64"):
        return "arm64"
    raise OSError(f"there is no download for this processor ({machine or 'unknown'})")


def fetch(url, path):
    """Save what a URL answers to a file, showing the progress of a large one."""
    with urllib.request.urlopen(url, timeout=60) as response, open(str(path), "wb") as file:
        total, done, shown = int(response.headers.get("Content-Length") or 0), 0, 0
        for chunk in iter(lambda: response.read(1 << 20), b""):
            file.write(chunk)
            done += len(chunk)
            if total > 20_000_000 and 100 * done // total >= shown + 25:
                shown = 100 * done // total
                print(f"  {shown}% of {total / 1e6:.0f} MB", flush=True)


def save(url, path):
    """fetch(), or else curl. Python cannot complete a certificate chain that a server sent incompletely, and
    some Pythons, such as MSYS2's, bring incomplete certificates. curl comes with Windows 10, macOS and most Linux."""
    TOOLS.mkdir(exist_ok=True)
    try:
        fetch(url, path)
    except OSError:
        if not shutil.which("curl"):
            raise
        subprocess.check_call(["curl", "-fsSL", "--retry", "3", "-o", str(path), url])


def download(url, what):
    """Download an archive and unpack it into .tools/unpacking, which is returned."""
    zipped = url.endswith(".zip")
    archive = TOOLS / ("download.zip" if zipped else "download.tar.gz")
    unpacked = TOOLS / "unpacking"
    shutil.rmtree(str(unpacked), ignore_errors=True)
    print(f"Downloading {what}. This happens once.", flush=True)
    try:
        save(url, archive)
        if zipped:
            with zipfile.ZipFile(str(archive)) as bundle:
                bundle.extractall(str(unpacked))
        else:
            with tarfile.open(str(archive)) as bundle:
                # The data filter refuses files that would land outside the folder. Older Pythons lack it.
                if hasattr(tarfile, "data_filter"):
                    bundle.extractall(str(unpacked), filter="data")
                else:
                    bundle.extractall(str(unpacked))
    finally:
        if archive.exists():
            archive.unlink()
    return unpacked


def put_in_place(source, target):
    """Move a downloaded folder to where it is used, replacing an older copy, and tidy up."""
    shutil.rmtree(str(target), ignore_errors=True)
    shutil.move(str(source), str(target))
    shutil.rmtree(str(TOOLS / "unpacking"), ignore_errors=True)


def node_version(node):
    """(major, minor) of a Node.js program, or None if it does not run."""
    try:
        output = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=60).stdout
        return tuple(int(part) for part in output.strip().lstrip("v").split(".")[:2])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def find_node():
    """Node.js 22.12 or newer: the installed one, or else a copy in .tools that is downloaded once."""
    local = LOCAL_NODE / ("node.exe" if WINDOWS else "bin/node")
    for node in (shutil.which("node"), str(local)):
        version = node_version(node) if node else None
        if version and version >= NODE_MINIMUM:
            return node

    try:
        releases = TOOLS / "node-releases.json"
        save("https://nodejs.org/dist/index.json", releases)
        release = next(entry["version"] for entry in json.loads(releases.read_text(encoding="utf-8")) if entry["lts"])
        releases.unlink()
        system = {"win32": "win", "darwin": "darwin"}.get(sys.platform, "linux")
        name = f"node-{release}-{system}-{processor()}"
        url = f"https://nodejs.org/dist/{release}/{name}." + ("zip" if WINDOWS else "tar.gz")
        put_in_place(download(url, f"Node.js {release} for the frontend") / name, LOCAL_NODE)
    except DOWNLOAD_ERRORS + (StopIteration,) as error:
        sys.exit(f"Node.js could not be downloaded ({error}). Install Node.js 22.12 or newer from https://nodejs.org")
    return str(local)


def npm_command(node):
    """npm, run by the given Node.js so that both are the same version."""
    folder = Path(node).resolve().parent
    cli = (folder if WINDOWS else folder.parent / "lib") / "node_modules" / "npm" / "bin" / "npm-cli.js"
    if cli.is_file():
        return [node, str(cli)]
    npm = shutil.which("npm")
    if not npm:
        sys.exit("npm was not found next to Node.js. Install Node.js 22.12 or newer from https://nodejs.org")
    return [npm]


def find_uv():
    """uv, which can download a Python. The installed one, or else a copy in .tools."""
    local = TOOLS / "uv" / ("uv.exe" if WINDOWS else "uv")
    if shutil.which("uv"):
        return shutil.which("uv")
    if local.is_file():
        return str(local)
    try:
        machine = {"x64": "x86_64", "arm64": "aarch64"}[processor()]
        system = {"win32": "pc-windows-msvc", "darwin": "apple-darwin"}.get(sys.platform, "unknown-linux-gnu")
        url = f"https://github.com/astral-sh/uv/releases/latest/download/uv-{machine}-{system}." + (
            "zip" if WINDOWS else "tar.gz"
        )
        unpacked = download(url, "uv, which installs Python for the backend")
        found = next(path for path in unpacked.rglob(local.name) if path.is_file())
        put_in_place(found.parent, local.parent)
    except DOWNLOAD_ERRORS + (StopIteration,) as error:
        sys.exit(f"Python could not be downloaded ({error}). Install Python 3.11 or newer from https://www.python.org")
    return str(local)


def create_venv():
    """backend/.venv, with an installed Python 3.11+ or else with one that uv downloads into .tools."""
    python = find_python()
    if python:
        subprocess.check_call(python + ["-m", "venv", str(VENV)])
        return
    print(f"No Python 3.11 or newer was found, so the backend gets its own Python {BACKEND_PYTHON}.", flush=True)
    shutil.rmtree(str(VENV), ignore_errors=True)
    subprocess.check_call(
        [find_uv(), "venv", "--seed", "--python", BACKEND_PYTHON, str(VENV)],
        # Only uv's own Python: others, such as Anaconda's, can make venvs that fail outside their environment.
        env={**os.environ, "UV_PYTHON_INSTALL_DIR": str(TOOLS / "python"), "UV_PYTHON_PREFERENCE": "only-managed"},
    )


def download_stockfish():
    """Download Stockfish into .tools and return its path, or None if that did not work."""
    try:
        if sys.platform == "darwin":
            asset = "macos-universal.tar.gz"
        else:
            system = "windows" if WINDOWS else "linux"
            asset = f"{system}-{processor().replace('x64', 'x86-64')}-universal." + ("zip" if WINDOWS else "tar.gz")
        url = f"https://github.com/official-stockfish/Stockfish/releases/download/{STOCKFISH_RELEASE}/stockfish-{asset}"
        unpacked = download(url, "Stockfish, the chess engine (about 100 MB)")
        # The archive holds the engine, which is by far its largest file, and its license.
        engine = max((path for path in unpacked.rglob("*") if path.is_file()), key=lambda path: path.stat().st_size)
        put_in_place(engine.parent, LOCAL_STOCKFISH.parent)
        (LOCAL_STOCKFISH.parent / engine.name).rename(LOCAL_STOCKFISH)
        answer = subprocess.run(
            [str(LOCAL_STOCKFISH)], input="uci\nquit\n", capture_output=True, text=True, timeout=60
        ).stdout
        if "uciok" not in answer:
            raise OSError("the downloaded engine does not run on this computer")
    except DOWNLOAD_ERRORS + (subprocess.SubprocessError,) as error:
        print(f"Stockfish could not be downloaded ({error}).", flush=True)
        shutil.rmtree(str(LOCAL_STOCKFISH.parent), ignore_errors=True)
        return None
    return str(LOCAL_STOCKFISH)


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
    return None


def install_if_changed(stamp, sources, install, also=""):
    """Run `install` only when the dependency files, or `also`, changed since the last run."""
    digest = hashlib.sha256(b"".join(path.read_bytes() for path in sources) + also.encode()).hexdigest()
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
    """Install whatever is missing. Returns Node.js and npm, as commands."""
    node = find_node()
    # npm's own scripts call `node`, and must get this one.
    os.environ["PATH"] = str(Path(node).resolve().parent) + os.pathsep + os.environ.get("PATH", "")
    npm = npm_command(node)

    env_file = ROOT / ".env"
    if not env_file.exists():
        shutil.copy(str(ROOT / ".env.example"), str(env_file))
        print("Created .env from .env.example", flush=True)

    if not VENV_PYTHON.exists():
        print("Creating backend/.venv", flush=True)
        create_venv()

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
        subprocess.check_call(npm + ["ci", "--no-fund", "--no-audit"], cwd=str(FRONTEND))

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
        # Packages with native parts are chosen for one Node.js version. Another one needs them again.
        also="node %d.%d" % node_version(node),
    )
    return node, npm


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
    node, _ = setup()
    env_file = ROOT / ".env"
    stockfish = find_stockfish(env_file) or download_stockfish()
    if not stockfish:
        print(
            f"\nStockfish is missing, so games cannot be analyzed yet. Run this again, or install it with: "
            f"{STOCKFISH_INSTALL}\nIf it is in an unusual place, set STOCKFISH_PATH in .env.",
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
        start([node, str(vite)], FRONTEND),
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
    _, npm = setup()
    backend = subprocess.call([str(VENV_PYTHON), "-m", "pytest"], cwd=str(BACKEND))
    frontend = subprocess.call(npm + ["test"], cwd=str(FRONTEND))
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
