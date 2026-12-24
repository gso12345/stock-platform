"""한 회사의 여러 종류 주식 — 알파벳 A(GOOGL)·C(GOOG), 버크셔 A·B, 폭스 A·B …

사용자: "알파벳 A와 C같은 거는 합쳐야되는 거 아닌가?" — 스크리닝·대시보드 시가총액 순위에 같은 회사가 종류마다 한
줄씩 나와(알파벳 3·4위, 버크셔 13·15위) 순위가 밀리고 같은 회사가 두 번 보였다. 목록에서는 거래가 가장 많은 종류
하나만 보이고 나머지는 그 줄에 '함께 상장된 종류' 로 붙인다(지우지는 않는다 — 관심종목·종목 상세가 GOOG 를
그대로 찾는다).

같은 회사인가 —
  · 주식 종류를 뗀 회사 이름이 같고('Alphabet Inc. Class C Capital Stock' = 'Alphabet Inc.')
  · 티커가 한 줄기다: 한 글자(또는 '-' 와 한 글자) 꼬리만 다르다 — GOOG·GOOGL, FOX·FOXA, HEI·HEI-A, BRK-A·BRK-B,
    LBTYA·LBTYK. 스크리닝 재무에 쓰는 느슨한 규칙(형제티커인가)은 FBP·FBNC(이름이 같은 남남 'First Bancorp')도
    잇는데, 목록에서 숨기는 일에는 그 실수가 크다
  · 예탁증서(ADR)는 묶지 않는다 — 브라데스코 BBD(우선주 ADR)·BBDO(보통주 ADR)처럼 종류마다 권리가 다르다
    (국내 우선주를 보통주와 따로 두는 것과 같다)
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Iterable

#: 회사 이름에서 주식 종류를 떼는 꼬리 — 'Alphabet Inc. Class C Capital Stock' → 'alphabet'
_종류꼬리 = re.compile(
    r"\b(class|series)\s+[a-z0-9]\b.*$|\b(american\s+)?(common|capital|ordinary|preferred|depositary)\b.*$")
_회사꼬리말 = frozenset({"inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "the"})
#: 예탁증서 — 상장 이름에 이 말이 있으면 묶지 않는다
_예탁말 = re.compile(r"depositary|\badrs?\b|\bads\b", re.I)
#: 보일 이름 끝의 종류 — '알파벳 Class A' → '알파벳', '맥코믹 앤 컴퍼니 무의결권주' → '맥코믹 앤 컴퍼니'
_이름꼬리 = re.compile(r"\s*(?:\b(?:class|series)\s+[a-z0-9]{1,2}|무의결권주|의결권주|보통주)\s*$", re.I)


# 표를 지을 때마다(5분) 같은 이름 6천 개를 세 번씩 묻는다
@lru_cache(maxsize=16384)
def 회사이름(이름: object) -> str | None:
    """주식 종류를 뺀 회사 이름 — 'Alphabet Inc. Class A Common Stock' 과 'Alphabet Inc. Class C Capital Stock' 이 같다"""
    if not isinstance(이름, str) or not 이름.strip():
        return None
    글 = _종류꼬리.sub(" ", re.sub(r"\(.*?\)", " ", 이름.lower()))
    낱말 = [w for w in re.split(r"[^a-z0-9]+", 글) if w and w not in _회사꼬리말]
    return " ".join(낱말) or None


def 형제티커인가(a: str, b: str) -> bool:
    """같은 줄기의 티커인가 — BRK-A·BRK-B, GOOG·GOOGL, FOX·FOXA, LBRDA·LBRDK, Z·ZG(짧은 쪽의 끝 한 글자만 다르거나
    짧은 쪽이 다른 쪽의 앞머리). 이름만 같은 남남을 잇지 않게 — 재무를 빌려 쓰는 데(스크리닝 SEC) 쓴다"""
    같은앞 = len(os.path.commonprefix([a, b]))
    return 같은앞 >= max(1, min(len(a), len(b)) - 1)


def 종류꼬리만다른가(a: str, b: str) -> bool:
    """티커가 주식 종류 한 글자만 다른가 — 목록에서 숨길 때 쓰는 엄격한 규칙.
    길이가 같으면 끝 한 글자만 다르고(BRK-A·BRK-B, LBTYA·LBTYK), 다르면 긴 쪽이 짧은 쪽 + 한 글자(GOOG·GOOGL,
    FOX·FOXA) 또는 + '-' 와 한 글자(HEI·HEI-A, LEN·LEN-B)"""
    if a == b:
        return False
    짧은, 긴 = sorted((a, b), key=len)
    if len(짧은) == len(긴):
        return 짧은[:-1] == 긴[:-1] and 짧은[-1].isalpha() and 긴[-1].isalpha()
    if not 긴.startswith(짧은):
        return False
    꼬리 = 긴[len(짧은):]
    return (len(꼬리) == 1 and 꼬리.isalpha()) or (len(꼬리) == 2 and 꼬리[0] == "-" and 꼬리[1].isalpha())


def 보일이름(이름: object) -> object:
    """묶은 줄의 이름 — 종류를 뗀다('알파벳 Class A' → '알파벳'). 떼고 남는 것이 없으면 그대로"""
    if not isinstance(이름, str):
        return 이름
    뗀것 = _이름꼬리.sub("", 이름).strip()
    return 뗀것 or 이름


def _거래대금(줄: dict) -> float:
    try:
        가격, 양 = float(줄.get("price") or 0), float(줄.get("volume") or 0)
    except (TypeError, ValueError):
        return 0.0
    return 가격 * 양 if 가격 == 가격 and 양 == 양 else 0.0


def 묶기(줄들: Iterable[dict], 상장이름: dict | None = None) -> dict[str, list[str]]:
    """같은 회사의 여러 종류 주식 → {대표: [대표, 나머지 …]} — 둘 이상인 묶음만.

    줄: {"symbol", "name"(영문 회사 이름), "price", "volume"}. 상장이름 — {종목: 나스닥 목록의 이름}(예탁증서를
    가리는 데 쓴다. 영문 이름이 'Banco Bradesco S.A.' 로만 와서 그것으로는 우선주 ADR 인지 모른다).
    대표는 거래대금(가격 × 거래량)이 가장 큰 종류 — 화면의 가격·등락·거래량이 그 종류의 것이다. 같으면 짧은 티커"""
    상장이름 = 상장이름 or {}
    회사별: dict[str, list[dict]] = {}
    for 줄 in 줄들:
        s = 줄.get("symbol")
        열쇠 = 회사이름(줄.get("name"))
        if not isinstance(s, str) or not s or not 열쇠:
            continue
        if any(isinstance(n, str) and _예탁말.search(n) for n in (줄.get("name"), 상장이름.get(s))):
            continue
        회사별.setdefault(열쇠, []).append(줄)
    묶음들: dict[str, list[str]] = {}
    for 무리 in 회사별.values():
        if len(무리) < 2:
            continue
        # 한 회사 이름 안에서도 티커 줄기마다 따로 — 이름이 같은 남남(First Bancorp)을 잇지 않는다
        남은 = sorted(무리, key=lambda r: (len(r["symbol"]), r["symbol"]))
        while 남은:
            뿌리 = 남은.pop(0)
            같은 = [뿌리] + [r for r in 남은 if 종류꼬리만다른가(r["symbol"], 뿌리["symbol"])]
            남은 = [r for r in 남은 if r not in 같은]
            if len(같은) < 2:
                continue
            같은.sort(key=lambda r: (-_거래대금(r), len(r["symbol"]), r["symbol"]))
            묶음들[같은[0]["symbol"]] = [r["symbol"] for r in 같은]
    return 묶음들


def 숨길것(묶음들: dict[str, list[str]]) -> set[str]:
    """목록에서 숨길 종류 — 묶음마다 대표 말고 나머지"""
    return {s for 대표, 무리 in 묶음들.items() for s in 무리 if s != 대표}
