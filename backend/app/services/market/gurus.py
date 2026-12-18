"""투자 대가 포트폴리오 — SEC 13F 공시.

미국 주식을 1억 달러 넘게 굴리는 운용사는 분기가 끝나고 45일 안에 그 분기 말에 들고 있던 미국 주식을
SEC 에 낸다(13F-HR). 버핏(버크셔)·애크먼(퍼싱 스퀘어)·국민연금이 무엇을 얼마나 담았는지 여기서 본다.

  · data.sec.gov/submissions/CIK{번호}.json    — 그 회사가 낸 공시 목록(최근 1년쯤)
  · Archives/edgar/data/{번호}/{접수번호}/index.json — 한 공시에 든 파일들
  · 정보표(information table) XML               — 종목마다 이름·CUSIP·평가액·주식 수
  · primary_doc.xml                             — 고친 공시(13F-HR/A)가 통째로 바꾼 것인지, 빠졌던 종목을 더한
                                                  것인지(amendmentType: RESTATEMENT · NEW HOLDINGS)

정보표는 CUSIP(미국 증권 번호)만 적고 티커는 없다. SEC 가 보름마다 올리는 결제 불이행 자료(fails-to-deliver)가
CUSIP 와 티커를 함께 적어서, 우리가 받은 13F 종목의 91%(주식 평가액으로는 거의 전부)가 거기서 풀린다. 나머지는
회사 이름으로 우리 미국 종목 DB 에서 하나만 맞을 때 잇는다(엑슨모빌처럼 결제 불이행이 없던 종목).

13F 의 한계 — 화면 아래에 적는다
  · 미국 상장 주식·ETF 의 '산 것(롱)' 만. 공매도·현금·채권·해외 주식은 없다
  · 분기 말 하루의 사진이고, 길게는 45일 늦게 나온다
  · 액면분할이 있었던 종목은 주식 수가 늘어 '추가' 로 보일 수 있다
옵션(풋·콜)과 전환사채(PRN)는 비중에서 뺀다 — 옵션의 '평가액' 은 기초 주식의 값이라 비중을 부풀린다.
"""
from __future__ import annotations

import io
import logging
import re
import threading
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone

import httpx

log = logging.getLogger(__name__)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBMISSIONS_MORE_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
FTD_URL = "https://www.sec.gov/files/data/fails-deliver-data/cnsfails{ym}.zip"

