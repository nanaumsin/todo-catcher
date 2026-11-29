"""Run the REAL LLM once on a chat file and print what survived validation.

Mocks check our code; this checks whether our rules fit the real model (tutorial Step 2).
Usage (PowerShell):
    $env:LLM_API_KEY="..."; python scripts/try_llm.py docs/sample_chat.txt
"""
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.llm import DEFAULT_BASE_URL, DEFAULT_MODEL, LLMClient, extract_todos  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else "docs/sample_chat.txt"
chat = Path(path).read_text(encoding="utf-8")
llm = LLMClient(
    api_key=os.environ.get("LLM_API_KEY") or os.environ.get("FACTCHAT_API_KEY"),
    base_url=os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL),
    model=os.environ.get("LLM_MODEL", DEFAULT_MODEL),
    reasoning_effort=os.environ.get("LLM_REASONING_EFFORT", "low"),
)
print(llm)
result = extract_todos(chat, date.today(), llm)
print(f"llm_calls={result.llm_calls} llm_failures={result.llm_failures} "
      f"used_fallback={result.used_fallback} reason={result.fallback_reason} discarded={dict(result.discarded)}")
for e in result.errors:
    print("  error:", e)
for t in result.todos:
    print(f"- [{t.source}] {t.due} | {t.assignee or '미정'} | {t.task} | 근거: {t.evidence}")
