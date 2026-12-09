"""
공모주 상장일 시초가 예측 — '공모주' 메뉴.

자료
----
38커뮤니케이션(www.38.co.kr)의 세 목록을 종목 이름으로 합친다.

  · 수요예측결과  — 희망공모가 밴드, 확정 공모가, 공모금액, 기관경쟁률, 의무보유확약
  · 공모주 청약일정 — 청약일, 청약경쟁률
  · 신규상장      — 상장일, 공모가, 시초가, 첫날 종가

표는 칸의 '자리' 가 아니라 머리글 이름으로 읽는다. 사이트가 칸을 하나 넣거나
빼도 그대로 읽히고, 머리글 이름이 바뀌어 못 읽으면 지금 머리글이 무엇인지를
관리자 화면 '공모주 …' 줄에 남긴다. 이 코드를 만든 환경은 바깥 사이트에
나갈 수 없어서 실제 페이지를 열어 맞춰 보지 못했다 — 처음 배포되는 회차에
그 줄이 답이다.

받은 것은 종목별 기록으로 DB 에 쌓는다(ipo_snapshots). 평소에는 목록의 앞쪽
몇 쪽만 다시 받으므로, 지난 공모주는 DB 에 남아 있어야 견줄 과거가 생긴다.
처음에는(쌓인 것이 모자라면) 새 규칙이 시작된 때까지 거슬러 받는다.

예측
----
2023-06-26 상장분부터 첫날 가격 범위가 공모가의 60~400% 로 바뀌었다. 그 전에는
시초가가 공모가의 90~200% 안에서만 정해져 '2배' 에서 막혀 있었다 — 지금과
견줄 수 없으므로 그날 이후 상장만 쓴다.

맞히는 값은 '시초가 ÷ 공모가' 의 로그다. 두 가지를 같이 쓴다.

  · 비슷했던 공모주 — 기관경쟁률·의무보유확약·청약경쟁률·밴드 안 위치·공모금액·
    최근 공모주 분위기가 가까운 과거 공모주들. 범위(가운데 절반)와 확률
    (따블 이상, 공모가 아래)도 여기서 나온다. 화면에 그 종목들을 그대로 보여 준다.
  · 회귀(릿지) — 같은 항목으로 세운 직선 모델.

둘의 가운데를 예측값으로 한다. 그리고 시간 순서대로 걸어가며 — 그때까지
상장한 것만으로 다음 공모주를 맞혀 보며 — 얼마나 맞았는지를 함께 보여 준다.
스팩·리츠는 성격이 달라 저희끼리만 견준다.

분위기를 재는 법(직전 10곳 평균 / 요즘 상장일수록 크게), '최근 오차 보정'
(직전 몇 곳이 예측보다 높게·낮게 시작한 만큼 반쯤 따라간다), 상세 페이지에서 읽은
유통물량·균등 수량·구주매출 비중까지 견주는지를 엮은 여덟 방식에, 넓게 보는 보정
(직전 8곳 오차를 모두)과 여러 방식의 평균을 더한 열 방식을 모두 걸어가며 맞혀 보고,
맞힐 날까지 가장 잘 맞아 온 방식을 쓴다(방식들).
"""
from __future__ import annotations

import bisect
import logging
import math
import os
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

import httpx

from app.core.http import SSL

log = logging.getLogger(__name__)

KST = timezone(timedelta(hours=9))

#: 이날 상장분부터 첫날 가격 범위가 공모가의 60~400% 다(그 전에는 시초가 90~200%)
새규칙_시작 = date(2023, 6, 26)
하한배율, 상한배율 = 0.6, 4.0

#: 자료 원천. https 가 안 되면 http 로 한 번 더 묻는다
_바탕들 = [os.getenv("IPO_SOURCE_BASE", "https://www.38.co.kr"), "http://www.38.co.kr"]
#: 수요예측은 두 쪽이다 — 결과(o=r1: 기관경쟁률·의무보유확약)와 일정(o=r: 수요예측일·
#: 밴드·확정공모가·공모금액). 처음에는 o=r 을 결과로 알고 읽었는데, 배포해 보니 그
#: 표의 머리글이 '종목명 | 수요예측일 | 희망공모가(원) | 확정공모가 | 공모금액(백만) |
#: 주간사' 였다 — 경쟁률·확약이 없다. 일정 쪽도 공모금액을 주므로 같이 읽는다.
_목록경로 = {
    "수요예측": "/html/fund/index.htm?o=r1",
    "수요예측일정": "/html/fund/index.htm?o=r",
    "청약": "/html/fund/index.htm?o=k",
    "신규상장": "/html/fund/index.htm?o=nw",
}
#: 관리자 화면 '데이터 수집' 줄 이름
_건강이름 = {"수요예측": "공모주 수요예측", "수요예측일정": "공모주 수요예측일정",
            "청약": "공모주 청약일정", "신규상장": "공모주 신규상장"}

_H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://www.38.co.kr/",
}

#: 평소 다시 받는 쪽 수 / 처음 거슬러 받을 때의 최대 쪽 수.
#: 처음 배포에서 청약일정이 30쪽에 420줄(쪽당 14줄)이었다 — 새 규칙 시작(2023-06)
#: 까지 닿으려면 30쪽으로는 모자랄 수 있다. 그 날짜에 닿으면 알아서 멈춘다
평소_쪽수 = int(os.getenv("IPO_PAGES", 2))
거슬러_쪽수 = int(os.getenv("IPO_BACKFILL_PAGES", 50))
#: 목록을 다시 받는 간격(초). 6시간이던 것을 30분으로 — 상장한 날 시초가가 몇 시간 늦게
#: 들어왔다(사용자: "자료를 항상 더 빨리 받도록 해줘"). 목록은 넷 × 평소_쪽수 쪽이라 가볍다
갱신간격 = int(os.getenv("IPO_REFRESH_SEC", 30 * 60))
#: 상장 전 공모주의 상세 페이지를 다시 받는 간격(초). 공모주마다 한 쪽씩이라 목록보다 무겁고,
#: 값(균등·비례)은 청약이 끝날 때쯤 한 번 바뀐다 — 목록보다 느슨하게
상세_갱신간격 = int(os.getenv("IPO_DETAIL_REFRESH_SEC", 3600))
#: 하나도 못 받았으면 이만큼은 다시 묻지 않는다(초) — 막힌 동안 화면을 열 때마다
#: 원천을 두드리지 않게
실패쉼 = int(os.getenv("IPO_RETRY_SEC", 600))
#: 쪽 사이에 쉬는 시간(초) — 남의 사이트를 몰아서 두드리지 않는다
쪽_쉼 = float(os.getenv("IPO_PAGE_PAUSE", 0.3))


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


# ── 표 읽기 ────────────────────────────────────────────────
def _표들(html: str) -> list:
    """페이지의 표마다 줄 목록. 칸은 (글자, 링크).

    표가 표 안에 겹겹이 든 페이지다(바깥은 화면 틀). 줄과 칸은 자기 표의
    것만 담는다 — 안 그러면 바깥 표의 한 칸에 안쪽 표 전체 글자가 들어간다."""
    from bs4 import BeautifulSoup
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        soup = BeautifulSoup(html, "html.parser")
    out = []
    for t in soup.find_all("table"):
        줄들 = []
        for tr in t.find_all("tr"):
            if tr.find_parent("table") is not t:
                continue
            칸들 = []
            for c in tr.find_all(["td", "th"]):
                if c.find_parent("tr") is not tr:
                    continue
                a = c.find("a")
                칸들.append((" ".join(c.get_text(" ", strip=True).split()),
                             (a.get("href") or "") if a else ""))
            if 칸들:
                줄들.append(칸들)
        if 줄들:
            out.append(줄들)
    return out


def _말(s: str) -> str:
    """머리글 견주기용 — 빈칸과 괄호 속 단위를 뺀다('공모가(원)' → '공모가')."""
    return re.sub(r"\s+", "", re.sub(r"\(.*?\)", "", str(s or "")))


def _칸찾기(머리글: list, 규칙: dict) -> "dict | None":
    """규칙: 칸 이름 → (꼭 있어야 할 것인가, [들어 있을 말 후보…], [들어 있으면 안 될 말…]).

    칸마다 다른 칸이어야 한다 — 한 칸에 모든 말이 들어 있으면(바깥 화면 틀의
    한 칸이 안쪽 표 전체를 품은 경우) 표가 아니다."""
    말들 = [_말(h) for h in 머리글]
    자리: dict = {}
    for 이름, (꼭, 후보, 빼기) in 규칙.items():
        for i, h in enumerate(말들):
            if i in 자리.values():
                continue
            if any(k in h for k in 후보) and not any(x in h for x in 빼기) and len(h) <= 12:
                자리[이름] = i
                break
        if 이름 not in 자리 and 꼭:
            return None
    return 자리


def _표에서(html: str, 규칙: dict) -> "tuple[list[dict], str]":
    """규칙에 맞는 머리글을 가진 표를 찾아 줄마다 {칸이름: (글자, 링크)} 로. (줄들, 실패 이유)

    못 찾으면 '자료 표처럼 생긴 것'(첫 줄과 칸 수가 같은 줄이 가장 많은 표)의
    첫 줄을 이유에 붙인다 — 머리글 이름이 바뀌었으면 무엇으로 바뀌었는지 보인다."""
    닮은표: "tuple[int, str] | None" = None
    for 줄들 in _표들(html):
        for i, 줄 in enumerate(줄들[:4]):
            자리 = _칸찾기([c[0] for c in 줄], 규칙)
            if not 자리:
                continue
            결과 = []
            for 다음 in 줄들[i + 1:]:
                if len(다음) <= max(자리.values()):
                    continue
                결과.append({k: 다음[j] for k, j in 자리.items()})
            return 결과, ""
        칸수 = len(줄들[0])
        if 칸수 >= 4:
            같은줄 = sum(1 for z in 줄들 if len(z) == 칸수)
            if not 닮은표 or 같은줄 > 닮은표[0]:
                닮은표 = (같은줄, " | ".join(c[0] for c in 줄들[0])[:80])
    return [], ("표를 못 찾음" + (f" — 원천 표 머리글(그대로): {닮은표[1]}" if 닮은표 else ""))


def _번호(링크: str) -> str:
    m = re.search(r"[?&]no=(\d+)", 링크 or "")
    return m.group(1) if m else ""


def _상세주소(링크: str) -> dict:
    """목록 이름 칸의 링크 → {"no": 상세 페이지 번호}. 번호가 없으면 진단용으로 링크를
    그대로 남긴다({"link"}) — 관리자 화면에서 무엇이 걸려 있었는지 보이게."""
    if 번호 := _번호(링크):
        return {"no": 번호}
    return {"link": 링크[:120]} if 링크 else {}


_이름칸 = (True, ["기업명", "종목명", "회사명"], [])
#: 주관사 칸 — 원천(38)은 옛 용어 '주간사' 로 적어서 둘 다 찾는다. 화면 글은 표준 용어 '주관사'

_규칙 = {
    "수요예측": {
        "이름": _이름칸,
        "예측일": (False, ["예측일"], []),
        "희망": (False, ["희망"], []),
        "공모가": (False, ["공모가", "확정가"], ["희망", "대비", "/"]),
        "금액": (False, ["공모금액", "금액"], []),
        "기관": (True, ["경쟁률"], []),
        "확약": (True, ["확약"], []),
        "주관사": (False, ["주관사", "주간사"], []),
    },
    "수요예측일정": {
        "이름": _이름칸,
        "예측일": (True, ["예측일"], []),
        "희망": (True, ["희망"], []),
        "공모가": (False, ["확정공모가", "확정", "공모가"], ["희망", "대비", "/"]),
        "금액": (False, ["공모금액", "금액"], []),
        "주관사": (False, ["주관사", "주간사"], []),
    },
    "청약": {
        "이름": _이름칸,
        "일정": (True, ["일정", "청약일"], []),
        "공모가": (False, ["확정공모가", "확정"], ["희망"]),
        "희망": (False, ["희망"], []),
        "청약": (True, ["경쟁률"], []),
        "주관사": (False, ["주관사", "주간사"], []),
    },
    "신규상장": {
        "이름": _이름칸,
        "상장일": (True, ["상장일"], []),
        "공모가": (True, ["공모가"], ["대비", "/", "희망"]),
        "시초가": (True, ["시초가"], ["/", "대비"]),
        "종가": (False, ["첫날종가", "첫날"], []),
    },
}


