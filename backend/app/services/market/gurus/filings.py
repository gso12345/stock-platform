"""공시 읽기 — 공시 목록과 정보표(XML), 한 분기의 보유(고친 공시까지 얹어서)."""
from __future__ import annotations

import logging
import re
import statistics

from app.core.untrusted_files import xml_꼬리, xml_묶음들, xml_읽기

from .sec import ARCHIVE_URL, SUBMISSIONS_MORE_URL, SUBMISSIONS_URL, _받기

log = logging.getLogger(__name__)

#: 정보표 하나를 증권 번호마다 모은 것 — (주식 {CUSIP: {cusip, name, cls, value(달러), shares}},
#  옵션 {"CUSIP:CALL"·"CUSIP:PUT": 평가액}, 전환사채 {CUSIP: 평가액})
모은표 = tuple[dict[str, dict], dict[str, float], dict[str, float]]


# ── 읽기 ──────────────────────────────────────────────────
def _수(s) -> float:
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0


def 정보표_읽기(본문: bytes, 천단위: bool = False) -> 모은표:
    """13F 정보표 XML → 증권 번호마다 모은 것(모은표).

    한 종목이 여러 줄일 수 있다(함께 운용한 회사 otherManager 마다 한 줄) — 더한다. 줄을 모아 두지 않고 읽는 대로
    더한다: 시타델의 정보표는 만 줄이 넘는다(8MB).
    2023-01-03 전에 낸 공시는 평가액을 천 달러로 적었다(천단위). 그 뒤에도 그렇게 적는 곳이 있다(_천단위로_적었나)"""
    주식: dict[str, dict] = {}
    옵션: dict[str, float] = {}
    채권: dict[str, float] = {}
    한주값: list[float] = []
    for d in xml_묶음들(본문, "infoTable"):
        cusip = d.get("cusip", "").upper()
        if not cusip:
            continue
        값, 수 = _수(d.get("value")), _수(d.get("sshPrnamt"))
        if 풋콜 := d.get("putCall", "").upper():
            옵션[f"{cusip}:{풋콜}"] = 옵션.get(f"{cusip}:{풋콜}", 0.0) + 값
        elif d.get("sshPrnamtType", "").upper() == "PRN":
            채권[cusip] = 채권.get(cusip, 0.0) + 값
        else:
            h = 주식.get(cusip)
            if h is None:
                h = 주식[cusip] = {"cusip": cusip, "name": d.get("nameOfIssuer", ""), "cls": d.get("titleOfClass", ""),
                                 "value": 0.0, "shares": 0.0}
            h["value"] += 값
            h["shares"] += 수
            if 값 > 0 and 수 > 0:
                한주값.append(값 / 수)
    if 천단위 or _천단위로_적었나(한주값):
        for h in 주식.values():
            h["value"] *= 1000.0
        옵션, 채권 = {k: v * 1000.0 for k, v in 옵션.items()}, {k: v * 1000.0 for k, v in 채권.items()}
    return 주식, 옵션, 채권


def _천단위로_적었나(한주값: list[float]) -> bool:
    """2023년 뒤에도 평가액을 천 달러로 적는 곳이 있다(바우포스트·듀케인 — 합이 5백만 달러로 나왔다).
    주식 한 주의 값(줄마다 평가액 ÷ 주식 수)의 가운데 값이 1달러도 안 되면 천 달러로 적은 것이다 — 달러로 적었으면
    수십~수백 달러다. 천 달러로 적었으면 천 달러짜리 주식이 1로 보여, 가운데 값이 1을 넘기기 어렵다."""
    return bool(한주값) and statistics.median(한주값) < 1.0


def _얹기(바탕: 모은표, 더한것: 모은표) -> None:
    """빠졌던 종목을 뒤에 밝힌 고친 공시(NEW HOLDINGS)를 바탕에 더한다"""
    for c, h in 더한것[0].items():
        if 있던 := 바탕[0].get(c):
            있던["value"] += h["value"]
            있던["shares"] += h["shares"]
        else:
            바탕[0][c] = h
    for 앞, 뒤 in ((바탕[1], 더한것[1]), (바탕[2], 더한것[2])):
        for k, v in 뒤.items():
            앞[k] = 앞.get(k, 0.0) + v


def 고친종류(본문: bytes) -> str:
    """primary_doc.xml → 'RESTATEMENT'(통째로 바꿈) · 'NEW HOLDINGS'(빠졌던 종목을 더함) · ''"""
    try:
        root = xml_읽기(본문)
    except Exception:
        return ""
    for el in root.iter():
        if xml_꼬리(el.tag) == "amendmentType":
            return (el.text or "").strip().upper()
    return ""


def 공시목록(sub: dict) -> list[dict]:
    """submissions JSON → 13F 공시들 [{form, acc, filed, period}] (새것부터 — SEC 가 준 순서)"""
    r = ((sub or {}).get("filings") or {}).get("recent") or {}
    return _공시줄(r)


def _공시줄(r: dict) -> list[dict]:
    폼 = r.get("form") or []
    번호, 낸날, 기간 = r.get("accessionNumber") or [], r.get("filingDate") or [], r.get("reportDate") or []
    out = []
    for i, f in enumerate(폼):
        if f not in ("13F-HR", "13F-HR/A"):
            continue
        if i >= len(번호) or i >= len(낸날) or i >= len(기간) or not 기간[i]:
            continue
        out.append({"form": f, "acc": 번호[i], "filed": 낸날[i], "period": 기간[i]})
    return out


