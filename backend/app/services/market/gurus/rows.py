"""저장한 보유 줄 → 화면에 보낼 줄. 목록·상세·여럿이 고른 종목이 함께 쓴다. 기준 분기와 다음 마감일도."""
from __future__ import annotations

import re
from datetime import date, timedelta

from . import store
from .tickers import (
    _ftd티커,
    _꼬리말,
    _미국꼴,
    _영문다듬기,
    다른종류의_본티커,
    보일이름,
    없어졌나,
    이름열쇠,
    티커풀기,
)


def 기준분기(오늘: "date | None" = None) -> str:
    """지금 다 나왔어야 할 가장 최근 분기 말 — 분기 끝나고 45일(마감)이 지난 것. 마감이 주말이면 다음 영업일에
    내도 되어 닷새를 더 둔다"""
    오늘 = 오늘 or date.today()
    끝들 = []
    for y in (오늘.year - 1, 오늘.year):
        for m, d in ((3, 31), (6, 30), (9, 30), (12, 31)):
            끝 = date(y, m, d)
            if (오늘 - 끝).days > 50:
                끝들.append(끝)
    return max(끝들).isoformat()


def 다음마감(기준: str) -> dict:
    """기준 분기 다음 분기와 그 공시 마감일 → {"period", "due"}. 분기가 끝나고 45일 — 마감이 주말이나 대통령의 날(2월 셋째
    월요일)이면 다음 영업일이다. 45일째는 5/15 · 8/14 · 11/14 · 2/14 뿐이라 다른 휴일과는 겹치지 않는다"""
    y, m = int(기준[:4]), int(기준[5:7]) + 3
    if m > 12:
        y, m = y + 1, m - 12
    끝 = date(y, m, 30 if m in (6, 9) else 31)
    마감 = 끝 + timedelta(days=45)
    while 마감.weekday() >= 5 or (마감.month == 2 and 마감.weekday() == 0 and 15 <= 마감.day <= 21):
        마감 += timedelta(days=1)
    return {"period": 끝.isoformat(), "due": 마감.isoformat()}


_한글 = re.compile(r"[가-힣]")


def _찾을영문(줄: dict) -> str:
    """한글 이름으로 보이는 줄을 영문 이름으로도 찾게 — 13F 이름에서 법인 꼬리를 떼고 소문자로. 한글이 없으면(이미 영문) ''"""
    if not _한글.search(줄.get("display") or ""):
        return ""
    return " ".join(w for w in re.sub(r"[^A-Z0-9&]+", " ", str(줄.get("issuer") or "").upper()).split()
                    if w not in _꼬리말).lower()


def _보낼줄(줄: dict) -> dict:
    """화면 줄 → 상세로 보낼 줄. 증권 번호와 13F 이름은 빼고(영문으로 찾을 말 en 만), 빈 칸(None)도 뺀다 — 화면은 없는 칸을
    빈 칸으로 본다. 천구백 종목인 곳의 응답이 111KB 에서 89KB 로 준다(줄인 뒤 크기)"""
    out = {k: v for k, v in 줄.items() if v is not None and k not in ("cusip", "issuer")}
    if en := _찾을영문(줄):
        out["en"] = en
    return out


def _붙이기(h: dict, 미국: dict) -> dict:
    """저장한 보유 줄 → 화면 줄. 화면이 쓰는 칸만 보낸다(주식 수·종류는 안 쓴다 — 천 종목 가까운 곳도 다 보내니까).
    symbol: 우리 화면의 티커, 그게 없으면 결제 불이행 자료의 티커(글로만). market: 누를 수 있을 때만 'US'·'ETF'.
    gone: 이제 거래되지 않는 종목(없어졌나) — 누를 수 없는 까닭을 화면이 적는다"""
    sym = 티커풀기(h, store._티커표, 미국)
    잇기 = bool(sym) and (sym in 미국["syms"] or (not 미국["full"] and bool(_미국꼴.match(sym))))
    글티커 = sym or _ftd티커(h)
    설명 = ((store._티커표.get("ftd") or {}).get(h.get("cusip")) or ["", ""])
    보일 = 보일이름(글티커, h, 미국, 설명[1] if len(설명) > 1 else "")
    if not 잇기 and not _한글.search(보일) and (본 := 다른종류의_본티커(h, store._티커표, 미국)):
        보일 = f"{보일이름(본, h, 미국)} (다른 종류)"     # 같은 회사의 워런트·우선주 — 보통주 화면으로 잇지 않는다
    out = {"cusip": h["cusip"], "issuer": h.get("name"), "value": h.get("value"),
           "symbol": 글티커 or None,
           "market": ("ETF" if sym in 미국["etf"] else "US") if 잇기 else None,
           "display": 보일}
    for k in ("weight", "prev_weight", "change", "change_pct", "split"):
        if k in h:
            out[k] = h[k]
    if not 잇기 and 없어졌나(h, store._티커표, 미국):
        out["gone"] = True
    # 이름까지 바뀐 것만 — 번호만 바뀌었으면(병합) '…에서 이어짐' 이 같은 이름을 되풀이한다
    if h.get("from_name") and 이름열쇠(h["from_name"]) != 이름열쇠(h.get("name")):
        out["from_name"] = _영문다듬기(str(h["from_name"]))
    return out


def _메타(대가: dict) -> dict:
    return {k: 대가[k] for k in ("id", "name", "en", "firm", "style")}


def _한글판() -> int:
    try:
        from app.services.listings.ticker_service import ko_version
        return ko_version()
    except Exception:
        return 0


def _화면판(미국: dict, 기준: str) -> tuple:
    """지어 둔 화면 값의 열쇠 — 받은 자료·우리 종목 DB·기준 분기·한글 이름 가운데 하나라도 바뀌면 다시 짓는다"""
    return (store._판[0], id(미국), 기준, _한글판())
