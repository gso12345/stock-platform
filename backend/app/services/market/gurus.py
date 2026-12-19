"""투자 대가 포트폴리오 — SEC 13F 공시.

미국 주식을 1억 달러 넘게 굴리는 운용사는 분기가 끝나고 45일 안에 그 분기 말에 들고 있던 미국 주식을
SEC 에 낸다(13F-HR). 버핏(버크셔)·애크먼(퍼싱 스퀘어)·국민연금이 무엇을 얼마나 담았는지 여기서 본다.

  · data.sec.gov/submissions/CIK{번호}.json    — 그 회사가 낸 공시 목록(최근 1년쯤)
  · Archives/edgar/data/{번호}/{접수번호}/index.json — 한 공시에 든 파일들
  · 정보표(information table) XML               — 종목마다 이름·CUSIP·평가액·주식 수
  · primary_doc.xml                             — 고친 공시(13F-HR/A)가 통째로 바꾼 것인지, 빠졌던 종목을 더한
                                                  것인지(amendmentType: RESTATEMENT · NEW HOLDINGS)

정보표는 CUSIP(미국 증권 번호)만 적고 티커는 없다. SEC 가 보름마다 올리는 결제 불이행 자료(fails-to-deliver)가
CUSIP 와 티커를 함께 적는다. 열두 달 치를 뒤지면 13F 종목 1,672곳 중 3곳만 남는다(석 달 치로는 26곳 — 2026-12 재봄).
나머지는 회사 이름으로 우리 미국 종목 DB 에서 하나만 맞을 때 잇는다(엑슨모빌처럼 결제 불이행이 없던 종목).
티커를 알아도 우리 DB 에 없으면(인수돼 상장 폐지 따위) 누를 곳이 없으니 티커를 글로만 보인다.

13F 의 한계 — 화면 아래에 적는다
  · 미국 상장 주식·ETF 의 '산 것(롱)' 만. 공매도·현금·채권·해외 주식은 없다
  · 분기 말 하루의 사진이고, 길게는 45일 늦게 나온다
액면분할·병합은 같은 종목을 가진 대가들을 함께 보고 알아본다 — 한 주 값은 누구에게나 같고, 분할하면 그대로 들고
있던 대가의 주식 수가 모두 딱 N배가 된다. 앞 분기 주식 수를 그 비율로 맞춰 견준다(분할 표시). 예전엔 '추가' 로 보였다.
옵션(풋·콜)과 전환사채(PRN)는 비중에서 뺀다 — 옵션의 '평가액' 은 기초 주식의 값이라 비중을 부풀린다.
"""
from __future__ import annotations

import io
import json
import logging
import math
import re
import statistics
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
    # 2026-12 더한 여섯 — 점검의 '대가 추가'. 예로 든 하워드 막스·데이비드 아인혼은 위처럼 13F 를 더 내지 않아,
    # 지금도 분기마다 내는 곳(2026년 3분기 13F-HR 을 SEC 에서 확인)으로 골랐다
    {"id": "greenblatt", "cik": 1510387, "name": "조엘 그린블라트", "en": "Joel Greenblatt",
     "firm": "고담 애셋 매니지먼트", "style": "마법공식·가치투자"},
    {"id": "hohn", "cik": 1647251, "name": "크리스토퍼 혼", "en": "Christopher Hohn",
     "firm": "TCI 펀드 매니지먼트", "style": "행동주의·집중"},
    {"id": "laffont", "cik": 1135730, "name": "필립 라퐁", "en": "Philippe Laffont",
     "firm": "코투 매니지먼트", "style": "기술 성장주"},
    {"id": "miller", "cik": 1135778, "name": "빌 밀러", "en": "Bill Miller",
     "firm": "밀러 밸류 파트너스", "style": "역발상 가치투자"},
    {"id": "cohen", "cik": 1603466, "name": "스티브 코헨", "en": "Steve Cohen",
     "firm": "포인트72 애셋 매니지먼트", "style": "멀티 전략"},
    {"id": "cooperman", "cik": 898382, "name": "리언 쿠퍼먼", "en": "Leon Cooperman",
     "firm": "오메가 패밀리 오피스", "style": "가치투자"},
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
#: 결제 불이행 자료를 몇 개까지 뒤지나(보름에 하나 — 열두 달 치). 석 달 치(6)로는 못 찾은 종목이 26곳이었는데
#  열두 달 치로 3곳이 됐다 — 거래가 드물어 석 달 동안 결제 불이행이 없던 종목(리 루·소로스의 작은 종목들)
FTD최대 = 24
#: 못 찾은 것(miss)을 적은 꼴의 판 — 뒤지는 범위를 넓히면 올려, 이레를 기다리지 않고 바로 다시 찾게 한다
티커판 = 2
#: 화면에 보내는 종목 수의 상한 — 브리지워터(974)·국민연금(553)도 다 보낸다. 예전엔 위 300개만 보내, 카드(전체로
#  센 신규·추가·축소)와 상세 탭의 숫자가 달랐다(국민연금 카드 '추가 282' · 상세 탭 '늘린 148')
보낼종목수 = 3000
보낼매도수 = 3000
#: 이만큼 안 바뀐 주식 수는 '유지'(반올림·소수점 주식)
유지폭 = 0.005
#: 저장하는 꼴의 판 — 바뀌면 공시가 그대로여도 다시 받아 새로 견준다(분할을 대가들끼리 맞춰 보려면 줄마다 앞 분기
#  평가액이 있어야 한다 — 3 · 증권 번호가 바뀐 종목을 잇는다(_번호바뀜_잇기) — 4)
자료판 = 4
#: 분기별 흐름 — 대가마다 남기는 분기 수(두 해). 지금·앞 분기는 받는 김에, 그 앞은 한 번만 받아 둔다(흐름:{id})
흐름분기수 = 8
#: 한 분기에 남기는 종목 수(비중 큰 것부터) — 흐름은 지금 위쪽 종목만 그리니 다 남길 까닭이 없다(DB 를 아낀다)
흐름종목수 = 200
#: 분기별 흐름에 그리는 종목 수(지금 비중 큰 것부터)
흐름줄수 = 10
#: 액면분할·병합으로 볼 비율 N(병합은 1/N)
분할배수 = (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 100)
#: 분할을 그대로 넘긴 대가로 볼 폭 — 주식 수가 딱 N배에서 이만큼 안
_분할_주식폭 = 0.03
#: 분할 뒤 그 분기에 한 주 값이 움직였다고 볼 폭(로그로 위아래 같게). 맞는 대가가 둘 넘으면 넓힌다 — 엔비디아
#  10:1(2024-06)은 분할을 빼고도 그 분기에 +37% 올랐다
_분할_값폭 = 0.35
_분할_값폭_여럿 = 0.8
#: 병합(1:N)은 큰 회사엔 드물어 좁게 본다 — 소로스가 아틀라시안을 1/3만 남긴 분기(한 주 값 2.3배)를 1:3 병합으로
#  본 적이 있다(2026-09, SEC 주식 수로 병합 아님을 확인)
_병합_값폭 = 0.15
_병합_값폭_여럿 = 0.35
_배후보 = (1.0, *(float(n) for n in 분할배수), *(1.0 / n for n in 분할배수))
#: 한 주 값이 남들과 딱 N배 다른 대가 — 분할한 뒤에 공시를 내며 앞 분기 주식 수를 이미 나눈 수로 적었다고 볼 폭
_바탕폭 = 0.015
#: SEC 발행 주식 수가 1배·N배라고 볼 폭 — 반년 사이 자사주 매입·새 발행은 대개 이 안이다
_sec폭 = 0.04
#: 한 주 값이 이만큼 넘게 움직인 종목만 SEC 발행 주식 수를 찾아본다 — 2:1 분할로 볼 수 있는 경계가 √2 다
_sec후보 = 1.4
#: SEC 발행 주식 수를 다시 받는 간격 — 늦게 낸 분기 보고서(표지의 발행 주식 수)가 뒤에 붙는다
증거간격 = 3 * 86400
SHARES_URL = "https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/{기간}.json"


# ── 받기 ──────────────────────────────────────────────────
_요청자물쇠 = threading.Lock()
_마지막요청 = [0.0]