#: 대가 목록 — 사람마다 공시를 내는 회사(CIK). 순서가 화면 순서다.
#: 고르는 기준: 국내 투자자가 많이 찾는 이름 + 지금도 13F 를 내는 곳(마지막 공시를 SEC 에서 확인했다).
#:   · 애크먼은 2026년 2분기부터 퍼싱 스퀘어 Inc.(2026053)가 낸다 — 예전 운용사(1336528)는 '다른 곳이 낸다'(13F-NT)
#:   · 오크트리(하워드 막스)는 2026년 3분기부터 13F-NT(브룩필드가 함께 낸다) — 오래된 것만 남아 뺐다
#:   · 그린라이트(아인혼)는 2023년 말 뒤로 13F 가 없어 뺐다
#:   · 사이언(마이클 버리)은 2025년 3분기가 마지막이다 — 많이 찾는 이름이라 남기고 '공시 멈춤' 을 단다
대가들: tuple[dict, ...] = (
    {"id": "buffett", "cik": 1067983, "name": "워런 버핏", "en": "Warren Buffett",
     "firm": "버크셔 해서웨이", "style": "가치투자"},
    {"id": "ackman", "cik": 2026053, "name": "빌 애크먼", "en": "Bill Ackman",
     "firm": "퍼싱 스퀘어", "style": "소수 종목 집중"},
    {"id": "nps", "cik": 1608046, "name": "국민연금", "en": "National Pension Service",
     "firm": "국민연금공단 (미국 주식)", "style": "연기금"},
    {"id": "wood", "cik": 1697748, "name": "캐시 우드", "en": "Cathie Wood",
     "firm": "ARK 인베스트", "style": "혁신 성장주"},
    {"id": "burry", "cik": 1649339, "name": "마이클 버리", "en": "Michael Burry",
     "firm": "사이언 애셋 매니지먼트", "style": "역발상"},
    {"id": "dalio", "cik": 1350694, "name": "레이 달리오", "en": "Ray Dalio",
     "firm": "브리지워터 어소시에이츠 (달리오가 세운 회사)", "style": "거시경제·분산"},
    {"id": "soros", "cik": 1029160, "name": "조지 소로스", "en": "George Soros",
     "firm": "소로스 펀드 매니지먼트", "style": "거시경제"},
    {"id": "druckenmiller", "cik": 1536411, "name": "스탠리 드러켄밀러", "en": "Stanley Druckenmiller",
     "firm": "듀케인 패밀리 오피스", "style": "거시경제·성장주"},
    {"id": "tepper", "cik": 1656456, "name": "데이비드 테퍼", "en": "David Tepper",
     "firm": "아팔루사 매니지먼트", "style": "역발상"},
    {"id": "klarman", "cik": 1061768, "name": "세스 클라먼", "en": "Seth Klarman",
     "firm": "바우포스트 그룹", "style": "가치투자"},
    {"id": "lilu", "cik": 1709323, "name": "리루", "en": "Li Lu",
     "firm": "히말라야 캐피털", "style": "가치투자"},
    {"id": "icahn", "cik": 921669, "name": "칼 아이칸", "en": "Carl Icahn",
     "firm": "아이칸 엔터프라이즈", "style": "행동주의"},
    {"id": "gates", "cik": 1166559, "name": "빌 게이츠", "en": "Bill Gates",
     "firm": "게이츠 재단 신탁", "style": "장기 보유"},
    {"id": "smith", "cik": 1569205, "name": "테리 스미스", "en": "Terry Smith",
     "firm": "펀드스미스", "style": "우량주 장기 보유"},
    {"id": "pabrai", "cik": 1549575, "name": "모니시 파브라이", "en": "Mohnish Pabrai",
     "firm": "달랄 스트리트", "style": "가치투자·집중"},
    {"id": "coleman", "cik": 1167483, "name": "체이스 콜먼", "en": "Chase Coleman",
     "firm": "타이거 글로벌", "style": "기술 성장주"},
    {"id": "loeb", "cik": 1040273, "name": "대니얼 로브", "en": "Daniel Loeb",
     "firm": "서드 포인트", "style": "행동주의"},
    {"id": "peltz", "cik": 1345471, "name": "넬슨 펠츠", "en": "Nelson Peltz",
     "firm": "트라이언 펀드 매니지먼트", "style": "행동주의"},
    {"id": "gayner", "cik": 1096343, "name": "토머스 게이너", "en": "Thomas Gayner",
     "firm": "마켈 그룹", "style": "가치투자·장기 보유"},
    {"id": "watsa", "cik": 915191, "name": "프렘 왓사", "en": "Prem Watsa",
     "firm": "페어팩스 파이낸셜", "style": "가치투자"},
    {"id": "akre", "cik": 1112520, "name": "척 에이크리", "en": "Chuck Akre",
     "firm": "에이크리 캐피털 (에이크리가 세운 회사)", "style": "복리 성장주"},
)
_대가 = {d["id"]: d for d in 대가들}

#: 요청 사이 쉬는 시간(초) — SEC 는 초당 열 번까지
_간격 = 0.15
#: 한 파일이 이보다 크면 받지 않는다(가장 큰 정보표도 수 MB)
_최대크기 = 40 * 1024 * 1024
#: 그 분기 공시를 다시 볼 간격 — 13F 는 분기 끝나고 45일 안에 몰려 나온다
갱신간격 = 6 * 3600
#: 못 받았으면 이만큼 쉬고 다시
실패쉼 = 15 * 60
#: 한 대가를 못 받았으면 그 사람은 이만큼 지나 다시 — 공시를 멈춘 곳 하나 때문에 15분마다 모두를 다시 묻지 않게
실패다시 = 3600
#: 결제 불이행 자료에서 못 찾은 CUSIP 은 이만큼 지나 다시 찾는다(새로 상장·새로 거래된 종목)
티커재시도 = 7 * 86400
#: 결제 불이행 자료를 몇 개까지 뒤지나(보름에 하나 — 석 달 치)
FTD최대 = 6
#: 화면에 보내는 종목 수 — 브리지워터·국민연금은 천 종목 가까이 된다. 나머지는 '그 밖' 으로 묶는다
보낼종목수 = 300
보낼매도수 = 100
#: 이만큼 안 바뀐 주식 수는 '유지'(반올림·소수점 주식)
유지폭 = 0.005


# ── 받기 ──────────────────────────────────────────────────
_요청자물쇠 = threading.Lock()
_마지막요청 = [0.0]


