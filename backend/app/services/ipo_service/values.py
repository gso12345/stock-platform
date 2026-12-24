"""글자 → 값 — 숫자·경쟁률·퍼센트·날짜·기간, 종목 이름 맞추기, 오늘(한국 시간)."""
from __future__ import annotations
import re
from datetime import date, datetime, timedelta, timezone


KST = timezone(timedelta(hours=9))

#: 이날 상장분부터 첫날 가격 범위가 공모가의 60~400% 다(그 전에는 시초가 90~200%)
새규칙_시작 = date(2023, 6, 26)


def 오늘() -> date:
    return datetime.now(KST).date()


# ── 글자 → 값 ──────────────────────────────────────────────
def _수(s) -> "float | None":
    """'12,000원' → 12000.0. 숫자가 없으면 None."""
    m = re.search(r"-?\d+(?:\.\d+)?", str(s or "").replace(",", ""))
    return float(m.group()) if m else None


def _경쟁률(s) -> "float | None":
    """'1,234.56:1' · '1234.56 대 1' → 1234.56. 0 이나 '-' 는 '아직 없음' 이다."""
    v = _수(str(s or "").split(":")[0])
    return v if v and v > 0 else None


def _퍼센트(s) -> "float | None":
    """'45.67%' → 45.67. 확약 0% 는 값이다('없음' 과 다르다)."""
    글 = str(s or "").strip()
    if not 글 or 글 in ("-", "—"):
        return None
    return _수(글)


def _범위(s) -> "tuple[float | None, float | None]":
    """'10,000~12,000' → (10000, 12000). 하나뿐이면 (v, v)."""
    수들 = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(s or "").replace(",", ""))]
    if not 수들:
        return None, None
    return (수들[0], 수들[1]) if len(수들) >= 2 else (수들[0], 수들[0])


_날짜꼴 = re.compile(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})")


def _날짜(s) -> "date | None":
    """'2025.10.13' · '2025/10/13' · '2025-10-13' → date. 범위면 앞의 것."""
    m = _날짜꼴.search(str(s or ""))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _기간(s) -> "tuple[date | None, date | None]":
    """'2025.10.13~10.14' → (10/13, 10/14). 끝에 해가 없으면 시작의 해(해를 넘기면 다음 해)."""
    글 = str(s or "")
    시작 = _날짜(글)
    if not 시작:
        return None, None
    뒤 = 글.split("~", 1)[1] if "~" in 글 else ""
    끝 = _날짜(뒤)
    if not 끝 and (m := re.search(r"(\d{1,2})[./-](\d{1,2})", 뒤)):
        try:
            끝 = date(시작.year, int(m.group(1)), int(m.group(2)))
            if 끝 < 시작:
                끝 = date(시작.year + 1, 끝.month, 끝.day)
        except ValueError:
            끝 = None
    return 시작, 끝 or 시작


def 열쇠(이름: str) -> str:
    """같은 종목을 세 목록에서 같은 이름으로 찾기 위한 열쇠."""
    s = re.sub(r"\s+", "", str(이름 or ""))
    s = s.replace("(주)", "").replace("㈜", "").replace("주식회사", "")
    s = re.sub(r"\((?:유가|코스피|코스닥|코넥스|KOSPI|KOSDAQ)\)$", "", s, flags=re.I)
    return s.upper()


def 종류(이름: str) -> str:
    """스팩·리츠는 따로 견준다 — 시초가가 움직이는 까닭이 일반 공모주와 다르다."""
    s = re.sub(r"\s+", "", str(이름 or ""))
    if "스팩" in s or "SPAC" in s.upper():
        return "spac"
    if "리츠" in s or "REIT" in s.upper():
        return "reit"
    return "normal"


def _iso(d: "date | None") -> "str | None":
    return d.isoformat() if d else None


def _d(s) -> "date | None":
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None
