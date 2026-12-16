"""Entering an API key in the browser."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.coach import keys
from app.coach.providers.base import Provider, ProviderError
from app.config import Settings
from app.main import create_app

HERE = {"origin": "http://localhost:5173"}
KEY = "AQ.Ab8-the_key"


class Vendor(Provider):
    """Accepts one key."""

    def __init__(self, settings: Settings):
        self.name, self.model = settings.api_vendor, settings.api_model or "default"
        self._key = getattr(settings, f"{settings.api_vendor}_api_key")
        self.is_ready = bool(self._key)

    async def chat(self, messages, tools=(), may_call=True, schema=None):
        if self._key != KEY:
            raise ProviderError("The key is wrong.")
        yield "OK"


@pytest.fixture
def key_file(tmp_path):
    return tmp_path / ".env"


@pytest.fixture
def start(chesscom, tmp_path, key_file, monkeypatch):
    monkeypatch.setattr("app.main.create_provider", Vendor)
    monkeypatch.setattr(keys, "create_provider", Vendor)
    clients = []

    def start(**settings) -> TestClient:
        settings = {"key_file": str(key_file), **settings}
        client = TestClient(
            create_app(
                Settings(_env_file=None, database_path=str(tmp_path / "test.db"), **settings), httpx.MockTransport(chesscom)
            )
        )
        client.__enter__()
        clients.append(client)
        return client

    yield start
    for client in clients:
        client.__exit__(None, None, None)


def enter(client, vendor="gemini", key=KEY, headers=HERE) -> httpx.Response:
    return client.put("/api/api-key", json={"vendor": vendor, "key": key}, headers=headers)


def model_of(client) -> dict:
    return client.get("/api/features").json()["language_model"]


def test_a_key_works_at_once_and_is_kept(start, key_file):
    key_file.write_text("# Mine\nPROFILE_GAMES=20\nGEMINI_API_KEY=old\nOLLAMA_MODEL=qwen\nGEMINI_API_KEY=older\n")
    client = start()
    assert client.get("/api/features").json()["accepts_key"]
    assert not model_of(client)["is_ready"]

    answer = enter(client, key=f"  {KEY}\n")

    assert answer.json() == model_of(client) == {"provider": "gemini", "model": "default", "is_ready": True}
    assert client.app.state.coach._provider is client.app.state.roster._provider is client.app.state.llm
    assert key_file.read_text().splitlines() == [
        "# Mine",
        "PROFILE_GAMES=20",
        f"GEMINI_API_KEY={KEY}",
        "OLLAMA_MODEL=qwen",
        "LLM_PROVIDER=api",
        "API_VENDOR=gemini",
    ]
    assert Settings(_env_file=key_file).gemini_api_key == KEY


def test_the_local_model_can_be_exchanged_for_a_key(start, key_file):
    client = start(llm_provider="ollama", api_model="gemini-pro")
    assert enter(client, "anthropic").status_code == 200

    assert model_of(client) == {"provider": "anthropic", "model": "default", "is_ready": True}
    settings = Settings(_env_file=key_file)
    assert (settings.llm_provider, settings.api_vendor, settings.api_model) == ("api", "anthropic", "")


def test_a_chosen_model_stays_with_its_vendor(start):
    client = start(api_model="gemini-pro")
    enter(client)
    assert model_of(client)["model"] == "gemini-pro"


def test_a_wrong_key_changes_nothing(start, key_file):
    client = start()
    answer = enter(client, key="AQ.another-key")

    assert (answer.status_code, answer.json()["detail"]) == (422, "The key is wrong.")
    assert not model_of(client)["is_ready"] and not key_file.exists()


@pytest.mark.parametrize("key", ["", "short", f"{KEY}\nDATABASE_URL=evil", f"GEMINI_API_KEY={KEY}", f"{KEY} # mine"])
def test_only_a_key_can_be_entered(start, key_file, key):
    answer = enter(start(), key=key)
    assert answer.status_code == 422 and "does not look like an API key" in answer.json()["detail"]
    assert not key_file.exists()


@pytest.mark.parametrize(
    "origin", [None, "null", "https://example.com", "http://localhost.example.com:5173", "http://192.168.0.5:5173"]
)
def test_no_other_page_can_enter_a_key(start, key_file, origin):
    answer = enter(start(), headers={"origin": origin} if origin else {})
    assert answer.status_code == 403 and not key_file.exists()


def test_a_public_site_accepts_no_key(start):
    client = start(key_file="")
    assert not client.get("/api/features").json()["accepts_key"]
    assert enter(client).status_code == 403


def test_a_key_that_cannot_be_saved_is_not_used(start, tmp_path):
    client = start(key_file=str(tmp_path / "missing" / ".env"))
    answer = enter(client)
    assert answer.status_code == 500 and "could not be saved" in answer.json()["detail"]
    assert KEY not in answer.text and not model_of(client)["is_ready"]


def test_the_entered_key_wins_over_the_environment(key_file, monkeypatch):
    """Docker hands the project's .env over as environment variables."""
    for name, value in {"KEY_FILE": str(key_file), "API_VENDOR": "openai", "API_MODEL": "gpt", "PROFILE_GAMES": "7"}.items():
        monkeypatch.setenv(name, value)
    assert config.get_settings.__wrapped__().api_vendor == "openai", "nothing has been entered yet"

    keys.save(key_file, {"API_VENDOR": "gemini", "GEMINI_API_KEY": KEY, "API_MODEL": ""})
    settings = config.get_settings.__wrapped__()
    assert (settings.api_vendor, settings.gemini_api_key, settings.api_model) == ("gemini", KEY, "")
    assert settings.profile_games == 7


def test_the_start_script_keeps_the_usual_order(monkeypatch, key_file):
    """Without Docker, the key is in .env itself, and a variable from the terminal still comes first."""
    key_file.write_text("API_VENDOR=gemini\n")
    monkeypatch.setattr(config, "ENV_FILE", key_file)
    monkeypatch.setenv("KEY_FILE", str(key_file))
    monkeypatch.setenv("API_VENDOR", "openai")
    assert config.get_settings.__wrapped__().api_vendor == "openai"
