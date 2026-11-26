"""Parse pasted team chats into messages. Pure, no I/O."""
from __future__ import annotations

import re
from dataclasses import dataclass

# [김민수] [오후 3:12] 메시지   (KakaoTalk export)
_KAKAO = re.compile(r"^\[(?P<name>[^\]]{1,30})\]\s*\[(?:오전|오후|AM|PM)?\s*\d{1,2}:\d{2}\]\s*(?P<text>.*)$")
# [이름] 메시지
_BRACKET = re.compile(r"^\[(?P<name>[^\]]{1,30})\]\s*(?P<text>.+)$")
# 이름: 메시지   (name has no spaces/slashes so URLs like https://... are not speakers)
_COLON = re.compile(r"^(?P<name>[^\s:/\[\]]{1,20})\s*:\s+(?P<text>.+)$")
# --------------- 2026년 12월 1일 화요일 ---------------
_BANNER = re.compile(r"^-{3,}.*-{3,}$")


@dataclass(frozen=True)
class Message:
    speaker: str
    text: str


def parse_chat(raw: str) -> list[Message]:
    messages: list[Message] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or _BANNER.match(line):
            continue
        m = _KAKAO.match(line) or _BRACKET.match(line) or _COLON.match(line)
        if m:
            messages.append(Message(m.group("name").strip(), m.group("text").strip()))
        elif messages:
            prev = messages[-1]
            messages[-1] = Message(prev.speaker, prev.text + "\n" + line)
    return messages


def members(messages: list[Message]) -> list[str]:
    seen: list[str] = []
    for msg in messages:
        if msg.speaker not in seen:
            seen.append(msg.speaker)
    return seen