def 읽기_수요예측(html: str) -> "tuple[list[dict], str]":
    줄들, 이유 = _표에서(html, _규칙["수요예측"])
    out = []
    for z in 줄들:
        이름 = z["이름"][0]
        if not 이름 or 이름 in ("기업명", "종목명"):
            continue
        기관 = _경쟁률(z["기관"][0])
        out.append({
            "name": 이름, **_상세주소(z["이름"][1]),
            **_일정칸(z),
            "inst_ratio": 기관,
            "lockup_pct": _확약(z["확약"][0], 기관),
        })
    return out, 이유 if not out else ""


def _확약(글, 기관: "float | None") -> "float | None":
    """의무보유확약 — 원천은 확약이 하나도 없으면(0%) 목록에 '-' 로 적는다. 엠비디(2026-11)가 목록은 '-', 상세
    페이지는 '의무보유확약 0.00%'(15일·1개월·3개월 확약 모두 0)였다. 그래서 기관경쟁률이 나왔는데 확약 칸이 '-'·빈칸이면
    0%. 경쟁률도 없으면 아직 결과 전이라 모른다(None). 예전에는 '-' 를 늘 '모름' 으로 읽어, 확약 0% 공모주가 청약
    날까지 예측이 없었다(사용자: "공모청약날인데도 공모가예측이 안되는 종목이 있어")"""
    v = _퍼센트(글)
    if v is None and 기관 is not None and str(글 or "").strip() in ("-", "—", "–", ""):
        return 0.0
    return v


def _일정칸(z: dict) -> dict:
    """수요예측 두 표에 함께 있는 칸 — 있는 것만."""
    r: dict = {}
    if "예측일" in z:
        r["forecast_date"] = _iso(_날짜(z["예측일"][0]))
    if "희망" in z:
        r["band_low"], r["band_high"] = _범위(z["희망"][0])
    if "공모가" in z:
        r["offer_price"] = _수(z["공모가"][0])
    if "금액" in z:
        r["offer_amount"] = _수(z["금액"][0])
    if "주관사" in z:
        r["underwriter"] = z["주관사"][0]
    return r


def 읽기_수요예측일정(html: str) -> "tuple[list[dict], str]":
    줄들, 이유 = _표에서(html, _규칙["수요예측일정"])
    out = []
    for z in 줄들:
        이름 = z["이름"][0]
        if not 이름 or 이름 in ("기업명", "종목명"):
            continue
        out.append({"name": 이름, **_상세주소(z["이름"][1]), **_일정칸(z)})
    return out, 이유 if not out else ""


def 읽기_청약(html: str) -> "tuple[list[dict], str]":
    줄들, 이유 = _표에서(html, _규칙["청약"])
    out = []
    for z in 줄들:
        이름 = z["이름"][0]
        if not 이름 or 이름 in ("기업명", "종목명"):
            continue
        시작, 끝 = _기간(z["일정"][0])
        r = {
            "name": 이름, **_상세주소(z["이름"][1]),
            "sub_start": _iso(시작), "sub_end": _iso(끝),
            "sub_ratio": _경쟁률(z["청약"][0]),
            "underwriter": z["주관사"][0] if "주관사" in z else None,
        }
        if "공모가" in z:
            r["offer_price"] = _수(z["공모가"][0])
        if "희망" in z:
            r["band_low"], r["band_high"] = _범위(z["희망"][0])
        out.append(r)
    return out, 이유 if not out else ""


def 읽기_신규상장(html: str) -> "tuple[list[dict], str]":
    줄들, 이유 = _표에서(html, _규칙["신규상장"])
    out = []
    for z in 줄들:
        이름 = z["이름"][0]
        if not 이름 or 이름 in ("기업명", "종목명"):
            continue
        out.append({
            "name": 이름, **_상세주소(z["이름"][1]),
            "list_date": _iso(_날짜(z["상장일"][0])),
            "offer_price": _수(z["공모가"][0]),
            "open_price": _수(z["시초가"][0]),
            "close_price": _수(z["종가"][0]) if "종가" in z else None,
        })
    return out, 이유 if not out else ""


_읽기 = {"수요예측": 읽기_수요예측, "수요예측일정": 읽기_수요예측일정,
        "청약": 읽기_청약, "신규상장": 읽기_신규상장}
#: 쪽을 넘기다 멈출 때 볼 날짜 칸
_날짜칸 = {"수요예측": "forecast_date", "수요예측일정": "forecast_date",
          "청약": "sub_start", "신규상장": "list_date"}


def _iso(d: "date | None") -> "str | None":
    return d.isoformat() if d else None


def _d(s) -> "date | None":
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


# ── 받기 ──────────────────────────────────────────────────
_좋은바탕: "str | None" = None


def _글로(r) -> str:
    """38 은 EUC-KR(cp949) 이다. 알려 주는 것이 utf-8 이면 그것을 따른다."""
    본 = r.content
    알림 = (r.headers.get("content-type") or "").lower()
    머리 = 본[:2048].decode("ascii", "ignore").lower()
    if "utf-8" in 알림 or "charset=utf-8" in 머리:
        return 본.decode("utf-8", "replace")
    return 본.decode("cp949", "replace")


def _받기(목록: str, 쪽: int) -> "tuple[str | None, str]":
    """(본문, 실패 이유)"""
    return _경로받기(f"{_목록경로[목록]}&page={쪽}")


def _경로받기(경로: str) -> "tuple[str | None, str]":
    """원천의 한 쪽 — https 가 안 되면 http 로. (본문, 실패 이유)"""
    global _좋은바탕
    이유 = ""
    for 바탕 in ([_좋은바탕] if _좋은바탕 else []) + [b for b in _바탕들 if b != _좋은바탕]:
        try:
            r = httpx.get(f"{바탕}{경로}", headers=_H, timeout=12,
                          verify=SSL, follow_redirects=True)
        except Exception as e:
            이유 = f"연결 실패({type(e).__name__})"
            continue
        if r.status_code != 200:
            이유 = f"HTTP {r.status_code}"
            continue
        _좋은바탕 = 바탕
        return _글로(r), ""
    return None, 이유


def _목록받기(목록: str, 쪽수: int) -> "tuple[list[dict], str]":
    """한 목록을 앞에서부터 쪽수만큼. 새 규칙보다 한참 앞 것이 나오면 멈춘다."""
    모음: list = []
    이유 = ""
    지난이름: set = set()
    멈출날 = 새규칙_시작 - timedelta(days=60)
    for 쪽 in range(1, 쪽수 + 1):
        본문, 이유 = _받기(목록, 쪽)
        if 본문 is None:
            break
        줄들, 이유 = _읽기[목록](본문)
        이름들 = {r["name"] for r in 줄들}
        if not 줄들 or 이름들 <= 지난이름:      # 끝 쪽을 넘으면 같은 쪽을 다시 준다
            break
        모음 += 줄들
        지난이름 |= 이름들
        날짜들 = [d for r in 줄들 if (d := _d(r.get(_날짜칸[목록])))]
        if 날짜들 and max(날짜들) < 멈출날:
            break
        if 쪽 < 쪽수 and 쪽_쉼:
            time.sleep(쪽_쉼)
    return 모음, ("" if 모음 else 이유 or "빈손")


# ── 상세 페이지 ────────────────────────────────────────────
#: 목록에 없는 값 — 상장일 유통가능물량, 균등 배정 수량, 청약 건수, 비례 경쟁률,
#: 구주매출 비중. 공모주마다 38 상세 페이지(목록의 이름 칸이 가리키는 o=v&no=…)를
#: 한 번씩 더 받아 읽는다.
#:
#: 이 코드를 만든 환경은 38 에 나갈 수 없어서 실제 상세 페이지를 열어 보지 못했다.
#: 그래서 칸 자리가 아니라 '유통가능' · '균등' 같은 말을 찾아 읽고(이름칸 → 값칸, 안 되면
#: 페이지 글 전체), 몇 곳에서 무엇을 읽었는지와 페이지에 있던 칸 이름들을 관리자 화면
#: '공모주 상세' 줄에 남긴다 — 수요예측 목록 때처럼 첫 배포에서 그 줄이 답이다
_상세경로 = "/html/fund/?o=v&no={no}&l=&page=1"
#: 상세 페이지 사이에 쉬는 시간(초) / 한 번에 받는 최대 곳 수(처음엔 지난 것까지 모두)
상세_쉼 = float(os.getenv("IPO_DETAIL_PAUSE", 0.5))
상세_한번 = int(os.getenv("IPO_DETAIL_MAX", 400))
#: 상세 값의 화면 이름 — 관리자 진단 줄과 같은 순서
_상세이름 = {"float_pct": "유통물량", "equal_shares": "균등", "sub_accounts": "청약건수",
            "prop_ratio": "비례", "old_pct": "구주매출"}
#: 상세 페이지에서 읽는 값 전부
_상세칸 = ("float_pct", "float_shares", "equal_shares", "sub_accounts", "prop_ratio", "old_pct", "total_shares")
#: 상세 페이지 읽는 법(읽기_상세)의 판 — 읽는 법을 고치면 올린다.
#: 상장한 공모주는 상세를 한 번 받으면 끝낸다(detail_done). 그래서 1077ada 에서 '유통물량'·
#: '균등 몫' 읽기를 넓혔어도 이미 받아 둔 지난 공모주 수백 곳은 옛 읽기 그대로였다(사용자:
#: "유통물량과 균등수량, 구주매출은 여전히 안나와"). 판이 다른 것은 다시 받아 새로 읽는다
상세판 = 2
#: 관리자 '공모주 상세' 줄의 단서 — 서버가 뜬 뒤 받은 페이지들에서 모은다. 차례마다 받는 곳이
#: 다르다(상장 전 몇 곳만이거나 0곳). 그 차례 것만 적으면 수백 곳을 다시 읽은 때의 단서가 사라진다
_진단보관: dict = {"글": {}, "본말": set(), "칸": [], "본곳": 0}

_주수 = r"([\d,]+(?:\.\d+)?)\s*주"
_몫 = r"([\d]+(?:\.\d+)?)\s*%"


def _칸쌍(html: str) -> list:
    """표의 줄마다 (이름칸, 값칸) 쌍 — '총공모주식수 | 1,500,000주 | 액면가 | 500원' 같은 줄.
    이름칸은 빈칸을 뺀 짧은 글자만(바깥 화면 틀이 품은 긴 글은 이름이 아니다)."""
    쌍 = []
    for 줄들 in _표들(html):
        for 줄 in 줄들:
            글들 = [c[0] for c in 줄]
            for i in range(0, len(글들) - 1, 2):
                이름 = re.sub(r"\s+", "", 글들[i])
                if 이름 and len(이름) <= 20 and not re.search(r"\d", 이름):
                    쌍.append((이름, 글들[i + 1]))
    return 쌍


