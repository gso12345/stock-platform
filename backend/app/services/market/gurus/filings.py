"""공시 읽기 — 공시 목록과 정보표(XML), 한 분기의 보유(고친 공시까지 얹어서)."""
from __future__ import annotations

import logging
import re

from app.core.untrusted_files import xml_읽기

from .sec import ARCHIVE_URL, SUBMISSIONS_MORE_URL, SUBMISSIONS_URL, _받기

log = logging.getLogger(__name__)


# ── 읽기 ──────────────────────────────────────────────────
def _꼬리(tag) -> str:
    """'{이름공간}value' · 'ns1:value' → 'value'"""
    return str(tag).rsplit("}", 1)[-1].split(":")[-1]


def _수(s) -> float:
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0


def 정보표_읽기(본문: bytes, 천단위: bool = False) -> list[dict]:
    """13F 정보표 XML → 줄들 [{cusip, name, cls, value(달러), shares, kind(SH·PRN), put_call}].

    한 종목이 여러 줄일 수 있다(함께 운용한 회사 otherManager 마다 한 줄) — 모으기 가 더한다.
    2023-01-03 전에 낸 공시는 평가액을 천 달러로 적었다(천단위)."""
    root = xml_읽기(본문)
    out: list[dict] = []
    배 = 1000.0 if 천단위 else 1.0
    for it in root.iter():
        if _꼬리(it.tag) != "infoTable":
            continue
        d: dict[str, str] = {}
        for c in it.iter():
            if c is it:
                continue
            k = _꼬리(c.tag)
            v = (c.text or "").strip()
            if v and k not in d:
                d[k] = v
        cusip = d.get("cusip", "").strip().upper()
        if not cusip:
            continue
        out.append({
            "cusip": cusip,
            "name": d.get("nameOfIssuer", "").strip(),
            "cls": d.get("titleOfClass", "").strip(),
            "value": _수(d.get("value")) * 배,
            "shares": _수(d.get("sshPrnamt")),
            "kind": (d.get("sshPrnamtType") or "SH").strip().upper(),
            "put_call": (d.get("putCall") or "").strip().upper(),
        })
    if not 천단위 and _천단위로_적었나(out):
        for r in out:
            r["value"] *= 1000.0
    return out


def _천단위로_적었나(줄들: list[dict]) -> bool:
    """2023년 뒤에도 평가액을 천 달러로 적는 곳이 있다(바우포스트·듀케인 — 합이 5백만 달러로 나왔다).
    주식 한 주의 값(평가액 ÷ 주식 수)의 가운데 값이 1달러도 안 되면 천 달러로 적은 것이다 — 달러로 적었으면
    수십~수백 달러다. 천 달러로 적었으면 천 달러짜리 주식이 1로 보여, 가운데 값이 1을 넘기기 어렵다."""
    값들 = sorted(r["value"] / r["shares"] for r in 줄들
                 if not r["put_call"] and r["kind"] == "SH" and r["shares"] > 0 and r["value"] > 0)
    if len(값들) < 1:
        return False
    가운데 = 값들[len(값들) // 2] if len(값들) % 2 else (값들[len(값들) // 2 - 1] + 값들[len(값들) // 2]) / 2
    return 가운데 < 1.0


def 고친종류(본문: bytes) -> str:
    """primary_doc.xml → 'RESTATEMENT'(통째로 바꿈) · 'NEW HOLDINGS'(빠졌던 종목을 더함) · ''"""
    try:
        root = xml_읽기(본문)
    except Exception:
        return ""
    for el in root.iter():
        if _꼬리(el.tag) == "amendmentType":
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


def 모으기(줄들: list[dict]) -> tuple[dict[str, dict], dict, dict]:
    """정보표 줄 → (CUSIP 별 주식 {cusip, name, cls, value, shares}, 옵션 {count, value}, 채권 {count, value})"""
    주식: dict[str, dict] = {}
    옵션: dict[str, float] = {}
    채권: dict[str, float] = {}
    for r in 줄들:
        if r["put_call"]:
            k = r["cusip"] + ":" + r["put_call"]
            옵션[k] = 옵션.get(k, 0.0) + r["value"]
            continue
        if r["kind"] == "PRN":
            채권[r["cusip"]] = 채권.get(r["cusip"], 0.0) + r["value"]
            continue
        h = 주식.get(r["cusip"])
        if h is None:
            h = 주식[r["cusip"]] = {"cusip": r["cusip"], "name": r["name"], "cls": r["cls"],
                                    "value": 0.0, "shares": 0.0}
        h["value"] += r["value"]
        h["shares"] += r["shares"]
    return (주식, {"count": len(옵션), "value": sum(옵션.values())},
            {"count": len(채권), "value": sum(채권.values())})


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


def _한공시(cik: int, f: dict, 고친것인가: bool) -> tuple[list[dict], str]:
    """공시 하나 → (정보표 줄들, 고친 종류). 다른 회사 번호로 낸 공시(f["cik"])는 그 번호의 폴더에 있다"""
    폴더 = ARCHIVE_URL.format(cik=f.get("cik") or cik, acc=f["acc"].replace("-", ""))
    index = _받기(폴더 + "index.json", json으로=True)
    이름 = _정보표이름(index)
    종류 = ""
    if 고친것인가:
        종류 = 고친종류(_받기(폴더 + "primary_doc.xml"))
    if not 이름:
        return [], 종류
    return 정보표_읽기(_받기(폴더 + 이름), _천단위인가(f["filed"])), 종류


def 분기자료(cik: int, 기간: str, 공시들: list[dict]) -> "dict | None":
    """한 기간의 보유 — 원래 공시(13F-HR)에 뒤에 낸 고친 공시(13F-HR/A)를 차례로 얹는다.
    RESTATEMENT 는 통째로 바꾸고, NEW HOLDINGS 는 더한다(버크셔가 비밀로 했던 종목을 뒤에 밝힌 것 따위)."""
    이것들 = sorted((f for f in 공시들 if f["period"] == 기간), key=lambda f: (f["filed"], f["acc"]))
    원래 = [f for f in 이것들 if f["form"] == "13F-HR"]
    if not 원래:
        return None
    바탕 = 원래[-1]
    줄들, _ = _한공시(cik, 바탕, False)
    고친 = [f for f in 이것들 if f["form"] == "13F-HR/A" and (f["filed"], f["acc"]) > (바탕["filed"], 바탕["acc"])]
    마지막 = 바탕
    for f in 고친[-3:]:                     # 한 분기에 고친 공시가 여럿이면 최근 세 개까지
        더줄, 종류 = _한공시(cik, f, True)
        if 종류 == "RESTATEMENT" and 더줄:
            줄들 = 더줄
        elif 종류 == "NEW HOLDINGS":
            줄들 = 줄들 + 더줄
        else:
            continue
        마지막 = f
    주식, 옵션, 채권 = 모으기(줄들)
    return {"period": 기간, "filed": 바탕["filed"], "accession": 바탕["acc"],
            "amended": 마지막 is not 바탕, "last_filed": 마지막["filed"],
            "accessions": [f["acc"] for f in [바탕, *고친]],
            "holdings": 주식, "options": 옵션, "bonds": 채권}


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
