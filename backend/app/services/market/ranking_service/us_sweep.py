"""야후 시세로 전종목을 나눠 훑기 — 한 번에 US_SWEEP 개씩, 다음 번에 이어서."""
import asyncio
import logging
import os

from app.core import memory
from app.core.cache import cache

from . import us_state
from .us_nasdaq import 나스닥_챙기기
from .us_ranks import _미국순위_모두_담기
from .us_saved import _전종목_남기기, 해외_전종목_깔기, 해외순위_사진_불러오기
from .us_state import US_ROWS_CK, US_ROWS_TTL, _안온수, _표_잠금, _확인한것, 없는종목_물음
from .us_table import _us_rows_from_cache, _표에_쌓기, us_universe

log = logging.getLogger(__name__)


#: 한 요청에 담는 종목 수. 주소 길이 한계가 있어 늘리기 어렵다
US_BATCH = 100

#: 한 번 돌 때 훑는 종목 수.
#
# 전종목이 8~9천이라 한 번에 다 받으면 몇 분씩 걸리고, 그동안 0.15 CPU 를
# 통째로 물고 있게 된다. 나눠서 훑고 다음 번에 이어 받는다 — 뉴스 수집이
# 언론사를 돌아가며 가져오는 것과 같은 방식이다.
# 1500개면 요청 15번, 대략 30초 안팎이다.
US_SWEEP = int(os.getenv("US_SWEEP", 1500))

#: 서버가 막 시작했을 때만 쓰는, 더 작은 양.
#
# 시작 직후는 라이브러리를 다 올린 직후라 메모리가 가장 높다. 거기서
# 1500개를 훑다가 프로덕션이 3분 만에 96%(493/512MB)까지 올라가 강제
# 재시작을 반복했다. 화면이 비지 않을 만큼만 채우고(앞쪽이 인기종목·
# S&P500 이라 300개면 상위 순위는 제대로 나온다) 나머지는 주기 갱신이
# 이어서 돈다 — 커서가 남아 있으므로 훑던 자리에서 계속된다.
US_STARTUP_SWEEP = int(os.getenv("US_STARTUP_SWEEP", 300))


def _회차_담기() -> list[dict]:
    """훑은 시세를 표에 쌓고 분류별 순위를 새 표로 다시 세운다.

    이벤트 루프에서 부르지 않는다. 1만 줄을 풀고 쌓고 일곱 가지로 줄 세우는 데 0.15 CPU 로 2초쯤 걸려, 거기서 하면
    그동안 모든 요청이 멈춘다(장중에는 5분마다 그랬다)."""
    with _표_잠금:
        rows = _표에_쌓기(_us_rows_from_cache())
        if rows:
            cache.set(US_ROWS_CK, rows, US_ROWS_TTL)
    if rows:
        _미국순위_모두_담기(rows)
    return rows


def _채울차례(빠진것: list[str], 아는것: str, 수: int) -> list[str]:
    """덜 찬 표를 채울 종목들 — 묶음(US_BATCH)마다 맨 앞에 늘 시세가 오는 종목(아는것)을 끼운다.

    빠진 것만 모으면 야후가 모르는 종목끼리 몰려 묶음 하나가 통째로 빌 수 있다. 야후 쪽은 그것을 '막혔다' 로 보고 그
    회차를 접으니(price_fetcher._fetch_yf_spark), 다음에도 그 묶음부터 물어 거기서 영영 못 벗어난다"""
    칸 = US_BATCH - 1
    out: list = []
    for i in range(0, len(빠진것), 칸):
        if len(out) >= 수:
            break
        out += [아는것, *빠진것[i:i + 칸]]
    return out[:수]


def _확인하기(묶음: list[str], 받음: dict) -> None:
    """답이 온 묶음의 종목을 확인한 것으로 — 시세가 안 온 것은 한 번 더 물어본 뒤에(그 묶음의 일부만 막혔을 수 있다)"""
    for s in 묶음:
        if not (받음.get(s) or {}).get("price"):
            _안온수[s] = _안온수.get(s, 0) + 1
            if _안온수[s] < 없는종목_물음:
                continue
        _확인한것.add(s)