def _받기(url: str, json으로: bool = False):
    """SEC 에서 받는다. 요청 사이를 _간격 만큼 띄운다. 실패는 그대로 올린다(httpx 예외).

    크기는 받으면서 잰다 — 예전엔 끝까지 다 받은 뒤에 재서, 엄청 큰 응답이면 메모리에 다 올린 뒤에야 버렸다.
    iter_bytes 는 압축을 푼 바이트라, 작게 와서 크게 풀리는 응답(압축 폭탄)도 여기서 걸린다."""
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
    with 공용_동기("sec13f", timeout=30.0, follow_redirects=True).stream("GET", url, headers=머리) as r:
        if r.status_code >= 400:
            r.read()        # 까닭(SEC 의 '신고 안 된 자동화 도구')을 읽을 수 있게 — 오류 본문은 작다
            r.raise_for_status()
        if int(r.headers.get("content-length") or 0) > _최대크기:
            raise ValueError("파일이 너무 큼")
        조각들: list[bytes] = []
        합 = 0
        for 조각 in r.iter_bytes():
            합 += len(조각)
            if 합 > _최대크기:
                raise ValueError("파일이 너무 큼")
            조각들.append(조각)
    본문 = b"".join(조각들)
    return json.loads(본문) if json으로 else 본문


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


_없음 = object()


def _맞는배(x: float, 폭: float) -> "float | None":
    """x 가 1·N·1/N(분할배수) 가운데 하나에서 폭 안이면 그 값"""
    if not x or x <= 0:
        return None
    for r in _배후보:
        if abs(x / r - 1) <= 폭:
            return r
    return None


def _sec로(sec, 값배: float):
    """SEC 발행 주식 수 (배, 13F 두 분기 말을 다 덮었나) → 분할 비율 · None(분할 없음) · _없음(모른다)"""
    try:
        배, 다덮음 = float(sec[0]), bool(sec[1])
    except (TypeError, ValueError, IndexError):
        return _없음
    n = _맞는배(배, _sec폭)
    if n is None:
        return _없음                        # 주식을 많이 새로 냈다(인수·증자) — 대가들로 본다
    if n == 1.0:
        return None if 다덮음 else _없음      # 다 덮지 못했으면 그 뒤에 나눴을 수 있다
    # 나눴다 — 13F 두 분기 말 사이였나는 한 주 값으로 가린다: 분할로 볼 때 덜 움직였으면 그 사이다
    return n if abs(math.log(n * 값배)) < abs(math.log(값배)) else None


#: 야후가 적는 분할 비율 중 믿는 것 — 정수 분할(2:1 … 100:1)·병합과 작은 정수끼리의 비(3:2 · 5:4 · 2:3 …).
#  야후는 회사를 쪼개 내보낸 것(분사)도 분할 칸에 1.243 같은 조정 비율로 적는다(미들비 2026년 3분기) — 그건 가진
#  사람의 주식 수가 바뀐 게 아니다
_야후비율 = sorted({*_배후보, *(p / q for p in range(1, 11) for q in range(1, 11))})


def _야후로(배, 값배: float, 여럿: bool = False):
    """야후가 적은 두 분기 말 사이 액면분할(비율의 곱, 없으면 1) → 분할 비율 · None(분할 없음) · _없음(모른다).
    믿는 비율(_야후비율 의 0.1% 안)이고 한 주 값이 분할 쪽으로 움직였을 때만 분할로 본다. '분할 없음' 은 가진 사람이
    하나일 때만 믿는다 — 여럿이면 그들의 주식 수가 더 센 증거다(티커가 엇갈려 다른 종목을 물었을 수 있다)"""
    try:
        배 = float(배)
    except (TypeError, ValueError):
        return _없음
    if abs(배 - 1) < 1e-6:
        return _없음 if 여럿 else None
    맞음 = next((r for r in _야후비율 if abs(배 / r - 1) <= 0.001), None)
    if 맞음 is None or abs(맞음 - 1) < 1e-9:
        return _없음
    return 맞음 if abs(math.log(맞음 * 값배)) < abs(math.log(값배)) else _없음


def _대가들로(배들: list[float], 바탕증거: list[float], 값배: float) -> "float | None":
    """SEC 가 모를 때 — 주식 수가 N배(±3%)인 대가(+ 바탕이 N배 다른 대가)가 1배(±3%)인 대가보다 많고, 한 주 값이
    거꾸로 N배 언저리로 움직였을 때만 분할로 본다. 주식을 정말 두 배로 산 것(한 주 값이 그대로)과 가른다"""
    그대로 = sum(1 for q in 배들 if abs(q - 1) <= _분할_주식폭)
    고른: list[tuple[int, float]] = []
    for r in _배후보[1:]:
        맞음 = (sum(1 for q in 배들 if abs(q / r - 1) <= _분할_주식폭)
              + sum(1 for b in 바탕증거 if abs(b / r - 1) < 1e-6))
        if 맞음 <= 그대로:
            continue
        if r > 1:
            폭 = _분할_값폭_여럿 if 맞음 >= 2 else _분할_값폭
        else:
            폭 = _병합_값폭_여럿 if 맞음 >= 2 else _병합_값폭
        # 분할 r 이면 지금 한 주 값 ≈ 앞 한 주 값 ÷ r × (1 + 그 분기 수익)
        if abs(math.log(r * 값배)) <= math.log(1 + 폭):
            고른.append((맞음, r))
    if not 고른:
        return None
    고른.sort(reverse=True)
    if len(고른) > 1 and 고른[0][0] == 고른[1][0]:
        return None     # 대가들이 두 비율로 갈린다 — 모른다
    return 고른[0][1]


def 분할정하기(짝들: "list[tuple[float, float, float, float]]", sec=None,
              야후=None) -> "tuple[float | None, list[float]]":
    """한 종목을 앞 분기와 이번 분기에 다 가진 대가들의 (지금 주식 수, 앞 주식 수, 지금 평가액, 앞 평가액) →
    (액면분할 비율(2 → 2:1, 0.1 → 1:10 병합) 또는 None, 대가마다 앞 주식 수에 곱해 지금 주식 수와 견줄 배).

    sec — SEC 가 적은 그 회사 발행 주식 수의 배(13F 앞 분기 말 전 → 지금 분기 말 뒤)와 두 분기 말을 다 덮었나.
    있으면 그것을 믿는다(_sec로). 없으면(여러 종류 주식·ETF·해외 회사는 한 값으로 적지 않는다) 야후가 적은 분할
    (야후 — 그 사이 분할 비율의 곱, _야후로), 그것도 없으면 대가들로(_대가들로).
    한 주 값(평가액 ÷ 주식 수)은 그 분기 말 값이라 누구에게나 같다 — 한 사람만 보면 그 사람이 그 분기에 사고판
    종목은 분할을 놓치고(달리오 암페놀 2:1 → '축소 -60%', 실은 -80%), 우연히 1/3만 남긴 종목을 병합으로 본다
    (소로스 아틀라시안). 예전엔 분할이 '추가 +900%' 로 보였다."""
    쓸것 = [i for i, x in enumerate(짝들) if min(x) > 0]
    if not 쓸것:
        return None, [1.0] * len(짝들)
    지금값 = statistics.median(짝들[i][2] / 짝들[i][0] for i in 쓸것)
    앞값 = statistics.median(짝들[i][3] / 짝들[i][1] for i in 쓸것)
    # 바탕 — 분할한 뒤에 공시를 내며 앞 분기 주식 수를 이미 나눈 수로 적은 대가가 있다(아크의 크라우드스트라이크
    # 2026-06 분: 한 주 값이 남들의 딱 1/4). 한 주 값이 남들과 딱 N배 다르면 그만큼 맞추고 분할의 증거로 센다
    바탕: dict[int, tuple[float, float]] = {}
    for i in 쓸것:
        s, ps, v, pv = 짝들[i]
        바탕[i] = (_맞는배(앞값 / (pv / ps), _바탕폭) or 1.0, _맞는배(지금값 / (v / s), _바탕폭) or 1.0)
    r = _sec로(sec, 지금값 / 앞값) if sec else _없음
    if r is _없음 and 야후 is not None:
        r = _야후로(야후, 지금값 / 앞값, 여럿=len(쓸것) >= 2)
    if r is _없음:
        r = _대가들로([짝들[i][0] / 짝들[i][1] * 바탕[i][0] / 바탕[i][1] for i in 쓸것],
                    [바탕[i][0] for i in 쓸것 if 바탕[i][0] != 1.0]
                    + [1.0 / 바탕[i][1] for i in 쓸것 if 바탕[i][1] != 1.0], 지금값 / 앞값)
    배수 = [r or 1.0] * len(짝들)
    for i in 쓸것:
        배수[i] = (r or 1.0) * 바탕[i][1] / 바탕[i][0]
    return r, 배수


