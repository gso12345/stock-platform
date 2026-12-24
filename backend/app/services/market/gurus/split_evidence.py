"""분할 증거 — SEC 분기 보고서의 발행 주식 수와 야후의 분할 기록으로, 분할인지 더 산 것인지 가린다.

상장사는 분기 보고서(10-Q·10-K) 표지에 발행 주식 수를 적고, SEC 는 그것을 '분기 하나 → 모든 회사' 로 준다(frames).
13F 앞 분기 말 전 마지막 값과 지금 분기 말 뒤 첫 값이 딱 N배면 그 사이에 N:1 로 나눈 것이다. 대가들의 13F 만으로는
가진 사람이 한 명이고 그 분기에 사고팔았으면 못 알아본다(달리오의 뮬러 인더스트리 2:1 → '추가 +174%', 실은 +37%).
여러 종류 주식(알파벳·버크셔)·ETF·해외 회사는 한 값으로 적지 않아 여기 없다 — 그때는 대가들로 본다."""
from __future__ import annotations

import logging
import math
import re
import time
from datetime import date

import httpx

from . import store
from .sec import SHARES_URL, _받기
from .splits import _sec로, _sec후보, _없음
from .store import _db_쓰기
from .tickers import _ftd티커, _미국표, 티커풀기

log = logging.getLogger(__name__)


#: SEC 발행 주식 수를 다시 받는 간격 — 늦게 낸 분기 보고서(표지의 발행 주식 수)가 뒤에 붙는다
증거간격 = 3 * 86400


def _분기틀(날: str, 더할: int = 0) -> str:
    """'2026-06-30' 이 든 달력 분기에서 더할 만큼 옮긴 분기의 시점 틀 이름 — CY2026Q2I"""
    n = int(날[:4]) * 4 + (int(날[5:7]) - 1) // 3 + 더할
    return f"CY{n // 4}Q{n % 4 + 1}I"


def 발행주식_읽기(j) -> dict[int, list[tuple[str, float]]]:
    """frames 응답 → {CIK: [(표지 날짜, 발행 주식 수), …]}"""
    out: dict[int, list[tuple[str, float]]] = {}
    for p in (j.get("data") if isinstance(j, dict) else None) or []:
        try:
            cik, 날, 값 = int(p["cik"]), str(p["end"])[:10], float(p["val"])
        except (KeyError, TypeError, ValueError):
            continue
        if 값 > 0 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", 날):
            out.setdefault(cik, []).append((날, 값))
    return out


def 발행주식배(기록: list[tuple[str, float]], 앞: str, 지금: str) -> "tuple[float, bool] | None":
    """(날짜, 발행 주식 수)들 → (13F 앞 분기 말 전 마지막 값 → 지금 분기 말 뒤 첫 값의 배, 두 분기 말을 다 덮었나).
    지금 분기 말 뒤 값이 아직 없으면 그 사이 마지막 값과 견준다(다 덮지 못함)"""
    기록 = sorted(set(기록))
    전 = [x for x in 기록 if x[0] <= 앞]
    if not 전:
        return None
    뒤 = [x for x in 기록 if x[0] >= 지금]
    if 뒤:
        return 뒤[0][1] / 전[-1][1], True
    사이 = [x for x in 기록 if 앞 < x[0] < 지금]
    return (사이[-1][1] / 전[-1][1], False) if 사이 else None


def _분할후보(d: dict[str, dict], 미국: dict) -> dict[str, tuple[str, float]]:
    """한 주 값이 크게(_sec후보 배 넘게) 움직인 종목 — 분할일 수 있는 것. {"cusip|앞|지금": (티커, 한 주 값의 배)}"""
    후보: dict[str, tuple[str, float]] = {}
    for v in d.values():
        if not v or not v.get("prev_period"):
            continue
        for h in v.get("holdings") or []:
            if h.get("from_cusip"):
                continue
            try:
                값배 = (h["value"] / h["shares"]) / (h["prev_value"] / h["prev_shares"])
            except (KeyError, TypeError, ZeroDivisionError):
                continue
            if not 값배 > 0 or 1 / _sec후보 < 값배 < _sec후보:
                continue
            sym = 티커풀기(h, store._티커표, 미국) or _ftd티커(h)
            if sym:
                후보[f"{h['cusip']}|{v['prev_period']}|{v['period']}"] = (sym.upper().replace(".", "-"), 값배)
    return 후보


#: 한 번에 야후에 분할을 물을 종목 수 — 많아야
야후최대 = 200


def 야후분할(sym: str, 앞: str, 지금: str) -> "float | None":
    """야후가 적은 액면분할 — 앞 분기 말 다음 날부터 지금 분기 말까지 분할 비율의 곱(없으면 1.0).
    야후에 없는 종목은 None, 받다가 실패하면 예외"""
    from datetime import timedelta

    from app.services.market.yf_service.session import _야후일봉
    시작 = (date.fromisoformat(앞) + timedelta(days=1)).isoformat()
    끝 = (date.fromisoformat(지금) + timedelta(days=1)).isoformat()
    df = _야후일봉(sym, start=시작, end=끝, interval="1d", actions=True, auto_adjust=False)
    if df is None or df.empty:
        return None
    곱 = 1.0
    if "Stock Splits" in df.columns:
        for x in df["Stock Splits"].tolist():
            if isinstance(x, (int, float)) and x > 0:
                곱 *= float(x)
    return round(곱, 6)


