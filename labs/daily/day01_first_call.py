"""Day 1 lab — your first Claude API call.

Run:  python labs/daily/day01_first_call.py --offline     (no credentials needed)
      python labs/daily/day01_first_call.py               (real call: `ant auth login` or ANTHROPIC_API_KEY)

What to observe:
  1. The response is a Message object: content BLOCKS, stop_reason, usage.
  2. "Memory" is just the list of messages you resend. ask() appends both turns.
  3. A tiny max_tokens produces stop_reason == "max_tokens" — your code must notice.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.lab import MODEL, banner, final_text, get_client, last_user_text, text  # noqa: E402


def script(kw):                                    # offline replies (control flow only)
    q = last_user_text(kw)
    if kw["max_tokens"] <= 30:
        return [text("An agentic loop is a pattern in which the model")], "max_tokens"
    if "name" in q.lower() and len(kw["messages"]) > 1:
        return [text("You told me earlier: your company is Northwind Traders.")]
    return [text("Hello! An agent is an LLM that uses tools in a loop until a goal is met.")]


client = get_client(script)
history: list[dict] = []                           # conversation state lives in YOUR code


def ask(question: str, max_tokens: int = 500, remember: bool = True) -> str:
    history.append({"role": "user", "content": question})
    resp = client.messages.create(model=MODEL, max_tokens=max_tokens,
                                  system="You are a concise tutor for software architects.",
                                  messages=history)
    print(f"  id={resp.id} model={resp.model} stop_reason={resp.stop_reason}")
    print(f"  usage: input={resp.usage.input_tokens} output={resp.usage.output_tokens}")
    print(f"  content block types: {[b.type for b in resp.content]}")
    if resp.stop_reason == "max_tokens":
        print("  ! output was TRUNCATED — raise max_tokens or continue; never treat as final")
    if remember:
        history.append({"role": "assistant", "content": resp.content})   # keep full content
    else:
        history.pop()
    return final_text(resp)


if __name__ == "__main__":
    banner("1. A single request")
    print(ask("In one sentence, what is an AI agent? My company is Northwind Traders."))
    banner("2. Follow-up works only because we resent the history")
    print(ask("What is the name of my company?"))
    print(f"  history now has {len(history)} messages")
    banner("3. Truncation")
    print(ask("Explain agentic loops in depth.", max_tokens=20, remember=False))