def 읽기_상세(html: str) -> dict:
    """상세 페이지 → 읽은 값만 {float_shares, float_pct, equal_shares, sub_accounts,
    prop_ratio, old_pct, total_shares} + "_칸": 페이지의 이름칸들(진단용)."""
    from bs4 import BeautifulSoup
    쌍 = _칸쌍(html)
    try:
        글 = " ".join(BeautifulSoup(html, "lxml").get_text(" ").split())
    except Exception:
        글 = " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())

    def 값(말: str) -> str:
        """이름칸에 말이 든 값칸들을 이어서 — 없으면 ''"""
        return " ".join(v for 이름, v in 쌍 if 말 in 이름)

    def 찾기(본: str, 꼴: str) -> "re.Match | None":
        return re.search(꼴, 본) if 본 else None

    out: dict = {}
    # 상장일 유통가능물량 — '3,500,000주 (35.2%)' · '35.20%'. '유통가능' 말고 '유통물량'·
    # '유통주식' 으로 적기도 한다('유통제한'·'비유통' 은 아니다). 이름칸이 없으면 글 전체에서
    유통 = " ".join(v for 이름, v in 쌍 if re.search(r"유통(?:가능|물량|주식)", 이름)) \
        or (m.group(0) if (m := re.search(r"(?<!비)유통\s*(?:가능|물량|주식)[^%]{0,80}?%", 글)) else "")
    if m := 찾기(유통, _몫):
        if 0 < (v := float(m.group(1))) <= 100:
            out["float_pct"] = v
    if m := 찾기(유통, _주수):
        out["float_shares"] = float(m.group(1).replace(",", ""))
    # 균등 배정 수량(계좌당) — '2주' · '약 1.53주'. 균등 몫 전체('750,000주')만 적혀 있으면
    # 아래에서 청약 건수로 나눈다. '최소청약 10주' 는 배정 수량이 아니라 청약 단위다 — 빼고 읽는다
    최소청약 = r"최소\s*청약[^\d]{0,10}[\d,]+\s*주"
    균등 = re.sub(최소청약, "", 값("균등")) or (
        m.group(0) if (m := re.search(r"균등[^\d]{0,25}?[\d.,]+\s*주", re.sub(최소청약, "", 글))) else "")
    균등몫 = None
    if m := 찾기(균등, _주수):
        v = float(m.group(1).replace(",", ""))
        if 0 < v < 1000:
            out["equal_shares"] = v
        elif v >= 1000:
            균등몫 = v
    # 청약 건수 — '152,345건'
    건수 = 값("청약건수") or 값("청약자수") or (
        m.group(0) if (m := re.search(r"청약\s*(?:건수|자\s*수)[^\d]{0,10}?[\d,]+", 글)) else "")
    if (m := 찾기(건수, r"([\d,]{2,})")) and (v := float(m.group(1).replace(",", ""))) > 0:
        out["sub_accounts"] = v
    if "equal_shares" not in out and 균등몫 and out.get("sub_accounts"):
        out["equal_shares"] = round(균등몫 / out["sub_accounts"], 2)
    # 비례 경쟁률 — '비례 2,468.13:1' (청약경쟁률 칸 안에 함께 적혀 있기도 하다)
    if m := re.search(r"비례[^\d]{0,20}?([\d,]+(?:\.\d+)?)\s*(?::|대)\s*1", 글):
        out["prop_ratio"] = _경쟁률(m.group(1))
    # 구주매출 비중 — '신주모집 : 1,200,000 주 (80%) / 구주매출 : 300,000 주 (20%)'.
    # 신주만 적혀 있으면 0
    if m := re.search(r"구주\s*매출[^\d%]{0,15}?[\d,]+\s*주[^%\d]{0,15}?\(?\s*" + _몫, 글):
        out["old_pct"] = float(m.group(1))
    elif ("신주모집" in 글 and "구주" not in 글) or re.search(r"구주\s*매출\s*[:：]?\s*(?:-|0\s*주|없음)", 글):
        out["old_pct"] = 0.0
    if m := 찾기(값("총공모주식수") or 값("공모주식수"), _주수):
        out["total_shares"] = float(m.group(1).replace(",", ""))
    out["_칸"] = list(dict.fromkeys(이름 for 이름, _ in 쌍))[:40]
    # 원문 조각 — 못 읽은 값이 페이지에 어떻게 적혀 있는지 관리자 화면에서 보이게. 숫자와
    # 단위(주·%·명·건)가 뒤따르는 자리를 먼저 고른다 — 메뉴·안내 글에 먼저 나온 말은 단서가 못 된다
    out["_글"] = {}
    for 말 in ("균등", "유통"):
        if 자리 := [m.start() for m in re.finditer(말, 글)]:
            i = next((i for i in 자리 if re.search(r"\d[\d,.]*\s*(?:주|%|명|건)", 글[i:i + 40])), 자리[0])
            out["_글"][말] = 글[max(0, i - 8):i + 42]
    return out


def _상세볼때(r: dict) -> bool:
    """새 규칙보다 한참 앞 것은 상세를 받지 않는다(견줄 때 안 쓴다)."""
    날짜들 = [d for f in ("list_date", "sub_end", "forecast_date") if (d := _d(r.get(f)))]
    return not 날짜들 or max(날짜들) >= 새규칙_시작 - timedelta(days=60)


def _상세받을것(기록: dict, 지금: float) -> list:
    """상세 페이지를 (다시) 받을 공모주 열쇠들 — 아직 안 받은 것, 지금과 다른 판(상세판)으로 읽은
    것, 그리고 상장 전이라 값이 바뀌는 것(상세_갱신간격마다). 상장한 뒤에 지금 판으로 한 번 받았으면
    끝이다. 새 규칙보다 한참 앞 것은 받지 않는다."""
    out = []
    for k, r in 기록.items():
        # 일정표에서 빠진 것(철회·연기 — _빠진것_표시)은 상장 전이어도 다시 받지 않는다
        if not r.get("no") or not _상세볼때(r) or r.get("gone"):
            continue
        if r.get("detail_ver") == 상세판 and (
                r.get("detail_done") or 지금 - float(r.get("detail_at") or 0) < 상세_갱신간격):
            continue
        out.append(k)
    # 받은 적 없는 것 → 옛 판으로 읽은 것 → 다시 볼 때가 된 것. 그 안에서는 최근 것부터
    out.sort(key=lambda k: (bool(기록[k].get("detail_at")) + (기록[k].get("detail_ver") == 상세판),
                            -(_d(기록[k].get("list_date") or 기록[k].get("sub_end")) or date.min).toordinal()))
    return out[:상세_한번]


def 상세채우기(기록: dict, 저장=None) -> dict:
    """상세 페이지를 받아 기록에 붙인다. 진단 {받음, 실패, 이유, 항목별 읽은 곳 수, 칸 이름}.

    저장 — 50곳마다 불러 중간 결과를 남긴다(처음엔 수백 곳이라 서버가 도중에 다시 떠도
    처음부터가 아니게)."""
    from collections import Counter
    지금 = time.time()
    받음, 실패, 이유 = 0, 0, ""
    칸들: Counter = Counter()
    못읽은글: dict = {}      # 말 → 그 값을 못 읽은 페이지의 원문 조각 — 고칠 단서
    본말: set = set()        # 페이지에 나오기는 한 말
    for i, k in enumerate(_상세받을것(기록, 지금)):
        r = 기록[k]
        본문, 이유_ = _경로받기(_상세경로.format(no=r["no"]))
        if 본문 is None:
            실패, 이유 = 실패 + 1, 이유_
            if 실패 >= 3 and not 받음:      # 막혀 있으면 수백 번 두드리지 않는다
                break
            continue
        읽음 = 읽기_상세(본문)
        칸들.update(읽음.pop("_칸"))
        for 말, 조각 in 읽음.pop("_글").items():
            본말.add(말)
            if {"균등": "equal_shares", "유통": "float_pct"}[말] not in 읽음:
                못읽은글[말] = 조각
        # 같은 판이면 이번에 빠진 값도 알던 대로 둔다(상장 전 페이지는 값이 잠깐 빠지기도 한다).
        # 판이 바뀌었으면 옛 판이 읽은 값은 버린다 — 잘못 읽었던 값이 남지 않게
        바탕 = r if r.get("detail_ver") == 상세판 else {f: v for f, v in r.items() if f not in _상세칸}
        기록[k] = {**바탕, **읽음, "detail_at": 지금, "detail_done": bool(r.get("open_price")),
                  "detail_ver": 상세판}
        받음 += 1
        if 저장 and 받음 % 50 == 0:
            저장(기록)
        if 상세_쉼:
            time.sleep(상세_쉼)
    읽은수 = {f: sum(1 for r in 기록.values() if r.get(f) is not None) for f in _상세이름}
    return {"받음": 받음, "실패": 실패, "이유": 이유, "읽은수": 읽은수,
            "칸": [c for c, _ in 칸들.most_common(15)], "글": 못읽은글, "본말": 본말}


def _상세진단글(진단: dict, 기록: dict) -> str:
    """관리자 '공모주 상세' 줄 — 이번에 받은 곳, 항목별로 값을 읽은 곳(누적), 페이지에 있던 칸 이름,
    균등·유통을 못 읽은 페이지의 원문 조각(다 읽었으면 '다 읽음', 어느 페이지에도 없으면 '페이지에 없음')"""
    받은적 = sum(1 for r in 기록.values() if r.get("detail_at"))
    볼것 = [r for r in 기록.values() if _상세볼때(r)]
    주소 = sum(1 for r in 볼것 if r.get("no"))
    항목 = " · ".join(f"{이름} {진단['읽은수'].get(f, 0)}" for f, 이름 in _상세이름.items())
    글 = f"이번 {진단['받음']}곳 · 누적 {받은적}곳 · 상세 주소 {주소}/{len(볼것)}곳 — {항목}"
    if 진단["칸"]:
        글 += f" · 칸: {'/'.join(진단['칸'])}"
    if not 주소 and (예 := next((r["link"] for r in 볼것 if r.get("link")), "")):
        글 += f" · 목록 링크에 상세 번호가 없음(예: {예})"
    if 진단["받음"] or 진단.get("본곳"):
        조각, 본말 = 진단.get("글") or {}, 진단.get("본말") or set()
        글 += " · 원문 — " + " / ".join(
            f"{말}: '{조각[말]}'" if 말 in 조각 else f"{말}: 다 읽음" if 말 in 본말 else f"{말}: 페이지에 없음"
            for 말 in ("균등", "유통"))
    return 글


# ── 기록 합치기 ────────────────────────────────────────────
def 합치기(기록: dict, 줄들: list) -> dict:
    """줄마다 그 종목 기록에 덮어쓴다 — 값이 있는 칸만(없는 칸이 알던 값을 지우지 않게). 원천 목록에 다시 보이면
    '일정표에서 빠짐' 표시(gone — _빠진것_표시)를 뗀다."""
    for r in 줄들:
        k = 열쇠(r.get("name"))
        if not k:
            continue
        옛 = dict(기록.get(k) or {"name": r["name"], "kind": 종류(r["name"])})
        옛.pop("gone", None)
        for f, v in r.items():
            if v is not None and v != "":
                옛[f] = v
        기록[k] = 옛
    return 기록


#: 원천의 일정표와 그 표의 날짜 칸 — 상장 전 공모주가 여기서 빠지면 공모를 철회했거나 미룬 것이다(_빠진것_표시)
_일정목록 = {"수요예측일정": "forecast_date", "청약": "sub_start"}
#: 한 일정표에서 받은 범위 안의 공모주가 이만큼 넘게 빠졌으면 철회가 아니라 표를 잘못 읽은 것으로 본다(그 표는 안 쓴다)
빠짐_한도 = 1 / 3


def _본것(목록: str, 줄들: list) -> "tuple[set, date | None]":
    """일정표 한 번 받은 것 → (본 종목 열쇠들, 받은 줄들의 가장 이른 날짜). 원천 목록은 최근 날짜부터라, 그 날짜
    뒤의 공모주는 아직 일정표에 있다면 이번에 받은 쪽들 안에 있어야 한다."""
    날짜들 = [d for r in 줄들 if (d := _d(r.get(_일정목록[목록])))]
    return {열쇠(r.get("name")) for r in 줄들}, (min(날짜들) if 날짜들 else None)


