"""국내 분기 순이익·자본(지난 여섯 해) — 가치 위치의 PER·PBR 자리를 지난 5년 내내 최근 4분기로 셈하게(사용자: "분기자료를
더 길게 받아와줘").

야후·네이버는 국내 분기 재무를 최근 5분기만 준다. 그 앞의 날은 연간 실적으로 셈해, 실적이 빠르게 바뀐 종목이 크게
틀렸다. DART 재무정보 일괄다운로드를 1MB 남짓한 파일 하나로 줄여(dart_bulk) 코드와 함께 배포하고, 여기서는 묻는 종목의
줄만 읽는다.

예전에는 저장소의 가지에 종목마다 파일을 올려 두고 물을 때마다 받았다. 저장소가 비공개면 서버가 그 파일을 받지 못하고,
이미 지난 분기는 거의 안 바뀌어 그때그때 받을 까닭도 없다. 새 분기는 야후가 준다 — 이 파일은 한 해에 몇 번만 새로 만들면
된다(.github/workflows/kr-quarterly.yml 이 석 달마다 만들어 둔다).

읽은 줄은 종목별 원천(야후)의 재무와 합친다(합치기) — 같은 기간이면 순이익·자본을 DART 것으로(한 기준으로 이어지게),
DART 에 아직 없는 최근 분기는 야후 것을 그대로 둔다.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import logging
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

#: 코드와 함께 배포하는 파일 — 종목마다 한 줄, 종목코드 차례(모양은 dart_bulk 맨 위)
파일 = Path(__file__).resolve().parents[3] / "data" / "kr_quarterly.tsv.gz"
#: 파일 모양의 판(dart_bulk.판) — 이것만 읽는다(옛 판은 정정 전 값이라 버린다)
아는판 = 3


def _종목코드(symbol: str) -> str:
    return str(symbol or "").split(".")[0].strip().upper()


def _맞는꼴(d) -> bool:
    return (isinstance(d, dict) and d.get("v") == 아는판
            and isinstance(d.get("q"), list) and isinstance(d.get("y"), list))


def _읽기(코드: str) -> Optional[dict]:
    """그 종목의 줄. 종목코드 차례라 앞에서부터 읽다가 멈춘다 — 풀면 3MB 가 넘어 통째로 들고 있지 않는다"""
    찾는것 = 코드.encode("utf-8")
    with gzip.open(파일, "rb") as f:
        for 줄 in f:
            있는것, _, 글 = 줄.partition(b"\t")
            if 있는것 == 찾는것:
                return json.loads(글)
            if 있는것 > 찾는것:
                break
    return None


async def 받기(symbol: str) -> Optional[dict]:
    """그 종목의 줄 — {"v", "code", "fs", "q": [[끝, 순이익, 자본]…], "y": […]}. 없으면 None"""
    코드 = _종목코드(symbol)
    if not 코드:
        return None
    try:
        d = await asyncio.to_thread(_읽기, 코드)
    except Exception as e:                     # 파일이 없거나 깨졌다 — 야후가 주는 최근 분기로만 셈한다
        log.warning("국내 분기 재무 파일을 못 읽음 %s", type(e).__name__)
        return None
    return d if _맞는꼴(d) else None


def 출처(d: Optional[dict]) -> dict:
    """가치 위치 응답에 싣는 분기 자료 출처 — 있으면 처음 분기·분기 수"""
    if _맞는꼴(d) and d["q"]:
        return {"source": "DART", "first": d["q"][0][0], "quarters": len(d["q"]), "v": d["v"]}
    return {"source": None}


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
