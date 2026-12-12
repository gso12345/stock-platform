"""
지금 누군가 화면에서 보고 있는 종목 목록.

시세를 자주 갱신하려면 '무엇을' 갱신할지부터 좁혀야 한다. 지금까지는
스케줄러가 모든 사용자의 포트폴리오·관심종목을 통째로(1년째 로그인 안 한
사용자 것까지) 5분마다 긁어왔다. 그래서 주기를 줄일 수가 없었다 —
사용자 1000명이면 한 사이클에 네이버로만 약 2,900회가 나간다.

WebSocket이 열려 있다는 건 그 종목을 지금 누가 보고 있다는 뜻이다.
그 집합만 갱신하면 호출량이 한 자릿수 배로 줄고, 그만큼 주기를 당길 수 있다.

연결이 닫히면 참조를 빼고, 참조가 0이 되면 목록에서 사라진다.
"""
from __future__ import annotations

import asyncio

#: (종목, 시장) -> {접속 주소: 그 주소에서 이 종목을 보고 있는 연결 수}
#
# 예전엔 종목 기호 하나로 셌다(_refcount[종목], _market_of[종목] = 마지막에 본 시장). 그래서
#  · 같은 기호를 다른 시장으로 구독하면 시장 칸을 덮어써, 남의 구독이 엉뚱한 시장으로 갱신됐다(점검)
#  · 한 사람이 연결을 여럿 열어 같은 종목을 올리면 '많이 보는 종목' 앞자리를 차지해, 상한(MAX_WATCHED)
#    밖으로 밀린 다른 사람들의 종목이 실시간 갱신에서 빠졌다(점검)
# 이제 (종목, 시장) 짝으로 세고, 순위는 '서로 다른 접속 주소 수' 로 매긴다.
_보는곳: dict[tuple[str, str], dict[str, int]] = {}
_lock = asyncio.Lock()

# 한 번에 갱신할 최대 종목 수. 접속자가 몰려도 외부 API 호출이 무한정
# 늘어나지 않도록 상한을 둔다. 넘치면 많이 보는(서로 다른 주소가 많은) 종목 우선.
MAX_WATCHED = 300


async def subscribe(pairs: list[tuple[str, str]], 주소: str = "") -> None:
    async with _lock:
        for sym, mkt in pairs:
            if not sym:
                continue
            곳 = _보는곳.setdefault((sym, mkt), {})
            곳[주소] = 곳.get(주소, 0) + 1


async def unsubscribe(pairs: list[tuple[str, str]], 주소: str = "") -> None:
    async with _lock:
        for sym, mkt in pairs:
            곳 = _보는곳.get((sym, mkt))
            if not sym or 곳 is None or 주소 not in 곳:
                continue
            곳[주소] -= 1
            if 곳[주소] <= 0:
                곳.pop(주소, None)
            if not 곳:
                _보는곳.pop((sym, mkt), None)


def snapshot() -> list[tuple[str, str]]:
    """지금 보고 있는 (종목, 시장) 목록 — 많이 보는 순(서로 다른 접속 주소 수, 같으면 연결 수).

    락 없이 읽는다. 갱신 태스크가 한 틱 늦게 반영해도 문제가 없고,
    매 틱 락을 잡으면 연결/해제가 밀린다. 다른 스레드가 고치는 중일 수 있어 한 벌 떠서 센다."""
    items = sorted(list(_보는곳.items()), key=lambda kv: (-len(kv[1]), -sum(kv[1].values())))
    return [짝 for 짝, _ in items[:MAX_WATCHED]]


def stats() -> dict:
    곳들 = list(_보는곳.values())
    return {"symbols": len(곳들), "connections": sum(sum(곳.values()) for 곳 in 곳들)}


def 비우기() -> None:
    """시험에서 상태를 되돌릴 때 쓴다."""
    _보는곳.clear()
