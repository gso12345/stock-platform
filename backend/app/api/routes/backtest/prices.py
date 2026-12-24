"""백테스트에 넣을 자료 모으기 — 시세·환율·배당, ETF 가 생기기 전 구간을 지수로 잇기."""
import asyncio
import bisect
import logging
import re
from typing import Optional

from app.services.market.yf_service import yf_service

log = logging.getLogger(__name__)


#: ETF 가 생기기 전 구간을 **그 ETF 가 따라가는 지수**로 잇는다.
#  화면의 '확장된 ETF 가격 사용'.
#
#  SPY 는 1993년에 생겼다. 1980년부터 보고 싶으면 그 앞 13년은 자료가
#  아예 없어서, 요청한 기간이 조용히 잘린다. 지수는 훨씬 길게 있다.
#
#  **공짜가 아니다** — 지수는 배당이 빠진 가격지수이고 운용보수도 없다.
#  이은 구간은 실제 ETF 보다 배당만큼 낮게, 보수만큼 높게 나온다.
#  그래서 어느 자산을 언제부터 이었는지 응답에 적어 화면에 띄운다.
지수잇기: dict[str, str] = {
    "SPY": "^GSPC", "VOO": "^GSPC", "IVV": "^GSPC", "SPLG": "^GSPC",
    "QQQ": "^IXIC", "QQQM": "^IXIC",
    "DIA": "^DJI",
    "IWM": "^RUT", "VTWO": "^RUT",
    "069500": "^KS11", "102110": "^KS11", "148020": "^KS11",
    "229200": "^KQ11",
}


def _기간이름(시작: str, 끝: str) -> str:
    """yfinance 가 받는 기간 이름. 넉넉히 잡는다.

    yfinance 의 period 는 **오늘 기준**이라, 옛날 구간을 보려면 그만큼
    길게 받아 와서 날짜로 잘라야 한다. 짧게 잡으면 요청한 구간이
    통째로 비어 '자료가 없다' 가 된다."""
    from datetime import datetime as _dt
    오늘 = _dt.now().date()
    시작일 = _dt.strptime(시작, "%Y-%m-%d").date()
    지난날 = (오늘 - 시작일).days
    #: 기간 이름이 덮는 날수에서 열흘쯤 덜어 낸 데까지 — 예전엔 두 배씩 넉넉히(365일이면 2y, 730일이면 5y, 넘으면
    #  10y·max) 잡아, 기본인 5년 백테스트(앞의 400일 워밍업까지 2,200일쯤)가 max(상장 이후 전부)를 받았다.
    #  15y 는 야후 이름에 없어 시작 날짜로 받는다(yf_service.날짜로받는기간)
    for 한계, 이름 in [(720, "2y"), (1815, "5y"), (3640, "10y"), (5465, "15y")]:
        if 지난날 <= 한계:
            return 이름
    return "max"


def 앞에잇기(짧은것: dict, 긴것: dict) -> tuple[dict, Optional[str]]:
    """ETF 가 생기기 전 구간을 지수로 잇는다.

    **가격을 그대로 이어 붙이면 안 된다.** SPY 는 400 근처이고 ^GSPC 는
    5,000 근처라, 그냥 붙이면 ETF 가 시작하는 날 하루 만에 92% 폭락한
    것으로 잡힌다. 최대 낙폭이 -92% 로 나오고 수익률도 통째로 망가진다.

    이어야 할 것은 **수익률**이다. ETF 첫날 가격을 기준으로 지수를
    비율만큼 되감아, 두 구간이 그 지점에서 이어지게 만든다.

        되감은 가격(d) = ETF 첫날 가격 × 지수(d) / 지수(ETF 첫날)

    돌려주는 둘째 값은 '언제부터 이었나'. 조용히 이으면 사용자는
    1980년치 SPY 자료가 있는 줄 안다 — 실제로는 지수를 본 것이다.
    """
    if not 짧은것 or not 긴것:
        return 짧은것, None
    이음날 = min(짧은것)
    앞날들 = [d for d in 긴것 if d < 이음날]
    if not 앞날들:
        return 짧은것, None
    기준 = 긴것.get(이음날)
    if not 기준 or 기준 <= 0:
        """이음날에 지수 값이 없으면(그날 지수가 휴장) 바로 앞 날로 맞춘다.
        기준이 없다고 1.0 으로 두면 배율이 통째로 어긋난다."""
        앞선것 = [d for d in 긴것 if d <= 이음날]
        if not 앞선것:
            return 짧은것, None
        기준 = 긴것[max(앞선것)]
        if 기준 <= 0:
            return 짧은것, None
    배율 = 짧은것[이음날] / 기준
    이은것 = {d: 긴것[d] * 배율 for d in 앞날들}
    이은것.update(짧은것)
    return 이은것, min(앞날들).isoformat()