def 최근기간(공시들: list[dict], 개수: int = 2) -> list[str]:
    """원래 공시(13F-HR)가 있는 기간 중 최근 것부터"""
    return sorted({f["period"] for f in 공시들 if f["form"] == "13F-HR"}, reverse=True)[:개수]


def _천단위인가(낸날: str) -> bool:
    return str(낸날) < "2023-01-03"


def _정보표이름(index: dict) -> str:
    """공시 폴더(index.json) → 정보표 파일 이름. 이름이 회사마다 다르다(infotable.xml · 60471.xml · form13f_….xml)"""
    이름들 = [str(i.get("name") or "") for i in ((index or {}).get("directory") or {}).get("item") or []]
    후보 = [n for n in 이름들 if n.lower().endswith(".xml") and n.lower() != "primary_doc.xml"]
    for n in 후보:
        if "info" in n.lower() or "table" in n.lower():
            return n
    return 후보[0] if 후보 else ""


def _한공시(cik: int, f: dict, 고친것인가: bool) -> tuple[모은표, str]:
    """공시 하나 → (모은표, 고친 종류). 다른 회사 번호로 낸 공시(f["cik"])는 그 번호의 폴더에 있다"""
    폴더 = ARCHIVE_URL.format(cik=f.get("cik") or cik, acc=f["acc"].replace("-", ""))
    index = _받기(폴더 + "index.json", json으로=True)
    이름 = _정보표이름(index)
    종류 = ""
    if 고친것인가:
        종류 = 고친종류(_받기(폴더 + "primary_doc.xml"))
    if not 이름:
        return ({}, {}, {}), 종류
    return 정보표_읽기(_받기(폴더 + 이름), _천단위인가(f["filed"])), 종류


def 분기자료(cik: int, 기간: str, 공시들: list[dict]) -> "dict | None":
    """한 기간의 보유 — 원래 공시(13F-HR)에 뒤에 낸 고친 공시(13F-HR/A)를 차례로 얹는다.
    RESTATEMENT 는 통째로 바꾸고, NEW HOLDINGS 는 더한다(버크셔가 비밀로 했던 종목을 뒤에 밝힌 것 따위)."""
    이것들 = sorted((f for f in 공시들 if f["period"] == 기간), key=lambda f: (f["filed"], f["acc"]))
    원래 = [f for f in 이것들 if f["form"] == "13F-HR"]
    if not 원래:
        return None
    바탕 = 원래[-1]
    모은, _ = _한공시(cik, 바탕, False)
    고친 = [f for f in 이것들 if f["form"] == "13F-HR/A" and (f["filed"], f["acc"]) > (바탕["filed"], 바탕["acc"])]
    마지막 = 바탕
    for f in 고친[-3:]:                     # 한 분기에 고친 공시가 여럿이면 최근 세 개까지
        더한것, 종류 = _한공시(cik, f, True)
        if 종류 == "RESTATEMENT" and any(더한것):
            모은 = 더한것
        elif 종류 == "NEW HOLDINGS":
            _얹기(모은, 더한것)
        else:
            continue
        마지막 = f
    주식, 옵션, 채권 = 모은
    return {"period": 기간, "filed": 바탕["filed"], "accession": 바탕["acc"],
            "amended": 마지막 is not 바탕, "last_filed": 마지막["filed"],
            "accessions": [f["acc"] for f in [바탕, *고친]], "holdings": 주식,
            "options": {"count": len(옵션), "value": sum(옵션.values())},
            "bonds": {"count": len(채권), "value": sum(채권.values())}}


def 대가의_공시들(대가: dict) -> tuple[str, list[dict]]:
    """한 사람의 (회사 이름, 13F 공시들). 운용사가 바뀐 사람(before)은 그 분기까지를 예전 운용사의 공시로 갈아 끼운다 —
    예전 것을 못 받으면 지금 회사의 것만"""
    회사, 공시들 = _공시들_받기(대가["cik"])
    if 대가.get("before"):
        옛번호, 까지 = 대가["before"]
        try:
            _, 옛것 = _공시들_받기(옛번호)
        except Exception as e:
            log.info("예전 운용사 공시 목록 %s 받기 실패: %s", 옛번호, type(e).__name__)
            옛것 = []
        옛것 = [{**f, "cik": 옛번호} for f in 옛것 if f["period"] <= 까지]
        바꿀 = {f["period"] for f in 옛것 if f["form"] == "13F-HR"}
        공시들 = [f for f in 공시들 if f["period"] not in 바꿀] + [f for f in 옛것 if f["period"] in 바꿀]
    return 회사, 공시들


def _공시들_받기(cik: int) -> tuple[str, list[dict]]:
    sub = _받기(SUBMISSIONS_URL.format(cik=cik), json으로=True)
    공시들 = 공시목록(sub)
    if len(최근기간(공시들)) < 2:
        # 공시가 아주 많은 회사는 최근 목록(1년치·1000건)에 앞 분기가 없을 수 있다 — 다음 쪽을 하나 더 본다
        for 쪽 in ((sub.get("filings") or {}).get("files") or [])[:1]:
            이름 = str(쪽.get("name") or "")
            if re.fullmatch(r"CIK\d{10}-submissions-\d{3}\.json", 이름):
                공시들 += _공시줄(_받기(SUBMISSIONS_MORE_URL.format(name=이름), json으로=True))
    return str(sub.get("name") or ""), 공시들