def _변화(지금주식: float, 앞주식: float, 배: float = 1.0) -> tuple[str, float]:
    """(change, change_pct) — 분할이면 앞 분기 주식 수에 그 배를 곱해 견준다"""
    앞 = 앞주식 * (배 or 1.0)
    d = (지금주식 - 앞) / 앞
    return ("same" if abs(d) < 유지폭 else ("add" if d > 0 else "reduce")), round(d * 100, 2)


def 견주기(지금: dict[str, dict], 전: "dict[str, dict] | None") -> tuple[list[dict], list[dict]]:
    """이번 분기와 앞 분기 → (보유 종목들(평가액 큰 것부터, 비중·변화 포함), 다 판 종목들)

    change: new(새로 삼) · add(늘림) · reduce(줄임) · same(그대로) · None(앞 분기를 모름).
    분할·병합한 종목은 앞 분기 주식 수를 그 비율로 맞춰 견주고 split 에 비율을 적는다."""
    합 = sum(h["value"] for h in 지금.values()) or 0.0
    보유 = []
    for c, h in 지금.items():
        p = 전.get(c) if 전 is not None else None
        줄 = {**h, "weight": (h["value"] / 합 * 100) if 합 > 0 else 0.0,
              "prev_shares": p["shares"] if p else None, "prev_value": p["value"] if p else None,
              "change": None, "change_pct": None}
        if 전 is not None:
            if not p or p["shares"] <= 0:
                줄["change"] = "new"
            else:
                # 이 사람만 보고 정한다 — 대가들을 다 받은 뒤 분할맞추기 가 같은 종목을 가진 사람들·SEC 발행 주식
                # 수와 함께 다시 본다
                분할, 배수 = 분할정하기([(h["shares"], p["shares"], h["value"], p["value"])])
                줄["change"], 줄["change_pct"] = _변화(h["shares"], p["shares"], 배수[0])
                if 분할:
                    줄["split"] = 분할
        보유.append(줄)
    보유.sort(key=lambda x: -x["value"])
    판것 = []
    if 전 is not None:
        앞합 = sum(h["value"] for h in 전.values()) or 0.0
        for c, p in 전.items():
            if c not in 지금:
                판것.append({**p, "prev_weight": (p["value"] / 앞합 * 100) if 앞합 > 0 else 0.0})
        판것.sort(key=lambda x: -x["value"])
        _번호바뀜_잇기(보유, 판것)
    return 보유, 판것


def _번호바뀜_잇기(보유: list[dict], 판것: list[dict]) -> None:
    """같은 회사가 증권 번호(CUSIP)를 바꾼 것을 잇는다 — 본사를 옮기거나 회사를 다시 세우면 번호가 바뀐다.
    앞 분기엔 옛 번호, 이번 분기엔 새 번호로 적혀 '다 판 것' 과 '신규' 로 갈렸다(트라이언의 퍼거슨: 'Ferguson Plc'
    매도 6.1% · 'Ferguson Enterprises' 신규 7.3% — 실은 21% 줄였다). 이름 열쇠가 같거나 한쪽이 다른 쪽의 앞부분인
    신규·다 판 것이 서로 하나씩만 맞고, 발행사 번호(앞 여섯 자리)가 다를 때만 — 같으면 같은 회사의 다른 종류(구글
    A주를 다 팔고 C주를 산 것)다. 주식 수가 다섯 배 넘게 다르면 잇지 않는다. 고친 줄은 from_cusip·from_name 을 단다"""
    새것 = [h for h in 보유 if h.get("change") == "new"]
    if not 새것 or not 판것:
        return

    def 같은이름(a: dict, b: dict) -> bool:
        ka, kb = 이름열쇠(a.get("name")), 이름열쇠(b.get("name"))
        짧, 긴 = sorted((ka, kb), key=len)
        return len(짧) >= 4 and 긴.startswith(짧)

    짝: dict[int, list[dict]] = {}
    for p in 판것:
        맞는 = [n for n in 새것 if n["cusip"][:6] != p["cusip"][:6] and 같은이름(n, p)]
        if len(맞는) == 1:
            짝.setdefault(id(맞는[0]), []).append(p)
    for n in 새것:
        옛것 = 짝.get(id(n)) or []
        if len(옛것) != 1:
            continue
        p = 옛것[0]
        if not (p["shares"] > 0 and 0.2 <= n["shares"] / p["shares"] <= 5):
            continue
        n["change"], n["change_pct"] = _변화(n["shares"], p["shares"])
        n.update(prev_shares=p["shares"], prev_value=p["value"], from_cusip=p["cusip"], from_name=p.get("name"))
        판것.remove(p)


def 분할맞추기(d: dict[str, dict], 증거: "dict | None" = None, 야후: "dict | None" = None) -> set[str]:
    """분할·병합을 다시 정한다 — 같은 두 분기에 같은 종목(CUSIP)을 가진 대가들을 함께, SEC 발행 주식 수(증거:
    {"cusip|앞 분기|이번 분기": [배, 다덮음]}, 없으면 받아 둔 것)와 함께 본다(분할정하기).
    바뀐 대가는 줄을 새로 만들어 통째로 갈아 끼운다 — 화면을 짓는 쪽이 반쯤 고친 줄을 읽지 않게.
    야후: {"cusip|앞|지금": 그 사이 분할 비율의 곱} — SEC 가 모를 때 쓴다(없으면 받아 둔 것).
    바뀐 대가 id 들을 돌려준다."""
    if 증거 is None:
        증거 = _분할증거.get("sec") or {}
    if 야후 is None:
        야후 = _분할증거.get("yahoo") or {}
    무리: dict[tuple, list[tuple[str, int]]] = {}
    for gid, v in d.items():
        if not v or not v.get("prev_period"):
            continue
        for i, h in enumerate(v.get("holdings") or []):
            # 증권 번호가 바뀐 줄(from_cusip)은 앞 분기 값이 다른 번호의 것이라 같은 번호끼리 맞춰 보는 데서 뺀다
            if h.get("prev_value") is not None and (h.get("prev_shares") or 0) > 0 and not h.get("from_cusip"):
                무리.setdefault((h["cusip"], v["prev_period"], v["period"]), []).append((gid, i))
    고칠: dict[str, dict[int, dict]] = {}
    for (c, 앞, 지금), 자리들 in 무리.items():
        줄들 = [d[gid]["holdings"][i] for gid, i in 자리들]
        r, 배수 = 분할정하기([(h["shares"], h["prev_shares"], h["value"], h["prev_value"]) for h in 줄들],
                          증거.get(f"{c}|{앞}|{지금}"), 야후.get(f"{c}|{앞}|{지금}"))
        분할 = round(r, 4) if r else None
        for (gid, i), h, 배 in zip(자리들, 줄들, 배수):
            변화, 퍼센트 = _변화(h["shares"], h["prev_shares"], 배)
            if (h.get("change"), h.get("change_pct"), h.get("split")) == (변화, 퍼센트, 분할):
                continue
            새 = {k: x for k, x in h.items() if k != "split"}
            새.update(change=변화, change_pct=퍼센트)
            if 분할:
                새["split"] = 분할
            고칠.setdefault(gid, {})[i] = 새
    for gid, 새줄 in 고칠.items():
        v = d[gid]
        d[gid] = {**v, "holdings": [새줄.get(i, h) for i, h in enumerate(v["holdings"])]}
    return set(고칠)


# ── 분할 증거 — SEC 가 적은 발행 주식 수 ───────────────────────
# 상장사는 분기 보고서(10-Q·10-K) 표지에 발행 주식 수를 적고, SEC 는 그것을 '분기 하나 → 모든 회사' 로 준다(frames).
# 13F 앞 분기 말 전 마지막 값과 지금 분기 말 뒤 첫 값이 딱 N배면 그 사이에 N:1 로 나눈 것이다. 대가들의 13F 만으로는
# 가진 사람이 한 명이고 그 분기에 사고팔았으면 못 알아본다(달리오의 뮬러 인더스트리 2:1 → '추가 +174%', 실은 +37%).
# 여러 종류 주식(알파벳·버크셔)·ETF·해외 회사는 한 값으로 적지 않아 여기 없다 — 그때는 대가들로 본다.
#: {"key": 그때의 공시들, "at": 받은 때(초), "sec": {"cusip|앞|지금": [배, 다덮음]}, "yahoo": {"cusip|앞|지금": 배}}
_분할증거: dict = {}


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
            sym = 티커풀기(h, _티커표, 미국) or _ftd티커(h)
            if sym:
                후보[f"{h['cusip']}|{v['prev_period']}|{v['period']}"] = (sym.upper().replace(".", "-"), 값배)
    return 후보