def _구간자르기(표들: dict, 시작: str, 끝: str) -> dict:
    """{심볼: {날짜: 값}} 을 [시작, 끝] 으로 자른다. 비면 그 심볼은 뺀다."""
    잘린것 = {}
    for 심볼, 표 in (표들 or {}).items():
        남은것 = {d: v for d, v in 표.items() if 시작 <= d.isoformat() <= 끝}
        if 남은것:
            잘린것[심볼] = 남은것
    return 잘린것


async def _시세모으기(자산들: list, 기간: str, 시작: str, 끝: str,
                      확장: bool = False, 알림=None) -> tuple[dict, dict]:
    """자산마다 일봉을 받아 {심볼: {날짜: 종가}} 로 만든다.

    현금은 건너뛴다 — 받아올 시세가 없다.
    동시에 받는 수를 묶는다. 0.15 CPU 에서 열두 개를 한꺼번에 던지면
    그 자체가 부담이고, 야후도 몰아치면 막는다.

    확장 — ETF 가 생기기 전 구간을 지수로 이을까(앞에잇기 참고).

    둘째로 돌려주는 것은 {심볼: 이은 시작일} 이다. 화면에 띄워야 한다.
    """
    from datetime import date as _date

    from app.services.backtest.portfolio_backtest import 현금류

    loop = asyncio.get_running_loop()
    sem = asyncio.Semaphore(4)

    def 표만들기(봉들) -> dict:
        표 = {}
        for r in 봉들 or []:
            d = r.get("date")
            종가 = r.get("close")
            if not d or not 종가 or not (시작 <= d <= 끝):
                continue
            try:
                표[_date.fromisoformat(d)] = float(종가)
            except (ValueError, TypeError):
                continue
        return 표

    async def 받기(심볼: str, 시장: str) -> dict:
        async with sem:
            try:
                봉들 = await loop.run_in_executor(
                    None, yf_service.get_ohlcv, 심볼, 기간, "1d", 시장)
            except Exception as e:
                log.info("자산배분 시세 실패 %s: %s", 심볼, type(e).__name__)
                return {}
        return 표만들기(봉들)

    async def 하나(a):
        if a.symbol in 현금류:
            return a.symbol, {}, None
        mkt = "KR" if a.market == "KR" else "US"
        표 = await 받기(a.symbol, mkt)
        이은날 = None
        #: 꼬리(.KS·.KQ)를 떼고 찾는다 — 화면의 'KODEX 200' 은 069500.KS 로 와서, 표의 069500 과 안 맞아
        #  '확장' 을 켜도 조용히 안 이어졌다
        지수 = 지수잇기.get(re.sub(r"\.(KS|KQ)$", "", a.symbol.upper())) if 확장 else None
        if 지수 and 표:
            """지수를 받는 데 실패해도 원래 시세는 그대로 쓴다.
            '확장' 은 더 보여 주려는 것이지 없으면 못 쓰는 것이 아니다."""
            표, 이은날 = 앞에잇기(표, await 받기(지수, mkt))
        return a.symbol, 표, 이은날

    """하나 받을 때마다 알려 준다.

    gather 가 다 끝난 뒤에 한 번 알리면 진행바가 그 사이 내내 멈춰
    있다 — 자산 여덟이면 제일 오래 걸리는 구간이 통째로 죽은 시간이
    된다. 끝난 순서대로 세어 올린다(시작한 순서가 아니다)."""
    센것 = [0]

    async def 하나세며(a):
        결과 = await 하나(a)
        센것[0] += 1
        if 알림:
            알림(센것[0], len(자산들), getattr(a, "name", None) or getattr(a, "symbol", ""))
        return 결과

    나온것 = await asyncio.gather(*[하나세며(a) for a in 자산들])
    return ({심볼: 표 for 심볼, 표, _ in 나온것 if 표},
            {심볼: 날 for 심볼, _, 날 in 나온것 if 날})


async def _환율표(시작: str, 끝: str, 기간: str) -> dict:
    """일별 원/달러. {날짜: 환율}.

    통화를 맞추는 것이 이 기능에서 제일 놓치기 쉬운 자리다. 원화로 보는
    사람에게 미국 주식은 '주가 × 환율' 이고, 환율을 빼면 2022년처럼
    환율이 20% 오른 해의 결과가 통째로 틀린다. 한국 투자자에게 이건
    작은 항이 아니다.
    """
    from datetime import date as _date
    loop = asyncio.get_running_loop()
    try:
        봉들 = await loop.run_in_executor(
            None, yf_service.get_ohlcv, "USDKRW=X", 기간, "1d", "US")
    except Exception as e:
        log.info("환율 시계열 실패: %s", type(e).__name__)
        return {}
    표 = {}
    for r in 봉들 or []:
        d, 값 = r.get("date"), r.get("close")
        if d and 값 and 시작 <= d <= 끝:
            try:
                표[_date.fromisoformat(d)] = float(값)
            except (ValueError, TypeError):
                continue
    return 표