def 야후증거_받기(d: dict[str, dict], 미국: dict, sec: dict, 옛: dict) -> dict:
    """SEC 발행 주식 수로 못 정한 분할 후보(가진 사람이 하나이고 그 분기에 사고판 종목 — 여러 종류 주식·ETF·해외
    회사)를 야후에 묻는다 → {"cusip|앞|지금": 분할 비율의 곱}. 지난 일이라 한 번 받은 것은 다시 묻지 않는다(옛).
    한 번에 야후최대 개, 한 주 값이 크게 움직인 것부터. 내리 세 번 실패하면 그만(막혔다) — 다음에 마저 묻는다"""
    후보 = {}
    for 열쇠, (sym, 값배) in _분할후보(d, 미국).items():
        s = sec.get(열쇠)
        if s and _sec로(s, 값배) is not _없음:
            continue                        # SEC 가 정했다
        후보[열쇠] = (sym, abs(math.log(값배)))
    out = {k: 옛[k] for k in 후보 if k in 옛}
    물을 = sorted((k for k in 후보 if k not in out), key=lambda k: -후보[k][1])[:야후최대]
    내리실패 = 0
    for 열쇠 in 물을:
        _, 앞, 지금 = 열쇠.split("|")
        try:
            x = 야후분할(후보[열쇠][0], 앞, 지금)
        except Exception as e:
            내리실패 += 1
            log.debug("야후 분할 %s 실패: %s", 후보[열쇠][0], type(e).__name__)
            if 내리실패 >= 3:
                break
            continue
        내리실패 = 0
        if x is not None:
            out[열쇠] = x
    return out


def 분할증거_받기(d: dict[str, dict], 미국: dict) -> dict:
    """한 주 값이 크게 움직인 종목(분할일 수 있는 것)마다 SEC 발행 주식 수의 배 → {"cusip|앞|지금": [배, 다덮음]}.
    그런 종목이 없으면 SEC 에 묻지 않는다. 받다가 막히면 그대로 올린다(받아 둔 것을 쓴다)"""
    from app.services.fundamentals.sec_frames import TICKERS_URL, 티커표_읽기
    후보 = {k: t for k, (t, _) in _분할후보(d, 미국).items()}
    if not 후보:
        return {}
    번호: dict[str, int] = {}
    for cik, 티커들 in 티커표_읽기(_받기(TICKERS_URL, json으로=True)).items():
        for t in 티커들:
            번호.setdefault(t, cik)
    틀들: set[str] = set()
    for 열쇠 in 후보:
        _, 앞, 지금 = 열쇠.split("|")
        틀들 |= {_분기틀(앞, -1), _분기틀(앞), _분기틀(지금), _분기틀(지금, 1)}
    기록: dict[int, list[tuple[str, float]]] = {}
    for 이름 in sorted(틀들):
        try:
            j = _받기(SHARES_URL.format(기간=이름), json으로=True)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                continue            # 아직 아무도 내지 않은 분기
            raise
        for cik, xs in 발행주식_읽기(j).items():
            기록.setdefault(cik, []).extend(xs)
    out: dict[str, list] = {}
    for 열쇠, t in 후보.items():
        cik = 번호.get(t)
        if cik is None or cik not in 기록:
            continue
        _, 앞, 지금 = 열쇠.split("|")
        x = 발행주식배(기록[cik], 앞, 지금)
        if x:
            out[열쇠] = [round(x[0], 4), x[1]]
    return out


def _공시지문(d: dict[str, dict]) -> list:
    return sorted([gid, str(v.get("accession")), v.get("v")] for gid, v in d.items() if v)


def _분할증거_새로(d: dict[str, dict]) -> None:
    """공시가 바뀌었거나 받은 지 증거간격이 지났으면 SEC 발행 주식 수를 다시 받는다. 못 받으면 받아 둔 것을 쓴다"""
    지문 = _공시지문(d)
    if 지문 == store._분할증거.get("key") and time.time() - float(store._분할증거.get("at") or 0) < 증거간격:
        return
    미국 = _미국표()
    try:
        새 = {"key": 지문, "at": time.time(), "sec": 분할증거_받기(d, 미국)}
    except Exception as e:
        log.warning("분할 증거(SEC 발행 주식 수) 받기 실패: %s", type(e).__name__)
        return
    옛야후 = store._분할증거.get("yahoo") or {}
    try:
        새["yahoo"] = 야후증거_받기(d, 미국, 새["sec"], 옛야후)
    except Exception as e:
        log.warning("분할 증거(야후) 받기 실패: %s", type(e).__name__)
        새["yahoo"] = 옛야후
    store._분할증거 = 새
    _db_쓰기("splits", 새)