def _빠진것_표시(기록: dict, 본것: dict) -> list:
    """본것: 일정표 → _본것. 상장 전인데, 그 종목의 날짜가 받은 범위 안인 일정표 모두에서 빠졌으면 gone(빠진 날)을
    단다 — 원천은 철회·연기한 공모주를 일정표에서 지운다. 씨앤엠·제이앤티지가 2026-11-11 수요예측 뒤 상장을 철회했는데
    받아 둔 일정(청약 11/12~13)이 남아, 공모주 메뉴에 '확정 공모가가 나오면 예측해요' 로 청약 날까지 떠 있었고 청약 아침
    알림·달력에도 남았다. 다시 보이면 합치기가 뗀다. 범위 안의 3분의 1 넘게 빠진 표는 잘못 읽은 것으로 보고 안 쓴다.
    새로 단 공모주 이름들"""
    def 범위안(r: dict, 칸: str, 처음: date) -> bool:
        return not r.get("open_price") and bool((d := _d(r.get(칸))) and d >= 처음)

    믿을표 = {}
    for 목록, (열쇠들, 처음) in 본것.items():
        if not 열쇠들 or 처음 is None:
            continue
        안 = [k for k, r in 기록.items() if not r.get("gone") and 범위안(r, _일정목록[목록], 처음)]
        if 안 and sum(k not in 열쇠들 for k in 안) <= 빠짐_한도 * len(안):
            믿을표[목록] = (열쇠들, 처음)
    새로 = []
    for k, r in list(기록.items()):
        if r.get("gone") or r.get("open_price"):
            continue
        볼 = [열쇠들 for 목록, (열쇠들, 처음) in 믿을표.items() if 범위안(r, _일정목록[목록], 처음)]
        if 볼 and all(k not in 열쇠들 for 열쇠들 in 볼):
            기록[k] = {**r, "gone": 오늘().isoformat()}      # 새 dict — 받기 전 기록(_기록)과 나눠 쓰는 줄을 고치지 않게
            새로.append(r.get("name"))
    return 새로


def _코드붙이기(기록: dict) -> None:
    """상장한 종목에 코드·시장을 붙인다(종목 화면으로 이어 주려고)."""
    try:
        from app.services.listings.ticker_service import get_kr_db
        이름표 = {열쇠(t["n"]): t for t in get_kr_db() if t.get("n") and t.get("c")}
    except Exception:
        return
    for r in 기록.values():
        if not r.get("code") and (t := 이름표.get(열쇠(r.get("name")))):
            r["code"], r["market"] = t["c"], t.get("x")


# ── 저장 ──────────────────────────────────────────────────
_기록: "dict | None" = None
_받은때: float = 0.0
_상태: dict = {}          # 목록별 {"rows", "reason", "at"}
_갱신중 = False
_시도때: float = 0.0       # 마지막으로 받으러 간 때(성공·실패 모두)
_자물쇠 = threading.Lock()
#: 기록이 메모리에서 바뀔 때마다 하나씩 올린다 — 보관한 화면 값(_예측보관)이 지금 기록으로 셈한 것인가.
#  예전엔 바뀔 때마다 보관한 값을 비웠다(clear) — 그 뒤 처음 연 사람이 화면 값을 통째로 셈하는 동안 기다렸다
_판 = 0
#: 기록을 DB 에 마지막으로 남긴 때(DB 의 fetched_at) — 서버가 다시 떠도 같은 값이라, DB 에 남긴 화면 값이
#  그 기록으로 셈한 것인지 견줄 수 있다
_저장때: float = 0.0


def _db_읽기() -> "tuple[dict, float, dict]":
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(IpoSnapshot, "records")
            if 줄 and isinstance(줄.data, dict):
                at = 줄.fetched_at.replace(tzinfo=timezone.utc).timestamp() if 줄.fetched_at else 0.0
                return dict(줄.data.get("records") or {}), at, dict(줄.data.get("status") or {})
        finally:
            db.close()
    except Exception as e:
        log.debug("공모주 기록 읽기 실패: %s", type(e).__name__)
    return {}, 0.0, {}


def _db_쓰기(기록: dict, 상태: dict) -> None:
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            global _저장때
            줄 = db.get(IpoSnapshot, "records")
            값 = {"records": 기록, "status": 상태}
            그때 = datetime.utcnow()
            if 줄:
                줄.data, 줄.fetched_at = 값, 그때
            else:
                db.add(IpoSnapshot(key="records", data=값, fetched_at=그때))
            db.commit()
            _저장때 = 그때.replace(tzinfo=timezone.utc).timestamp()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.warning("공모주 기록 남기기 실패: %s", type(e).__name__)


def 기록들() -> dict:
    """메모리에 든 기록. 처음 부를 때 DB 에서 읽는다."""
    global _기록, _받은때, _상태, _저장때
    if _기록 is None:
        with _자물쇠:
            if _기록 is None:
                _기록, _받은때, _상태 = _db_읽기()
                _저장때 = _받은때          # DB 의 fetched_at 그대로
    return _기록


def _결과수(기록: dict) -> int:
    return sum(1 for r in 기록.values()
               if r.get("kind") == "normal" and r.get("open_price") and r.get("offer_price")
               and (d := _d(r.get("list_date"))) and d >= 새규칙_시작)


def 새로받기(쪽수: "int | None" = None) -> dict:
    """목록들을 받아 기록에 합치고 DB 에 남긴다. 목록별 줄 수를 돌려준다.

    목록마다 '거슬러 받기를 마쳤는지' 를 기억한다. 아직이면 새 규칙 시작
    때까지 거슬러 받고, 마쳤으면 앞쪽 몇 쪽만 받는다. 예전에는 '결과가 있는
    공모주가 충분한가' 하나로 정했는데, 그러면 나중에 고친 목록(수요예측결과)이
    다른 목록 덕에 '충분하다' 로 보여 과거를 영영 안 받았다."""
    global _기록, _받은때, _상태, _시도때, _판
    from app.core import health
    _시도때 = time.time()
    기록 = dict(기록들())
    상태 = {}
    본것: dict = {}
    for 목록 in _목록경로:
        마침 = bool((_상태.get(목록) or {}).get("backfilled"))
        이번쪽수 = 쪽수 if 쪽수 is not None else (평소_쪽수 if 마침 else 거슬러_쪽수)
        줄들, 이유 = _목록받기(목록, 이번쪽수)
        합치기(기록, 줄들)
        # 일정표에서 본 것만 적어 두고, 빠짐 표시는 네 목록을 다 합친 뒤에 단다(_빠진것_표시)
        if 목록 in _일정목록 and 줄들:
            본것[목록] = _본것(목록, 줄들)
        상태[목록] = {"rows": len(줄들), "reason": 이유, "at": time.time(),
                     "backfilled": 마침 or (bool(줄들) and 이번쪽수 >= 거슬러_쪽수)}
        if 줄들:
            health.record_ok(_건강이름[목록], None, f"{len(줄들)}줄 · {이번쪽수}쪽까지")
        else:
            health.record_fail(_건강이름[목록], 이유 or "빈손")
    _코드붙이기(기록)
    if 빠진 := _빠진것_표시(기록, 본것):
        log.info("공모주 일정표에서 빠짐(철회·연기): %s", ", ".join(map(str, 빠진)))
    받은것 = any(s["rows"] for s in 상태.values())
    #: 화면의 '자료 상태'(목록마다 받은 줄 수·못 받은 까닭)가 바뀌었나
    상태바뀜 = ({k: (v.get("rows"), v.get("reason")) for k, v in 상태.items()}
               != {k: (v.get("rows"), v.get("reason")) for k, v in (_상태 or {}).items()})
    if 받은것:
        _db_쓰기(기록, 상태)
        _기록, _받은때 = 기록, time.time()
    _상태 = 상태
    if 받은것 or 상태바뀜:
        """보관한 화면 값을 비우지 않는다 — 판만 올리고 여기(뒤에서 도는 스레드)서 새로 셈해 바꿔 끼운다.
        예전엔 비워서, 새 목록이 들어온 뒤 처음 연 사람이 화면 값을 통째로 셈하는 동안 기다렸다(0.15 CPU 로
        3초 남짓). 못 받았고 상태도 그대로면 그대로 둔다 — 예전엔 실패해도 비워 다시 셈했다(점검)"""
        _판 += 1
        _데우기()
    # 상세 페이지 — 목록을 받았을 때만(목록이 막혔으면 상세도 막혀 있다). 처음엔 수백 곳이라
    # 몇 분 걸린다. 그동안 화면은 목록까지 받은 기록으로 맞힌다
    if 받은것:
        _상세받기(기록, 상태)
    return {k: v["rows"] for k, v in 상태.items()}


def _상세받기(기록: dict, 상태: dict) -> None:
    """상세 페이지를 받아 기록에 붙이고 관리자 '공모주 상세' 줄에 남긴다. 받은 것이 있으면
    DB 에 남기고, 화면 값을 다시 셈해 둔다."""
    global _판
    from app.core import health
    진단 = 상세채우기(기록, 저장=lambda 기: _db_쓰기(기, 상태))
    # 단서는 서버가 뜬 뒤 모은 것으로 적는다(_진단보관)
    보관 = _진단보관
    보관["글"].update(진단["글"])
    보관["본말"] |= 진단["본말"]
    보관["칸"] = 진단["칸"] or 보관["칸"]
    보관["본곳"] += 진단["받음"]
    진단 = {**진단, "글": dict(보관["글"]), "본말": set(보관["본말"]), "칸": 보관["칸"], "본곳": 보관["본곳"]}
    if 진단["받음"] or not 진단["실패"]:
        health.record_ok("공모주 상세", None, _상세진단글(진단, 기록))
    else:
        health.record_fail("공모주 상세", 진단["이유"] or "빈손")
    if 진단["받음"]:
        _db_쓰기(기록, 상태)
        _판 += 1
        _데우기()                 # 받은 것이 없으면 다시 셈하지 않는다 — 예전엔 늘 셈했다(점검)


def 상세만받기() -> None:
    """목록은 갱신간격 안이라 그대로 두고, 상세가 모자란 공모주만 받는다.

    처음에는 상세를 목록과 함께만 받았다. 그런데 목록은 (그때) 6시간마다만 다시 받아서,
    배포 직전에 목록을 받아 둔 서버는 배포 뒤 몇 시간 동안 상세를 한 번도 받지 않았다
    (사용자: "유통물량 균등수량 안불러오고 있는데")."""
    global _시도때
    _시도때 = time.time()
    _상세받기(기록들(), _상태)


def _모자란목록() -> bool:
    """받아야 할 목록 중 아직 한 번도 못 받은 것이 있나(새로 더한 목록, 막힌 목록)."""
    return any(not (_상태.get(k) or {}).get("rows") for k in _목록경로)


def _뒤에서_받기() -> bool:
    """오래됐거나 못 받은 목록이 있으면 뒤에서 새로 받는다(한 번에 하나만). 시작했으면 True.
    목록은 새것인데 상세가 모자란 공모주가 있으면 상세만 받는다.

    못 받은 목록이 있으면 갱신간격을 기다리지 않는다 — 고친 것을 배포해도 몇 시간
    뒤에야 반영되던 것을 막는다. 다만 막힌 동안은 실패쉼(10분)마다 한 번만."""
    global _갱신중
    지금 = time.time()
    if _갱신중 or 지금 - _시도때 < 실패쉼:
        return False
    목록때 = 지금 - _받은때 >= 갱신간격 or _모자란목록()
    if not 목록때 and not _상세받을것(기록들(), 지금):
        return False
    try:
        from app.core import memory
        if not memory.has_headroom("공모주 자료"):
            return False
    except Exception:
        pass
    _갱신중 = True

    def 일():
        global _갱신중
        # 받기·읽기·화면 값 셈하기 모두 뒤에서 도는 일이다 — 화면 요청보다 CPU 를 먼저 쓰지 않게(점검: 같은
        # 우선순위라 0.15 CPU 를 나눠 쓰며 그동안의 공모주 요청이 3~12초로 늘었다)
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        try:
            새로받기() if 목록때 else 상세만받기()
        except Exception as e:
            log.warning("공모주 자료 받기 실패: %s", type(e).__name__)
        finally:
            _갱신중 = False
    threading.Thread(target=일, daemon=True, name="ipo-refresh").start()
    return True


