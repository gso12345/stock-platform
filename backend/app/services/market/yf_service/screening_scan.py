"""시장 전체 훑기 — 종목마다 통째로(6시간마다), 가격만 묶음 시세로(5분마다). 느린 서버라 겹치는 수·메모리·시간을 아낀다."""
from __future__ import annotations

import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from app.core.cache import cache
from app.core.cpu import 낮은_우선순위
from app.core.lazy_modules import pd, yf

from .income import _어림주식수, _옛판흐름, 연간흐름, 흐름_수명, 흐름_판
from .quotes import 야후시세
from .screening_row import _시세_덮기, _요약이_왔나, _줄_잇기, 스크리닝줄, 스크리닝줄_판
from .screening_snapshot import (
    SCREEN_FAIL_COOLDOWN,
    SCREEN_FIRST_WAIT,
    SCREEN_FULL_RETRY,
    SCREEN_ROW_KEEP,
    _마지막_통째,
    _사진_남기기,
    _사진_읽기,
    _스크리닝_사진,
    _스크리닝_새로찍는중,
    _스크리닝_시작잠금,
    _스크리닝_실패,
    _스크리닝_잠금,
    _스크리닝_짓기,
    _스크리닝_한시장씩,
    _요약이_밀렸나,
    _통째_해본때,
    _흐름_잇기,
)
from .symbols import ETF_SYMBOLS, KOSDAQ_SYMBOLS, KOSPI_SYMBOLS, SP500_SYMBOLS

log = logging.getLogger(__name__)


SCREEN_ROW_TTL = 1800  # 스크리닝 종목 한 줄 30분 — 재무값은 하루에 한 번, 시세는 이 정도면 충분

#: 시장 전체를 **종목마다** 새로 받는(재무 + 1년 시세) 간격. 재무는 분기마다, RSI·수익률은 하루 단위로
#  변한다. 예전엔 30분마다 300곳을 다시 받았는데, 화면이 열자마자 표를 채우게 되자 그 일이 잦아져
#  0.15 CPU·512MB 서버의 메모리가 100% 를 찍고 종목상세 요청이 30초를 넘겨 끊겼다(관리자 화면 실측)
SCREEN_FULL_TTL = int(os.getenv("SCREEN_FULL_TTL_SEC", 6 * 3600))
#: 가격·등락·거래량·시가총액만 **묶음 시세**로 새로 받는 간격 — 요청 몇 번이면 시장 전체가 된다
SCREEN_PRICE_TTL = int(os.getenv("SCREEN_PRICE_TTL_SEC", 300))
#: 종목마다 받을 때 동시에 묻는 수. 늘리면 빨라지는 것보다 메모리가 한꺼번에 오르는 쪽이 크다 —
#  야후 응답을 풀어 담는 동안의 버퍼가 동시에 묻는 수만큼 쌓인다
SCREEN_SCAN_WORKERS = int(os.getenv("SCREEN_SCAN_WORKERS", 4))
#: 시장 전체 받기를 멈추는 메모리 비율 — 넘으면 정리해 보고, 그래도 넘으면 남은 종목은 지난 줄로 둔다
SCREEN_MEMORY_STOP = float(os.getenv("SCREEN_MEMORY_STOP", 0.9))


#: 뒤에서 도는 받기 스레드는 낮은 우선순위로(app.core.cpu.낮은_우선순위)
_뒤로_미루기 = 낮은_우선순위


def _메모리_빠듯함() -> bool:
    """시장 전체를 받다가 멈춰야 하나 — 넘으면 한 번 털어 보고 다시 본다. 잴 수 없으면(로컬) 안 멈춘다"""
    try:
        from app.core import memory
    except Exception:
        return False
    비율 = memory.usage_ratio()
    if 비율 is None or 비율 < SCREEN_MEMORY_STOP:
        return False
    memory.trim_if_tight()
    비율 = memory.usage_ratio()
    return 비율 is not None and 비율 >= SCREEN_MEMORY_STOP


