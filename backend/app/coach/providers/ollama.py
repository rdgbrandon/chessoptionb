"""A local model served by Ollama."""

import json
from collections.abc import AsyncIterator, Sequence

import httpx

from app.coach.providers.base import Message, Part, Provider, ProviderError, Tool, ToolCall, Usage

OPTIONS = {
    # Low, because the coach reports facts; not zero, so that a second attempt can differ.
    "temperature": 0.3,
    # Room for the rules, a game summary's facts and a few chat turns.
    "num_ctx": 8192,
    "num_predict": 700,
}
# For a JSON object, which is something made up and not a report.
CREATIVE = {"temperature": 0.9, "num_predict": 1200}
# Loading the model takes seconds, so keep it in memory between questions.
KEEP_ALIVE = "30m"
# The first answer can wait for the model to load from disk.
TIMEOUT = httpx.Timeout(10, read=180)


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, url: str, model: str, transport: httpx.AsyncBaseTransport | None = None):
        self.model = model
        self._url = url.rstrip("/")
        self._transport = transport

    async def chat(
        self,
        messages: Sequence[Message],
        tools: Sequence[Tool] = (),
        may_call: bool = True,
        schema: dict | None = None,
    ) -> AsyncIterator[Part]:
        request = {
            "model": self.model,
            "messages": [_to_ollama(message) for message in messages],
            "stream": True,
            # Thinking models would spend most of the wait on text nobody sees.
            "think": False,
            "keep_alive": KEEP_ALIVE,
            "options": OPTIONS,
        }
        if schema:
            request |= {"format": schema, "options": OPTIONS | CREATIVE}
        if tools and may_call:
            request["tools"] = [
                {
                    "type": "function",
                    "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters},
                }
                for tool in tools
            ]
        try:
            async with (
                httpx.AsyncClient(timeout=TIMEOUT, transport=self._transport) as http,
                http.stream("POST", f"{self._url}/api/chat", json=request) as response,
            ):
                if response.status_code != 200:
                    raise self._failure(response.status_code, (await response.aread()).decode(errors="replace"))
                async for line in response.aiter_lines():
                    if line:
                        for part in self._parse(json.loads(line)):
                            yield part
        except httpx.ConnectError as error:
            raise ProviderError(f"Ollama is not running at {self._url}. Start it, then try again.") from error
        except httpx.TimeoutException as error:
            raise ProviderError("The local model took too long to answer. Try again.") from error
        except httpx.TransportError as error:
            raise ProviderError("The connection to Ollama broke off. Try again.") from error

    def _parse(self, chunk: dict) -> list[Part]:
        if "error" in chunk:
            raise ProviderError(f"Ollama reported a problem: {chunk['error']}")
        message = chunk.get("message", {})
        parts: list[Part] = []
        if message.get("content"):
            parts.append(message["content"])
        for call in message.get("tool_calls") or []:
            parts.append(ToolCall(call["function"]["name"], call["function"].get("arguments") or {}))
        if chunk.get("done"):
            parts.append(Usage(chunk.get("prompt_eval_count", 0), chunk.get("eval_count", 0)))
        return parts

    def _failure(self, status: int, body: str) -> ProviderError:
        if status == 404:
            return ProviderError(
                f"The model “{self.model}” is not downloaded yet. If you have just started the app for the first time, "
                f"wait until the download is finished. Otherwise, run “ollama pull {self.model}”, then try again."
            )
        try:
            body = json.loads(body)["error"]
        except (ValueError, KeyError, TypeError):
            pass
        return ProviderError(f"Ollama reported a problem: {body[:200]}")


def _to_ollama(message: Message) -> dict:
    result: dict = {"role": message.role, "content": message.content}
    if message.tool_calls:
        result["tool_calls"] = [
            {"function": {"name": call.name, "arguments": call.args}} for call in message.tool_calls
        ]
    if message.result_of:
        result["tool_name"] = message.result_of.name
    return result