# ── 예측 ──────────────────────────────────────────────────
#: 견줄 항목 — (이름, 화면 이름)
기본항목 = (("inst", "기관경쟁률"), ("lock", "의무보유확약"), ("sub", "청약경쟁률"),
          ("band", "밴드 안 위치"), ("size", "공모금액"), ("mood", "최근 분위기"))
#: 상세 페이지에서 읽은 항목 — '유통물량 등' 방식만 쓴다(방식들). 상장일에 팔 수 있는
#: 주식이 적을수록, 개인이 많이 몰려 계좌당 균등 수량이 적을수록 위로 튀기 쉽다
상세항목 = (("float", "유통물량"), ("equal", "균등 수량"), ("old", "구주매출 비중"))
항목들 = 기본항목 + 상세항목
#: 상세 항목은 학습표의 이만큼 이상에 값이 있어야 쓴다 — 덜 받은 동안 몇 곳만으로 견주지 않게
상세_최소몫 = 0.6
이웃수 = 8
#: 그룹 안에 결과가 이만큼은 있어야 예측한다
최소학습 = 8
#: 회귀는 이만큼 줄이 있어야 세운다
최소회귀 = 15


def 특징(r: dict, 분위기: "float | None") -> dict:
    """기록 → 견줄 값들. 모르는 것은 None."""
    def _v(k):
        v = r.get(k)
        return float(v) if isinstance(v, (int, float)) else None
    기관, 확약, 청약 = _v("inst_ratio"), _v("lockup_pct"), _v("sub_ratio")
    공모가, 상단, 금액 = _v("offer_price"), _v("band_high"), _v("offer_amount")
    유통, 균등, 구주 = _v("float_pct"), _v("equal_shares"), _v("old_pct")
    return {
        "inst": math.log1p(기관) if 기관 is not None else None,
        "lock": 확약 / 100 if 확약 is not None else None,
        "sub": math.log1p(청약) if 청약 is not None else None,
        "band": (공모가 / 상단 - 1) if 공모가 and 상단 else None,
        "size": math.log(금액) if 금액 and 금액 > 0 else None,
        "mood": 분위기,
        "float": 유통 / 100 if 유통 is not None else None,
        # 계좌당 0.3주(추첨)부터 수십 주까지 — 몇 배 차이가 뜻이 있어 로그로
        "equal": math.log(균등 + 0.1) if 균등 is not None else None,
        "old": 구주 / 100 if 구주 is not None else None,
    }


def 결과배율(r: dict) -> "float | None":
    시초, 공모 = r.get("open_price"), r.get("offer_price")
    if not 시초 or not 공모 or 시초 <= 0 or 공모 <= 0:
        return None
    return 시초 / 공모


def _학습감(기록: dict, 그룹: str) -> list:
    """새 규칙 뒤 상장해 시초가가 있는 같은 그룹 공모주를 상장일 순으로."""
    out = []
    for r in 기록.values():
        d = _d(r.get("list_date"))
        if (r.get("kind") or 종류(r.get("name"))) != 그룹 or not d or d < 새규칙_시작:
            continue
        if 결과배율(r) is None:
            continue
        out.append(r)
    out.sort(key=lambda r: r["list_date"])
    return out


def _분위기값(앞y: list, 반감: "float | None" = None) -> "float | None":
    """앞서 상장한 공모주들의 log(시초가/공모가) 를 모은 값 — 요즘 공모주 시장 온도.

    반감이 없으면 직전 10곳 평균(처음 방식). 있으면 직전 20곳을, 그 곳 수만큼
    거슬러 갈 때마다 무게가 절반이 되게 가중평균한다 — 분위기가 바뀌면 빨리 따라간다."""
    if len(앞y) < 3:
        return None
    if 반감 is None:
        앞 = 앞y[-10:]
        return sum(앞) / len(앞)
    앞 = 앞y[-20:]
    무게 = [0.5 ** ((len(앞) - 1 - k) / 반감) for k in range(len(앞))]
    return sum(w * y for w, y in zip(무게, 앞)) / sum(무게)


class 모델:
    """기록 한 벌로 여러 번 맞힐 때 학습표를 한 번만 만든다.

    학습표의 각 줄은 '그 공모주 상장일 전' 의 분위기를 쓴다 — 줄의 값이
    맞힐 대상에 따라 달라지지 않으므로, 대상마다 '그날 전 상장' 까지만
    잘라 쓰면 된다(시간순 검증이 60번 맞혀도 표는 한 번).

    반감 — 분위기를 모으는 방식(_분위기값). 학습표와 맞힐 대상이 같은 방식을 쓴다.
    상세 — 상세 페이지 항목(유통물량 등)까지 견주나."""

    def __init__(self, 기록: dict, 반감: "float | None" = None, 상세: bool = False):
        self.기록 = 기록
        self.반감 = 반감
        self.상세 = 상세
        self.항목 = tuple(f for f, _ in (항목들 if 상세 else 기본항목))
        self._표: dict = {}
        self._배열: dict = {}

    def 표(self, 그룹: str) -> list:
        """[(특징, y, 기록, 상장일)] — 상장일 순."""
        if 그룹 not in self._표:
            감 = _학습감(self.기록, 그룹)
            ys = [math.log(결과배율(r)) for r in 감]
            날 = [_d(r["list_date"]) for r in 감]
            표, j = [], 0
            for i, r in enumerate(감):
                while j < i and 날[j] < 날[i]:      # 같은 날 상장은 서로의 '앞' 이 아니다
                    j += 1
                표.append((특징(r, _분위기값(ys[:j], self.반감)), ys[i], r, 날[i]))
            self._표[그룹] = 표
        return self._표[그룹]

    def 배열(self, 그룹: str) -> tuple:
        """학습표를 숫자 배열로 — (특징 n×항목(없으면 nan), y, 상장일 서수, 학습표). 맞힐 때마다
        '그날 전' 은 앞에서부터의 한 덩어리라(상장일 순) 잘라 쓰기만 하면 된다.

        예전에는 맞힐 때마다 줄을 하나씩 돌며 통계·거리·회귀를 셈했는데, 방식이 넷(모델 넷)
        으로 늘자 걸어가며 맞히기가 0.15 CPU 서버에서 몇 초씩 걸렸다."""
        if 그룹 not in self._배열:
            import numpy as np
            표 = self.표(그룹)
            F = np.array([[np.nan if x[0][f] is None else x[0][f] for f in self.항목] for x in 표],
                         dtype=float).reshape(len(표), len(self.항목))
            self._배열[그룹] = (F, np.array([x[1] for x in 표], dtype=float),
                               [x[3].toordinal() for x in 표], 표)
        return self._배열[그룹]

    def 그날전(self, 그룹: str, 기준일: date) -> list:
        return [x for x in self.표(그룹) if x[3] < 기준일]

    def 분위기(self, 그룹: str, 기준일: date) -> "float | None":
        return _분위기값([x[1] for x in self.그날전(그룹, 기준일)], self.반감)

    def 예측(self, 대상: dict, 기준일: "date | None" = None) -> dict:
        return _예측(self, 대상, 기준일 or 오늘())


def 분위기(기록: dict, 기준일: date, 그룹: str = "normal") -> "float | None":
    """기준일 전 상장한 공모주 10개의 log(시초가/공모가) 평균 — 요즘 공모주 시장 온도."""
    return 모델(기록).분위기(그룹, 기준일)


def _가중분위(값무게: list, q: float) -> float:
    쌍 = sorted(값무게)
    전체 = sum(w for _, w in 쌍)
    누적 = 0.0
    for v, w in 쌍:
        누적 += w
        if 누적 >= q * 전체 - 1e-12:
            return v
    return 쌍[-1][0]


def _통계(F, 열: tuple) -> dict:
    """항목마다 (평균, 표준편차) — 값이 5곳 넘게 있고 흩어진 것만. 상세 항목은 학습표의
    상세_최소몫 넘게 차 있어야 한다(덜 받은 동안은 쓰지 않는다). F 의 칸 = 열."""
    import numpy as np
    상세 = {f for f, _ in 상세항목}
    있음 = ~np.isnan(F)
    개수 = 있음.sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        평 = np.where(있음, F, 0.0).sum(axis=0) / 개수
        편 = np.sqrt(np.where(있음, (F - 평) ** 2, 0.0).sum(axis=0) / 개수)
    return {f: (float(평[j]), float(편[j])) for j, f in enumerate(열)
            if 개수[j] >= 5 and (f not in 상세 or 개수[j] >= 상세_최소몫 * len(F)) and 편[j] > 1e-9}


def _이웃(F, Y, 표: list, 대상: dict, 통계: dict, 열: tuple, 항목: tuple, k: int = 이웃수):
    """대상과 가까운 k 곳 [(거리, y, 기록)], 견준 항목. 거리는 표준화한 차이 제곱의 평균의
    제곱근 — 양쪽에 다 있는 항목으로만 재고, 쓸 항목에서 하나까지만 빠져도 된다."""
    import numpy as np
    쓸것 = [f for f in 항목 if 대상.get(f) is not None and f in 통계]
    if len(쓸것) < 2:
        return None
    칸 = [열.index(f) for f in 쓸것]
    값 = F[:, 칸]
    있음 = ~np.isnan(값)
    공통수 = 있음.sum(axis=1)
    차 = (np.array([대상[f] for f in 쓸것]) - 값) / np.array([통계[f][1] for f in 쓸것])
    with np.errstate(invalid="ignore", divide="ignore"):
        거리 = np.sqrt(np.where(있음, 차 * 차, 0.0).sum(axis=1) / 공통수)
    후보 = np.nonzero(공통수 >= max(2, len(쓸것) - 1))[0]
    if len(후보) < min(k, 최소학습):
        return None
    고른 = 후보[np.argsort(거리[후보], kind="stable")][:k]       # 같은 거리면 먼저 상장한 것
    return [(float(거리[i]), float(Y[i]), 표[i][2]) for i in 고른], 쓸것


def _릿지(F, Y, 대상: dict, 통계: dict, 열: tuple, 항목: tuple, λ: float = 1.0) -> "float | None":
    """대상에 있는 항목으로 직선 모델을 세워 맞힌다. 줄이 모자라면 항목을 덜어 낸다."""
    import numpy as np
    쓸것 = [f for f in 항목 if 대상.get(f) is not None and f in 통계]
    # 적게 채워진 항목부터 덜어 낸다
    개수 = {f: int((~np.isnan(F[:, 열.index(f)])).sum()) for f in 쓸것}
    쓸것.sort(key=lambda f: -개수[f])
    while 쓸것:
        칸 = [열.index(f) for f in 쓸것]
        완전 = ~np.isnan(F[:, 칸]).any(axis=1)
        if 완전.sum() >= 최소회귀:
            break
        쓸것.pop()
    if not 쓸것:
        return None
    평 = np.array([통계[f][0] for f in 쓸것])
    편 = np.array([통계[f][1] for f in 쓸것])
    X = (F[완전][:, 칸] - 평) / 편
    y = Y[완전]
    평y = y.mean()
    β = np.linalg.solve(X.T @ X + λ * np.eye(len(쓸것)), X.T @ (y - 평y))
    v = (np.array([대상[f] for f in 쓸것]) - 평) / 편
    return float(평y + v @ β)