def _받기(url: str, json으로: bool = False):
    """SEC 에서 받는다. 요청 사이를 _간격 만큼 띄운다. 실패는 그대로 올린다(httpx 예외)."""
    from app.core.http import 공용_동기
    from app.services.fundamentals.sec_frames import _머리
    with _요청자물쇠:
        쉼 = _간격 - (time.monotonic() - _마지막요청[0])
        if 쉼 > 0:
            time.sleep(쉼)
        _마지막요청[0] = time.monotonic()
    머리 = _머리()
    if not json으로:
        머리 = {"User-Agent": 머리["User-Agent"]}
    r = 공용_동기("sec13f", timeout=30.0, follow_redirects=True).get(url, headers=머리)
    r.raise_for_status()
    if len(r.content) > _최대크기:
        raise ValueError("파일이 너무 큼")
    return r.json() if json으로 else r.content


# ── 읽기 ──────────────────────────────────────────────────
def _꼬리(tag) -> str:
    """'{이름공간}value' · 'ns1:value' → 'value'"""
    return str(tag).rsplit("}", 1)[-1].split(":")[-1]


def _수(s) -> float:
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0


def _xml(본문: bytes) -> ET.Element:
    # SEC 가 주는 파일이지만 문서형 선언(DTD)이 든 것은 읽지 않는다 — 엔티티를 부풀리는 파일을 막는다
    # (엔티티는 DTD 안에서만 선언된다. XML 의 DOCTYPE 은 대문자로만 쓴다)
    if b"<!DOCTYPE" in 본문:
        raise ValueError("DTD 가 든 XML")
    return ET.fromstring(본문)


def 정보표_읽기(본문: bytes, 천단위: bool = False) -> list[dict]:
    """13F 정보표 XML → 줄들 [{cusip, name, cls, value(달러), shares, kind(SH·PRN), put_call}].

    한 종목이 여러 줄일 수 있다(함께 운용한 회사 otherManager 마다 한 줄) — 모으기 가 더한다.
    2023-01-03 전에 낸 공시는 평가액을 천 달러로 적었다(천단위)."""
    root = _xml(본문)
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
        root = _xml(본문)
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


def 견주기(지금: dict[str, dict], 전: "dict[str, dict] | None") -> tuple[list[dict], list[dict]]:
    """이번 분기와 앞 분기 → (보유 종목들(평가액 큰 것부터, 비중·변화 포함), 다 판 종목들)

    change: new(새로 삼) · add(늘림) · reduce(줄임) · same(그대로) · None(앞 분기를 모름)"""
    합 = sum(h["value"] for h in 지금.values()) or 0.0
    보유 = []
    for c, h in 지금.items():
        p = 전.get(c) if 전 is not None else None
        줄 = {**h, "weight": (h["value"] / 합 * 100) if 합 > 0 else 0.0,
              "prev_shares": p["shares"] if p else None, "change": None, "change_pct": None}
        if 전 is not None:
            if not p or p["shares"] <= 0:
                줄["change"] = "new"
            else:
                d = (h["shares"] - p["shares"]) / p["shares"]
                줄["change"] = "same" if abs(d) < 유지폭 else ("add" if d > 0 else "reduce")
                줄["change_pct"] = round(d * 100, 2)
        보유.append(줄)
    보유.sort(key=lambda x: -x["value"])
    판것 = []
    if 전 is not None:
        앞합 = sum(h["value"] for h in 전.values()) or 0.0
        for c, p in 전.items():
            if c not in 지금:
                판것.append({**p, "prev_weight": (p["value"] / 앞합 * 100) if 앞합 > 0 else 0.0})
        판것.sort(key=lambda x: -x["value"])
    return 보유, 판것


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
    """공시 하나 → (정보표 줄들, 고친 종류)"""
    폴더 = ARCHIVE_URL.format(cik=cik, acc=f["acc"].replace("-", ""))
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


def 한사람받기(대가: dict, 전값: "dict | None" = None) -> dict:
    """대가 한 명의 최근 두 분기를 받아 견준다. 공시가 그대로면 전값을 그대로(확인한 때만 고쳐) 돌려준다."""
    cik = 대가["cik"]
    회사, 공시들 = _공시들_받기(cik)
    기간들 = 최근기간(공시들)
    if not 기간들:
        raise ValueError("13F 공시 없음")
    필요 = sorted(f["acc"] for f in 공시들 if f["period"] in 기간들)
    지금때 = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if 전값 and 전값.get("source") == 필요:
        return {**전값, "checked_at": 지금때}
    지금 = 분기자료(cik, 기간들[0], 공시들)
    if 지금 is None:
        raise ValueError("13F 공시 없음")
    전 = 분기자료(cik, 기간들[1], 공시들) if len(기간들) > 1 else None
    보유, 판것 = 견주기(지금["holdings"], 전["holdings"] if 전 else None)
    return {
        "id": 대가["id"], "cik": cik, "filer": 회사,
        "period": 지금["period"], "filed": 지금["filed"], "accession": 지금["accession"],
        "amended": 지금["amended"], "last_filed": 지금["last_filed"],
        "prev_period": 전["period"] if 전 else None,
        "prev_total": sum(h["value"] for h in 전["holdings"].values()) if 전 else None,
        "total": sum(h["value"] for h in 보유), "count": len(보유),
        "holdings": [_줄이기(h) for h in 보유],
        "sold": [_줄이기(h) for h in 판것],
        "options": 지금["options"], "bonds": 지금["bonds"],
        "source": 필요, "checked_at": 지금때, "fetched_at": 지금때,
    }


