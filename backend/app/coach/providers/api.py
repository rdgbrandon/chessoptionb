"""Hosted models: Anthropic or OpenAI, through their official SDKs."""

import json
from collections.abc import AsyncIterator, Sequence

import anthropic
import openai

from app.coach.providers.base import Message, Original, Part, Provider, ProviderError, Tool, ToolCall, Usage

ANTHROPIC_DEFAULT_MODEL = "claude-opus-5-5"
# Answers are short; the rest is room for the model to think.
MAX_TOKENS = 8000


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, http_client: object = None):
        self.model = model or ANTHROPIC_DEFAULT_MODEL
        # Without a key, the SDK looks for other credentials, such as an `ant auth login` profile.
        self._client = anthropic.AsyncAnthropic(api_key=api_key or None, http_client=http_client)

    async def chat(
        self,
        messages: Sequence[Message],
        tools: Sequence[Tool] = (),
        may_call: bool = True,
        schema: dict | None = None,
    ) -> AsyncIterator[Part]:
        request: dict = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": "\n\n".join(message.content for message in messages if message.role == "system"),
            "messages": _to_anthropic(messages),
        }
        if tools:
            request["tools"] = [
                {"name": tool.name, "description": tool.description, "input_schema": tool.parameters} for tool in tools
            ]
            # A conversation that used tools has to keep naming them.
            request["tool_choice"] = {"type": "auto" if may_call else "none"}
        try:
            async with self._client.messages.stream(**request) as stream:
                async for text in stream.text_stream:
                    yield text
                final = await stream.get_final_message()
        except anthropic.AuthenticationError as error:
            raise ProviderError("Anthropic did not accept the API key. Check ANTHROPIC_API_KEY in .env.") from error
        except anthropic.RateLimitError as error:
            raise ProviderError("The Anthropic rate limit is reached. Wait a moment, then try again.") from error
        except anthropic.APIStatusError as error:
            raise ProviderError(f"Anthropic reported a problem: {error.message}") from error
        except anthropic.APIConnectionError as error:
            raise ProviderError("Anthropic could not be reached. Check the internet connection.") from error
        except (anthropic.AnthropicError, TypeError) as error:  # no credentials at all
            raise ProviderError("No Anthropic credentials were found. Set ANTHROPIC_API_KEY in .env.") from error

        if final.stop_reason == "refusal":
            raise ProviderError("The model declined to answer this question.")
        for block in final.content:
            if block.type == "tool_use":
                yield ToolCall(block.name, dict(block.input), block.id)
        yield Original(final.content)
        yield Usage(final.usage.input_tokens, final.usage.output_tokens)


def _to_anthropic(messages: Sequence[Message]) -> list[dict]:
    result: list[dict] = []
    for message in messages:
        if message.role == "system":
            continue
        if message.result_of:
            block = {"type": "tool_result", "tool_use_id": message.result_of.id, "content": message.content}
            # The results of parallel calls belong in one turn.
            if result and result[-1]["role"] == "user" and isinstance(result[-1]["content"], list):
                result[-1]["content"].append(block)
            else:
                result.append({"role": "user", "content": [block]})
        else:
            result.append({"role": message.role, "content": message.original or message.content})
    return result


class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, api_key: str, model: str, http_client: object = None):
        self.model = model
        self._api_key = api_key
        self._http_client = http_client

    async def chat(
        self,
        messages: Sequence[Message],
        tools: Sequence[Tool] = (),
        may_call: bool = True,
        schema: dict | None = None,
    ) -> AsyncIterator[Part]:
        if not self._api_key or not self.model:
            raise ProviderError("Set OPENAI_API_KEY and API_MODEL in .env to use OpenAI.")
        request: dict = {
            "model": self.model,
            "max_completion_tokens": MAX_TOKENS,
            "messages": [_to_openai(message) for message in messages],
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            request["tools"] = [
                {
                    "type": "function",
                    "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters},
                }
                for tool in tools
            ]
            request["tool_choice"] = "auto" if may_call else "none"
        # Tool calls arrive in pieces, keyed by their position.
        calls: dict[int, dict[str, str]] = {}
        extras: dict[int, dict] = {}
        try:
            async with openai.AsyncOpenAI(api_key=self._api_key, http_client=self._http_client) as client:
                async for chunk in await client.chat.completions.create(**request):
                    if chunk.usage:
                        yield Usage(chunk.usage.prompt_tokens, chunk.usage.completion_tokens)
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if delta.content:
                        yield delta.content
                    for piece in delta.tool_calls or []:
                        call = calls.setdefault(piece.index, {"id": "", "name": "", "args": ""})
                        extras.setdefault(piece.index, {}).update(piece.model_extra or {})
                        call["id"] += piece.id or ""
                        call["name"] += piece.function.name or ""
                        call["args"] += piece.function.arguments or ""
        except openai.AuthenticationError as error:
            raise ProviderError("OpenAI did not accept the API key. Check OPENAI_API_KEY in .env.") from error
        except openai.RateLimitError as error:
            raise ProviderError("The OpenAI rate limit or quota is reached. Try again later.") from error
        except openai.APIStatusError as error:
            raise ProviderError(f"OpenAI reported a problem: {error.message}") from error
        except openai.APIConnectionError as error:
            raise ProviderError("OpenAI could not be reached. Check the internet connection.") from error
        for call in calls.values():
            yield ToolCall(call["name"], _arguments(call["args"]), call["id"])
        if any(extras.values()):
            # Gemini signs its tool calls and wants them back unchanged.
            yield Original([
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {"name": call["name"], "arguments": call["args"] or "{}"},
                    **extras[index],
                }
                for index, call in calls.items()
            ])


def _arguments(text: str) -> dict:
    try:
        arguments = json.loads(text or "{}")
    except ValueError:
        return {}  # The tool answers that an argument is missing, and the model can try again.
    return arguments if isinstance(arguments, dict) else {}


def _to_openai(message: Message) -> dict:
    result: dict = {"role": message.role, "content": message.content}
    if message.tool_calls:
        result["tool_calls"] = message.original or [
            {"id": call.id, "type": "function", "function": {"name": call.name, "arguments": json.dumps(call.args)}}
            for call in message.tool_calls
        ]
    if message.result_of:
        result["tool_call_id"] = message.result_of.id
    return result