async def refresh_us_rows(sweep: int | None = None) -> int:
    """미국 상장 종목의 시세를 받아 순위표를 다시 만든다.

    범위는 us_universe() — NASDAQ Trader 목록 전부다(약 8~9천). 예전에는
    코드에 적어 둔 335개뿐이라 'S&P500 안에서의 순위' 였다.

    한 번에 다 받지는 않는다. 8~9천을 한꺼번에 훑으면 몇 분이 걸리고
    그동안 서버가 다른 일을 못 한다. US_SWEEP 개씩 이어 훑어서 몇 번에
    걸쳐 한 바퀴를 돈다. 목록 앞쪽이 인기종목·S&P500 이라, 한 바퀴를 다
    돌기 전에도 시가총액 상위는 제대로 나온다.

    아직 다 못 채웠으면 자리(커서)를 따라 돌지 않고 **빠진 종목부터** 받는다.
    예전에는 훑던 자리가 목록 끝에 닿으면 다 찬 것으로 쳤다 — 그 앞쪽에서 빠진
    종목은 자리가 한 바퀴를 다시 돌 때까지(장이 닫혔으면 네 시간 반) 빠져 있었다.

    장이 닫혀 있어도 돈다 — 닫혀 있으면 종가가 안 변하므로 오히려 오래
    담아 둘 수 있다. 예전에는 장이 닫히면 아무것도 안 받아서, 한국 낮에
    들어온 사람은 순위가 거의 비어 있었다."""
    if us_state._us_rows_refreshing:
        return 0
    us_state._us_rows_refreshing = True
    try:
        from collections import Counter

        from app.services.market import market_hours
        from app.services.market.price_fetcher import fetch_yf_quotes
        from app.services.market.price_fetcher import yahoo_quotes as 야후시세

        # 표를 쌓기 전에 DB 에 남긴 마지막 순위부터 깐다(프로세스당 한 번).
        # 시가총액을 아는 줄이 먼저 있어야, spark(시가총액 없음)로만 받는
        # 동안에도 그 값이 지켜져 시가총액 순위가 선다
        await asyncio.to_thread(해외순위_사진_불러오기)
        # 지난 프로세스가 채워 둔 전 종목 표도(프로세스당 한 번)
        await asyncio.to_thread(해외_전종목_깔기)
        # 전종목을 먼저 표에 넣는다(나스닥 목록 한 번). 시가총액을 안 주는 spark
        # 로만 받아도 시가총액이 서게 주식 수도 같이 챙긴다
        await asyncio.to_thread(나스닥_챙기기)

        열림 = market_hours.us_session() != "closed"
        # 닫혀 있으면 종가라 값이 안 변한다. 길게 담아 둬야 한 바퀴 도는
        # 동안 앞서 받은 것이 만료되지 않는다
        시세수명 = 300 if 열림 else 21600   # 6시간

        전체 = us_universe()
        if not 전체:
            return 0
        # 다시 뜬 뒤 첫 회차(커서 0)는 앞쪽(인기종목·S&P500)을 훑고, 그다음은 지난 프로세스가 훑던 자리부터 잇는다 —
        # 뜰 때마다 앞의 1,500개부터 다시 훑으면 뒤쪽은 늘 묵는다
        if us_state._이어갈곳 and us_state._us_cursor:
            us_state._us_cursor, us_state._이어갈곳 = max(us_state._us_cursor, us_state._이어갈곳), 0
        시작, 수 = us_state._us_cursor % len(전체), min(sweep or US_SWEEP, len(전체))
        빠진것 = [] if us_state._한바퀴 or not us_state._us_cursor else [s for s in 전체 if s not in _확인한것]
        if 빠진것:
            훑을것 = _채울차례(빠진것, 전체[0], 수)
        else:
            # 목록을 두 번 이어 붙여 놓고 잘라 낸다 — 끝에서 앞으로 넘어간다
            훑을것 = (전체 + 전체)[시작:시작 + 수]
            us_state._us_cursor = (시작 + len(훑을것)) % len(전체)

        받은수 = 0
        길: Counter = Counter()          # 묶음마다 야후의 어느 길로 받았나
        for i in range(0, len(훑을것), US_BATCH):
            # 묶음 사이마다 여유를 본다.
            #
            # 예전에는 한 번 시작하면 끝까지 갔다. 야후 응답은 파싱 중간물이
            # 크게 잡히는데(프로덕션에서 '중간 크기 버퍼' 131.5MB), 15묶음을
            # 쉬지 않고 돌면 그 사이에 한도를 넘어 프로세스가 죽는다.
            # 죽으면 담아 둔 것까지 다 잃으므로, 받은 데까지로 표를 만들고
            # 멈추는 쪽이 낫다 — 커서는 남으니 다음 회차가 이어서 훑는다.
            if i and not memory.has_headroom("미국 순위표(시세 묶음)", 더쓸mb=15):
                if not 빠진것:
                    us_state._us_cursor = (시작 + i) % len(전체)
                log.info("메모리 여유 부족 — %d개까지만 훑고 멈춥니다", i)
                break
            묶음 = 훑을것[i:i + US_BATCH]
            try:
                받음 = await asyncio.wait_for(fetch_yf_quotes(묶음), timeout=25)
            except Exception as e:
                log.debug("미국 시세 묶음 실패: %s", type(e).__name__)
                continue
            if 받음:
                길[야후시세.마지막_야후경로] += 1
                if not us_state._한바퀴:
                    _확인하기(묶음, 받음)
            for sym, q in 받음.items():
                if q.get("price"):
                    q["symbol"] = sym
                    _시세_담기(sym, q, 시세수명)
                    받은수 += 1
            받음 = None          # 다음 묶음을 받기 전에 놓아준다
            await asyncio.sleep(0.3)

        rows = await asyncio.to_thread(_회차_담기)
        if not us_state._한바퀴 and _확인한것.issuperset(전체):
            us_state._한바퀴 = True
            _확인한것.clear()
            _안온수.clear()
        if rows:
            await asyncio.to_thread(_전종목_남기기, rows)
        _순위표_상태_남기기(받은수, len(훑을것), len(rows), 길, len(전체))
        log.info("미국 순위표 %d종목 / 전체 %d — 이번에 %d건 갱신 (다음 시작 %d)",
                 len(rows), len(전체), 받은수, us_state._us_cursor)
        return len(rows)
    finally:
        us_state._us_rows_refreshing = False