#: 한 번에 야후에 분할을 물을 종목 수 — 많아야
야후최대 = 200


def 야후분할(sym: str, 앞: str, 지금: str) -> "float | None":
    """야후가 적은 액면분할 — 앞 분기 말 다음 날부터 지금 분기 말까지 분할 비율의 곱(없으면 1.0).
    야후에 없는 종목은 None, 받다가 실패하면 예외"""
    from datetime import timedelta
    from app.services.market.yf_service import _야후일봉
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
    global _분할증거
    지문 = _공시지문(d)
    if 지문 == _분할증거.get("key") and time.time() - float(_분할증거.get("at") or 0) < 증거간격:
        return
    미국 = _미국표()
    try:
        새 = {"key": 지문, "at": time.time(), "sec": 분할증거_받기(d, 미국)}
    except Exception as e:
        log.warning("분할 증거(SEC 발행 주식 수) 받기 실패: %s", type(e).__name__)
        return
    옛야후 = _분할증거.get("yahoo") or {}
    try:
        새["yahoo"] = 야후증거_받기(d, 미국, 새["sec"], 옛야후)
    except Exception as e:
        log.warning("분할 증거(야후) 받기 실패: %s", type(e).__name__)
        새["yahoo"] = 옛야후
    _분할증거 = 새
    _db_쓰기("splits", 새)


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


def 한사람받기(대가: dict, 전값: "dict | None" = None, 흐름: "dict | None" = None) -> dict:
    """대가 한 명의 최근 두 분기를 받아 견준다. 공시가 그대로면 전값을 그대로(확인한 때만 고쳐) 돌려준다.
    흐름(분기별 비중 기록 {"periods": {분기: …}})을 주면 최근 흐름분기수 만큼 채운다 — 없는 분기만 받는다"""
    cik = 대가["cik"]
    회사, 공시들 = _공시들_받기(cik)
    기간들 = 최근기간(공시들)
    if not 기간들:
        raise ValueError("13F 공시 없음")
    필요 = sorted(f["acc"] for f in 공시들 if f["period"] in 기간들)
    지금때 = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if 전값 and 전값.get("source") == 필요 and 전값.get("v") == 자료판:
        if 흐름 is not None:
            _흐름채우기(cik, 공시들, 흐름, {})
        return {**전값, "checked_at": 지금때}
    지금 = 분기자료(cik, 기간들[0], 공시들)
    if 지금 is None:
        raise ValueError("13F 공시 없음")
    전 = 분기자료(cik, 기간들[1], 공시들) if len(기간들) > 1 else None
    if 흐름 is not None:
        _흐름채우기(cik, 공시들, 흐름, {x["period"]: x for x in (지금, 전) if x})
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
        "source": 필요, "checked_at": 지금때, "fetched_at": 지금때, "v": 자료판,
    }


def _흐름줄(x: dict, 출처: list[str]) -> dict:
    """분기자료 → 분기별 흐름에 남길 한 분기 — 평가액 합·종목 수·비중 큰 흐름종목수 개의 비중(%)"""
    줄들 = sorted(x["holdings"].values(), key=lambda h: -h["value"])
    합 = sum(h["value"] for h in 줄들) or 0.0
    return {"filed": x["filed"], "total": round(합), "count": len(줄들), "src": 출처,
            "w": {h["cusip"]: round(h["value"] / 합 * 100, 3) for h in 줄들[:흐름종목수]} if 합 > 0 else {}}


def _흐름채우기(cik: int, 공시들: list[dict], 흐름: dict, 받은: dict) -> None:
    """최근 흐름분기수 분기 중 흐름에 없는(또는 고친 공시가 붙어 출처가 바뀐) 분기를 채운다 — 받은({분기: 분기자료})은
    다시 받지 않고 쓴다. 한 분기를 못 받아도 나머지는 채운다(다음에 다시)"""
    분기들 = 흐름.setdefault("periods", {})
    for p in 최근기간(공시들, 흐름분기수):
        출처 = sorted(f["acc"] for f in 공시들 if f["period"] == p)
        if (분기들.get(p) or {}).get("src") == 출처:
            continue
        try:
            x = 받은.get(p) or 분기자료(cik, p, 공시들)
        except Exception as e:
            log.info("분기별 흐름 %s %s 받기 실패: %s", cik, p, type(e).__name__)
            continue
        if x:
            분기들[p] = _흐름줄(x, 출처)
    for p in sorted(분기들)[:-흐름분기수]:
        del 분기들[p]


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
        out["prev_value"] = round(h["prev_value"]) if h.get("prev_value") is not None else None
    if h.get("split"):
        out["split"] = round(h["split"], 4)
    if h.get("from_cusip"):
        out["from_cusip"], out["from_name"] = h["from_cusip"], h.get("from_name")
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


#: 결제 불이행 자료 하나를 풀었을 때의 상한 — 실제로는 6~10MB(zip 1.3MB). 작게 와서 크게 풀리는 파일을 막는다
_FTD풀림최대 = 80 * 1024 * 1024


def ftd_읽기(zip본문: bytes, 찾을: set[str]) -> dict[str, list[str]]:
    """결제 불이행 자료(zip 안의 '|' 로 나눈 글) → {CUSIP: [티커, 설명]} — 찾을 것만.
    푼 크기는 zip 이 적어 둔 값(file_size)만 믿지 않고 읽으면서도 센다 — 적어 둔 값은 거짓일 수 있다"""
    out: dict[str, list[str]] = {}
    읽음 = 0
    with zipfile.ZipFile(io.BytesIO(zip본문)) as zf:
        for 정보 in zf.infolist():
            if 정보.file_size > _FTD풀림최대:
                raise ValueError("결제 불이행 자료가 너무 큼")
            with zf.open(정보) as f:
                for 줄 in io.TextIOWrapper(f, encoding="latin-1", errors="replace"):
                    읽음 += len(줄)
                    if 읽음 > _FTD풀림최대:
                        raise ValueError("결제 불이행 자료가 너무 큼")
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
    """표({"ftd": {CUSIP: [티커, 설명]}, "miss": {CUSIP: 못 찾은 때}, "seen": {반달: 훑은 때}})에 없는 CUSIP 을
    결제 불이행 자료에서 찾는다. 바뀌었으면 True.

    결제 불이행 자료는 한 번 올라오면 바뀌지 않는다 — 다 훑은 반달(seen)은 처음 찾는 CUSIP 이 있을 때만 다시 연다.
    못 찾았던 것을 이레마다 다시 찾을 때 열두 달 치(31MB)를 또 받지 않고, 그 뒤에 올라온 반달만 본다."""
    지금 = time.time() if 지금 is None else 지금
    알던것, 못찾은것 = 표.setdefault("ftd", {}), 표.setdefault("miss", {})
    훑은것 = 표.setdefault("seen", {})
    판바뀜 = 표.get("v") != 티커판
    if 판바뀜:
        못찾은것.clear()        # 뒤지는 범위를 넓혔다 — 못 찾았던 것을 이레 기다리지 않고 바로 다시 찾는다
        훑은것.clear()
        표["v"] = 티커판
    찾을 = {c for c in cusip들
           if c not in 알던것 and (c not in 못찾은것 or 지금 - float(못찾은것[c] or 0) >= 티커재시도)}
    if not 찾을:
        return 판바뀜
    처음 = {c for c in 찾을 if c not in 못찾은것}
    찾은: dict[str, list[str]] = {}
    본수 = 0
    for ym in ftd_이름들(date.today(), FTD최대 + 6):     # 아직 안 올라온 반달(404)을 건너뛸 몫까지
        남은 = 찾을 - 찾은.keys()
        if 본수 >= FTD최대 or not 남은:
            break
        if ym in 훑은것:
            본수 += 1
            남은 &= 처음                    # 못 찾았던 것은 이 반달에 없었다
            if not 남은:
                continue
        try:
            본문 = _받기(FTD_URL.format(ym=ym))
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                continue                     # 아직 안 올라온 반달
            raise
        if ym not in 훑은것:
            본수 += 1
        찾은.update(ftd_읽기(본문, 남은))
        훑은것[ym] = 지금
    if not 본수:
        return 판바뀜
    알던것.update(찾은)
    for c in 찾을 - 찾은.keys():
        못찾은것[c] = 지금
    for ym in sorted(훑은것)[:-(FTD최대 + 6)]:       # 열두 달보다 오래된 반달 기록은 버린다
        del 훑은것[ym]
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
        # 같은 회사의 여러 종류(버크셔 A·B) — 13F 의 종류(CL A)와 DB 이름의 'Class A' 가 맞는 하나만. DB 이름에 종류가
        # 없으면(나스닥 목록이 둘 다 'Berkshire Hathaway Inc.' 로 줄 때) 기호 끝의 종류 글자로(BRK-A). 예전엔 이때
        # 마켈·페어팩스의 버크셔 A주(결제 불이행이 거의 없는 종목)가 종목 화면으로 이어지지 않았다
        m = re.search(r"\bCL(?:ASS)?\s+([A-Z])\b", str(h.get("cls") or "").upper())
        if not m:
            return ""
        이름맞음 = [s for s in 후보 if re.search(rf"\bClass {m.group(1)}\b", 미국["syms"].get(s, ""), re.I)]
        후보 = 이름맞음 or [s for s in 후보 if s.endswith("-" + m.group(1))]
    if len(후보) != 1:
        return ""
    # 결제 불이행 자료가 이 티커를 같은 회사의 다른 증권 번호(발행사 여섯 자리가 같은 것)에 적었다 — 이 줄은 그 회사의
    # 워런트·우선주 같은 다른 증권이다(국민연금의 옥시덴탈 워런트를 'OCCIDENTAL PETROLEUM · COM' 으로 적었다)
    if any(c != h["cusip"] and c[:6] == h["cusip"][:6] for c in _ftd역(표, 미국).get(후보[0], ())):
        return ""
    return 후보[0]


