"""자산배분 백테스트(/portfolio) — '이렇게 굴렸으면 어떻게 됐을까'.

매매 신호(signals)와 다른 종류다. 그쪽은 종목에 매매 신호를 걸어 보는 것이고, 이쪽은 여러 자산을 비중대로 담아
적립·리밸런싱하며 굴려 보는 것이다. 보통 사람이 실제로 하는 투자에 훨씬 가깝다."""
import asyncio
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from ._common import limiter
from .prices import _구간자르기, _기간이름, _배당표, _시세모으기, _통화맞추기, _환율표
from .progress import _진행쓰기
from .schemas import 벤치마크표, 자산배분요청, 자산칸

log = logging.getLogger(__name__)
router = APIRouter()


def 같은종목_합치기(자산들: list) -> list:
    """같은 종목이 두 번 오면 비중을 더해 한 줄로(처음 것의 시장·이름을 쓴다).

    엔진도 합치지만(정규화) 여기서 먼저 합쳐야 시세·배당을 두 번 받지 않고, 응답의 assets 가
    엔진이 실제로 굴린 줄과 하나씩 맞는다."""
    칸: dict[str, 자산칸] = {}
    for a in 자산들:
        if a.symbol in 칸:
            칸[a.symbol] = 칸[a.symbol].model_copy(update={"weight": 칸[a.symbol].weight + a.weight})
        else:
            칸[a.symbol] = a
    return list(칸.values())


@router.post("/portfolio")
@limiter.limit("10/minute")
async def run_portfolio_backtest(request: Request, req: 자산배분요청):
    """자산배분 백테스트 실행."""
    from app.services.backtest import portfolio_backtest as PB

    req.assets = 같은종목_합치기(req.assets)
    시작dt = datetime.strptime(req.start_date, "%Y-%m-%d")
    끝dt = datetime.strptime(req.end_date, "%Y-%m-%d")
    if 끝dt <= 시작dt:
        raise HTTPException(status_code=400, detail="종료일은 시작일보다 이후여야 합니다")
    if (끝dt - 시작dt).days < 60:
        raise HTTPException(status_code=400, detail="기간이 너무 짧습니다 (최소 2개월)")

    기간 = _기간이름(req.start_date, req.end_date)
    열쇠 = req.progress_key

    고른벤치 = 벤치마크표.get(req.benchmark) or 벤치마크표["none"]

    def _통화(시장: str) -> str:
        return "KRW" if 시장 == "KR" else "USD"

    """서로 기다릴 이유가 없는 것은 **처음부터 같이** 받는다.

    예전에는 내 자산 시세 → 환율 → 배당 → 계산 → 벤치마크 시세 → 벤치마크
    배당 을 차례로 했다. 환율과 벤치마크 시세는 요청만 보면 무엇을 받을지
    정해지는데도 앞의 일이 끝나길 기다렸다 — 왕복이 그만큼 줄줄이 붙었다.
    벤치마크 시세는 요청한 기간으로 받아 두고, 내 포트폴리오가 실제로 잰
    구간으로 나중에 자른다(아래 '내 포트폴리오가 실제로 잰 구간' 참고)."""
    바꿔야하나 = any(_통화(a.market) != req.currency for a in req.assets) or \
        any(_통화(x["market"]) != req.currency for x in 고른벤치["assets"])
    환율일 = asyncio.ensure_future(_환율표(req.start_date, req.end_date, 기간)) if 바꿔야하나 else None
    벤치칸들 = [자산칸(**x) for x in 고른벤치["assets"]]
    벤치시세일 = (asyncio.ensure_future(_시세모으기(
        벤치칸들, 기간, req.start_date, req.end_date, req.extended)) if 벤치칸들 else None)
    미리받는것 = [환율일, 벤치시세일]
    try:
        return await _자산배분_본문(req, PB, 기간, 열쇠, 고른벤치, _통화, 바꿔야하나,
                                    환율일, 벤치칸들, 벤치시세일, 미리받는것)
    finally:
        # 앞에서 터져 끝났으면(시세를 하나도 못 받음 등) 미리 받던 것은 버린다
        for 일 in 미리받는것:
            if 일 is not None and not 일.done():
                일.cancel()


