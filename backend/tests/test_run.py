"""The start script: finding Stockfish and downloading the coach's language model."""

import importlib.util
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run.py"
if not SCRIPT.exists():
    pytest.skip("The Docker image has no start script.", allow_module_level=True)

spec = importlib.util.spec_from_file_location("run_script", SCRIPT)
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    for name in ("STOCKFISH_PATH", "LLM_PROVIDER", "OLLAMA_URL", "OLLAMA_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path / ".env"


@pytest.fixture
def ollama(env_file):
    """A stand-in for Ollama that has one model and records what it is asked to download."""

    class Handler(BaseHTTPRequestHandler):
        pulled = []
        answer = [{"status": "pulling", "total": 2_500_000_000, "completed": 1_250_000_000}, {"status": "success"}]

        def do_GET(self):
            self.reply(json.dumps({"models": [{"name": "small:4b"}, {"name": "mine:latest"}]}))

        def do_POST(self):
            self.pulled.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"])
            self.reply("\n".join(map(json.dumps, self.answer)))

        def reply(self, text):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(text.encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Handler.settings = f"LLM_PROVIDER=ollama\nOLLAMA_URL=http://127.0.0.1:{server.server_port}/\n"
    yield Handler
    server.shutdown()
    server.server_close()


def program(path):
    path.write_text("")
    path.chmod(0o755)
    return str(path)


def test_the_configured_stockfish_comes_first(env_file, tmp_path, monkeypatch):
    mine, other = program(tmp_path / "mine.exe"), program(tmp_path / "other.exe")
    monkeypatch.setattr(run, "STOCKFISH_PLACES", [other])
    env_file.write_text(f"STOCKFISH_PATH={mine}  # my own\n")
    assert run.find_stockfish(env_file) == mine


def test_an_installed_stockfish_replaces_a_wrong_path(env_file, tmp_path, monkeypatch):
    other = program(tmp_path / "other.exe")
    monkeypatch.setattr(run, "STOCKFISH_PLACES", [str(tmp_path / "nothing"), other])
    env_file.write_text("STOCKFISH_PATH=/nowhere/stockfish\n")
    assert run.find_stockfish(env_file) == other

    monkeypatch.setattr(run, "STOCKFISH_PLACES", [])
    assert run.find_stockfish(env_file) is None


def test_a_missing_model_is_downloaded(env_file, ollama, capsys):
    env_file.write_text(ollama.settings + "OLLAMA_MODEL=large:9b\n")
    run.prepare_model(env_file)
    assert ollama.pulled == ["large:9b"]
    assert "50% of 2.5 GB" in capsys.readouterr().out


@pytest.mark.parametrize("model", ["small:4b", "mine"])
def test_a_model_that_is_there_is_not_downloaded_again(env_file, ollama, model):
    env_file.write_text(ollama.settings + f"OLLAMA_MODEL={model}\n")
    run.prepare_model(env_file)
    assert ollama.pulled == []


@pytest.mark.parametrize("provider", ["=api", "="])
def test_a_hosted_model_needs_no_ollama(env_file, ollama, capsys, provider):
    env_file.write_text(ollama.settings.replace("=ollama", provider) + "OLLAMA_MODEL=large:9b\n")
    run.prepare_model(env_file)
    assert ollama.pulled == [] and capsys.readouterr().out == ""


@pytest.mark.parametrize("has_key", [True, False])
def test_the_browser_opens_if_the_coach_needs_a_key(monkeypatch, has_key):
    answers = [OSError("not up yet"), io.BytesIO(json.dumps({"language_model": {"is_ready": has_key}}).encode())]

    def answer(*_, **__):
        result = answers.pop(0)
        if isinstance(result, OSError):
            raise result
        return result

    opened = []
    monkeypatch.setattr(run.urllib.request, "urlopen", answer)
    monkeypatch.setattr(run.time, "sleep", lambda _: None)
    monkeypatch.setattr(run.webbrowser, "open", opened.append)
    run.ask_for_key()
    assert opened == ([] if has_key else ["http://localhost:5173"])


def test_the_app_starts_without_the_model(env_file, ollama, capsys):
    ollama.answer = [{"error": "no such model"}]
    env_file.write_text(ollama.settings + "OLLAMA_MODEL=wrong\n")
    run.prepare_model(env_file)
    assert "no such model" in capsys.readouterr().out

    env_file.write_text("LLM_PROVIDER=ollama\nOLLAMA_URL=http://127.0.0.1:9\n")
    run.prepare_model(env_file)
    assert "ollama.com/download" in capsys.readouterr().out
