"""What the coach needs from a language model, whoever runs it."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Literal


class ProviderError(Exception):
    """The model could not answer. The message can be shown to the user."""


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict
    id: str = ""


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    # For role "tool": the call this is the result of.
    result_of: ToolCall | None = None
    # The provider's own form of an assistant turn that called tools.
    original: object = None


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    # JSON schema of the arguments.
    parameters: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass(frozen=True)
class Original:
    """An assistant turn exactly as the provider wants it back together with the tool results."""

    content: object


Part = str | ToolCall | Usage | Original


class Provider(ABC):
    name: str
    model: str
    # False as long as there is no API key.
    is_ready: bool = True

    @abstractmethod
    def chat(
        self,
        messages: Sequence[Message],
        tools: Sequence[Tool] = (),
        may_call: bool = True,
        schema: dict | None = None,
    ) -> AsyncIterator[Part]:
        """Stream one answer: pieces of text, tool calls, and the token usage at the end.

        Without `may_call`, the model has to answer in text even though the conversation used `tools`.
        `schema` asks for a JSON object of that form. Not every provider can guarantee it, so check the answer.
        """
