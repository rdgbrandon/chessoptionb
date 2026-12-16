"""The language model providers against simulated servers."""

import asyncio
import json

import httpx
import httpx2
import pytest

from app.coach.providers import create_provider
from app.coach.providers.api import AnthropicProvider, GeminiProvider, OpenAIProvider
from app.coach.providers.base import Message, Original, ProviderError, Tool, ToolCall, Usage
from app.coach.providers.ollama import OllamaProvider
from app.config import Settings

TOOL = Tool("look", "Looks.", {"type": "object", "properties": {"ply": {"type": "integer"}}})
CALL = ToolCall("look", {"ply": 3}, id="call-1")
QUESTION = [Message("system", "Be kind."), Message("user", "Why?")]
AFTER_A_CALL = [*QUESTION, Message("assistant", "", tool_calls=(CALL,)), Message("tool", '{"ok": 1}', result_of=CALL)]


def collect(provider, messages=QUESTION, tools=(TOOL,), may_call=True) -> list:
    async def run():
        return [part async for part in provider.chat(messages, tools, may_call)]

    return asyncio.run(run())


class Server:
    """Answers every request the same way and remembers the last one."""

    def __init__(self, status: int, body: str, library=httpx):
        self._status, self._body, self._library = status, body, library
        self.request: dict = {}

    def __call__(self, request):
        self.request = json.loads(request.content)
        kind = "text/event-stream" if self._body.startswith(("data:", "event:")) else "application/json"
        return self._library.Response(self._status, text=self._body, headers={"content-type": kind})


# Ollama


def ollama(handler) -> OllamaProvider:
    return OllamaProvider("http://ollama:11434/", "qwen", httpx.MockTransport(handler))


def lines(*chunks: dict) -> str:
    return "\n".join(json.dumps(chunk) for chunk in chunks)


def test_ollama_streams_text_tool_calls_and_usage():
    server = Server(
        200,
        lines(
            {"message": {"content": "Be"}},
            {"message": {"content": "cause.", "tool_calls": [{"function": {"name": "look", "arguments": {"ply": 3}}}]}},
            {"message": {"content": ""}, "done": True, "prompt_eval_count": 50, "eval_count": 7},
        ),
    )

    assert collect(ollama(server)) == ["Be", "cause.", ToolCall("look", {"ply": 3}), Usage(50, 7)]
    assert server.request["model"] == "qwen"
    assert server.request["think"] is False
    assert server.request["tools"][0]["function"]["name"] == "look"


def test_ollama_gets_tool_results_back():
    server = Server(200, lines({"message": {"content": "Ok."}, "done": True}))

    collect(ollama(server), AFTER_A_CALL, may_call=False)

    assert server.request["messages"][2]["tool_calls"] == [{"function": {"name": "look", "arguments": {"ply": 3}}}]
    assert server.request["messages"][3] == {"role": "tool", "content": '{"ok": 1}', "tool_name": "look"}
    assert "tools" not in server.request


def refuse(request):
    raise httpx.ConnectError("refused")


def time_out(request):
    raise httpx.ReadTimeout("slow")


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (refuse, "Ollama is not running at http://ollama:11434"),
        (time_out, "took too long"),
        (Server(404, '{"error": "model not found"}'), "run “ollama pull qwen”"),
        (Server(500, '{"error": "out of memory"}'), "out of memory"),
        (Server(200, lines({"error": "the runner crashed"})), "the runner crashed"),
    ],
)
def test_ollama_problems_are_explained(handler, message):
    with pytest.raises(ProviderError, match=message.replace("(", r"\(")):
        collect(ollama(handler))


# Anthropic


def anthropic(handler, key="key") -> AnthropicProvider:
    return AnthropicProvider(key, "", httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))


