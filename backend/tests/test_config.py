from pathlib import Path

from app.config import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def test_env_example_loads_and_matches_defaults(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)

    assert Settings(_env_file=ENV_EXAMPLE) == Settings(_env_file=None)


def test_env_example_documents_every_setting():
    documented = {
        line.split("=", 1)[0].lower()
        for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.startswith("#")
    }

    assert documented == set(Settings.model_fields)


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("ENGINE_POOL_SIZE", "4")

    assert Settings(_env_file=None).engine_pool_size == 4