_ftd역캐시: dict = {}


def _ftd역(표: dict, 미국: dict) -> dict[str, tuple[str, ...]]:
    """결제 불이행 자료로 찾은 티커 → 그 티커를 적은 CUSIP 들(우리 DB 꼴의 티커로)"""
    ftd = 표.get("ftd") or {}
    열쇠 = (id(ftd), len(ftd), id(미국), _판[0])     # 받기가 표를 그 자리에서 고쳐도(판이 오른다) 다시 짓게
    if _ftd역캐시.get("key") == 열쇠:
        return _ftd역캐시["value"]
    out: dict[str, list[str]] = {}
    for c, 값 in ftd.items():
        원 = (값 or [""])[0]
        t = 원 if 원 in 미국["syms"] else 미국["strip"].get(원, "")
        if t:
            out.setdefault(t, []).append(c)
    값 = {t: tuple(cs) for t, cs in out.items()}
    _ftd역캐시.update(key=열쇠, value=값)
    return 값


def 다른종류의_본티커(h: dict, 표: dict, 미국: dict) -> str:
    """티커풀기 가 '같은 회사의 다른 증권' 이라 비워 둔 줄 → 그 회사 보통주의 티커(이름만 빌린다). 아니면 ''"""
    if h.get("put_call") or "PRN" in str(h.get("kind") or "") or ((표.get("ftd") or {}).get(h["cusip"]) or [""])[0]:
        return ""
    후보 = 미국["names"].get(이름열쇠(h.get("name"))) or []
    if len(후보) != 1:
        return ""
    if any(c != h["cusip"] and c[:6] == h["cusip"][:6] for c in _ftd역(표, 미국).get(후보[0], ())):
        return 후보[0]
    return ""


_이름꼬리 = re.compile(r"\s+(?:-\s+)?(?:Class [A-Z] )?(?:Common Stock|Common Shares|Ordinary Shares|"
                      r"American Depositary Shares).*$", re.I)


#: 13F 이름이 운용사 신탁뿐인 펀드 — 'ISHARES TR' · 'SELECT SECTOR SPDR TR' · 'INVESCO EXCH TRADED FD TR II'.
#  펀드 이름은 결제 불이행 자료의 설명('ISHARES CORE S&P 500 ETF')에 있다. 예전엔 'Ishares Tr' 로만 보였다
_펀드꼴 = re.compile(r"\b(?:TR|TRUST|FD|FDS|FUND|FUNDS|ETF|ETFS|ETP|PORTFOLIO|SER|SERIES)\b(?:\s+[IVX]{1,4})?\s*$")
#: 13F 이름 끝의 법인 표시(델라웨어 법인·이름을 이은 새 회사 따위) — 'ONEOK INC NEW' · 'KKR & CO L P DEL'
_법인꼬리 = frozenset({"DEL", "NEW", "/DE/", "/DE", "/NEW/", "/NEW", "/MD/", "/PA/", "/VA/", "/NY/", "/MN/", "/NJ/"})
#: 첫 글자만 크게 하면 어색한 낱말
_고유표기 = {"ISHARES": "iShares", "SPDR": "SPDR", "ETF": "ETF", "ETFS": "ETFs", "ETN": "ETN", "MSCI": "MSCI",
           "REIT": "REIT", "ADR": "ADR", "USA": "USA", "NASDAQ": "Nasdaq", "VANECK": "VanEck",
           "PROSHARES": "ProShares", "WISDOMTREE": "WisdomTree", "JPMORGAN": "JPMorgan", "BLACKROCK": "BlackRock"}
_흔한말 = frozenset({"INC", "COM", "THE", "CO", "LTD", "PLC", "NEW", "DEL", "AND", "OF", "SA", "NV", "AG", "LP",
                   "LLC", "SE", "TR", "GRP", "HLD", "INTL", "FIN", "ENT"})


def _영문다듬기(이름: str) -> str:
    """대문자 13F 이름을 읽기 좋게 — 'KROGER CO' → 'Kroger Co' · 'CVS HEALTH CORP' → 'CVS Health Corp' ·
    'ONEOK INC NEW' → 'Oneok Inc' · 'ISHARES CORE S&P 500 ETF' → 'iShares Core S&P 500 ETF'.
    세 글자 이하 대문자는 약어(CVS·IBM)로 보고 두고, 숫자나 '&' 가 든 낱말(S&P·AT&T·500)도 그대로 둔다"""
    낱말 = 이름.split()
    while len(낱말) > 1 and 낱말[-1].upper() in _법인꼬리:
        낱말.pop()
    out = []
    for w in 낱말:
        큰 = w.upper()
        if 큰 in _고유표기:
            out.append(_고유표기[큰])
        elif "&" in w or any(ch.isdigit() for ch in w) or (len(w) <= 3 and w.isupper() and 큰 not in _흔한말):
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def _ftd티커(h: dict) -> str:
    """결제 불이행 자료의 티커 — 우리 DB 에 없어 누를 곳이 없을 때 글로만 보인다(인수돼 상장 폐지된 종목 따위)"""
    t = ((_티커표.get("ftd") or {}).get(h.get("cusip")) or [""])[0]
    return t if re.fullmatch(r"[A-Z][A-Z0-9]{0,6}", t or "") else ""


def 보일이름(sym: str, h: dict, 미국: dict, 설명: str = "") -> str:
    """한글 이름(별칭 → 네이버 해외주식) → 우리 DB 이름 → 13F 이름. 13F 이름이 운용사 신탁뿐인 펀드('ISHARES TR')는
    결제 불이행 자료의 설명(설명)을 쓴다. sym 은 우리 DB 에 없는 티커(글로만 보이는 것)여도 된다"""
    if sym:
        from app.services.listings.ticker_service import ko_name
        한글 = ko_name(sym)
        if 한글:
            return 한글
        if 미국["syms"].get(sym):
            return _이름꼬리.sub("", 미국["syms"][sym].split(" - ")[0]).strip()
    이름 = str(h.get("name") or "").strip()
    if 설명 and (not 이름 or _펀드꼴.search(이름.upper())):
        return _영문다듬기(설명)
    return _영문다듬기(이름) or h.get("cusip", "")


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
#: 대가 id → 분기별 흐름 {"periods": {분기: {"filed", "total", "count", "w": {cusip: 비중}, "src"}}} (DB 'flow:<id>').
#: 받는 쪽은 사본을 고친 뒤 통째로 바꿔 끼운다 — 화면이 읽는 도중에 바뀌지 않게
_흐름: dict[str, dict] = {}
#: 공시 뒤 수익률 {"at": 잰 때(초), "seen": {id: 그때의 공시일}, "gurus": {id: {"period", "since", "asof", "ret",
#: "cover", "spy"}}} (DB 'returns'). 바꿀 때는 통째로 바꿔 끼운다
_수익률: dict = {}


