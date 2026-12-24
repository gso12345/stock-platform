"""공모주마다 상세 페이지 — 유통물량·균등 수량·청약 건수·비례 경쟁률·구주매출."""
from __future__ import annotations

import os
import re
import time
from datetime import date, timedelta

from .lists import _표들
from .source import _경로받기
from .values import _d, _경쟁률, 새규칙_시작

#: 상장 전 공모주의 상세 페이지를 다시 받는 간격(초). 공모주마다 한 쪽씩이라 목록보다 무겁고,
#: 값(균등·비례)은 청약이 끝날 때쯤 한 번 바뀐다 — 목록보다 느슨하게
상세_갱신간격 = int(os.getenv("IPO_DETAIL_REFRESH_SEC", 3600))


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