def anthropic_events(*blocks: dict, stop_reason: str) -> str:
    events = [
        {
            "type": "message_start",
            "message": {
                "id": "m", "type": "message", "role": "assistant", "model": "claude", "content": [],
                "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 50, "output_tokens": 1},
            },
        }
    ]
    for index, block in enumerate(blocks):
        if block["type"] == "text":
            start, delta = {"type": "text", "text": ""}, {"type": "text_delta", "text": block["text"]}
        else:
            start = block | {"input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
        events += [
            {"type": "content_block_start", "index": index, "content_block": start},
            {"type": "content_block_delta", "index": index, "delta": delta},
            {"type": "content_block_stop", "index": index},
        ]
    events += [
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 7},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)


def test_anthropic_streams_text_tool_calls_and_usage():
    call = {"type": "tool_use", "id": "call-1", "name": "look", "input": {"ply": 3}}
    server = Server(200, anthropic_events({"type": "text", "text": "Wait."}, call, stop_reason="tool_use"), httpx2)

    text, tool_call, original, usage = collect(anthropic(server))

    assert (text, tool_call, usage) == ("Wait.", CALL, Usage(50, 7))
    assert isinstance(original, Original) and [block.type for block in original.content] == ["text", "tool_use"]
    assert server.request["model"] == "claude-opus-5-5"
    assert server.request["system"] == "Be kind."
    assert server.request["messages"] == [{"role": "user", "content": "Why?"}]
    assert server.request["tool_choice"] == {"type": "auto"}


def test_anthropic_gets_its_own_turn_and_the_tool_results_back():
    server = Server(200, anthropic_events({"type": "text", "text": "Ok."}, stop_reason="end_turn"), httpx2)
    other = ToolCall("look", {"ply": 4}, id="call-2")
    blocks = [{"type": "tool_use", "id": call.id, "name": "look", "input": call.args} for call in (CALL, other)]
    messages = [
        *QUESTION,
        Message("assistant", "", tool_calls=(CALL, other), original=blocks),
        Message("tool", "3", result_of=CALL),
        Message("tool", "4", result_of=other),
    ]

    collect(anthropic(server), messages, may_call=False)

    _, turn, results = server.request["messages"]
    assert turn == {"role": "assistant", "content": blocks}
    assert [(block["tool_use_id"], block["content"]) for block in results["content"]] == [("call-1", "3"), ("call-2", "4")]
    assert server.request["tools"], "a conversation that used tools has to keep naming them"
    assert server.request["tool_choice"] == {"type": "none"}


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (401, '{"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}', "did not accept"),
        (400, '{"type": "error", "error": {"type": "invalid_request_error", "message": "no credit"}}', "no credit"),
        (200, anthropic_events(stop_reason="refusal"), "declined"),
    ],
)
def test_anthropic_problems_are_explained(status, body, message):
    with pytest.raises(ProviderError, match=message):
        collect(anthropic(Server(status, body, httpx2)))


# OpenAI


