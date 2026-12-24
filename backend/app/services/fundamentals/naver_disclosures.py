"""국내 종목의 공시 목록 — 네이버(거래소가 보낸 공시를 인증키 없이 준다).

운영에서 보니 국내 종목의 '최근 공시' 가 늘 비어 있었다. OpenDART 는 인증키가 있어야 하는데 서버에 없었고, 그러면 곧바로
빈 목록을 줘서 화면이 삼성전자에도 '최근 공시가 없어요' 라고 적었다. 키가 있으면 여전히 DART 가 먼저다
(dart_service.get_disclosures).
"""
from __future__ import annotations

import html
import logging
import re

from app.core.http import 공용_동기

log = logging.getLogger(__name__)

목록주소 = "https://m.stock.naver.com/api/stock/{코드}/disclosure"
#: 제목을 누르면 열 곳 — 공시 본문이 바로 나온다
본문주소 = "https://m.stock.naver.com/domestic/stock/{코드}/notice/{번호}"
몇건 = 20
시한 = 8

_회사꼴 = re.compile(r"\(주\)|㈜|주식회사")
_펀드꼴 = re.compile(r"투자신탁|투자회사")
_홀로 = ("(주)", "㈜", "주식회사")
_번호꼴 = re.compile(r"[0-9A-Za-z_-]{1,40}")


def 이름떼기(제목: str) -> str:
    """'삼성전자(주) 유상증자결정' → '유상증자결정'. 그 종목의 화면이라 회사 이름은 되풀이일 뿐이고, 휴대폰에서는 정작
    무슨 공시인지가 뒤로 밀린다. 이름의 꼴('(주)'·'…투자신탁(주식)')을 알 때만 떼고, 떼면 남는 것이 없으면 그대로 둔다"""
    낱말들 = 제목.split()
    뗄수 = 0
    if 낱말들 and _회사꼴.search(낱말들[0]):
        뗄수 = 2 if 낱말들[0] in _홀로 else 1            # '주식회사 카카오 …' — 이름은 그다음 낱말이다
    elif len(낱말들) > 1 and 낱말들[1] in _홀로:
        뗄수 = 2                                       # '카카오 (주) …'
    else:
        # ETF — '삼성 KODEX 200증권상장지수투자신탁(주식) ETF기타시장안내'
        뗄수 = next((i + 1 for i, 말 in enumerate(낱말들[:6]) if _펀드꼴.search(말)), 0)
    return " ".join(낱말들[뗄수:]) or " ".join(낱말들)


def 보통주코드(코드: str) -> str | None:
    """우선주(005935 삼성전자우 · 00088K 한화3우B)면 그 보통주의 코드, 아니면 None. 공시는 회사 앞으로 나와 우선주로 물으면
    늘 비어 있다. 끝자리만 다른 남의 종목(ETN)이 있어 이름으로 확인한다"""
    if len(코드) != 6 or 코드.endswith("0"):
        return None
    from app.services.listings.ticker_service import get_kr_db
    보통, 이름 = 코드[:5] + "0", {}
    for x in get_kr_db():
        c = str(x.get("c") or str(x.get("s") or "").split(".")[0])
        if c in (코드, 보통):
            이름[c] = str(x.get("n") or "")
    나, 본 = 이름.get(코드, ""), 이름.get(보통, "")
    return 보통 if 본 and 나.startswith(본) and "우" in 나[len(본):] else None


def 목록(코드: str) -> list[dict] | None:
    """새것부터 [{title, date(YYYYMMDD), reporter, url}]. 못 받았으면(시한·막힘·모르는 꼴) None, 공시가 없으면 []"""
    from app.services.market.price_fetcher import NAVER_HEADERS
    try:
        r = 공용_동기("naver-finance", headers=NAVER_HEADERS, timeout=시한).get(
            목록주소.format(코드=코드), params={"pageSize": 몇건, "page": 1}, headers=NAVER_HEADERS, timeout=시한)
        줄들 = r.json() if r.status_code == 200 else None
    except Exception as e:
        log.warning("네이버 공시를 못 받음 %s: %s", 코드, type(e).__name__)
        return None
    if not isinstance(줄들, list):
        log.warning("네이버 공시의 답을 못 읽음 %s: %s", 코드, r.status_code)
        return None
    out = []
    for 줄 in 줄들:
        if not isinstance(줄, dict):
            continue
        제목 = html.unescape(str(줄.get("title") or "")).strip()
        번호 = str(줄.get("disclosureId") or "")
        if not 제목 or not _번호꼴.fullmatch(번호):
            continue
        out.append({
            "title": 이름떼기(제목),
            "date": str(줄.get("datetime") or "")[:10].replace("-", ""),
            # 네이버의 author 는 보낸 곳(KOSCOM)이다 — 공시를 낸 회사가 아니라서 비운다
            "reporter": "",
            "url": 본문주소.format(코드=코드, 번호=번호),
        })
    return out