#: ETF 탭에서 종목마다 야후에 물을(순자산·배당·베타·1년 시세) 주요 ETF 수 — 사용자: "스크리닝에 안나오는 종목들 나오도록
#  해줘". ETF 탭이 이 목록(손으로 적은 23곳)뿐이었다. 이제 전 ETF 가 기초 줄(시세)로 나오고(screening.service._ETF기초),
#  종목마다 묻는 것은 거래가 많은 미국 ETF·순자산이 큰 국내 ETF 몇십 곳만 — 종목마다 묻는 일은 무겁다(0.15 CPU)
ETF_주요_미국 = int(os.getenv("SCREEN_ETF_US_TOP", 60))
ETF_주요_국내 = int(os.getenv("SCREEN_ETF_KR_TOP", 20))


def _주요ETF() -> list[str]:
    """거래대금 큰 미국 ETF · 순자산 큰 국내 ETF(.KS). 순위표·국내 ETF 목록이 아직 없으면(서버가 막 떴다) 빈 것"""
    out: list[str] = []
    try:
        from app.services.listings.ticker_service import get_us_db
        from app.services.market.ranking_service import US_ROWS_CK
        from app.services.screening.service import _국내ETF_열쇠
    except Exception:
        return out
    ETF들 = {t["s"] for t in get_us_db() if t.get("s") and t.get("m") == "ETF"}
    줄들 = [r for r in (cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or [])
            if r.get("symbol") in ETF들 and (r.get("amount") or 0) > 0]
    줄들.sort(key=lambda r: -(r.get("amount") or 0))
    out += [r["symbol"] for r in 줄들[:ETF_주요_미국]]
    국내 = cache.get(_국내ETF_열쇠) or cache.get_stale(_국내ETF_열쇠) or {}
    out += [f"{c}.KS" for c, _ in sorted(국내.items(), key=lambda kv: -(kv[1].get("market_cap") or 0))[:ETF_주요_국내]]
    return out


def 스크리닝_종목들(market: str) -> list[str]:
    if market == "KR":
        return KOSPI_SYMBOLS + KOSDAQ_SYMBOLS
    if market == "ETF":
        return list(dict.fromkeys(ETF_SYMBOLS + _주요ETF()))
    return SP500_SYMBOLS
#: 스크리닝을 뒤에서 새로 찍을 때 연간 흐름을 새로 받는 종목 수와 시간 상한(초).
#: 한꺼번에 수백 곳을 물으면 0.15 CPU 서버가 오래 붙잡힌다 — 찍을 때마다 조금씩 채운다
흐름_한번 = int(os.getenv("SCREEN_FIN_PER_REFRESH", 60))
흐름_시간 = float(os.getenv("SCREEN_FIN_BUDGET_SEC", 120))


def _다_쓴_메모리_돌려주기(까닭: str) -> None:
    """야후 응답을 풀어 담던 버퍼는 놓아도 OS 로 바로 안 돌아간다 — 큰 일을 끝내면 곧바로 돌려준다"""
    try:
        from app.core import memory
        memory.trim_native(label=까닭)
    except Exception:
        pass