def _통화맞추기(가격표: dict, 자산들: list, 표시통화: str, 환율: dict) -> tuple[dict, list]:
    """자산의 원래 통화를 표시 통화로 바꾼다.

    국내 종목은 원, 해외는 달러로 온다. 한 포트폴리오 안에서 둘을 그냥
    더하면 '71,000 + 225' 같은 뜻 없는 수가 된다 — 조용히 틀리고
    화면에는 아무 표시도 안 난다.

    환율을 못 받았으면 **바꾸지 않고 그 자산을 뺀다.** 억지로 1:1 로
    더하느니 빼고 그 사실을 알리는 쪽이 낫다.

    그 '뺀다' 는 아래 한 군데에서만 일어난다 — 날마다 환율을 찾다가
    하나도 못 찾으면 새표가 비고, 빈 표는 뺀 것으로 친다. 환율 표가
    통째로 비었을 때를 위에서 따로 걸러도 결과는 똑같아서(그렇게
    짰다가 뮤테이션이 살아남는 것으로 확인했다) 두지 않는다.
    길이 하나면 한 군데만 맞으면 된다.
    """
    from app.services.backtest.portfolio_backtest import 현금류

    바뀐것, 뺀것 = {}, []
    for a in 자산들:
        표 = 가격표.get(a.symbol)
        if not 표 or a.symbol in 현금류:
            continue
        원래통화 = "KRW" if a.market == "KR" else "USD"
        if 원래통화 == 표시통화:
            바뀐것[a.symbol] = 표
            continue
        새표 = {}
        for d, 값 in 표.items():
            fx = 환율.get(d)
            if fx is None or fx <= 0:
                continue                      # 환율이 없는 날은 통째로 뺀다
            새표[d] = 값 * fx if 표시통화 == "KRW" else 값 / fx
        if 새표:
            바뀐것[a.symbol] = 새표
        else:
            뺀것.append(a.symbol)
    return 바뀐것, 뺀것


async def _배당표(자산들: list, 시작: str, 끝: str, 표시통화: str, 환율: dict,
                  알림=None) -> dict:
    """{심볼: {날짜: 주당 배당금}} — 표시 통화로 바꾼 값.

    배당도 통화를 맞춰야 한다. 안 맞추면 달러 배당이 원화 포트폴리오에
    1/1400 크기로 들어가 사실상 없는 것이 된다.
    """
    from datetime import date as _date

    from app.services.backtest.portfolio_backtest import 현금류
    from app.services.portfolio import dividend_service as DV

    loop = asyncio.get_running_loop()
    sem = asyncio.Semaphore(4)
    환율날들 = sorted(환율)

    def 그날환율(날) -> Optional[float]:
        """배당락일의 환율 — 그날 값이 없으면(환율 시세가 빈 날) 앞 이레 안의 가장 가까운 값.
        예전엔 그날 값이 없으면 그 배당을 통째로 버렸다."""
        if fx := 환율.get(날):
            return fx
        칸 = bisect.bisect_right(환율날들, 날) - 1
        if 칸 >= 0 and (날 - 환율날들[칸]).days <= 7:
            return 환율[환율날들[칸]] or None
        return None

    async def 하나(a):
        if a.symbol in 현금류:
            return a.symbol, {}
        async with sem:
            try:
                받은것 = await loop.run_in_executor(None, DV.한종목, a.symbol, a.market, True)
            except Exception:
                return a.symbol, {}
        원래통화 = "KRW" if a.market == "KR" else "USD"
        표 = {}
        #: 전부(history)를 쓴다 — recent 는 최근 120건뿐이라 긴 기간의 앞쪽 배당이 빠진다. 전부가 없는
        #  지난 캐시 값이면 recent 로 대신한다
        받은것 = 받은것 or {}
        for x in 받은것.get("history") or 받은것.get("recent") or []:
            d, 금액 = x.get("date"), x.get("amount")
            if not d or not 금액 or not (시작 <= d <= 끝):
                continue
            try:
                날 = _date.fromisoformat(d)
            except ValueError:
                continue
            값 = float(금액)
            if 원래통화 != 표시통화:
                fx = 그날환율(날)
                if not fx:
                    continue
                값 = 값 * fx if 표시통화 == "KRW" else 값 / fx
            표[날] = 값
        return a.symbol, 표

    센것 = [0]

    async def 하나세며(a):
        결과 = await 하나(a)
        센것[0] += 1
        if 알림:
            알림(센것[0], len(자산들), getattr(a, "name", None) or getattr(a, "symbol", ""))
        return 결과

    나온것 = await asyncio.gather(*[하나세며(a) for a in 자산들])
    return {심볼: 표 for 심볼, 표 in 나온것 if 표}