def 호가단위(가격: float) -> int:
    """유가증권·코스닥 공통 호가 단위(2023-01-25 부터)."""
    for 위, 단위 in ((2_000, 1), (5_000, 5), (20_000, 10), (50_000, 50),
                     (200_000, 100), (500_000, 500)):
        if 가격 < 위:
            return 단위
    return 1_000


def 가격으로(공모가: float, 배율: float) -> int:
    """공모가 × 배율 을 첫날 범위(60~400%) 안으로 넣고 호가 단위에 맞춘다."""
    배율 = min(max(배율, 하한배율), 상한배율)
    p = 공모가 * 배율
    단위 = 호가단위(p)
    return int(round(p / 단위) * 단위)


def 예측하기(기록: dict, 대상: dict, 기준일: "date | None" = None) -> dict:
    """대상(기록 모양) 의 시초가를 맞힌다. 기준일 전에 상장한 것만 쓴다.

    돌려주는 것 — 예측이 되면 {"ok": True, ...}, 안 되면 {"ok": False, "reason"}."""
    return 모델(기록).예측(대상, 기준일)


def _예측(m: "모델", 대상: dict, 기준일: date) -> dict:
    공모가 = 대상.get("offer_price")
    if not 공모가 or 공모가 <= 0:
        return {"ok": False, "reason": "확정 공모가가 나오면 예측해요"}
    # 확약은 없어도 맞힌다 — 견줄 항목에서 빠질 뿐이다(missing 에 '의무보유확약'). 예전에는 확약이 없으면 막아,
    # 확정 공모가·기관경쟁률이 다 나온 공모주가 청약 날에도 예측이 없었다(_확약)
    if 대상.get("inst_ratio") is None:
        return {"ok": False, "reason": "수요예측 결과(기관경쟁률)가 나오면 예측해요"}
    그룹 = 대상.get("kind") or 종류(대상.get("name"))
    F, Y, 날, 표 = m.배열(그룹)
    n = bisect.bisect_left(날, 기준일.toordinal())       # 상장일 순이라 '그날 전' 은 앞쪽 n 줄
    if n < 최소학습:
        이름 = {"spac": "스팩", "reit": "리츠"}.get(그룹, "공모주")
        return {"ok": False, "reason": f"견줄 {이름} 결과가 아직 {n}건뿐이에요"}
    F, Y = F[:n], Y[:n]
    통계 = _통계(F, m.항목)
    대상특징 = 특징(대상, _분위기값(Y[max(0, n - 20):].tolist(), m.반감))
    항목 = m.항목
    이웃결과 = _이웃(F, Y, 표, 대상특징, 통계, m.항목, 항목)
    if not 이웃결과 and m.상세:
        # 상세 항목까지 다 맞는 공모주가 모자라면(덜 받은 동안) 기본 항목으로 견준다
        항목 = tuple(f for f, _ in 기본항목)
        이웃결과 = _이웃(F, Y, 표, 대상특징, 통계, m.항목, 항목)
    if not 이웃결과:
        return {"ok": False, "reason": "견줄 만큼 비슷한 공모주가 없어요"}
    이웃, 쓴것 = 이웃결과
    무게 = [(y, 1.0 / (d + 0.25)) for d, y, _ in 이웃]
    이웃값 = _가중분위(무게, 0.5)
    회귀값 = _릿지(F, Y, 대상특징, 통계, m.항목, 항목)
    ŷ = (이웃값 + 회귀값) / 2 if 회귀값 is not None else 이웃값
    ŷ = min(max(ŷ, math.log(하한배율)), math.log(상한배율))
    합 = sum(w for _, w in 무게)
    아래, 위 = math.exp(_가중분위(무게, 0.25)), math.exp(_가중분위(무게, 0.75))
    배율 = math.exp(ŷ)
    이름표 = dict(항목들)
    return {
        "ok": True,
        "group": 그룹,
        "ratio": round(배율, 4),
        "price": 가격으로(공모가, 배율),
        "return_pct": round((min(max(배율, 하한배율), 상한배율) - 1) * 100, 1),
        "range": {"low_ratio": round(max(아래, 하한배율), 4), "high_ratio": round(min(위, 상한배율), 4),
                  "low_price": 가격으로(공모가, 아래), "high_price": 가격으로(공모가, 위)},
        "p_double": round(sum(w for y, w in 무게 if y >= math.log(2) - 1e-9) / 합, 3),
        "p_below": round(sum(w for y, w in 무게 if y < -1e-9) / 합, 3),
        "neighbors": [_이웃줄(r, y) for _, y, r in 이웃[:5]],
        "used": [이름표[f] for f in 쓴것],
        "missing": [이름표[f] for f in m.항목 if 대상특징.get(f) is None],
        "n_train": n,
        "parts": {"neighbors_ratio": round(math.exp(이웃값), 4),
                  "regression_ratio": round(math.exp(회귀값), 4) if 회귀값 is not None else None},
    }


def _이웃줄(r: dict, y: float) -> dict:
    return {"name": r.get("name"), "code": r.get("code"), "list_date": r.get("list_date"),
            "ratio": round(math.exp(y), 4), "inst_ratio": r.get("inst_ratio"),
            "lockup_pct": r.get("lockup_pct"), "sub_ratio": r.get("sub_ratio"),
            "offer_price": r.get("offer_price"), "open_price": r.get("open_price")}


#: 지난 공모주를 '맞혔다' 고 보는 폭(%) — 실제 시초가가 예측 시초가의 ±이만큼 안.
#: 수익률 차이(%p)로 재면 많이 오른 공모주일수록 차이가 커 보인다 — +270% 와 +300% 는
#: 30%p 차이지만 값으로는 3.7배와 4.0배, 8% 차이다. 예상 범위(비슷했던 공모주 가운데
#: 절반) 안에 들었는지로 재면 잘 맞아도 절반쯤은 밖이라, 쌓일수록 50% 로 모일 뿐이다.
#: ±15 → ±10 → ±20 (사용자: "±20%로 기준을 바꿔줘")
맞힘폭 = 20

#: 견줘 보는 방식 — (열쇠, 화면 이름, 분위기 반감, 최근 오차 보정, 상세 항목)
#:
#: 2026년 7~8월에는 연달아 높게 봤고, 9월 말부터는 여섯 곳이 연달아 예측보다 38~92%
#: 높게 시작했다 — 직전 10곳 평균으로 잰 분위기가 바뀐 시장을 늦게 따라갔다. 그래서
#: 셋을 더해 본다.
#:   · 빠른 분위기 — 요즘 상장한 곳일수록 크게 본다(_분위기값 반감 3곳)
#:   · 최근 오차 보정 — 직전 몇 곳이 그 방식의 예측보다 높게(낮게) 시작했으면 그
#:     평균의 절반만큼 올려(내려) 잡는다
#:   · 유통물량 등 — 상세 페이지의 유통물량·균등 수량·구주매출 비중까지 견준다
#: 어느 쪽이 나은지는 시장이 정한다 — 모두 걸어가며 맞혀 보고, 맞힐 날 전 직전 몇
#: 곳에서 가장 잘 맞아 온 방식을 쓴다(_고르기). 분위기가 몇 곳마다 바뀌는 가짜 세상
#: 에서는 보정이 맞힘을 30% → 40% 로 올렸고, 바뀌지 않는 세상에서는 기본이 골라졌다.
#: 상세 항목을 못 읽었으면 '유통물량 등' 은 기본 항목으로 견주어 짝과 같은 값이 된다.
#:
#: 2026-10 에 둘을 더했다(사용자: "할 수 있는 것은 모두 해줘" — 지난번 제안한 후보 둘).
#:   · 넓게 보는 보정 — 직전 3곳 오차의 절반 대신 직전 8곳 오차를 모두. 화면 사진의 25곳으로
#:     걸어가며 맞혀 봤을 때 유일하게 나아 보인 설정이다(맞힘 45% → 55%, 다만 두 곳 차이라
#:     우연일 수 있다 — 그래서 바로 쓰지 않고 후보로 넣는다)
#:   · 여러 방식의 평균 — 하나를 고르는 대신 나머지 아홉 방식의 예측(로그)을 평균한다. 직전
#:     40곳 성적으로 하나를 고르면 우연에 흔들리는데, 평균은 그 흔들림을 줄여 주는 경우가 많다
#: 둘 다 다른 방식과 똑같이 걸어가며 맞혀 보고, 직전 40곳에서 가장 잘 맞았을 때만 쓰인다 —
#: 덜 맞으면 안 쓰이니 넣어서 손해 볼 일은 없다.
#:
#: 보정 칸 — None 이면 보정 없음, (곳, 몫) 이면 직전 그 곳 수의 오차 평균에 그 몫을 곱해 붙인다
보정_곳, 보정_몫, 보정_기한 = 3, 0.5, 90
보정_한도 = math.log(1.5)
기본보정 = (보정_곳, 보정_몫)
넓은보정 = (8, 1.0)
#: 여러 방식의 평균 — 하나의 모델이 아니라 나머지 방식들의 평균이다(_방식별·_검증·_방식대로)
평균방식 = "avg"
방식들 = (
    ("base", "기본", None, None, False),
    ("fast", "빠른 분위기", 3, None, False),
    ("base_fix", "기본 + 최근 오차 보정", None, 기본보정, False),
    ("fast_fix", "빠른 분위기 + 최근 오차 보정", 3, 기본보정, False),
    ("base_x", "기본 + 유통물량 등", None, None, True),
    ("fast_x", "빠른 분위기 + 유통물량 등", 3, None, True),
    ("base_fix_x", "기본 + 최근 오차 보정 + 유통물량 등", None, 기본보정, True),
    ("fast_fix_x", "빠른 분위기 + 최근 오차 보정 + 유통물량 등", 3, 기본보정, True),
    ("base_wide", "기본 + 넓게 보는 보정", None, 넓은보정, False),
    (평균방식, "여러 방식의 평균", None, None, False),
)
#: 평균에 드는 방식들 — 평균 자신을 뺀 전부
def _평균_구성() -> list:
    return [m for m in 방식들 if m[0] != 평균방식]


#: 보정이 가장 멀리 보는 곳 수 — 걸어가며 맞힐 때 그만큼 더 앞에서 시작해야 첫 줄들도 제 보정을 받는다
_보정_최대곳 = max(f[0] for _, _, _, f, _ in 방식들 if f)
#: 방식 고르기 — 직전 몇 곳의 성적으로 고르나. 이보다 덜 쌓였으면 기본을 쓴다
고르기_곳, 고르기_최소 = 40, 10
#: 최근 상장 — 예측과 실제. 최근 이만큼을 그 전 상장만으로 맞혀 보고 모두 보여 준다(정확도도
#: 이 곳들로 센다). 예전에는 60곳을 맞혀 30곳만 보냈다(사용자: "최근상장 개수를 늘려줘").
#: 지금 쓸 방식은 기준일 직전 고르기_곳 곳으로만 고르므로 이 수와 상관없다
검증_곳 = 100


#: 청약이 끝나야 나오는 값 — '청약 전 예측' 은 이것들 없이 맞힌다. 유통물량·구주매출은
#: 증권신고서에 먼저 나오므로 그대로 둔다
청약뒤칸 = ("sub_ratio", "equal_shares")