def _줄이기(h: dict) -> dict:
    """저장할 칸만 — 수는 반올림해 JSON 을 줄인다"""
    out = {"cusip": h["cusip"], "name": h["name"], "cls": h["cls"],
           "value": round(h["value"]), "shares": round(h["shares"], 4)}
    for k in ("weight", "prev_weight"):
        if k in h:
            out[k] = round(h[k], 4)
    if "change" in h:
        out["change"] = h["change"]
        out["change_pct"] = h["change_pct"]
        out["prev_shares"] = round(h["prev_shares"], 4) if h["prev_shares"] is not None else None
    return out


# ── CUSIP → 티커 ──────────────────────────────────────────
def ftd_이름들(오늘: date, 개수: int = 10) -> list[str]:
    """결제 불이행 자료 이름(새것부터) — 'YYYYMMa'(1~15일) · 'YYYYMMb'(16일~말일)"""
    out: list[str] = []
    y, m = 오늘.year, 오늘.month
    while len(out) < 개수:
        out += [f"{y}{m:02d}b", f"{y}{m:02d}a"]
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[:개수]


def ftd_읽기(zip본문: bytes, 찾을: set[str]) -> dict[str, list[str]]:
    """결제 불이행 자료(zip 안의 '|' 로 나눈 글) → {CUSIP: [티커, 설명]} — 찾을 것만"""
    out: dict[str, list[str]] = {}
    with zipfile.ZipFile(io.BytesIO(zip본문)) as zf:
        for n in zf.namelist():
            with zf.open(n) as f:
                for 줄 in io.TextIOWrapper(f, encoding="latin-1", errors="replace"):
                    칸 = 줄.rstrip("\r\n").split("|")
                    if len(칸) < 5:
                        continue
                    c = 칸[1].strip().upper()
                    if c in 찾을 and c not in out:
                        s = 칸[2].strip().upper()
                        if s:
                            out[c] = [s, 칸[4].strip()[:80]]
    return out


def 티커채우기(cusip들: set[str], 표: dict, 지금: "float | None" = None) -> bool:
    """표({"ftd": {CUSIP: [티커, 설명]}, "miss": {CUSIP: 못 찾은 때}})에 없는 CUSIP 을 결제 불이행 자료에서
    찾는다. 바뀌었으면 True."""
    지금 = time.time() if 지금 is None else 지금
    알던것, 못찾은것 = 표.setdefault("ftd", {}), 표.setdefault("miss", {})
    찾을 = {c for c in cusip들
           if c not in 알던것 and (c not in 못찾은것 or 지금 - float(못찾은것[c] or 0) >= 티커재시도)}
    if not 찾을:
        return False
    찾은: dict[str, list[str]] = {}
    본수 = 0
    for ym in ftd_이름들(date.today()):
        if 본수 >= FTD최대 or not (찾을 - 찾은.keys()):
            break
        try:
            본문 = _받기(FTD_URL.format(ym=ym))
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                continue                     # 아직 안 올라온 반달
            raise
        본수 += 1
        찾은.update(ftd_읽기(본문, 찾을 - 찾은.keys()))
    if not 본수:
        return False
    알던것.update(찾은)
    for c in 찾을 - 찾은.keys():
        못찾은것[c] = 지금
    return True


_꼬리말 = frozenset({
    "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "COS", "LTD", "LIMITED", "PLC", "LP",
    "LLC", "HLDGS", "HLDG", "HOLDINGS", "HOLDING", "GROUP", "GRP", "THE", "NEW", "DEL", "SA", "NV", "AG",
    "SE", "COM", "N", "V", "TR", "TRUST"})
