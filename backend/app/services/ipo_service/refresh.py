"""새로 받기 — 목록은 30분마다, 상장 전 공모주의 상세는 한 시간마다 뒤에서."""
from __future__ import annotations

import logging
import os
import threading
import time

from . import store
from .detail import _상세받을것, _상세진단글, _진단보관, 상세채우기
from .lists import _건강이름, _목록경로, _목록받기
from .overview import _데우기
from .store import _db_쓰기, _본것, _빠진것_표시, _일정목록, _코드붙이기, 기록들, 합치기

log = logging.getLogger(__name__)


#: 평소 다시 받는 쪽 수 / 처음 거슬러 받을 때의 최대 쪽 수.
#: 처음 배포에서 청약일정이 30쪽에 420줄(쪽당 14줄)이었다 — 새 규칙 시작(2023-06)
#: 까지 닿으려면 30쪽으로는 모자랄 수 있다. 그 날짜에 닿으면 알아서 멈춘다
평소_쪽수 = int(os.getenv("IPO_PAGES", 2))
거슬러_쪽수 = int(os.getenv("IPO_BACKFILL_PAGES", 50))
#: 목록을 다시 받는 간격(초). 6시간이던 것을 30분으로 — 상장한 날 시초가가 몇 시간 늦게
#: 들어왔다(사용자: "자료를 항상 더 빨리 받도록 해줘"). 목록은 넷 × 평소_쪽수 쪽이라 가볍다
갱신간격 = int(os.getenv("IPO_REFRESH_SEC", 30 * 60))
#: 하나도 못 받았으면 이만큼은 다시 묻지 않는다(초) — 막힌 동안 화면을 열 때마다
#: 원천을 두드리지 않게
실패쉼 = int(os.getenv("IPO_RETRY_SEC", 600))


def 새로받기(쪽수: "int | None" = None) -> dict:
    """목록들을 받아 기록에 합치고 DB 에 남긴다. 목록별 줄 수를 돌려준다.

    목록마다 '거슬러 받기를 마쳤는지' 를 기억한다. 아직이면 새 규칙 시작
    때까지 거슬러 받고, 마쳤으면 앞쪽 몇 쪽만 받는다. 예전에는 '결과가 있는
    공모주가 충분한가' 하나로 정했는데, 그러면 나중에 고친 목록(수요예측결과)이
    다른 목록 덕에 '충분하다' 로 보여 과거를 영영 안 받았다."""
    from app.core import health
    store._시도때 = time.time()
    기록 = dict(기록들())
    상태 = {}
    본것: dict = {}
    for 목록 in _목록경로:
        마침 = bool((store._상태.get(목록) or {}).get("backfilled"))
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
               != {k: (v.get("rows"), v.get("reason")) for k, v in (store._상태 or {}).items()})
    if 받은것:
        _db_쓰기(기록, 상태)
        store._기록, store._받은때 = 기록, time.time()
    store._상태 = 상태
    if 받은것 or 상태바뀜:
        """보관한 화면 값을 비우지 않는다 — 판만 올리고 여기(뒤에서 도는 스레드)서 새로 셈해 바꿔 끼운다.
        예전엔 비워서, 새 목록이 들어온 뒤 처음 연 사람이 화면 값을 통째로 셈하는 동안 기다렸다(0.15 CPU 로
        3초 남짓). 못 받았고 상태도 그대로면 그대로 둔다 — 예전엔 실패해도 비워 다시 셈했다(점검)"""
        store._판 += 1
        _데우기()
    # 상세 페이지 — 목록을 받았을 때만(목록이 막혔으면 상세도 막혀 있다). 처음엔 수백 곳이라
    # 몇 분 걸린다. 그동안 화면은 목록까지 받은 기록으로 맞힌다
    if 받은것:
        _상세받기(기록, 상태)
    return {k: v["rows"] for k, v in 상태.items()}


def _상세받기(기록: dict, 상태: dict) -> None:
    """상세 페이지를 받아 기록에 붙이고 관리자 '공모주 상세' 줄에 남긴다. 받은 것이 있으면
    DB 에 남기고, 화면 값을 다시 셈해 둔다."""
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
        store._판 += 1
        _데우기()                 # 받은 것이 없으면 다시 셈하지 않는다 — 예전엔 늘 셈했다(점검)


def 상세만받기() -> None:
    """목록은 갱신간격 안이라 그대로 두고, 상세가 모자란 공모주만 받는다.

    처음에는 상세를 목록과 함께만 받았다. 그런데 목록은 (그때) 6시간마다만 다시 받아서,
    배포 직전에 목록을 받아 둔 서버는 배포 뒤 몇 시간 동안 상세를 한 번도 받지 않았다
    (사용자: "유통물량 균등수량 안불러오고 있는데")."""
    store._시도때 = time.time()
    _상세받기(기록들(), store._상태)


def _모자란목록() -> bool:
    """받아야 할 목록 중 아직 한 번도 못 받은 것이 있나(새로 더한 목록, 막힌 목록)."""
    return any(not (store._상태.get(k) or {}).get("rows") for k in _목록경로)


def _뒤에서_받기() -> bool:
    """오래됐거나 못 받은 목록이 있으면 뒤에서 새로 받는다(한 번에 하나만). 시작했으면 True.
    목록은 새것인데 상세가 모자란 공모주가 있으면 상세만 받는다.

    못 받은 목록이 있으면 갱신간격을 기다리지 않는다 — 고친 것을 배포해도 몇 시간
    뒤에야 반영되던 것을 막는다. 다만 막힌 동안은 실패쉼(10분)마다 한 번만."""
    지금 = time.time()
    if store._갱신중 or 지금 - store._시도때 < 실패쉼:
        return False
    목록때 = 지금 - store._받은때 >= 갱신간격 or _모자란목록()
    if not 목록때 and not _상세받을것(기록들(), 지금):
        return False
    try:
        from app.core import memory
        if not memory.has_headroom("공모주 자료", 더쓸mb=20):
            return False
    except Exception:
        pass
    store._갱신중 = True

    def 일():
        # 받기·읽기·화면 값 셈하기 모두 뒤에서 도는 일이다 — 화면 요청보다 CPU 를 먼저 쓰지 않게(점검: 같은
        # 우선순위라 0.15 CPU 를 나눠 쓰며 그동안의 공모주 요청이 3~12초로 늘었다)
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        try:
            새로받기() if 목록때 else 상세만받기()
        except Exception as e:
            log.warning("공모주 자료 받기 실패: %s", type(e).__name__)
        finally:
            store._갱신중 = False
    threading.Thread(target=일, daemon=True, name="ipo-refresh").start()
    return True
