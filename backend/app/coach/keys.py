"""An API key that the user enters in the browser. It is tried out, kept in a file on this computer and used at once."""

import asyncio
import re
from pathlib import Path
from urllib.parse import urlsplit

from app.coach.prompts import CHECK_KEY_V1
from app.coach.providers import create_provider
from app.coach.providers.base import Message, Provider
from app.config import Settings, Vendor

# Anything else, such as a line break, could also change other settings in the file.
KEY = re.compile(r"[A-Za-z0-9._-]{10,500}")
THIS_COMPUTER = {"localhost", "127.0.0.1", "::1"}


def is_from_this_computer(origin: str | None) -> bool:
    """Whether the page that sends the request was opened on this computer. Browsers name the page in `Origin`."""
    return urlsplit(origin or "").hostname in THIS_COMPUTER


def looks_like_a_key(key: str) -> bool:
    return KEY.fullmatch(key) is not None


def with_key(settings: Settings, vendor: Vendor, key: str) -> tuple[Settings, dict[str, str]]:
    """The settings with the new key, and the changes as lines for the file."""
    changes = {"llm_provider": "api", "api_vendor": vendor, f"{vendor}_api_key": key}
    if vendor != settings.api_vendor:
        changes["api_model"] = ""  # A model that was chosen before belongs to the other vendor.
    return settings.model_copy(update=changes), {name.upper(): value for name, value in changes.items()}


async def try_out(settings: Settings) -> Provider:
    """The language model for these settings, after one short question to it. Raises ProviderError if it fails."""
    # Loading a vendor's library takes seconds.
    provider = await asyncio.to_thread(create_provider, settings)
    async for _ in provider.chat([Message("system", CHECK_KEY_V1), Message("user", "OK?")]):
        pass
    return provider


def save(file: Path, values: dict[str, str]) -> None:
    """Write the values into a file like .env, and leave its other lines as they are."""
    lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
    for name, value in values.items():
        places = [index for index, line in enumerate(lines) if line.partition("=")[0].strip() == name]
        # The last line with a name counts, so it must be the only one.
        for index in reversed(places[1:]):
            del lines[index]
        if places:
            lines[places[0]] = f"{name}={value}"
        else:
            lines.append(f"{name}={value}")
    file.touch(mode=0o600)  # Nobody else on this computer needs to read a new file.
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