_종류말 = re.compile(r"\b(?:CLASS|CL|SERIES|SER)\s+[A-Z]\b|\b(?:COMMON STOCK|COMMON SHARES|ORDINARY SHARES?|"
                    r"AMERICAN DEPOSITARY SHARES?|DEPOSITARY SHARES?|SPONSORED ADR|ADR|ADS|CAP STK)\b.*$")


def 이름열쇠(이름: str) -> str:
    """회사 이름 → 견줄 열쇠. 'Amazon.com, Inc. - Common Stock' 과 'AMAZON COM INC' 가 같아진다"""
    s = str(이름 or "").upper().split(" - ")[0]
    s = _종류말.sub(" ", s)
    s = s.replace("&", " AND ")
    낱말 = [w for w in re.sub(r"[^A-Z0-9]+", " ", s).split() if w not in _꼬리말]
    return "".join(낱말)


_미국꼴 = re.compile(r"^[A-Z]{1,5}(-[A-Z])?$")
#: 미국 종목 DB 가 이만큼은 돼야 '다 읽었다' 고 본다(내장 목록은 백몇십 개뿐)
미국DB최소 = 1000
_미국표캐시: dict = {}


def _미국표() -> dict:
    """우리 미국 종목 DB → {"syms": {티커: 이름}, "strip": {구분자 뺀 티커: 티커}, "names": {이름열쇠: [티커…]},
    "etf": {ETF 티커}, "full": bool}"""
    try:
        from app.services.listings import ticker_service as ts
        db = ts.get_us_db() or []
    except Exception:
        db = []
    열쇠 = (id(db), len(db))
    if _미국표캐시.get("key") == 열쇠:
        return _미국표캐시["value"]
    syms: dict[str, str] = {}
    strip: dict[str, str | None] = {}
    names: dict[str, list[str]] = {}
    etf: set[str] = set()
    for r in db:
        s = str(r.get("s") or "").upper()
        if not s or r.get("m") not in ("US", "ETF"):
            continue
        # 이름 없이 티커만 든 목록도 있다(나스닥 파일이 막혀 다른 곳에서 받은 때 — 이름이 'OXY') — 그런 이름은 버린다
        이름 = str(r.get("n") or "").strip()
        syms[s] = "" if 이름.upper() == s else 이름
        k = s.replace("-", "")
        strip[k] = s if k not in strip else (strip[k] if strip[k] == s else None)
        if r.get("m") == "US" and syms[s]:
            names.setdefault(이름열쇠(이름), []).append(s)
        elif r.get("m") == "ETF":
            etf.add(s)
    값 = {"syms": syms, "strip": {k: v for k, v in strip.items() if v}, "names": names, "etf": etf,
         "full": len(syms) >= 미국DB최소}
    _미국표캐시.update(key=열쇠, value=값)
    return 값


def 티커풀기(h: dict, 표: dict, 미국: dict) -> str:
    """보유 줄 → 우리 화면의 티커('' 은 모름). 결제 불이행 자료의 티커는 구분자가 없어(BRKB) DB 로 맞춘다."""
    원 = ((표.get("ftd") or {}).get(h["cusip"]) or [""])[0]
    if 원:
        if 원 in 미국["syms"]:
            return 원
        if 원 in 미국["strip"]:
            return 미국["strip"][원]
        if not 미국["full"] and _미국꼴.match(원):
            return 원
        return ""
    if h.get("put_call") or "PRN" in str(h.get("kind") or ""):
        return ""
    후보 = 미국["names"].get(이름열쇠(h.get("name"))) or []
    if len(후보) > 1:
        # 같은 회사의 여러 종류(버크셔 A·B) — 13F 의 종류(CL A)와 DB 이름의 'Class A' 가 맞는 하나만
        m = re.search(r"\bCL(?:ASS)?\s+([A-Z])\b", str(h.get("cls") or "").upper())
        후보 = [s for s in 후보 if m and re.search(rf"\bClass {m.group(1)}\b", 미국["syms"].get(s, ""), re.I)]
    return 후보[0] if len(후보) == 1 else ""


_이름꼬리 = re.compile(r"\s+(?:-\s+)?(?:Class [A-Z] )?(?:Common Stock|Common Shares|Ordinary Shares|"
                      r"American Depositary Shares).*$", re.I)


