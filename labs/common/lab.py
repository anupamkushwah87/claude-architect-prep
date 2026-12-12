"""Shared helpers for every lab and project.

Two modes, same code path:

* **Online** (default when credentials exist): a real `anthropic.Anthropic()` client.
  Credentials: run `ant auth login` once, or set ANTHROPIC_API_KEY.
* **Offline** (`--offline` flag or LAB_OFFLINE=1): a scripted `FakeClient` whose
  `messages.create()` / `messages.parse()` return genuine SDK objects
  (`anthropic.types.Message`, `ParsedMessage`) built from a script you supply. Offline runs
  are deterministic, free, and let you test the *control flow* of your code: loops, gates,
  retries, error handling. They do NOT test model quality — run online for that.
"""
from __future__ import annotations

import itertools
import json
import os
import sys
from typing import Any, Callable

import anthropic
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage
from anthropic.types.parsed_message import ParsedMessage, ParsedTextBlock

MODEL = os.environ.get("LAB_MODEL", "claude-opus-5-5")
for _stream in (sys.stdout, sys.stderr):           # Windows consoles/pipes may not be UTF-8
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")
_ids = itertools.count(1)


def offline_requested(argv: list[str] | None = None) -> bool:
    argv = sys.argv if argv is None else argv
    return "--offline" in argv or os.environ.get("LAB_OFFLINE") == "1"


# ---------- building genuine SDK response objects ----------

def text(t: str) -> dict:
    return {"type": "text", "text": t}


def tool_call(name: str, **inp: Any) -> dict:
    return {"type": "tool_use", "name": name, "input": inp}


def make_message(blocks: list[dict], stop_reason: str | None = None) -> Message:
    content = []
    for b in blocks:
        if b["type"] == "text":
            content.append(TextBlock(type="text", text=b["text"], citations=None))
        else:
            content.append(ToolUseBlock(type="tool_use", id=f"toolu_fake_{next(_ids):04d}",
                                        name=b["name"], input=b["input"]))
    if stop_reason is None:
        stop_reason = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    words = sum(len(json.dumps(b)) for b in blocks) // 4
    return Message(id=f"msg_fake_{next(_ids):04d}", type="message", role="assistant", model=MODEL,
                   content=content, stop_reason=stop_reason, stop_sequence=None,
                   usage=Usage(input_tokens=0, output_tokens=max(1, words)))


# ---------- the fake client ----------

Script = Callable[[dict], Any]


class _FakeMessages:
    def __init__(self, script: Script, log: list):
        self._script, self.calls = script, log

    def create(self, **kwargs) -> Message:
        self.calls.append(kwargs)
        out = self._script(kwargs)
        if isinstance(out, Message):
            return out
        blocks, stop = (out if isinstance(out, tuple) else (out, None))
        return make_message(blocks, stop)

    def parse(self, *, output_format, **kwargs) -> ParsedMessage:
        """The script returns a dict (validated into `output_format`) or (dict, stop_reason)."""
        self.calls.append({**kwargs, "output_format": output_format.__name__})
        out = self._script({**kwargs, "output_format": output_format})
        data, stop = (out if isinstance(out, tuple) else (out, "end_turn"))
        raw = json.dumps(data)
        parsed = output_format.model_validate(data) if stop == "end_turn" else None
        block = ParsedTextBlock[output_format](type="text", text=raw, parsed_output=parsed, citations=None)
        return ParsedMessage[output_format](id=f"msg_fake_{next(_ids):04d}", type="message", role="assistant",
                                            model=MODEL, content=[block], stop_reason=stop, stop_sequence=None,
                                            usage=Usage(input_tokens=0, output_tokens=len(raw) // 4))


class FakeClient:
    """Drop-in stand-in for `anthropic.Anthropic()` in offline labs."""

    def __init__(self, script: Script):
        self.calls: list[dict] = []
        self.messages = _FakeMessages(script, self.calls)


def get_client(script: Script | None = None, argv: list[str] | None = None):
    """Real client online; FakeClient(script) offline. Never put API keys in code."""
    if offline_requested(argv):
        if script is None:
            raise SystemExit("This lab has no offline script; run it online.")
        print("[offline] using scripted FakeClient — control flow only, not model quality\n")
        return FakeClient(script)
    return anthropic.Anthropic()


# ---------- small utilities used across labs ----------

def last_user_text(kwargs: dict) -> str:
    """Text of the latest user turn (string content or text blocks)."""
    for m in reversed(kwargs["messages"]):
        if m["role"] == "user":
            c = m["content"]
            if isinstance(c, str):
                return c
            return " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


def tool_results(kwargs: dict) -> list[dict]:
    """tool_result blocks in the latest user turn (empty if none)."""
    last = kwargs["messages"][-1]
    if last["role"] != "user" or isinstance(last["content"], str):
        return []
    return [b for b in last["content"] if isinstance(b, dict) and b.get("type") == "tool_result"]


def turn_count(kwargs: dict) -> int:
    return sum(1 for m in kwargs["messages"] if m["role"] == "assistant")


def final_text(msg) -> str:
    return "".join(b.text for b in msg.content if b.type == "text")


def banner(title: str) -> None:
    print("=" * 70 + f"\n{title}\n" + "=" * 70)