def _걸음(기록: dict, 곳: int) -> list:
    """최근 상장한 일반 공모주 '곳' 개를 상장일 순으로, 모델마다 그 전 상장만으로 맞힌다.

    [(기록, 상장일, 실제 y, {(반감, 상세): log 예측배율}, {(반감, 상세): 청약 전 log 예측배율 | None},
      {(반감, 상세): 따블 확률})]
    — 한 모델이라도 못 맞힌 줄은 뺀다. 청약 전 예측은 청약뒤칸을 빼고 맞힌 것이다(못 맞히면 None).
    청약할지는 청약 전에 정하는데, 그때의 예측은 청약 결과 없이 계산해서 더 빗나간다 — 그
    정확도를 따로 보이려고 같이 맞혀 둔다. 따블 확률은 화면의 '따블 이상으로 시작' 이 맞는지
    지난 결과로 점검하려고 남긴다."""
    모델들 = {(반감, 상세): 모델(기록, 반감, 상세) for _, _, 반감, _, 상세 in 방식들}
    out = []
    for _, y, r, d in next(iter(모델들.values())).표("normal")[-곳:]:
        대상 = {**r, "open_price": None, "close_price": None}
        예측들 = {열: m.예측(대상, d) for 열, m in 모델들.items()}
        if all(p.get("ok") for p in 예측들.values()):
            청약전 = {**대상, **{f: None for f in 청약뒤칸}}
            전 = {열: m.예측(청약전, d) for 열, m in 모델들.items()}
            out.append((r, d, y, {열: math.log(p["ratio"]) for 열, p in 예측들.items()},
                        {열: math.log(p["ratio"]) if p.get("ok") else None for 열, p in 전.items()},
                        {열: p.get("p_double") for 열, p in 예측들.items()}))
    return out


#: 따블 확률 점검 — 예측한 따블 확률을 이 경계로 묶어(0~20%, 20~40% …) 실제 따블 비율과 견준다
따블_경계 = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)


def _따블점검(쌍들: list) -> dict:
    """[(예측한 따블 확률, 실제로 따블이었나)] → 구간마다 {from, to(%), n, predicted, actual} (곳이 있는
    구간만)과 전체 평균. 예측한 확률과 실제 비율이 가까울수록 '따블 23%' 같은 숫자를 믿을 만하다.
    사용자: "따블확률점검도 해줘"."""
    구간들 = []
    for i, (아래, 위) in enumerate(zip(따블_경계, 따블_경계[1:])):
        마지막 = i == len(따블_경계) - 2
        든것 = [(p, a) for p, a in 쌍들 if 아래 <= p < 위 or (마지막 and p >= 위)]
        if 든것:
            구간들.append({"from": round(아래 * 100), "to": round(위 * 100), "n": len(든것),
                          "predicted": round(sum(p for p, _ in 든것) / len(든것), 3),
                          "actual": round(sum(a for _, a in 든것) / len(든것), 3)})
    n = len(쌍들)
    return {"n": n, "bins": 구간들,
            "predicted": round(sum(p for p, _ in 쌍들) / n, 3) if n else None,
            "actual": round(sum(a for _, a in 쌍들) / n, 3) if n else None}


def _보정값(걸음: list, 기본: list, 기준일: date, 곳: int = 보정_곳, 몫: float = 보정_몫) -> float:
    """기준일 전 직전 '곳' 곳(보정_기한 일 안)이 이 방식의 예측(기본)보다 얼마나 높게
    시작했나 — log 오차 평균에 '몫' 을 곱해 ±보정_한도 로 자른 값. 없으면 0."""
    오차 = [e[2] - 기본[j] for j, e in enumerate(걸음)
            if e[1] < 기준일 and (기준일 - e[1]).days <= 보정_기한][-곳:]
    if not 오차:
        return 0.0
    return min(max(몫 * sum(오차) / len(오차), -보정_한도), 보정_한도)


def _방식별(걸음: list, 칸: int = 3) -> dict:
    """{방식 열쇠: [줄마다 log 예측배율]} — 보정은 그 줄 상장일 전의 오차만 쓴다.

    칸=4 면 청약 전 예측(못 맞혔으면 None). 보정은 그때도 청약 결과까지 넣고 맞힌 예측의
    오차로 한다 — 다가오는 공모주를 청약 전에 맞힐 때 붙이는 보정과 같게.
    여러 방식의 평균은 같은 줄의 나머지 방식 값(못 맞힌 것은 빼고)을 평균한다."""
    out = {}
    for k, _, 반감, 보정, 상세 in _평균_구성():
        기본 = [e[3][(반감, 상세)] for e in 걸음]
        out[k] = [None if (v := e[칸][(반감, 상세)]) is None else
                  min(max(v + (_보정값(걸음, 기본, e[1], *보정) if 보정 else 0.0),
                          math.log(하한배율)), math.log(상한배율))
                  for e in 걸음]
    값들 = list(out.values())
    out[평균방식] = [None if not (있음 := [v[j] for v in 값들 if v[j] is not None]) else sum(있음) / len(있음)
                    for j in range(len(걸음))]
    return out


def _고르기(걸음: list, 방식값: dict, 기준일: date) -> str:
    """기준일 전 상장한 직전 고르기_곳 곳에서 가장 잘 맞아 온 방식 — log 오차 절댓값의 합이
    가장 작은 것. 같으면 방식들의 앞쪽. 덜 쌓였으면 기본."""
    앞 = [j for j, e in enumerate(걸음) if e[1] < 기준일][-고르기_곳:]
    if len(앞) < 고르기_최소:
        return 방식들[0][0]
    return min((k for k, *_ in 방식들),
               key=lambda k: sum(abs(걸음[j][2] - 방식값[k][j]) for j in 앞))


def _차이(r: dict, 로그배율: float) -> tuple:
    """(예측 배율, 예측 시초가, 실제 ÷ 예측 − 1 을 화면에 적는 정수 %)"""
    배율 = math.exp(로그배율)
    가격 = 가격으로(r["offer_price"], 배율)
    return 배율, 가격, round((r["open_price"] / 가격 - 1) * 100)