def 보일이름(sym: str, h: dict, 미국: dict) -> str:
    """한국어 별칭 → 우리 DB 이름 → 13F 이름(대문자 약어를 첫 글자만 크게)"""
    if sym:
        from app.services.listings.ticker_service import get_display_name
        한글 = get_display_name(sym, "US", "")
        if 한글 and 한글 != sym:
            return 한글
        if 미국["syms"].get(sym):
            return _이름꼬리.sub("", 미국["syms"][sym].split(" - ")[0]).strip()
    이름 = str(h.get("name") or "").strip()
    # 'KROGER CO' → 'Kroger Co' · 'CVS HEALTH CORP' → 'CVS Health Corp' — 세 글자 이하는 약어(CVS·IBM)로 보고 둔다
    return " ".join(w if len(w) <= 3 and w.isupper() and w not in _흔한말 else w.capitalize()
                    for w in 이름.split()) or h.get("cusip", "")


_흔한말 = frozenset({"INC", "COM", "THE", "CO", "LTD", "PLC", "NEW", "DEL", "AND", "OF", "SA", "NV", "AG", "LP",
                   "LLC", "SE", "TR", "GRP", "HLD", "INTL", "FIN", "ENT"})


# ── 저장 ──────────────────────────────────────────────────
_자료: "dict[str, dict] | None" = None     # 대가 id → 저장한 값
_티커표: dict = {"ftd": {}, "miss": {}}
_자물쇠 = threading.Lock()
_갱신중 = False
_시도때 = 0.0
_시도한때: dict[str, float] = {}     # 대가 id → 마지막으로 받으러 간 때(성공·실패 모두)
_상태: dict = {"reason": "", "failed": [], "at": None, "needs_contact": False}
_판 = [0]
_화면캐시: dict = {}


def _db_읽기() -> tuple[dict, dict]:
    자료, 표 = {}, {"ftd": {}, "miss": {}}
    try:
        from app.db.database import SessionLocal
        from app.models.stock import GuruSnapshot
        db = SessionLocal()
        try:
            for 줄 in db.query(GuruSnapshot).all():
                if not isinstance(줄.data, dict):
                    continue
                if 줄.key == "tickers":
                    표 = {"ftd": dict(줄.data.get("ftd") or {}), "miss": dict(줄.data.get("miss") or {})}
                elif 줄.key.startswith("guru:") and 줄.key[5:] in _대가:
                    자료[줄.key[5:]] = 줄.data
        finally:
            db.close()
    except Exception as e:
        log.debug("투자 대가 기록 읽기 실패: %s", type(e).__name__)
    return 자료, 표


def _db_쓰기(열쇠: str, 값: dict) -> None:
    try:
        from app.db.database import SessionLocal
        from app.models.stock import GuruSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(GuruSnapshot, 열쇠)
            그때 = datetime.utcnow()
            if 줄:
                줄.data, 줄.fetched_at = 값, 그때
            else:
                db.add(GuruSnapshot(key=열쇠, data=값, fetched_at=그때))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.warning("투자 대가 기록 남기기 실패: %s", type(e).__name__)


def 자료() -> dict[str, dict]:
    global _자료, _티커표
    if _자료 is None:
        with _자물쇠:
            if _자료 is None:
                _자료, _티커표 = _db_읽기()
    return _자료


def _오래된가(지금: float) -> bool:
    """다시 받을 대가가 있나 — 확인한 지 갱신간격이 지났거나 아직 없는데, 최근(실패다시)에 받으러 가지 않은 사람"""
    d = 자료()
    for x in 대가들:
        v = d.get(x["id"])
        try:
            때 = datetime.fromisoformat(str(v.get("checked_at"))).timestamp() if v else 0.0
        except (TypeError, ValueError):
            때 = 0.0
        if 지금 - 때 >= 갱신간격 and 지금 - _시도한때.get(x["id"], 0.0) >= 실패다시:
            return True
    return False


