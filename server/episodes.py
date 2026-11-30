"""Một link nhiều tập (video nhiều phần P1, P2… hoặc tuyển tập 合集) → mỗi tập một job.

Chọn tập bằng chuỗi kiểu: "" / "tất cả" = cả bộ · "3-10" · "1,3,5-7" · "5" · "này" = đúng tập trong link.
Trong tin nhắn Telegram viết kèm chữ "tập": `https://b23.tv/xxx tập 1-10 sư tôn`."""
from __future__ import annotations

import re

ALL = ("", "all", "tất cả", "tat ca", "hết", "het", "cả bộ", "ca bo")
CURRENT = ("này", "nay", "1 tập", "chỉ tập này")

# "tập 1-10", "tap 3", "ep 2,4", "tập tất cả", "tập này"
_IN_NOTE = re.compile(r"(?i)(?:^|\s)(?:tập|tap|ep)\s*(tất cả|tat ca|này|nay|\d+(?:\s*[-–]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-–]\s*\d+)?)*)")


def split_note(note: str) -> tuple[str, str]:
    """Tách phần chọn tập ra khỏi ghi chú: ("tập 1-10 sư tôn") -> ("1-10", "sư tôn")."""
    m = _IN_NOTE.search(note or "")
    if not m:
        return "", (note or "").strip()
    rest = (note[:m.start()] + " " + note[m.end():]).strip(" ,;")
    return m.group(1).strip(), re.sub(r"\s{2,}", " ", rest)


def parse(spec: str, count: int, current: int = 1) -> list[int]:
    """Chuỗi chọn tập -> danh sách số tập (1..count), giữ thứ tự tăng dần. Sai cú pháp -> ValueError."""
    s = (spec or "").strip().lower()
    if s in ALL:
        return list(range(1, count + 1))
    if s in CURRENT:
        return [min(max(current, 1), count)]
    out: set[int] = set()
    for part in re.split(r"\s*,\s*", s):
        m = re.fullmatch(r"(\d+)(?:\s*[-–]\s*(\d+))?", part)
        if not m:
            raise ValueError(f"Không hiểu “{spec}” — viết kiểu 3-10, 1,3,5 hoặc để trống = tất cả")
        a = int(m.group(1))
        b = int(m.group(2) or a)
        if a > b:
            a, b = b, a
        out.update(range(max(a, 1), min(b, count) + 1))
    if not out:
        raise ValueError(f"Bộ này chỉ có {count} tập")
    return sorted(out)
