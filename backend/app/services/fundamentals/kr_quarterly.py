"""국내 분기 순이익·자본(2016년~) — 가치 위치의 PER·PBR 자리를 지난 5년 내내 최근 4분기로 셈하게(사용자: "분기자료를
더 길게 받아와줘").

야후·네이버는 국내 분기 재무를 최근 5분기만 준다. 그 앞의 날은 연간 실적으로 셈해, 실적이 빠르게 바뀐 종목이 크게
틀렸다. DART 재무정보 일괄다운로드를 GitHub Actions 가 주마다 종목별 파일로 만들어 올리고(dart_bulk ·
.github/workflows/kr-quarterly.yml), 여기서는 묻는 종목의 파일 하나만 받는다(settings.KR_QUARTERLY_URL).

받은 줄은 종목별 원천(야후)의 재무와 합친다(합치기) — 같은 기간이면 순이익·자본을 DART 것으로(한 기준으로 이어지게),
DART 에 아직 없는 최근 분기(일괄 파일은 공시보다 몇 주 늦다)는 야후 것을 그대로 둔다.
"""
from __future__ import annotations

import logging
from typing import Optional

from app.core.bounded_dict import 상한사전
from app.core.cache import cache
from app.core.config import settings

log = logging.getLogger(__name__)

#: 파일 모양의 판(dart_bulk.판) — 이것만 읽는다(옛 판은 정정 전 값이라 버린다)
아는판 = 3
#: 받은 파일을 들고 있는 시간 — 파일은 주마다 바뀐다
보관초 = 12 * 3600
#: 없거나 못 받았을 때 — 짧게만(가지가 막 만들어졌을 때 곧 다시 본다)
없음보관초 = 600


def _종목코드(symbol: str) -> str:
    return str(symbol or "").split(".")[0].strip().upper()


def _맞는꼴(d) -> bool:
    return (isinstance(d, dict) and d.get("v") == 아는판
            and isinstance(d.get("q"), list) and isinstance(d.get("y"), list))


#: 종목마다 마지막으로 못 쓴 까닭 — 'http 404' · 'v2'(모르는 판) · 'ReadTimeout' 따위. 가치 위치 응답의 출처 칸에 싣는다
#: (서버 기록을 볼 수 없는 곳에서도 왜 DART 분기를 못 썼는지 보이게).
#: 묻는 종목마다 한 칸이라 상한을 둔다 — 형식만 맞는 가짜 종목을 줄줄이 물으면 끝없이 늘었다(점검). 국내 상장사가
#: 2,800곳 남짓이니 그만큼은 담고, 넘치면 가장 오래전에 쓴 것부터 버린다(그 종목은 까닭 없이 '못 받음' 으로 보일 뿐)
못쓴까닭: 상한사전 = 상한사전(3000)


async def 받기(symbol: str) -> Optional[dict]:
    """그 종목의 파일 — {"v", "code", "fs", "q": [[끝, 순이익, 자본]…], "y": […]}. 없거나 못 받으면 None"""
    코드 = _종목코드(symbol)
    if not 코드:
        return None
    if not settings.KR_QUARTERLY_URL:
        못쓴까닭[코드] = "주소 없음"                          # 배포한 저장소를 모른다(core/config._국내분기_주소)
        return None
    ck = f"kr_quarterly:{코드}"
    if (있던것 := cache.get(ck)) is not None:
        return 있던것 or None                                # {} 는 '없음' 을 들고 있는 것
    까닭 = None
    try:
        # 연결은 같이 쓴다(core/http.빌린_비동기 — 서버 루프에서는 TLS 를 종목마다 새로 맺지 않는다)
        from app.core.http import 빌린_비동기
        async with 빌린_비동기("kr_quarterly", timeout=8, follow_redirects=True) as cl:
            r = await cl.get(settings.KR_QUARTERLY_URL.format(code=코드))
        d = r.json() if r.status_code == 200 else None
        if r.status_code != 200:
            까닭 = f"http {r.status_code}"
    except Exception as e:
        log.info("국내 분기 재무 받기 실패 %s %s", 코드, type(e).__name__)
        d, 까닭 = None, type(e).__name__
    if not _맞는꼴(d):
        못쓴까닭[코드] = 까닭 or (f"v{d.get('v')}" if isinstance(d, dict) else "모양")
        cache.set(ck, {}, 없음보관초)
        return None
    못쓴까닭.pop(코드, None)
    cache.set(ck, d, 보관초)
    return d


def 출처(symbol: str, d: Optional[dict]) -> dict:
    """가치 위치 응답에 싣는 분기 자료 출처 — 받았으면 처음 분기·분기 수, 못 받았으면 그 까닭"""
    if _맞는꼴(d) and d["q"]:
        return {"source": "DART", "first": d["q"][0][0], "quarters": len(d["q"]), "v": d.get("v")}
    return {"source": None, "why": 못쓴까닭.get(_종목코드(symbol))}


def _합(줄들: list, dart줄: list) -> list:
    """period 가 같은 줄은 순이익·자본만 DART 것으로(값이 있을 때), 없는 기간은 줄을 더한다. 날짜 차례로"""
    표: dict[str, dict] = {}
    남은: list[dict] = []
    for 줄 in 줄들 or []:
        if isinstance(줄, dict) and len(str(줄.get("period") or "")) == 10:
            표[str(줄["period"])] = dict(줄)
        elif isinstance(줄, dict):
            남은.append(줄)                                   # '2026Q1' 같은 것은 날짜로 못 맞춘다 — 그대로
    for 항 in dart줄 or []:
        if not (isinstance(항, list) and len(항) >= 3 and isinstance(항[0], str) and len(항[0]) == 10):
            continue
        끝, 순, 자 = 항[0], 항[1], 항[2]
        줄 = 표.setdefault(끝, {"period": 끝})
        if isinstance(순, (int, float)):
            줄["net_income"] = 순
        if isinstance(자, (int, float)):
            줄["total_equity"] = 자
    return 남은 + [표[k] for k in sorted(표)]


def 합치기(재무: Optional[dict], d: Optional[dict]) -> Optional[dict]:
    """종목별 원천의 재무({"annual", "quarterly"})에 DART 분기·연간 순이익·자본을 합친 새 dict. d 가 없으면 그대로"""
    if not _맞는꼴(d):
        return 재무
    재무 = 재무 if isinstance(재무, dict) else {}
    return {**재무, "annual": _합(재무.get("annual") or [], d["y"]),
            "quarterly": _합(재무.get("quarterly") or [], d["q"])}