def _시세_담기(sym: str, q: dict, 수명: int) -> None:
    """새 시세를 담되, 새 값에 시가총액이 없으면 알던 것을 남긴다.

    야후 일괄 시세가 막혀 spark 로 받으면 시가총액이 안 온다. 그대로 덮으면
    종목 시세에서 시가총액이 사라진다(순위표는 _아는값_지키기 가 지킨다)."""
    if not q.get("market_cap"):
        알던 = (cache.get_stale(f"price:{sym}") or {}).get("market_cap")
        if 알던:
            q = {**q, "market_cap": 알던}
    cache.set(f"price:{sym}", q, 수명)


def _순위표_상태_남기기(받은수: int, 물은수: int, 표줄수: int,
                     길: "dict | None" = None, 전체수: int = 0) -> None:
    """관리자 화면 '데이터 수집' 에 해외 순위표를 어떻게 채웠는지 남긴다.

    해외 순위가 통째로 비어도 왜 그런지 볼 곳이 없었다 — '야후 시세' 줄은
    보고 있는 종목 갱신만 적었고, 순위표를 채우는 일괄 조회는 아무 데도
    안 적었다."""
    try:
        from app.core import health
        # 순위가 몇 종목을 두고 매긴 것인지가 먼저다 — 예전에는 이번 회차에 받은
        # 수('279/300종목')만 앞에 있어, 그게 순위의 기준인 줄로 읽혔다
        표글 = f"순위표 {표줄수:,}종목" + (f"(전체 목록 {전체수:,})" if 전체수 else "")
        if us_state._나스닥_장 is not None:
            표글 += f" · 나스닥 전종목 {us_state._나스닥_줄수:,}"
        if 받은수:
            어디서 = " · ".join(f"{k} {n}묶음" for k, n in (길 or {}).items())
            health.record_ok("해외 순위표", None,
                             f"{표글} · 이번에 야후 {받은수}/{물은수}종목"
                             + (f"({어디서})" if 어디서 else ""))
        else:
            health.record_fail("해외 순위표",
                               f"{표글} · 이번에 야후 0/{물은수}종목 — 일괄 시세·spark 모두 빈손")
    except Exception:
        pass