class YFinanceService(야후시세):
    """야후시세 + 스크리닝 — 시장 전체를 훑어 표의 줄(사진)을 만들고 새로 고친다"""

    def _screen_one(self, symbol: str, market: str) -> dict | None:
        #: 종목 한 줄은 조건과 상관없이 똑같다. 그래서 **조건이 아니라 종목에**
        #  캐시를 건다. 스크리닝은 조건을 조금씩 바꿔 가며 여러 번 누르는
        #  화면인데, 조건마다 400종목을 야후에 다시 물으면 매번 수십 초다.
        ck = f"screen_row:{symbol}"
        if cached := cache.get(ck):
            return cached
        try:
            ticker = yf.Ticker(symbol)
            try:
                info = ticker.info or {}
            except Exception:
                # 요약이 막혔다(야후열쇠) — 시세로 내는 값은 낸다. 재무·배수는 지난 줄의 것을 잇는다(_줄_잇기)
                info = {}
            #: 1년 조금 넘게 받는다. 예전엔 2일치만 받아서 등락률밖에 못 냈고,
            #  화면의 RSI·52주 고저·1/3/12개월 수익률 필터는 값이 없어
            #  **걸기만 하면 결과가 0개**였다. 요청 수는 그대로 한 번이다.
            #  딱 1y 로 받으면 첫날이 '1년 전 오늘'보다 하루 늦게 잡혀
            #  1년 수익률이 늘 '모름'이 된다 — 그래서 여유를 둔다.
            hist = ticker.history(start=(pd.Timestamp.today() - pd.Timedelta(days=400)).strftime("%Y-%m-%d"))
            row = 스크리닝줄(symbol, market, info, hist, 환율=self._장부환율(info), 자본찾기=self._자본찾기(symbol))
        except Exception:
            return None
        if row:
            # 종목마다 받은 때 — 시장 전체를 언제 마지막으로 통째로 받았는지 여기서 안다(DB 사진에도 남는다)
            row["scanned_at"] = time.time()
            if _요약이_왔나(row):
                #: 요약이 온 때 — 막혀서 며칠 묵으면 스크리닝 표가 최근 재무로 낸 배수를 먼저 쓴다(table.요약_묵음)
                row["v"], row["info_at"] = 스크리닝줄_판, row["scanned_at"]
            cache.set(ck, row, SCREEN_ROW_TTL)
        return row

    def _스크리닝_전체_새로(self, market: str, 흐름채우기: bool = False) -> list:
        """시장 전체를 새로 훑는다. 잠금을 잡은 쪽만 부른다.

        흐름채우기 — 연간 흐름이 없거나 오래된 종목을 조금(흐름_한번) 새로 받아 붙인다.
        뒤에서 새로 찍을 때만 한다 — 사진이 아예 없어 사람이 기다리는 때는 시세만 받는다."""
        _통째_해본때[market] = time.time()
        # 목록에 같은 종목이 두 번 적힌 곳이 있다(AMZN·NFLX·MRNA…).
        # 그대로 두면 결과에도 두 줄로 나온다.
        symbols = list(dict.fromkeys(스크리닝_종목들(market)))
        #: 처음 짓는 중이면 받는 대로 여기 쌓는다 — 화면이 다 받기 전에도 받은 줄부터 보여 준다
        짓기 = _스크리닝_짓기.get(market)
        if 짓기 is not None:
            짓기["전체"] = len(symbols)

        # 종목마다 묻는다(네트워크를 기다리는 일이라 몇 개씩 겹쳐서). 다만 겹치는 수만큼 야후 응답을
        # 풀어 담는 버퍼가 한꺼번에 쌓인다 — 0.15 CPU·512MB 서버라 넷만 겹치고, 한 번에 한 시장만,
        # 낮은 우선순위로 돈다(화면 요청이 먼저 CPU 를 쓰게). 메모리가 빠듯하면 남은 종목은 지난 줄로 둔다
        멈춤 = threading.Event()

        def 한종목(s: str):
            if 멈춤.is_set():
                return None
            if _메모리_빠듯함():
                if not 멈춤.is_set():
                    log.warning("메모리가 빠듯해 스크리닝 %s 받기를 멈춤 — 남은 종목은 지난 줄로", market)
                멈춤.set()
                return None
            return self._screen_one(s, market)

        받은것: dict = {}
        with _스크리닝_한시장씩:
            with ThreadPoolExecutor(max_workers=SCREEN_SCAN_WORKERS, initializer=_뒤로_미루기) as pool:
                일감 = {pool.submit(한종목, s): s for s in symbols}
                for 끝난 in as_completed(일감):
                    try:
                        r = 끝난.result()
                    except Exception:
                        r = None
                    받은것[일감[끝난]] = r
                    if 짓기 is not None:
                        if r:
                            짓기["줄들"].append(dict(r))
                        짓기["받은"] += 1

        def 보일이름(s: str) -> str:
            return s.rsplit(".", 1)[0] if s.endswith((".KS", ".KQ")) else s
        원래이름 = {보일이름(s): s for s in symbols}
        #: 야후가 잠깐 답을 못 한 종목은 지난 사진의 줄을 쓴다. 빼 버리면 다음에 찍을 때(30분)까지
        #  표에서 사라지고, 야후가 통째로 멈춘 때는 사진이 빈 목록이 되어 화면이 '맞는 종목이 없어요' 가 된다
        지난 = {r.get("symbol"): r for r in (_스크리닝_사진.get(market) or ([], 0.0))[0]}
        줄들 = []
        for s in symbols:
            새, 옛 = 받은것.get(s), 지난.get(보일이름(s))
            r = _줄_잇기(옛, 새) if 새 and 옛 else (새 or 옛)
            if r:
                # 줄은 종목마다 캐시된 것일 수 있다 — 흐름을 붙이기 전에 떼어 낸다(캐시를 건드리지 않게)
                줄들.append(dict(r))
        있는 = {보일이름(s) for s in symbols}
        줄들 += [dict(r) for 이름, r in 지난.items()
               if 이름 not in 있는 and time.time() - float(r.get("scanned_at") or 0) < SCREEN_ROW_KEEP]
        if not 줄들:
            # 한 줄도 못 받았다(야후가 막혔다). 빈 사진을 30분 동안 '맞는 종목이 없어요' 로 내놓지 않는다
            _스크리닝_실패[market] = time.time()
            return 줄들
        _흐름_잇기(market, 줄들)
        if 흐름채우기 and market != "ETF":
            self._흐름_채우기(줄들, 원래이름)
        _스크리닝_사진[market] = (줄들, time.time())
        _사진_남기기(market, 줄들)
        _다_쓴_메모리_돌려주기("스크리닝 시장 전체를 받은 뒤")
        return 줄들

    def _연간흐름_받기(self, symbol: str, 주식수: "float | None" = None) -> "dict | None":
        """한 종목의 연간 흐름. 못 물었으면 None(다음 차례에 다시), 받았는데 비었으면 {}"""
        try:
            return 연간흐름(yf.Ticker(symbol).income_stmt, 주식수)
        except Exception:
            return None

    def _흐름_채우기(self, 줄들: list, 원래이름: dict) -> int:
        """연간 흐름이 없거나 흐름_수명보다 오래된 종목을 시가총액이 큰 것부터 흐름_한번 곳까지,
        흐름_시간 안에서 받아 붙인다. 붙인 곳 수를 돌려준다."""
        지금 = time.time()
        고른 = sorted((r for r in 줄들 if 지금 - float(r.get("fin_at") or 0) > 흐름_수명 or _옛판흐름(r)),
                     key=lambda r: -(r.get("market_cap") or 0))[:흐름_한번]
        if not 고른:
            return 0

        def 하나(r):
            if time.time() - 지금 > 흐름_시간 or _메모리_빠듯함():
                return None                        # 시간이 다 됐거나 메모리가 빠듯하다 — 다음 차례에
            return self._연간흐름_받기(원래이름.get(r["symbol"], r["symbol"]), _어림주식수(r))

        with ThreadPoolExecutor(max_workers=2, initializer=_뒤로_미루기) as pool:
            받은것 = list(pool.map(하나, 고른))
        붙임 = 0
        for r, 흐름 in zip(고른, 받은것):
            if 흐름 is None:
                continue
            # 받았는데 비었어도(재무가 없는 종목) 받은 때는 남긴다 — 찍을 때마다 다시 묻지 않게
            r.update(흐름)
            r.setdefault("eps_basis", None)
            r["fin_at"], r["fin_v"] = 지금, 흐름_판      # 이 판으로 받았다는 표시 — 빈 흐름이어도(_옛판흐름)
            붙임 += 1
        return 붙임

    def 스크리닝_전체(self, market: str, 새로: bool = True) -> list:
        """시장 전체의 스크리닝 줄. **조건과 상관없이** 같다 — 조건은 그 뒤에 거른다.
        새로=False — 지난 사진만 돌려주고 새로 찍지 않는다(아무도 안 쓰는 동안 표만 다시 짓는 screening.원천_돌리기).

        예전에는 누를 때마다 300종목 넘게 줄을 다시 모았다. 종목마다 30분
        캐시가 있었지만, 30분이 지나거나 서버가 깨어나면(메모리가 빈다)
        다시 전부 야후에 물어 0.15 CPU 에서 수십 초를 기다렸다. 게다가
        여럿이 동시에 누르면 그 일을 각자 했다.

        · 마지막 결과(사진)를 들고 있다 — 서버가 깨도 쓸 수 있게 DB 에도.
        · 지났으면 그 사진으로 곧바로 답하고 새로 찍는 것은 뒤에서. 두 갈래다 —
          종목마다 통째로(재무·1년 시세)는 SCREEN_FULL_TTL(6시간)마다, 가격·등락·거래량·시가총액은
          묶음 시세로 SCREEN_PRICE_TTL(5분)마다. 예전엔 30분마다 통째로 받아 서버가 그 일에 붙잡혔다.
        · 사진이 아예 없으면(배포 직후·처음 여는 시장) 뒤에서 짓고 SCREEN_FIRST_WAIT 만 기다린다.
          그 안에 다 못 지었으면 받은 줄부터 돌려준다 — 화면은 '받는 중' 이라고 알리고 다시 묻는다.
          예전엔 다 지을 때까지(0.15 CPU 로 1~3분) 요청이 붙잡혀 표가 빈 채로 기다렸다.
          여럿이 동시에 눌러도 한 번만 짓는다."""
        있음 = _스크리닝_사진.get(market)
        if 있음 is None:
            있음 = _사진_읽기(market)
            if 있음 is not None:
                _스크리닝_사진[market] = 있음
        if not 새로:
            return 있음[0] if 있음 is not None else []
        if 있음 is not None:
            줄들, 찍은때 = 있음
            지금 = time.time()
            if ((지금 - _마지막_통째(줄들) > SCREEN_FULL_TTL or _요약이_밀렸나(줄들))
                    and 지금 - _통째_해본때.get(market, 0.0) > SCREEN_FULL_RETRY):
                self._스크리닝_뒤에서_새로(market)
            elif 지금 - 찍은때 > SCREEN_PRICE_TTL:
                self._스크리닝_뒤에서_새로(market, 시세만=True)
            return 줄들
        if self.스크리닝_못받음(market):
            return []
        # 사람이 기다리는 첫 사진에서는 연간 흐름을 받지 않는다 — 시세만 받아도 1~3분이다.
        # 짓기 시작한 요청만 잠깐 기다린다 — 짓는 동안 다시 묻는 요청(화면이 3초마다, 정렬을 바꿀 때)까지
        # 기다리게 하면 받는 동안 표가 굼떠진다
        if self._스크리닝_뒤에서_새로(market, 흐름채우기=False, 처음=True):
            if (짓기 := _스크리닝_짓기.get(market)) is not None:
                짓기["끝"].wait(SCREEN_FIRST_WAIT)
        if (다 := _스크리닝_사진.get(market)) is not None:
            return 다[0]
        짓기 = _스크리닝_짓기.get(market)
        return list(짓기["줄들"]) if 짓기 is not None else []

    def 스크리닝_짓는중(self, market: str) -> Optional[dict]:
        """사진이 없어 처음 짓는 중이면 {"done": 물어본 종목 수, "total": 전체 종목 수}, 아니면 None"""
        짓기 = _스크리닝_짓기.get(market)
        if 짓기 is None or _스크리닝_사진.get(market) is not None:
            return None
        return {"done": 짓기["받은"], "total": 짓기["전체"]}

    def 스크리닝_찍는중(self, market: str) -> bool:
        """뒤에서 사진을 새로 찍는 중인가(시세만이든 통째로든) — 다 찍으면 표의 가격이 바뀐다"""
        return market in _스크리닝_새로찍는중

    def 스크리닝_찍은때(self, market: str) -> Optional[float]:
        """지금 사진의 시세가 언제 것인가(유닉스 초) — 화면이 'N분 전 시세' 로 적는다"""
        있음 = _스크리닝_사진.get(market)
        return 있음[1] if 있음 is not None else None

    def 스크리닝_못받음(self, market: str) -> bool:
        """사진도 없는데 방금 지어 보니 한 줄도 못 받았다(야후가 막혔다) — 잠깐은 다시 짓지 않는다"""
        return (_스크리닝_사진.get(market) is None
                and time.time() - _스크리닝_실패.get(market, 0.0) < SCREEN_FAIL_COOLDOWN)

    def _스크리닝_뒤에서_새로(self, market: str, 흐름채우기: bool = True, 처음: bool = False,
                         시세만: bool = False) -> bool:
        """뒤에서 새로 찍기 시작했으면 True. 처음 — 사진이 없어서 짓는 것(그새 남이 다 지었으면 또 짓지 않는다).
        시세만 — 종목마다 받지 않고 묶음 시세로 가격에 딸린 칸만 고친다"""
        with _스크리닝_시작잠금:          # 보고-넣기 사이에 남이 끼면 시장 전체를 두 번 받는다
            if market in _스크리닝_새로찍는중 or (처음 and _스크리닝_사진.get(market) is not None):
                return False
            _스크리닝_새로찍는중.add(market)
            if _스크리닝_사진.get(market) is None:
                _스크리닝_짓기[market] = {"줄들": [], "받은": 0, "전체": 0, "끝": threading.Event()}

        def 끝내기():
            _스크리닝_새로찍는중.discard(market)
            if (짓기 := _스크리닝_짓기.pop(market, None)) is not None:
                짓기["끝"].set()

        def 일():
            try:
                with _스크리닝_잠금(market):
                    if 시세만:
                        self._스크리닝_시세_새로(market)
                    else:
                        self._스크리닝_전체_새로(market, 흐름채우기=흐름채우기)
            except Exception:
                pass                      # 못 찍었으면 지난 사진을 계속 쓴다
            finally:
                끝내기()

        try:
            from app.core.executor import background_executor
            background_executor.submit(일)
        except Exception:
            끝내기()
            return False
        return True

    def _스크리닝_시세_새로(self, market: str) -> list:
        """가격·등락·거래량·시가총액만 묶음 시세로 받아 사진에 덮는다 — 요청 몇 번이면 시장 전체다.
        재무·RSI·수익률은 종목마다 받는 쪽(SCREEN_FULL_TTL)에 맡긴다."""
        있음 = _스크리닝_사진.get(market)
        if 있음 is None:
            return []
        줄들 = [dict(r) for r in 있음[0]]
        시세 = self._묶음시세(줄들)
        for r in 줄들:
            if (q := 시세.get(r.get("symbol"))):
                _시세_덮기(r, q)
        _스크리닝_사진[market] = (줄들, time.time())
        _사진_남기기(market, 줄들)
        return 줄들

    def _묶음시세(self, 줄들: list) -> dict:
        """{표의 symbol: 시세}. 해외는 야후 묶음 시세(100곳씩), 국내는 네이버 가격만.
        막 받아 둔 시세(price:심볼 — 시세 갱신·관심종목 화면이 2분 단위로 채운다)는 다시 묻지 않는다."""
        import asyncio

        from app.services.market.price_fetcher import fetch_naver_prices_light, fetch_yf_quotes
        out: dict = {}
        해외: list = []
        국내: list = []
        for r in 줄들:
            s = r.get("symbol")
            if not s:
                continue
            q = cache.get(f"price:{s}")
            if q and q.get("price"):
                out[s] = q
            elif r.get("market") == "KR":
                국내.append(s)
            else:
                해외.append(s)

        async def 받기():
            for i in range(0, len(해외), 100):
                try:
                    out.update(await asyncio.wait_for(fetch_yf_quotes(해외[i:i + 100]), timeout=25))
                except Exception:
                    pass
            if 국내:
                try:
                    out.update(await asyncio.wait_for(fetch_naver_prices_light(국내, concurrency=8), timeout=30))
                except Exception:
                    pass

        try:
            asyncio.run(받기())
        except Exception:
            pass
        return out


yf_service = YFinanceService()