def _db_읽기() -> tuple[dict, dict]:
    """저장한 대가들·CUSIP→티커 표를 읽는다. 분할 증거(splits)는 _분할증거 에 넣는다"""
    global _분할증거, _수익률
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
                    표 = {"ftd": dict(줄.data.get("ftd") or {}), "miss": dict(줄.data.get("miss") or {}),
                         "seen": dict(줄.data.get("seen") or {}), "v": 줄.data.get("v")}
                elif 줄.key.startswith("guru:") and 줄.key[5:] in _대가:
                    자료[줄.key[5:]] = 줄.data
                elif 줄.key == "splits":
                    _분할증거 = dict(줄.data)
                elif 줄.key.startswith("flow:") and 줄.key[5:] in _대가:
                    _흐름[줄.key[5:]] = 줄.data
                elif 줄.key == "returns":
                    _수익률 = dict(줄.data)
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
                읽은, _티커표 = _db_읽기()
                try:
                    분할맞추기(읽은)     # 받다가 멈춰 맞춰 보지 못한 채 남은 것까지 — 몇 천 줄이라 금방이다
                except Exception as e:
                    log.warning("분할 맞춰 보기 실패: %s", type(e).__name__)
                _자료 = 읽은
    return _자료


def _오래된가(지금: float) -> bool:
    """다시 받을 대가가 있나 — 확인한 지 갱신간격이 지났거나 아직 없거나 저장 꼴(자료판)이 옛것인데, 최근(실패다시)에
    받으러 가지 않은 사람"""
    d = 자료()
    for x in 대가들:
        v = d.get(x["id"])
        try:
            때 = datetime.fromisoformat(str(v.get("checked_at"))).timestamp() if v and v.get("v") == 자료판 else 0.0
        except (TypeError, ValueError):
            때 = 0.0
        if 지금 - 때 >= 갱신간격 and 지금 - _시도한때.get(x["id"], 0.0) >= 실패다시:
            return True
    return False


def 분기이름(기간: str) -> str:
    """'2026-09-30' → '2026년 3분기'"""
    try:
        return f"{int(기간[:4])}년 {(int(기간[5:7]) - 1) // 3 + 1}분기"
    except (TypeError, ValueError):
        return str(기간)


def 새공시_알리기(대가: dict, v: dict) -> int:
    """새 분기 13F 가 나왔다 — 이 대가를 팔로우한 사람들에게 알림(알림 화면 + 휴대폰 푸시). 보낸 수"""
    from app.db.database import SessionLocal
    from app.models.community import Notification
    from app.models.stock import GuruFollow
    보유 = v.get("holdings") or []
    세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce")}
    글 = (f"{대가['name']} · {분기이름(v['period'])} 13F — 신규 {세기['new']} · 추가 {세기['add']} · "
          f"축소 {세기['reduce']} · 매도 {len(v.get('sold') or [])}")[:100]
    db = SessionLocal()
    try:
        받는이 = [u for (u,) in db.query(GuruFollow.user_id).filter(GuruFollow.guru_id == 대가["id"]).all()]
        if not 받는이:
            return 0
        새것 = [Notification(user_id=u, actor_id=None, kind="guru_filing", symbol=대가["id"], market="GURU",
                            preview=글) for u in 받는이]
        db.add_all(새것)
        db.flush()
        ids = [n.id for n in 새것]
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    from app.services import push_service
    push_service.알림_보내기(ids)
    return len(ids)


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
        전값 = d.get(대가["id"])
        흐름전 = _흐름.get(대가["id"]) or {}
        흐름 = {"periods": dict(흐름전.get("periods") or {})}     # 사본 — 한 분기 줄은 고치지 않고 통째로 바꾼다
        try:
            새값 = 한사람받기(대가, 전값, 흐름)
        except Exception as e:
            실패.append(대가["id"])
            사유 = 실패_까닭(e) if isinstance(e, httpx.HTTPError) else type(e).__name__
            막힘 = 막힘 or 연락처로_막힘(e)
            log.warning("13F 받기 실패 %s: %s", 대가["id"], 사유)
            continue
        finally:
            if 흐름["periods"] != (흐름전.get("periods") or {}):
                _흐름[대가["id"]] = 흐름
                _db_쓰기("flow:" + 대가["id"], 흐름)
                _판[0] += 1
        if 전값 and 새값.get("period", "") > str(전값.get("period") or ""):
            try:
                새공시_알리기(대가, 새값)
            except Exception as e:      # 알림을 못 보내도 자료는 그대로 남긴다
                log.warning("새 공시 알림 실패 %s: %s", 대가["id"], type(e).__name__)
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
    _분할증거_새로(d)
    try:
        고친대가 = 분할맞추기(d)
    except Exception as e:      # 맞춰 보지 못해도 한 사람씩 본 것은 그대로 보인다
        log.warning("분할 맞춰 보기 실패: %s", type(e).__name__)
        고친대가 = set()
    for gid in 고친대가:
        _db_쓰기("guru:" + gid, d[gid])
    if 고친대가:
        _판[0] += 1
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


def 주기_확인() -> bool:
    """스케줄러가 5분마다 — 받을 사람이 있으면 뒤에서 받기 시작한다. 예전엔 목록·상세를 여는 요청이 받기를 깨워,
    로그인 안 한 요청도 SEC 받기를 시작하게 했다(쉼 간격이 막아 주긴 했다). 이제 요청은 읽기만 한다"""
    return _뒤에서_받기()


def _받는중() -> bool:
    """화면에 '받는 중' 으로 알릴지 — 뒤에서 받고 있거나, 아직 없는 사람이 있어 스케줄러가 곧(5분 안에) 받으러 갈 때.
    화면이 이걸 보고 몇 초마다 다시 물어, 받기 시작하면 이어서 채워진다. 실패해 쉬는 중이면 아니다"""
    if _갱신중:
        return True
    d = 자료()
    return (any(not d.get(x["id"]) for x in 대가들) and not _상태["failed"]
            and time.time() - _시도때 >= 실패쉼)


# ── 공시 뒤 수익률 ─────────────────────────────────────────
#: 다시 재는 간격(초) — 하루 두 번. 새 분기 공시가 들어오면 기다리지 않는다
수익률간격 = 12 * 3600
#: 못 쟀으면(야후가 막혔다) 이만큼 뒤에 다시
수익률재시도 = 3600
#: 비중 큰 종목부터 합이 이만큼(%) 될 때까지, 많아야 수익률종목수 개 — 천 종목 넘는 곳도 앞쪽이 거의 다다
수익률덮개 = 80.0
수익률종목수 = 60
#: 이보다 오래된 공시(일)는 재지 않는다 — 공시를 멈춘 대가 하나 때문에 모두의 종가를 몇 해치 받지 않게
수익률최대날수 = 365
#: 견줄 지수 — S&P 500 ETF
견줄지수 = "SPY"
_수익률중 = [False]
_수익률시도 = [0.0]


def _수익률_대상(d: dict, 미국: dict, 오늘: "date | None" = None) -> dict[str, list[tuple[str, float]]]:
    """대가마다 [(티커, 비중)] — 비중 큰 종목부터. 우리 화면에 잇는 꼴의 티커만(티커를 모르는 것은 빼고, 덮은
    비중은 따로 센다). 공시가 수익률최대날수 보다 오래된 대가는 뺀다"""
    오늘 = 오늘 or date.today()
    out: dict[str, list[tuple[str, float]]] = {}
    for 대가 in 대가들:
        v = d.get(대가["id"])
        try:
            if not v or (오늘 - date.fromisoformat(str(v.get("filed")))).days > 수익률최대날수:
                continue
        except ValueError:
            continue
        줄들: list[tuple[str, float]] = []
        합 = 0.0
        for h in v.get("holdings") or []:
            if 합 >= 수익률덮개 or len(줄들) >= 수익률종목수:
                break
            w = float(h.get("weight") or 0.0)
            합 += w
            sym = 티커풀기(h, _티커표, 미국)
            if sym and w > 0 and _미국꼴.match(sym):
                줄들.append((sym, w))
        if 줄들:
            out[대가["id"]] = 줄들
    return out


def _그날종가(종가: list[tuple[int, float]], 날: str) -> "float | None":
    """그날(포함)까지의 마지막 종가 — 그날 전 자료가 없으면 None"""
    끝 = None
    for t, c in 종가:
        if datetime.fromtimestamp(t, timezone.utc).date().isoformat() > 날:
            break
        끝 = c
    return 끝