def _성적(차이들: list) -> dict:
    절대 = sorted(abs(x) for x in 차이들)
    n = len(절대)
    return {"median_abs_diff_pct": 절대[n // 2] if n else None,
            "hit_rate": round(sum(a <= 맞힘폭 for a in 절대) / n, 3) if n else None}


def _검증(기록: dict, 최근: int, 기준일: date) -> tuple:
    """(화면에 줄 시간순 검증, 기준일에 쓸 방식 {"key", "name", "반감", "상세", "보정"(log)}).

    줄마다 그 줄 상장일 전에 가장 잘 맞아 온 방식으로 맞힌 값을 보여 준다 — 방식을
    고를 때도 그 뒤의 결과는 보지 않는다. 방식별 성적(methods)은 같은 줄들을 그 방식
    하나로만 맞혔을 때다."""
    걸음 = _걸음(기록, 최근 + 고르기_곳 + _보정_최대곳)
    방식값 = _방식별(걸음)
    청약전값 = _방식별(걸음, 4)
    이름 = {k: 화면이름 for k, 화면이름, *_ in 방식들}
    줄들, 방향 = [], []
    청약전차이, 청약전방향 = [], []
    따블쌍: list = []
    열 = {k: (b, x) for k, _, b, _, x in 방식들}
    방식차이: dict = {k: [] for k in 이름}
    for i in range(max(0, len(걸음) - 최근), len(걸음)):
        r, d = 걸음[i][:2]
        고른 = _고르기(걸음, 방식값, d)
        배율, 가격, 차이 = _차이(r, 방식값[고른][i])
        실제 = 결과배율(r)
        방향.append((배율 >= 1) == (실제 >= 1))
        # 같은 날 같은 방식으로, 청약 결과만 모른 채 맞혔다면
        if (전값 := 청약전값[고른][i]) is not None:
            전배율, _, 전차이 = _차이(r, 전값)
            청약전차이.append(전차이)
            청약전방향.append((전배율 >= 1) == (실제 >= 1))
        # 그날 그 방식이 낸 따블 확률과 실제 따블(시초가가 공모가의 2배 이상) — 화면의 확률과 같은 것
        if (따블 := 걸음[i][5].get(열[고른])) is not None:
            따블쌍.append((따블, 실제 >= 2 - 1e-9))
        for k in 방식차이:
            방식차이[k].append(_차이(r, 방식값[k][i])[2])
        줄들.append({"name": r["name"], "code": r.get("code"), "list_date": r["list_date"],
                     "offer_price": r["offer_price"], "open_price": r["open_price"],
                     "actual_ratio": round(실제, 4), "pred_ratio": round(배율, 4), "pred_price": 가격,
                     "diff_pct": 차이, "hit": abs(차이) <= 맞힘폭, "method": 고른})
    n = len(줄들)
    지금 = _고르기(걸음, 방식값, 기준일)

    def 이날보정(b, f, x) -> float:
        return _보정값(걸음, [e[3][(b, x)] for e in 걸음], 기준일, *f) if f else 0.0
    # 구성 — [(반감, 상세, 보정)]. 한 방식이면 하나, 여러 방식의 평균이면 나머지 전부
    구성 = [(b, x, 이날보정(b, f, x)) for k, _, b, f, x in
            (_평균_구성() if 지금 == 평균방식 else [m for m in 방식들 if m[0] == 지금])]
    # 평균이면 첫 구성이 기본(방식들 맨 앞) — 범위·확률·비슷했던 공모주는 기본 모델 것을 보여 준다
    반감, 상세 = 구성[0][:2]
    # 평균이면 보정도 구성들 보정의 평균 — 평균 예측에서 '요즘 오차' 로 옮긴 몫이 정확히 그만큼이다
    c = sum(x[2] for x in 구성) / len(구성)
    검증 = {
        "n": n,
        "hit_band_pct": 맞힘폭,
        **_성적([x["diff_pct"] for x in 줄들]),
        "direction_hit": round(sum(방향) / n, 3) if n else None,
        "method": {"key": 지금, "name": 이름[지금], "pick_window": 고르기_곳},
        "methods": [{"key": k, "name": 이름[k], **_성적(방식차이[k])} for k in 이름],
        # 청약 전에 본 예측(청약경쟁률·균등 없이)의 성적 — 청약할지 정할 때 믿을 만한 정도
        "pre_sub": {"n": len(청약전차이), **_성적(청약전차이),
                    "direction_hit": round(sum(청약전방향) / len(청약전방향), 3) if 청약전방향 else None},
        "double_check": _따블점검(따블쌍),
        "rows": 줄들[::-1],
    }
    return 검증, {"key": 지금, "name": 이름[지금], "반감": 반감, "상세": 상세, "보정": c, "구성": 구성}


def 걸어가며_검증(기록: dict, 최근: int = 검증_곳) -> dict:
    """최근 상장한 일반 공모주를 하나씩, 그 전에 상장한 것만으로 맞혀 본다.

    차이는 '실제 시초가 ÷ 예측 시초가 − 1' 을 화면에 적는 정수(%)로 반올림한 값이고,
    맞힘도 그 정수로 가른다 — 적힌 숫자와 ✓·✗ 가 어긋나지 않게."""
    return _검증(기록, 최근, 오늘())[0]


def _방식대로(모델들: dict, 대상: dict, 기준일: date, 지금: dict) -> dict:
    """대상을 지금 쓰는 방식으로 맞힌다. 방식은 일반 공모주로 골랐으므로 스팩·리츠는 기본 그대로.

    모델들 — {(반감, 상세): 모델}. 기본(None, False)과 지금 방식(평균이면 구성 전부)의 모델이 들어 있어야 한다.

    여러 방식의 평균이면 구성마다 맞혀 보정을 붙인 로그 배율을 평균한다(걸어가며 맞힐 때와 같게).
    범위·확률·비슷했던 공모주는 기본 모델의 것을 그대로 보여 준다 — 실제로 시작한 값들이다."""
    if (대상.get("kind") or 종류(대상.get("name"))) != "normal":
        return 모델들[(None, False)].예측(대상, 기준일)
    구성 = 지금.get("구성") or [(지금["반감"], 지금["상세"], 지금["보정"])]
    p = 모델들[(지금["반감"], 지금["상세"])].예측(대상, 기준일)
    if not p.get("ok"):
        return p
    p = {**p, "method": {"key": 지금["key"], "name": 지금["name"]},
         "parts": {**p["parts"], "correction_pct": round((math.exp(지금["보정"]) - 1) * 100)}}
    if len(구성) > 1:
        아래, 위 = math.log(하한배율), math.log(상한배율)
        로그들 = [min(max(math.log(q["ratio"]) + c, 아래), 위)
                 for b, x, c in 구성 if (q := 모델들[(b, x)].예측(대상, 기준일)).get("ok")]
        배율 = math.exp(sum(로그들) / len(로그들))
    elif 지금["보정"]:
        배율 = min(max(p["ratio"] * math.exp(지금["보정"]), 하한배율), 상한배율)
    else:
        return p
    p.update(ratio=round(배율, 4), price=가격으로(대상["offer_price"], 배율),
             return_pct=round((배율 - 1) * 100, 1))
    return p


def _모델들(기록: dict, 지금: dict) -> dict:
    모델들 = {(None, False): 모델(기록)}
    for 열 in [(b, x) for b, x, _ in 지금.get("구성") or []] + [(지금["반감"], 지금["상세"])]:
        if 열 not in 모델들:
            모델들[열] = 모델(기록, *열)
    return 모델들


# ── 화면에 줄 것 ───────────────────────────────────────────
def 단계(r: dict, 기준일: date) -> str:
    상장 = _d(r.get("list_date"))
    if r.get("open_price"):
        return "상장"
    if 상장 and 상장 <= 기준일:
        return "상장"
    if 상장:
        return "상장 예정"
    if r.get("sub_ratio") is not None:
        return "청약 완료"
    끝 = _d(r.get("sub_end"))
    if 끝 and 끝 >= 기준일 and r.get("inst_ratio") is not None:
        return "청약 예정"
    if r.get("inst_ratio") is not None:
        return "수요예측 완료"
    return "수요예측 전"


def _다가오는(기록: dict, 기준일: date) -> list:
    """아직 시초가가 없는 최근·앞으로의 공모주. 원천 일정표에서 빠진 것(철회·연기 — gone)은 뺀다."""
    out = []
    for r in 기록.values():
        if r.get("open_price") or r.get("gone"):
            continue
        날짜들 = [d for k in ("list_date", "sub_end", "sub_start", "forecast_date") if (d := _d(r.get(k)))]
        if not 날짜들 or max(날짜들) < 기준일 - timedelta(days=7):
            continue
        out.append(r)
    out.sort(key=lambda r: (_d(r.get("list_date")) or date.max,
                            _d(r.get("sub_start")) or date.max, r.get("name") or ""))
    return out


_예측보관: dict = {}
#: 화면 값 셈하기는 한 번에 하나만 — 동시에 비어 있으면 여럿이 같은 셈을 했다(잠금이 없었다)
_셈중 = threading.Lock()
#: DB 에 남긴 화면 값을 한 번 읽어 봤나 — 없을 때 열 때마다 DB 를 두드리지 않게
_남긴값_읽음 = False
#: ipo_snapshots 에서 화면 값을 담는 줄
화면값_열쇠 = "overview"


def _보관열(기록: dict, 기준일: date) -> tuple:
    """보관한 화면 값이 지금 것인가를 가르는 열 — 기록(다른 기록이면 다르다)·받은 때·판(기록이 바뀌면 오른다)·날"""
    return (id(기록), _받은때, _판, 기준일)


def 한눈에() -> dict:
    """공모주 메뉴가 한 번에 받는 것 — 다가오는 공모주(예측과 함께)·최근 결과·정확도·자료 상태.

    화면 값은 방식마다 걸어가며 맞혀 보느라 무겁다(0.15 CPU 로 2~4초, 점검). 그래서 **요청 안에서 셈하지
    않는다** — 보관한 값이 있으면 그것을 곧바로 주고, 기록이 바뀌었거나 날이 바뀌었으면 뒤에서 새로 셈한다
    (그동안 refreshing=True 라 화면이 15초마다 다시 묻는다). 서버가 막 떠서 아무것도 없으면 DB 에 남겨 둔
    화면 값을 준다. 그것도 없을 때(처음 한 번)만 여기서 셈한다.

    예전엔 서버가 뜰 때마다·자정마다·새 목록이 들어올 때마다 보관한 값이 비어, 그 뒤 처음 연 사람이 통째로
    기다렸다(사용자: "공모주 성능 개선(정보 불러오는 속도)")."""
    기록 = 기록들()
    새로받는중 = _뒤에서_받기()
    기준일 = 오늘()
    열 = _보관열(기록, 기준일)
    있음 = _예측보관.get("값")
    if 있음 and _예측보관.get("열") == 열:
        return {**있음, "refreshing": 새로받는중 or _갱신중}
    if not 있음 and (남긴것 := _남긴값_꺼내기()):
        # DB 에 남긴 것이 지금 기록(DB 에 남긴 때가 같다)·오늘로 셈한 것이면 그대로 지금 값이다
        같음 = (남긴것.get("저장때") == _저장때 and 남긴것.get("기준일") == 기준일.isoformat())
        _예측보관.update(열=열 if 같음 else None, 값=남긴것["값"], 지금=남긴것.get("지금"))
        있음 = 남긴것["값"]
        if 같음:
            return {**있음, "refreshing": 새로받는중 or _갱신중}
    if 있음:
        _뒤에서_셈하기()
        return {**있음, "refreshing": True}
    with _셈중:
        if not ((있음 := _예측보관.get("값")) and _예측보관.get("열") == 열):
            값, 지금 = _한눈에값(기록, 기준일)
            _보관(열, 값, 지금, 기준일)
            있음 = 값
    return {**있음, "refreshing": 새로받는중 or _갱신중}


def _보관(열: tuple, 값: dict, 지금: dict, 기준일: date) -> None:
    """셈한 화면 값을 메모리에 바꿔 끼우고 DB 에도 남긴다(서버가 다시 떠도 곧바로 주게)"""
    _예측보관.update(열=열, 값=값, 지금=지금)
    _남긴값_쓰기({"값": 값, "지금": 지금, "기준일": 기준일.isoformat(), "저장때": _저장때})


def _남긴값_꺼내기() -> "dict | None":
    """DB 에 남긴 화면 값 — 서버가 뜬 뒤 한 번만 읽는다"""
    global _남긴값_읽음
    if _남긴값_읽음:
        return None
    _남긴값_읽음 = True
    남긴것 = _남긴값_읽기()
    return 남긴것 if isinstance(남긴것, dict) and isinstance(남긴것.get("값"), dict) else None


def _남긴값_읽기() -> "dict | None":
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(IpoSnapshot, 화면값_열쇠)
            return 줄.data if 줄 and isinstance(줄.data, dict) else None
        finally:
            db.close()
    except Exception as e:
        log.debug("공모주 화면 값 읽기 실패: %s", type(e).__name__)
        return None


def _남긴값_쓰기(값: dict) -> None:
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(IpoSnapshot, 화면값_열쇠)
            if 줄:
                줄.data, 줄.fetched_at = 값, datetime.utcnow()
            else:
                db.add(IpoSnapshot(key=화면값_열쇠, data=값, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.warning("공모주 화면 값 남기기 실패: %s", type(e).__name__)


def _뒤에서_셈하기() -> None:
    """화면 값을 뒤에서 새로 셈한다 — 이미 셈하는 중이면 안 한다. 화면 요청보다 CPU 를 먼저 쓰지 않게
    낮은 우선순위로(screening 과 같다)"""
    if _셈중.locked():
        return

    def 일():
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        _데우기()
    threading.Thread(target=일, daemon=True, name="ipo-overview").start()


def _한눈에값(기록: dict, 기준일: date) -> tuple:
    """(화면에 줄 값, 지금 쓰는 방식) — 방식마다 걸어가며 맞혀 보느라 무겁다(보관해 두고 쓴다)."""
    검증, 지금 = _검증(기록, 검증_곳, 기준일)
    모델들 = _모델들(기록, 지금)
    다가옴 = [{**_공개(r), "stage": 단계(r, 기준일), "prediction": _방식대로(모델들, r, 기준일, 지금)}
              for r in _다가오는(기록, 기준일)]
    값 = {
        "as_of": datetime.fromtimestamp(_받은때, KST).isoformat() if _받은때 else None,
        "upcoming": 다가옴,
        "recent": 검증.pop("rows"),
        "accuracy": 검증,
        "train_since": 새규칙_시작.isoformat(),
        "n_records": len(기록),
        "n_results": _결과수(기록),
        "source": {"name": "38커뮤니케이션", "lists": {k: {"rows": v.get("rows", 0), "reason": v.get("reason", "")}
                                                      for k, v in _상태.items()}},
    }
    return 값, 지금


def _데우기() -> None:
    """새로 받은 뒤 화면 값을 미리 셈해 둔다 — 그 뒤 처음 여는 사람이 기다리지 않게. 셈하는 동안에도 앞 값을
    그대로 주고, 다 되면 바꿔 끼운다. 이미 지금 것이면 안 셈한다."""
    with _셈중:
        try:
            기록 = 기록들()
            기준일 = 오늘()
            열 = _보관열(기록, 기준일)
            if _예측보관.get("값") and _예측보관.get("열") == 열:
                return
            값, 지금 = _한눈에값(기록, 기준일)
            _보관(열, 값, 지금, 기준일)
        except Exception as e:
            log.warning("공모주 화면 값 미리 셈하기 실패: %s", type(e).__name__)


_공개칸 = ("name", "code", "market", "kind", "forecast_date", "band_low", "band_high",
          "offer_price", "offer_amount", "inst_ratio", "lockup_pct", "sub_start", "sub_end",
          "sub_ratio", "list_date", "underwriter",
          # 상세 페이지에서 읽은 것 — 못 읽었으면 None
          "float_pct", "equal_shares", "sub_accounts", "prop_ratio", "old_pct")


def _공개(r: dict) -> dict:
    return {k: r.get(k) for k in _공개칸}


def 직접_예측(값: dict) -> dict:
    """사람이 넣은 숫자로 맞힌다(공모주 메뉴의 '직접 넣어 보기'). 다가오는 공모주와 같은 방식으로."""
    대상 = {
        "name": "직접 입력", "kind": 값.get("kind") or "normal",
        "offer_price": 값.get("offer_price"), "inst_ratio": 값.get("inst_ratio"),
        "lockup_pct": 값.get("lockup_pct"), "sub_ratio": 값.get("sub_ratio"),
        "band_low": 값.get("band_low"), "band_high": 값.get("band_high"),
        "offer_amount": 값.get("offer_amount"),
        "float_pct": 값.get("float_pct"), "equal_shares": 값.get("equal_shares"), "old_pct": 값.get("old_pct"),
    }
    기록 = 기록들()
    기준일 = 오늘()
    """화면을 열 때(한눈에) 고른 방식을 그대로 쓴다 — 조금 묵었어도(기록이 바뀌어 뒤에서 새로 셈하는 중) 그것으로.
    방식은 직전 40곳의 성적으로 고르므로 공모주 한두 곳에 잘 안 바뀐다. 예전엔 묵었으면 여기서 걸어가며 맞히기를
    통째로 다시 해(0.15 CPU 로 2초 남짓) '계산' 을 누를 때마다 기다렸다. 서버가 막 떠서 아무것도 없을 때만 고른다"""
    if (지금 := _예측보관.get("지금")) is None and (남긴것 := _남긴값_꺼내기()):
        _예측보관.setdefault("값", 남긴것["값"])
        지금 = _예측보관.setdefault("지금", 남긴것.get("지금"))
    if not 지금:
        지금 = _검증(기록, 검증_곳, 기준일)[1]
    elif _예측보관.get("열") != _보관열(기록, 기준일):
        _뒤에서_셈하기()
    return _방식대로(_모델들(기록, 지금), 대상, 기준일, 지금)