def 새로받기() -> dict:
    """대가들의 13F 를 새로 받는다(공시가 그대로인 사람은 목록만 보고 넘어간다). 끝나면 CUSIP→티커를 채운다."""
    from app.services.fundamentals.sec_frames import 실패_까닭, 연락처로_막힘
    d = 자료()
    실패: list[str] = []
    사유 = ""
    막힘 = False
    for 대가 in 대가들:
        if len(실패) >= 3 and len(실패) == 대가들.index(대가):
            # 처음 셋이 다 못 받았다 — 막힌 것이다. 더 두드리지 않는다(나머지도 받으러 간 것으로 친다)
            for 남은 in 대가들[대가들.index(대가):]:
                _시도한때[남은["id"]] = time.time()
            break
        _시도한때[대가["id"]] = time.time()
        try:
            전값 = d.get(대가["id"])
            새값 = 한사람받기(대가, 전값)
        except Exception as e:
            실패.append(대가["id"])
            사유 = 실패_까닭(e) if isinstance(e, httpx.HTTPError) else type(e).__name__
            막힘 = 막힘 or 연락처로_막힘(e)
            log.warning("13F 받기 실패 %s: %s", 대가["id"], 사유)
            continue
        d[대가["id"]] = 새값
        _db_쓰기("guru:" + 대가["id"], 새값)
        _판[0] += 1
    cusip들 = {h["cusip"] for v in d.values() for h in (v.get("holdings") or []) + (v.get("sold") or [])}
    try:
        if 티커채우기(cusip들, _티커표):
            _db_쓰기("tickers", _티커표)
            _판[0] += 1
    except Exception as e:
        log.warning("CUSIP→티커 받기 실패: %s", type(e).__name__)
    _상태.update(reason=사유 if 실패 else "", failed=실패, needs_contact=bool(실패) and 막힘,
                 at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return dict(_상태)


def 다시_받게() -> bool:
    """SEC 연락처를 바꿨다 — 실패해서 쉬던 것(15분·한 시간)을 풀고 바로 다시 받는다. 시작했으면 True"""
    global _시도때
    _시도때 = 0.0
    _시도한때.clear()
    _상태.update(reason="", failed=[], at=None, needs_contact=False)
    _판[0] += 1
    return _뒤에서_받기()


def 받기상태() -> dict:
    """관리자 화면에 보일 것 — 몇 명을 받았나, 받는 중인가, 왜 못 받았나"""
    d = 자료()
    return {"loaded": sum(1 for x in 대가들 if d.get(x["id"])), "total": len(대가들),
            "refreshing": _갱신중, "failed": bool(_상태["failed"]),
            "needs_contact": bool(_상태.get("needs_contact")), "reason": _상태.get("reason") or "",
            "at": _상태.get("at")}


def _뒤에서_받기() -> bool:
    """오래됐거나 없는 대가가 있으면 뒤에서 새로 받는다(한 번에 하나만). 시작했으면 True."""
    global _갱신중, _시도때
    지금 = time.time()
    if _갱신중 or 지금 - _시도때 < 실패쉼 or not _오래된가(지금):
        return False
    try:
        from app.core import memory
        if not memory.has_headroom("투자 대가 자료"):
            return False
    except Exception:
        pass
    _갱신중, _시도때 = True, 지금

    def 일():
        global _갱신중
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        try:
            새로받기()
        except Exception as e:
            log.warning("투자 대가 자료 받기 실패: %s", type(e).__name__)
        finally:
            _갱신중 = False
    threading.Thread(target=일, daemon=True, name="guru-refresh").start()
    return True


# ── 화면 값 ───────────────────────────────────────────────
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


def _붙이기(h: dict, 미국: dict) -> dict:
    sym = 티커풀기(h, _티커표, 미국)
    잇기 = bool(sym) and (sym in 미국["syms"] or (not 미국["full"] and bool(_미국꼴.match(sym))))
    return {**h, "symbol": sym or None, "market": "US" if 잇기 else None,
            "display": 보일이름(sym, h, 미국), "issuer": h.get("name")}


def _메타(대가: dict) -> dict:
    return {k: 대가[k] for k in ("id", "name", "en", "firm", "style")}


def _요약(대가: dict, v: "dict | None", 기준: str, 미국: dict) -> dict:
    out = {**_메타(대가), "loaded": v is not None}
    if not v:
        return out
    보유 = v.get("holdings") or []
    세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce")}
    out.update({
        "period": v["period"], "filed": v["filed"], "prev_period": v.get("prev_period"),
        "total": v["total"], "count": v["count"], "stale": v["period"] < 기준,
        "new": 세기["new"], "add": 세기["add"], "reduce": 세기["reduce"], "sold": len(v.get("sold") or []),
        "top": [_짧게(_붙이기(h, 미국)) for h in 보유[:5]],
    })
    return out


def _짧게(h: dict) -> dict:
    return {k: h.get(k) for k in ("symbol", "market", "display", "weight", "change")}


def _모두의선택(d: dict[str, dict], 기준: str, 미국: dict) -> dict:
    """최근 분기 공시를 낸 대가들이 많이 담은·많이 산·많이 판 종목"""
    담은: dict[str, dict] = {}
    산: dict[str, dict] = {}
    판: dict[str, dict] = {}

    def 넣기(곳: dict, h: dict, 누구: str, 비중: float) -> None:
        # 같은 회사의 여러 종류(구글 GOOGL·GOOG)는 하나로 센다 — 발행사 번호(CUSIP 앞 여섯 자리)와 보일 이름이 같으면.
        # ETF 는 운용사(아이셰어즈) 하나가 같은 발행사 번호로 여러 펀드를 내서 티커로만 가른다
        sym = h.get("symbol")
        if sym and sym not in 미국["etf"] and 미국["full"]:
            열쇠 = "i:" + h["cusip"][:6] + ":" + str(h.get("display") or "")
        else:
            열쇠 = sym or ("cusip:" + h["cusip"])
        x = 곳.get(열쇠)
        if x is None:
            x = 곳[열쇠] = {"symbol": h.get("symbol"), "market": h.get("market"), "display": h.get("display"),
                           "count": 0, "weight_sum": 0.0, "who": []}
        if 누구 not in x["who"]:
            x["count"] += 1
            x["who"].append(누구)
        x["weight_sum"] += 비중

    for 대가 in 대가들:
        v = d.get(대가["id"])
        if not v or v["period"] < 기준:
            continue
        for h in v.get("holdings") or []:
            h2 = _붙이기(h, 미국)
            넣기(담은, h2, 대가["id"], h.get("weight") or 0.0)
            if h.get("change") in ("new", "add"):
                넣기(산, h2, 대가["id"], h.get("weight") or 0.0)
            elif h.get("change") == "reduce":
                넣기(판, h2, 대가["id"], 0.0)
        for h in v.get("sold") or []:
            넣기(판, _붙이기(h, 미국), 대가["id"], 0.0)

    def 위(곳: dict, n: int = 10) -> list[dict]:
        줄 = [x for x in 곳.values() if x["count"] >= 2]
        줄.sort(key=lambda x: (-x["count"], -x["weight_sum"]))
        return [{**x, "weight_sum": round(x["weight_sum"], 2)} for x in 줄[:n]]
    return {"held": 위(담은), "bought": 위(산), "sold": 위(판)}


def 목록() -> dict:
    """대가 목록(요약) + 모두의 선택"""
    갱신 = _뒤에서_받기() or _갱신중
    d = 자료()
    미국 = _미국표()
    기준 = 기준분기()
    열쇠 = ("list", _판[0], id(미국), 기준)
    if _화면캐시.get("list", (None,))[0] != 열쇠:
        값 = {"gurus": [_요약(x, d.get(x["id"]), 기준, 미국) for x in 대가들],
             "consensus": _모두의선택(d, 기준, 미국), "basis_period": 기준}
        _화면캐시["list"] = (열쇠, 값)
    값 = _화면캐시["list"][1]
    return {**값, "refreshing": 갱신, "failed": bool(_상태["failed"]) and not d,
            "needs_contact": bool(_상태.get("needs_contact")) and not d}


def 상세(대가id: str) -> "dict | None":
    """대가 한 명의 보유 종목 전부(평가액 큰 것부터 보낼종목수 까지) · 다 판 종목. 모르는 id 면 None"""
    대가 = _대가.get(대가id)
    if not 대가:
        return None
    갱신 = _뒤에서_받기() or _갱신중
    v = 자료().get(대가id)
    if not v:
        return {**_메타(대가), "loaded": False, "refreshing": 갱신,
                "failed": bool(_상태["failed"]) and not 갱신,
                "needs_contact": bool(_상태.get("needs_contact")) and not 갱신}
    미국 = _미국표()
    기준 = 기준분기()
    보유 = v.get("holdings") or []
    보낼 = [_붙이기(h, 미국) for h in 보유[:보낼종목수]]
    나머지 = 보유[보낼종목수:]
    return {
        **_메타(대가), "loaded": True, "refreshing": 갱신,
        "filer": v.get("filer"), "cik": v.get("cik"),
        "period": v["period"], "filed": v["filed"], "amended": v.get("amended", False),
        "prev_period": v.get("prev_period"), "prev_total": v.get("prev_total"),
        "total": v["total"], "count": v["count"], "stale": v["period"] < 기준, "basis_period": 기준,
        "holdings": 보낼,
        "rest": {"count": len(나머지), "value": sum(h["value"] for h in 나머지),
                 "weight": round(sum(h.get("weight") or 0 for h in 나머지), 4)},
        "sold": [_붙이기(h, 미국) for h in (v.get("sold") or [])[:보낼매도수]],
        "sold_count": len(v.get("sold") or []),
        "options": v.get("options") or {"count": 0, "value": 0},
        "bonds": v.get("bonds") or {"count": 0, "value": 0},
        "source_url": ARCHIVE_URL.format(cik=v.get("cik"), acc=str(v.get("accession") or "").replace("-", "")),
    }