def 수익률_계산(대상: dict, 종가: dict, d: dict) -> dict:
    """공시한 날 종가에 그 비중대로 샀다면 지금까지 몇 % — 덮은 종목의 비중으로 나눈다(주가만, 배당 빼고).
    같은 날 S&P 500(SPY)도. 대가 id → {period, since, asof, ret, cover, spy}"""
    지수 = 종가.get(견줄지수) or []
    out: dict = {}
    for gid, 줄들 in 대상.items():
        v = d.get(gid) or {}
        날 = str(v.get("filed") or "")
        덮음 = 번 = 0.0
        끝날 = 0
        for sym, w in 줄들:
            c = 종가.get(sym)
            p0 = _그날종가(c, 날) if c else None
            if not p0:
                continue
            덮음 += w
            번 += w * (c[-1][1] / p0 - 1)
            끝날 = max(끝날, c[-1][0])
        if 덮음 <= 0:
            continue
        s0 = _그날종가(지수, 날) if 지수 else None
        out[gid] = {"period": v.get("period"), "since": 날,
                    "asof": datetime.fromtimestamp(끝날, timezone.utc).date().isoformat(),
                    "ret": round(번 / 덮음 * 100, 2), "cover": round(덮음, 1),
                    "spy": round((지수[-1][1] / s0 - 1) * 100, 2) if s0 else None}
    return out


def 수익률_재기() -> bool:
    """대가마다 최근 13F 공시일 뒤 수익률을 잰다(야후 spark 일별 종가). 잰 게 있으면 True"""
    import asyncio
    from app.services.market.price_fetcher import fetch_yf_closes, 날짜종가들_읽기
    global _수익률
    d = 자료()
    대상 = _수익률_대상(d, _미국표())
    본것 = {gid: (d.get(gid) or {}).get("filed") for gid in _대가 if d.get(gid)}
    if not 대상:
        return False
    가장앞 = min(date.fromisoformat(str(d[g]["filed"])) for g in 대상)
    날수 = (date.today() - 가장앞).days
    기간 = "3mo" if 날수 < 80 else "6mo" if 날수 < 170 else "1y" if 날수 < 350 else "2y"
    종목들 = sorted({s for 줄 in 대상.values() for s, _ in 줄} | {견줄지수})
    종가 = asyncio.run(fetch_yf_closes(종목들, 기간, 읽기=날짜종가들_읽기))
    값 = 수익률_계산(대상, 종가, d) if 종가 else {}
    if not 값:
        log.info("공시 뒤 수익률 못 잼 — 종가 %d/%d", len(종가), len(종목들))
        return False
    _수익률 = {"at": time.time(), "seen": 본것, "gurus": 값}
    _db_쓰기("returns", _수익률)
    _판[0] += 1
    return True


def 수익률_확인() -> bool:
    """스케줄러가 5분마다 — 잴 때가 됐으면(수익률간격이 지났거나 공시일이 바뀐 대가가 있다) 뒤에서 잰다.
    시작했으면 True. 못 쟀으면 수익률재시도 뒤에 다시"""
    지금 = time.time()
    if _수익률중[0] or 지금 - _수익률시도[0] < 수익률재시도:
        return False
    d = 자료()
    if not any(d.get(x["id"]) for x in 대가들):
        return False
    본것 = _수익률.get("seen") or {}
    바뀜 = any(d.get(g) and d[g].get("filed") != 본것.get(g) for g in _대가)
    if not 바뀜 and 지금 - float(_수익률.get("at") or 0) < 수익률간격:
        return False
    try:
        from app.core import memory
        if not memory.has_headroom("투자 대가 수익률"):
            return False
    except Exception:
        pass
    _수익률중[0], _수익률시도[0] = True, 지금

    def 일():
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        try:
            수익률_재기()
        except Exception as e:
            log.warning("공시 뒤 수익률 재기 실패: %s", type(e).__name__)
        finally:
            _수익률중[0] = False
    threading.Thread(target=일, daemon=True, name="guru-returns").start()
    return True


def _수익률보기(gid: str, v: dict) -> "dict | None":
    """지금 공시(공시일이 같은 것)로 잰 수익률만 — 새 분기가 들어온 뒤 옛 공시로 잰 값을 보이지 않게"""
    r = (_수익률.get("gurus") or {}).get(gid)
    if not r or r.get("since") != v.get("filed"):
        return None
    return {k: r.get(k) for k in ("since", "asof", "ret", "cover", "spy")}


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
    """저장한 보유 줄 → 화면 줄. 화면이 쓰는 칸만 보낸다(주식 수·종류는 안 쓴다 — 천 종목 가까운 곳도 다 보내니까).
    symbol: 우리 화면의 티커, 그게 없으면 결제 불이행 자료의 티커(글로만). market: 누를 수 있을 때만 'US'·'ETF'"""
    sym = 티커풀기(h, _티커표, 미국)
    잇기 = bool(sym) and (sym in 미국["syms"] or (not 미국["full"] and bool(_미국꼴.match(sym))))
    글티커 = sym or _ftd티커(h)
    설명 = ((_티커표.get("ftd") or {}).get(h.get("cusip")) or ["", ""])
    보일 = 보일이름(글티커, h, 미국, 설명[1] if len(설명) > 1 else "")
    if not 글티커 and (본 := 다른종류의_본티커(h, _티커표, 미국)):
        보일 = f"{보일이름(본, h, 미국)} (다른 종류)"     # 같은 회사의 워런트·우선주 — 보통주 화면으로 잇지 않는다
    out = {"cusip": h["cusip"], "issuer": h.get("name"), "value": h.get("value"),
           "symbol": 글티커 or None,
           "market": ("ETF" if sym in 미국["etf"] else "US") if 잇기 else None,
           "display": 보일}
    for k in ("weight", "prev_weight", "change", "change_pct", "split"):
        if k in h:
            out[k] = h[k]
    if h.get("from_name"):
        out["from_name"] = _영문다듬기(str(h["from_name"]))
    return out


def _메타(대가: dict) -> dict:
    return {k: 대가[k] for k in ("id", "name", "en", "firm", "style")}


def _흐름보기(gid: str, 보유: list[dict], 보낼: list[dict]) -> "dict | None":
    """분기별 흐름 — 오래된 분기부터 평가액·종목 수, 지금 비중 큰 흐름줄수 종목의 분기마다 비중(%).
    그 분기 상위 흐름종목수 안에 없었으면 None(안 가졌거나 아주 작았다). 두 분기가 안 되면 None"""
    분기들 = (_흐름.get(gid) or {}).get("periods") or {}
    ps = sorted(분기들)[-흐름분기수:]
    if len(ps) < 2:
        return None
    줄들 = []
    for h, 화면 in zip(보유[:흐름줄수], 보낼[:흐름줄수]):
        옛 = h.get("from_cusip")      # 번호가 바뀐 종목(본사를 옮겼다 따위)은 옛 번호로도 찾는다
        비중들 = []
        for p in ps:
            w = 분기들[p].get("w") or {}
            비중들.append(w.get(h["cusip"], w.get(옛) if 옛 else None))
        줄들.append({"cusip": h["cusip"], "symbol": 화면.get("symbol"), "market": 화면.get("market"),
                    "display": 화면.get("display"), "weights": 비중들})
    return {"periods": ps, "totals": [분기들[p].get("total") for p in ps],
            "counts": [분기들[p].get("count") for p in ps], "rows": 줄들}


def _보유업종(h: dict, sym: str, 분류: dict, 미국: dict) -> str | None:
    """보유 줄의 업종(나스닥 영문 이름) — 모르면 None. 사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아".
      1) 화면 티커와 결제 불이행 자료의 티커(우리 종목 DB 에 없는 우선주 BRKRP 도 여기엔 있다) — 꼴만 다른 것까지
      2) 같은 발행사의 다른 종목(13F 발행사 이름이 같은 것 — 버크셔 A·B, 브루커 우선주 → 브루커 보통주). 같은 회사라
         업종이 같다
      3) 나스닥이 업종을 비워 둔 해외 회사의 보충표(CNI·FERG·KSPI …) — sector_fill"""
    from app.services.market.sector_fill import 분류업종, 보충업종
    원 = ((_티커표.get("ftd") or {}).get(h.get("cusip")) or [""])[0]
    기호들 = [s for s in dict.fromkeys((sym, 원)) if s]
    for s in 기호들:
        if 업종 := 분류업종(s, 분류):
            return 업종
    for s in 미국.get("names", {}).get(이름열쇠(h.get("name"))) or []:
        if 업종 := 분류업종(s, 분류):
            return 업종
    for s in 기호들:
        if 업종 := 보충업종(s):
            return 업종
    return None


#: 이름이 ETF 인 것 — 우리 종목 DB 의 ETF 목록에 없는 상장지수상품(현물 비트코인 ETF 따위)
_ETF이름 = re.compile(r"\b(?:ETF|ETFS|ETP|ETN)\b")


