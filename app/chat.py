"""Parse pasted team chats into messages. Pure, no I/O."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

# [김민수] [오후 3:12] 메시지   (KakaoTalk export)
_KAKAO = re.compile(r"^\[(?P<name>[^\]]{1,30})\]\s*\[(?:오전|오후|AM|PM)?\s*\d{1,2}:\d{2}\]\s*(?P<text>.*)$")
# [이름] 메시지
_BRACKET = re.compile(r"^\[(?P<name>[^\]]{1,30})\]\s*(?P<text>.+)$")
# 이름: 메시지   (name has no spaces/slashes so URLs like https://... are not speakers)
_COLON = re.compile(r"^(?P<name>[^\s:/\[\]]{1,20})\s*:\s+(?P<text>.+)$")
# 2026. 12. 1. 오후 3:12, 김민수 : 메시지   /   2026년 12월 1일 오후 3:12, 김민수 : 메시지   (mobile export)
_MOBILE = re.compile(
    r"^(?P<y>\d{4})[.년]\s*(?P<mo>\d{1,2})[.월]\s*(?P<d>\d{1,2})[.일]?\s*(?:오전|오후|AM|PM)?\s*\d{1,2}:\d{2},\s*"
    r"(?P<name>[^:]{1,30}?)\s*:\s*(?P<text>.*)$"
)
# --------------- 2026년 12월 1일 화요일 ---------------
_BANNER = re.compile(r"^-{3,}.*-{3,}$")
_BANNER_DATE = re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일")


def _safe_date(y, m, d) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


@dataclass(frozen=True)
class Message:
    speaker: str
    text: str
    day: date | None = field(default=None, compare=False)  # chat day from the banner, if known


def parse_chat(raw: str) -> list[Message]:
    messages: list[Message] = []
    day: date | None = None
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if _BANNER.match(line):
            b = _BANNER_DATE.search(line)
            day = _safe_date(*b.groups()) if b else day
            continue
        mobile = _MOBILE.match(line)
        if mobile:
            day = _safe_date(mobile["y"], mobile["mo"], mobile["d"]) or day
            messages.append(Message(mobile["name"].strip(), mobile["text"].strip(), day))
            continue
        m = _KAKAO.match(line) or _BRACKET.match(line) or _COLON.match(line)
        if m:
            messages.append(Message(m.group("name").strip(), m.group("text").strip(), day))
        elif messages:
            prev = messages[-1]
            messages[-1] = Message(prev.speaker, prev.text + "\n" + line, prev.day)
    return messages


def members(messages: list[Message]) -> list[str]:
    seen: list[str] = []
    for msg in messages:
        if msg.speaker not in seen:
            seen.append(msg.speaker)
    return seen
