"""네 목록의 표 읽기 — 수요예측 결과·일정, 공모주 청약, 신규상장."""
from __future__ import annotations

import re
import time
from datetime import timedelta

from .source import _경로받기, 쪽_쉼
from .values import _d, _iso, _경쟁률, _기간, _날짜, _범위, _수, _퍼센트, 새규칙_시작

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


def _받기(목록: str, 쪽: int) -> "tuple[str | None, str]":
    """(본문, 실패 이유)"""
    return _경로받기(f"{_목록경로[목록]}&page={쪽}")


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