def openai(handler, key="key", model="gpt") -> OpenAIProvider:
    return OpenAIProvider(key, model, httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def openai_chunks(*deltas: dict) -> str:
    base = {"id": "c", "object": "chat.completion.chunk", "created": 0, "model": "gpt"}
    chunks = [base | {"choices": [{"index": 0, "delta": delta, "finish_reason": None}]} for delta in deltas]
    usage = {"prompt_tokens": 50, "completion_tokens": 7, "total_tokens": 57}
    chunks.append(base | {"choices": [], "usage": usage})
    return "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"


def test_openai_puts_tool_calls_together():
    def piece(**function) -> dict:
        return {"tool_calls": [{"index": 0, "function": function}]}

    first = piece(name="look", arguments="")
    first["tool_calls"][0] |= {"id": "call-1", "type": "function"}
    server = Server(200, openai_chunks({"content": "Wait."}, first, piece(arguments='{"pl'), piece(arguments='y": 3}')))

    assert collect(openai(server)) == ["Wait.", Usage(50, 7), CALL]
    assert server.request["tool_choice"] == "auto"


def test_openai_gets_tool_results_back():
    server = Server(200, openai_chunks({"content": "Ok."}))

    collect(openai(server), AFTER_A_CALL, may_call=False)

    _, _, turn, result = server.request["messages"]
    assert turn["tool_calls"][0]["function"] == {"name": "look", "arguments": '{"ply": 3}'}
    assert result == {"role": "tool", "content": '{"ok": 1}', "tool_call_id": "call-1"}
    assert server.request["tool_choice"] == "none"


def test_openai_returns_a_signed_tool_call_unchanged():
    signature = {"google": {"thought_signature": "abc"}}
    function = {"name": "look", "arguments": '{"ply": 3}'}
    signed = {"id": "call-1", "type": "function", "function": function, "extra_content": signature}
    server = Server(200, openai_chunks({"tool_calls": [{"index": 0, **signed}]}))

    *_, original = collect(openai(server))
    assert original == Original([signed])

    question, _, result = AFTER_A_CALL[-3:]
    turn = Message("assistant", "", tool_calls=(CALL,), original=original.content)
    collect(openai(server), [question, turn, result])
    assert server.request["messages"][1]["tool_calls"] == [signed]


def test_openai_problems_are_explained():
    with pytest.raises(ProviderError, match="OpenAI did not accept the API key"):
        collect(openai(Server(401, '{"error": {"message": "bad key"}}')))
    with pytest.raises(ProviderError, match="no OpenAI key yet"):
        collect(openai(Server(200, ""), key=""))


def test_openai_has_a_default_model_that_may_use_tools():
    server = Server(200, openai_chunks({"content": "Ok."}))
    collect(openai(server, model=""))
    assert (server.request["model"], server.request["reasoning_effort"]) == ("gpt-6-luna", "none")

    collect(openai(server, model="gpt-4.1"))
    assert "reasoning_effort" not in server.request, "older models do not know this setting"


def test_gemini_works_like_openai_at_its_own_address():
    addresses = []

    def google(request: httpx.Request) -> httpx.Response:
        addresses.append(str(request.url))
        return server(request)

    def gemini(key="key") -> GeminiProvider:
        return GeminiProvider(key, "", httpx.AsyncClient(transport=httpx.MockTransport(google)))

    server = Server(200, openai_chunks({"content": "Ok."}))
    assert collect(gemini()) == ["Ok.", Usage(50, 7)]
    assert addresses == ["https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"]
    assert server.request["model"] == "gemini-3.5-flash-lite"

    with pytest.raises(ProviderError, match="no Google Gemini key yet"):
        collect(gemini(key=""))
    # Recorded from the real service: Google wraps its errors in a list, and a wrong key is only a "bad request".
    for reason in ("Please pass a valid API key", "Invalid Auth key."):
        server = Server(400, json.dumps([{"error": {"code": 400, "message": reason, "status": "INVALID_ARGUMENT"}}]))
        with pytest.raises(ProviderError, match="Google Gemini did not accept the API key"):
            collect(gemini())
    server = Server(400, json.dumps([{"error": {"code": 400, "message": "Too long."}}]))
    with pytest.raises(ProviderError, match="reported a problem: Too long."):
        collect(gemini())


@pytest.mark.parametrize(
    ("settings", "kind"),
    [
        ({}, GeminiProvider),
        ({"llm_provider": "ollama"}, OllamaProvider),
        ({"api_vendor": "anthropic", "anthropic_api_key": "key"}, AnthropicProvider),
        ({"llm_provider": "api", "api_vendor": "openai"}, OpenAIProvider),
        ({"llm_provider": "api", "api_vendor": "gemini"}, GeminiProvider),
    ],
)
def test_settings_choose_the_provider(settings, kind):
    provider = create_provider(Settings(_env_file=None, **settings))
    assert isinstance(provider, kind)
    has_key = any(name.endswith("_key") for name in settings)
    assert provider.is_ready == (has_key or kind is OllamaProvider)


def test_ollama_can_be_held_to_a_schema():
    server = Server(200, lines({"message": {"content": "{}"}, "done": True}))
    schema = {"type": "object"}

    async def run():
        return [part async for part in ollama(server).chat(QUESTION, schema=schema)]

    asyncio.run(run())
    assert server.request["format"] == schema
    collect(ollama(server))
    assert "format" not in server.request