async def _자산배분_본문(req, PB, 기간, 열쇠, 고른벤치, _통화, 바꿔야하나,
                       환율일, 벤치칸들, 벤치시세일, 미리받는것):
    _진행쓰기(열쇠, "시세", 0, max(len(req.assets), 1), "시세를 받는 중")
    가격표, 이은것 = await _시세모으기(
        req.assets, 기간, req.start_date, req.end_date, req.extended,
        알림=lambda 된, 전, 이름: _진행쓰기(열쇠, "시세", 된, 전, f"{이름} 시세"))

    섞였나 = len({_통화(a.market) for a in req.assets}) > 1
    """환율은 **벤치마크 몫까지** 생각해서 받아야 한다.

    예전에는 내 자산만 봤다. 그러면 원화로 한국 종목만 담은 사람이
    S&P500 과 견주려 할 때 — 제일 흔한 조합이다 — 환율을 아예 안
    받는다. 벤치마크는 달러라 바꿀 환율이 없어 통째로 빠지고,
    화면에는 **아무 말도 없이** 비교 줄만 사라진다. 고른 것이 왜
    안 나오는지 알 길이 없다(실측: KRW+005930+S&P500 → benchmark None).
    """
    if 바꿔야하나:
        _진행쓰기(열쇠, "환율", 0, 1, "환율을 받는 중")
    환율 = await 환율일 if 환율일 is not None else {}
    _진행쓰기(열쇠, "환율", 1, 1, "환율 정리")
    가격표, 뺀것 = _통화맞추기(가격표, req.assets, req.currency, 환율)

    쓸자산 = [a for a in req.assets
              if a.symbol in 가격표 or a.symbol in PB.현금류]
    못받음 = [a.symbol for a in req.assets
              if a.symbol not in 가격표 and a.symbol not in PB.현금류]
    if not [a for a in 쓸자산 if a.symbol not in PB.현금류]:
        raise HTTPException(
            status_code=400,
            detail="시세를 받을 수 있는 자산이 없습니다. 종목 코드를 확인해 주세요")

    배당 = None
    벤치배당일 = None
    if req.total_return and 벤치칸들:
        # 벤치마크 배당도 내 배당과 같이 받는다(요청한 기간 — 나중에 자른다)
        벤치배당일 = asyncio.ensure_future(_배당표(
            벤치칸들, req.start_date, req.end_date, req.currency, 환율))
        미리받는것.append(벤치배당일)
    if req.total_return:
        _진행쓰기(열쇠, "배당", 0, max(len(쓸자산), 1), "배당 기록을 받는 중")
        배당 = await _배당표(
            쓸자산, req.start_date, req.end_date, req.currency, 환율,
            알림=lambda 된, 전, 이름: _진행쓰기(열쇠, "배당", 된, 전, f"{이름} 배당"))
    _진행쓰기(열쇠, "배당", 1, 1, "배당 정리")

    #: 화면은 퍼센트(0.1)로 주고 엔진은 비율(0.001)로 받는다.
    #  이 자리를 안 나누면 수수료가 100배가 된다 — 결과가 통째로 무너지는데
    #  오류는 안 나므로 '왜 이렇게 손해지' 만 남는다.
    비용률 = (req.cost_rate or 0) / 100

    def 돌리자(표: dict, 자산들: list[dict], 그배당: Optional[dict]) -> dict:
        return PB.돌리기(
            가격표=표,
            자산들=자산들,
            초기금액=req.initial_amount,
            적립주기=req.contribution_period,
            적립금액=req.contribution_amount,
            리밸런싱=req.rebalance_period,
            배당=그배당,
            거래비용=비용률,
            리밸런싱날=req.rebalance_day,
            적립날짜=req.rebalance_day,
            현금이자=(req.cash_rate or 0) / 100,
            무위험수익률=(req.risk_free_rate or 0) / 100,
        )

    내자산 = [a.model_dump() for a in 쓸자산]
    if req.equal_weight:
        #: '동일 비중' — 화면에서 적은 비중을 무시하고 똑같이 나눈다.
        #  0 을 넣으면 정규화가 알아서 균등하게 만든다.
        내자산 = [{**a, "weight": 0} for a in 내자산]

    loop = asyncio.get_running_loop()
    _진행쓰기(열쇠, "계산", 0, 1, "굴려 보는 중")
    결과 = await loop.run_in_executor(None, lambda: 돌리자(가격표, 내자산, 배당))
    _진행쓰기(열쇠, "계산", 1, 1, "계산 끝")
    if not 결과:
        raise HTTPException(
            status_code=400,
            detail="겹치는 기간이 너무 짧습니다. 기간을 늘리거나 자산을 줄여 주세요")

    # ── 벤치마크 ──
    #
    # 수익률만 보면 잘한 것인지 알 수 없다. 8년에 연 9%가 좋은 성적인지는
    # 같은 기간 S&P500 이 몇 %였나를 봐야 정해진다. **같은 기간·같은
    # 납입·같은 비용**으로 한 번 더 돌린다 — 조건이 하나라도 다르면
    # 견줄 수 없는 수가 된다.
    벤치 = None
    #: 고른벤치 는 위(환율을 받을지 정하는 자리)에서 이미 뽑아 뒀다.
    if 고른벤치["assets"]:
        _진행쓰기(열쇠, "벤치마크", 0, 1, f"{고른벤치['name']} 와 견주는 중")
        try:
            벤치표, _ = await 벤치시세일
            벤치표 = _구간자르기(벤치표, 결과["start_date"], 결과["end_date"])
            벤치표, _ = _통화맞추기(벤치표, 벤치칸들, req.currency, 환율)
            """**내 포트폴리오가 실제로 잰 구간**으로 자른다.

            요청한 기간이 아니라 결과의 기간이다. 자산 하나가 늦게
            상장해 2004년부터 재게 됐는데 벤치마크만 2003년부터 재면,
            더 긴 기간의 수익률과 견주는 셈이라 둘 다 맞고 비교만
            틀린 수가 된다 — 제일 알아채기 어려운 모양이다.
            (실제로 6040 이 277점, 내 것이 263점으로 나왔다.)"""
            쓸벤치 = [x for x in 고른벤치["assets"] if x["symbol"] in 벤치표]
            if 쓸벤치:
                """**벤치마크도 배당을 받아야 한다.**

                예전에는 여기에 None 을 넣었다. '토탈 리턴' 을 켜면 내
                포트폴리오만 배당을 재투자하고 견주는 상대는 못 받았다.
                SPY 한 종목으로 10년을 재 보니 **16.6% 차이**가 났다
                (배당 있음 2,347만원 · 없음 2,013만원). 이기는 쪽으로
                기울어진 비교라, 어떤 조합을 넣어도 '벤치마크를 이겼다'
                가 나오기 쉬웠다.

                같은 기간·같은 납입·같은 비용으로 재겠다고 바로 위에
                적어 놓고, 배당만 빠져 있었다."""
                벤치배당 = None
                if 벤치배당일 is not None:
                    벤치배당 = _구간자르기(await 벤치배당일, 결과["start_date"], 결과["end_date"])
                벤치결과 = await loop.run_in_executor(
                    None, lambda: 돌리자(벤치표, [dict(x) for x in 쓸벤치], 벤치배당))
                if 벤치결과:
                    """곡선까지 다 담으면 응답이 두 배가 된다. 견주는 데
                    필요한 것은 수치 몇 개와 곡선뿐이라 나머지는 뺀다."""
                    벤치 = {"key": req.benchmark, "name": 고른벤치["name"],
                            #: 지수는 배당이 없다. 감추면 사용자는 같은
                            #  기준으로 견준 줄 안다.
                            "index_only": bool(고른벤치.get("index_only")),
                            **{k: 벤치결과.get(k) for k in
                               #: 벤치마크가 실제로 잰 기간 — 내 조합보다 늦게 시작할 수 있다(6040 의 AGG 는
                               #  2003년부터라 1993년부터 잰 SPY 조합과 견주면 벤치마크만 열 해 짧다). 화면이
                               #  기간이 다르다고 말할 수 있게 싣는다
                               ("start_date", "end_date", "years",
                                "final_value", "total_return", "twr_annual",
                                "irr_annual", "mdd", "volatility", "sharpe",
                                #: 낙폭 곡선까지 준다 — 화면이 내 것과
                                #  나란히 그린다. 'mdd 는 6040 이 더
                                #  작았다' 만으로는 언제 얼마나 오래
                                #  잠겨 있었는지를 알 수 없다.
                                #: 요약표에서 나란히 견주는 것들. 없으면
                                #  '내 조합만 잰 수' 가 되어 비교가 안 된다.
                                "sortino", "best_month", "worst_month",
                                "positive_months", "total_months",
                                "this_month", "ytd",
                                "return_1y", "return_3y", "return_5y",
                                "std_1y", "std_3y", "std_5y",
                                "mdd_date", "crises",
                                #: **해마다도 준다.** 전체 수익률 하나로는
                                #  '언제 이겼나' 를 알 수 없다. 8년 중
                                #  6년을 지고도 한 해에 몰아쳐서 총합만
                                #  이긴 조합과, 해마다 조금씩 이긴 조합은
                                #  전혀 다른 것인데 합계는 비슷하게 나온다.
                                #  2008년·2022년 같은 하락장에서 어땠는지도
                                #  여기서만 보인다.
                                "yearly",
                                #: 아무 때나 사서 N년 — 내 조합의 것과 나란히 그린다
                                "rolling",
                                "contributed", "curve", "drawdown")}}
        except Exception as e:
            #: 벤치마크를 못 받았다고 내 결과까지 버리면 안 된다.
            #  견주는 것은 덤이고, 본래 답은 이미 나와 있다.
            log.info("벤치마크 실패 %s: %s", req.benchmark, type(e).__name__)

    """무엇을 못 했는지 **반드시 적어 보낸다.**

    자산 하나를 조용히 빼고 계산하면 사용자는 세 개를 담은 줄 알고
    두 개짜리 결과를 본다. 그건 틀린 값을 자신 있게 보여 주는 것이고,
    백테스트에서는 그게 가장 나쁜 실패다."""
    결과["currency"] = req.currency
    결과["assets"] = [{"symbol": a.symbol, "market": a.market, "name": a.name,
                       "weight": w["weight"]}
                      for a, w in zip(쓸자산, PB.정규화(내자산))]
    결과["skipped"] = 못받음
    결과["fx_skipped"] = 뺀것
    """**어느 자산 때문에 기간이 짧아졌는지** 말할 수 있게 한다.

    자산마다 상장일이 다르다. 2015년에 생긴 ETF 와 1993년 S&P500 을
    같이 담으면 **모든 자산에 값이 있는 날**만 쓰므로 2015년부터 재진다.
    그 자체는 맞는 처리인데, 화면이 '2015-01-02 ~ 2024-12-31' 만 보여
    주면 사용자는 왜 1993년이 사라졌는지 알 길이 없다. 기간을 늘려도
    또 같은 결과가 나오고, 무엇을 빼야 길어지는지도 모른다.

    자산마다 자료가 언제부터 언제까지 있는지 그대로 적어 보낸다.
    누가 발목을 잡았는지는 화면이 골라 말한다 — 여기서 한 자산만
    집어 보내면, 같은 날 시작하는 자산이 둘일 때 한쪽만 말하게 된다.

    요청한 기간도 같이 보낸다. 안 보내면 화면은 '짧아졌는지' 자체를
    알 수 없다(저장한 실험을 다시 열었을 때는 설정이 화면에 없다)."""
    결과["requested_start"] = req.start_date
    결과["requested_end"] = req.end_date
    결과["asset_range"] = {
        심볼: {"first": min(표).isoformat(), "last": max(표).isoformat()}
        for 심볼, 표 in 가격표.items() if 표
    }
    결과["mixed_currency"] = 섞였나
    결과["costs_included"] = 비용률 > 0
    #: 곡선을 솎는다 — 계산이 다 끝난 **뒤에** 한다. 수익률·낙폭은 모두
    #  날마다 곡선으로 이미 쟀고, 여기서는 보내는 양만 줄인다.
    결과["curve"] = PB.곡선솎기(결과["curve"])
    if 벤치 and 벤치.get("curve"):
        벤치["curve"] = PB.날짜맞추기(벤치["curve"], [x["date"] for x in 결과["curve"]])
    결과["benchmark"] = 벤치
    #: 어느 자산을 언제부터 지수로 이었나. 조용히 이으면 사용자는
    #  1980년치 SPY 자료가 있는 줄 안다 — 실제로는 지수를 본 것이다.
    결과["extended_from"] = {s: 날 for s, 날 in 이은것.items() if s in 가격표}
    #: 다 끝났다고 적어 둔다. 답이 늦게 와도 막대가 92% 에 걸려 있지
    #  않고 99 까지는 차 있다. **100 은 아니다** — 100 은 응답이
    #  실제로 왔을 때만이고, 그 몫은 화면이 맡는다(_진행쓰기 참고).
    _진행쓰기(열쇠, "벤치마크", 1, 1, "다 됐어요")
    return 결과