def _ETF같음(h: dict) -> bool:
    """우리 종목 DB 에 없는 ETF — 13F 이름이나 결제 불이행 자료의 설명에 ETF 가 들었다(우드의 'ARK 21Shares Bitcoin
    ETF' 가 업종 원에서 '기타' 였다)"""
    설명 = (_티커표.get("ftd") or {}).get(h.get("cusip")) or []
    return bool(_ETF이름.search(f"{h.get('name') or ''} {설명[1] if len(설명) > 1 else ''}".upper()))


def _섹터비중(보유: list[dict], 미국: dict, 분류: dict) -> list[dict]:
    """업종별 비중(%) — 나스닥 분류(우리 종목 DB 가 쓰는 것)로 묶는다. ETF 는 'ETF', 모르는 것은 '기타'.
    나스닥이 비워 둔 것은 같은 회사의 다른 종목·보충표로 채운다(_보유업종). 업종을 끝내 모르는데 이름이 ETF 면 'ETF'.
    분류를 아직 못 받았으면(서버가 막 떴다) 빈 목록 — 다 '기타' 로 보이지 않게"""
    from app.services.screening.table import 업종_한글
    if not 분류:
        return []
    합: dict[str, float] = {}
    for h in 보유:
        sym = 티커풀기(h, _티커표, 미국)
        if sym and sym in 미국["etf"]:
            이름 = "ETF"
        else:
            이름 = 업종_한글(_보유업종(h, sym, 분류, 미국)) or ("ETF" if _ETF같음(h) else "기타")
        합[이름] = 합.get(이름, 0.0) + float(h.get("weight") or 0.0)
    줄 = sorted(합.items(), key=lambda x: (x[0] == "기타", -x[1]))
    return [{"name": k, "weight": round(w, 2)} for k, w in 줄 if w > 0]


_빈분류: dict = {}


def _나스닥분류() -> dict:
    """{심볼: (업종, 산업, 국가)}. 상세의 캐시 열쇠가 이것의 id 를 쓰므로, 비었을 때도 늘 같은 빈 dict 를
    돌려준다(부를 때마다 새 {} 면 열쇠가 매번 달라 지어 둔 상세를 못 쓴다)"""
    try:
        from app.services.market.ranking_service import 나스닥_분류
        return 나스닥_분류() or _빈분류
    except Exception:
        return _빈분류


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
        "returns": _수익률보기(대가["id"], v),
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


def _한글판() -> int:
    try:
        from app.services.listings.ticker_service import ko_version
        return ko_version()
    except Exception:
        return 0


def 목록() -> dict:
    """대가 목록(요약) + 모두의 선택. 읽기만 한다 — 받기는 스케줄러가 맡긴다(주기_확인)"""
    갱신 = _받는중()
    d = 자료()
    미국 = _미국표()
    기준 = 기준분기()
    열쇠 = ("list", _판[0], id(미국), 기준, _한글판())
    if _화면캐시.get("list", (None,))[0] != 열쇠:
        값 = {"gurus": [_요약(x, d.get(x["id"]), 기준, 미국) for x in 대가들],
             "consensus": _모두의선택(d, 기준, 미국), "basis_period": 기준}
        _화면캐시["list"] = (열쇠, 값)
    값 = _화면캐시["list"][1]
    return {**값, "refreshing": 갱신, "failed": bool(_상태["failed"]) and not d,
            "needs_contact": bool(_상태.get("needs_contact")) and not d}


def 상세(대가id: str) -> "dict | None":
    """대가 한 명의 보유 종목 전부(평가액 큰 것부터) · 다 판 종목 · 거르기 탭의 수(counts — 전부로 센다).
    모르는 id 면 None. 같은 판(자료·종목 DB·한글 이름)이면 지어 둔 것을 쓴다"""
    대가 = _대가.get(대가id)
    if not 대가:
        return None
    갱신 = _받는중()
    v = 자료().get(대가id)
    if not v:
        return {**_메타(대가), "loaded": False, "refreshing": 갱신,
                "failed": bool(_상태["failed"]) and not 갱신,
                "needs_contact": bool(_상태.get("needs_contact")) and not 갱신}
    미국 = _미국표()
    기준 = 기준분기()
    분류 = _나스닥분류()
    열쇠 = (_판[0], id(미국), 기준, _한글판(), id(분류), len(분류))
    캐시 = _화면캐시.get("detail:" + 대가id)
    if not 캐시 or 캐시[0] != 열쇠:
        보유 = v.get("holdings") or []
        판것 = v.get("sold") or []
        보낼 = [_붙이기(h, 미국) for h in 보유[:보낼종목수]]
        나머지 = 보유[보낼종목수:]
        세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce", "same")}
        값 = {
            **_메타(대가), "loaded": True,
            "filer": v.get("filer"), "cik": v.get("cik"),
            "period": v["period"], "filed": v["filed"], "amended": v.get("amended", False),
            "prev_period": v.get("prev_period"), "prev_total": v.get("prev_total"),
            "total": v["total"], "count": v["count"], "stale": v["period"] < 기준, "basis_period": 기준,
            "holdings": 보낼,
            # 예전 화면(배포가 엇갈린 몇 분)이 읽는 칸 — 이제 다 보내 늘 0 이다
            "rest": {"count": len(나머지), "value": sum(h["value"] for h in 나머지),
                     "weight": round(sum(h.get("weight") or 0 for h in 나머지), 4)},
            "sold": [_붙이기(h, 미국) for h in 판것[:보낼매도수]],
            "sold_count": len(판것),
            "counts": {"all": len(보유), **세기, "sold": len(판것)},
            "options": v.get("options") or {"count": 0, "value": 0},
            "bonds": v.get("bonds") or {"count": 0, "value": 0},
            "source_url": ARCHIVE_URL.format(cik=v.get("cik"), acc=str(v.get("accession") or "").replace("-", "")),
            "flow": _흐름보기(대가id, 보유, 보낼),
            "sectors": _섹터비중(보유, 미국, 분류),
            "returns": _수익률보기(대가id, v),
        }
        캐시 = _화면캐시["detail:" + 대가id] = (열쇠, 값)
    return {**캐시[1], "refreshing": 갱신}


#: 종목 기호 꼴 — 프론트(utils/종목주소)·서버(_공용._SYMBOL_PATTERN)와 같다
_종목꼴 = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,19}$")


def 가진대가(symbol: str) -> "dict | None":
    """종목 상세의 '이 종목을 가진 투자 대가' — 최근 13F 에 이 종목을 담은 대가(비중 큰 순)와 이번 분기에 다 판 대가.
    같은 회사의 다른 종류(구글 GOOGL·GOOG)는 따로다 — 종목 화면이 종류마다 따로라서. 기호 꼴이 아니면 None"""
    sym = str(symbol or "").strip().upper()
    if not _종목꼴.match(sym):
        return None
    d = 자료()
    미국 = _미국표()
    기준 = 기준분기()
    열쇠 = (_판[0], id(미국), 기준)
    if _화면캐시.get("holders", (None,))[0] != 열쇠:
        가진: dict[str, list[dict]] = {}
        판: dict[str, list[dict]] = {}
        for 대가 in 대가들:
            v = d.get(대가["id"])
            if not v:
                continue
            공통 = {**_메타(대가), "period": v["period"], "stale": v["period"] < 기준}
            for h in v.get("holdings") or []:
                s = 티커풀기(h, _티커표, 미국)
                if s:
                    가진.setdefault(s, []).append({
                        **공통, "weight": h.get("weight"), "value": h.get("value"), "change": h.get("change"),
                        "change_pct": h.get("change_pct"), "split": h.get("split")})
            for h in v.get("sold") or []:
                s = 티커풀기(h, _티커표, 미국)
                if s:
                    판.setdefault(s, []).append({**공통, "prev_weight": h.get("prev_weight"), "value": h.get("value")})
        for 줄들 in 가진.values():
            줄들.sort(key=lambda x: (x["stale"], -(x["weight"] or 0)))
        for 줄들 in 판.values():
            줄들.sort(key=lambda x: -(x["prev_weight"] or 0))
        _화면캐시["holders"] = (열쇠, {"held": 가진, "sold": 판})
    색인 = _화면캐시["holders"][1]
    # 주소가 'BRK.B'·'BRK/B' 여도 우리 DB 의 'BRK-B' 로 — 예전엔 점 꼴이면 아무도 안 가진 것으로 나왔다
    if sym not in 색인["held"] and sym not in 색인["sold"]:
        sym = sym.replace(".", "-")
    return {"symbol": sym, "holders": 색인["held"].get(sym, []), "sold": 색인["sold"].get(sym, []),
            "basis_period": 기준, "loaded": any(d.get(x["id"]) for x in 대가들)}
