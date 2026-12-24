"""해외 순위표에 쌓기 — 대상 종목, 시세를 표의 줄로, 알던 값 지키기."""
import logging

from app.core.cache import cache
from app.services.market.yf_service.symbols import SP500_SYMBOLS

from .us_state import US_MIN_ROWS, US_ROWS_CK, US_ROWS_TTL, _주식수로_시총, _표_잠금

log = logging.getLogger(__name__)


def us_universe() -> list[str]:
    """순위를 매길 대상 — 미국에 상장된 모든 종목.

    예전에는 코드에 적어 둔 335개(인기 20 + S&P500 발췌 315)가 전부였다.
    그러면 'S&P500 안에서의 순위' 이지 미국 시장 순위가 아니다. 러셀
    소형주도, 나스닥 중소형도, ETF 도 아예 후보에 없었다.

    목록은 이미 갖고 있다. us_tickers 가 NASDAQ Trader 의 심볼 디렉터리를
    받아 두는데(나스닥 + NYSE·AMEX·ARCA·BATS·IEX), 우선주·워런트·유닛 같은
    조회 안 되는 것은 그쪽에서 이미 걸러진다. 약 8~9천 종목이다.

    차례가 중요하다. 인기종목과 S&P500 을 앞에 둔다 —
    전종목을 한 번에 다 받을 수는 없어서 나눠 훑는데(refresh_us_rows),
    앞에서부터 채워지므로 아직 절반만 받은 상태에서도 시가총액 상위는
    제대로 나온다. 알파벳 순으로 훑으면 A 로 시작하는 종목만 있는
    엉뚱한 순위가 한동안 뜬다.

    목록을 못 받았으면(내장 182개로 떨어진 상태) 예전처럼 335개로 돈다 —
    적은 목록으로 도는 것과 아예 안 나오는 것 중에는 전자가 낫다.
    """
    from app.services.scheduler.stocks import POPULAR_US

    """대표 ETF 를 앞줄에 함께 둔다.

    미국 목록을 GitHub 거울에서 받게 했는데(NASDAQ Trader 가 막힐 때),
    그 거울에는 NYSE Arca 가 없다. SPY·QQQ 같은 대표 ETF 가 거기 있어서
    거울로만 돌면 순위에서 통째로 빠진다 — 6,813 종목을 받아 놓고
    정작 거래대금 1위를 잃는 셈이다.

    앞줄에 박아 두면 어느 목록이 오든 안 잃는다. 순위표는 시세를 받은
    것만 담으므로, 거래소가 어디든 값만 오면 제자리를 찾아간다."""
    대표ETF = ["SPY", "QQQ", "IWM", "DIA", "VOO", "VTI", "GLD", "SLV",
               "TQQQ", "SQQQ", "SOXL", "SOXS", "ARKK", "XLK", "XLF", "XLE"]

    앞줄 = list(dict.fromkeys(POPULAR_US + 대표ETF + SP500_SYMBOLS))
    try:
        from app.services.listings.ticker_service import get_us_db
        전체 = [t["s"] for t in get_us_db() if t.get("s")]
    except Exception as e:
        log.debug("미국 종목 목록을 못 읽음: %s", type(e).__name__)
        전체 = []

    # 목록을 못 받았어도(내장 182개로 떨어진 상태) 그냥 이어 붙이면 된다.
    # 앞줄이 늘 먼저 오므로 결과는 '앞줄 + 조금' 이고, 예전 335개보다
    # 나쁠 수 없다. 따로 막을 것이 없어서 가드를 두지 않는다.
    본것 = set(앞줄)
    return 앞줄 + [s for s in 전체 if s not in 본것]


def _미국ETF들() -> set:
    """나스닥 목록에서 ETF 인 종목 — 순위 줄에 'ETF' 라고 적는다(화면이 ETF 화면으로 연다). 못 읽으면 빈 것"""
    try:
        from app.services.listings.ticker_service import get_us_db
        return {t["s"] for t in get_us_db() if t.get("s") and t.get("m") == "ETF"}
    except Exception:
        return set()


def _us_rows_from_cache() -> list[dict]:
    """지금 캐시에 있는 것만 주워 담는다 (새로 받지 않는다)."""
    rows = []
    #: ETF 는 줄에 kind='ETF' 를 단다 — 예전엔 순위에서 QQQ·SPY 를 누르면 /stocks/US/QQQ 로 열려, 종목 상세가 ETF 를
    #  못 알아보고 재무제표·투자의견 탭을 그렸다(검색·스크리닝은 ETF 로 연다, 점검)
    ETF들 = _미국ETF들()
    for sym in us_universe():
        p = cache.get(f"price:{sym}") or cache.get_stale(f"price:{sym}")
        if not p:
            continue
        price  = p.get("price") or 0
        volume = p.get("volume") or 0
        rows.append({
            "symbol":      sym,
            "name":        p.get("name", sym),
            "price":       price,
            "change":      p.get("change") or 0,
            "change_rate": p.get("change_rate") or 0,
            "volume":      volume,
            "amount":      price * volume if price and volume else 0,
            "market_cap":  p.get("market_cap") or _주식수로_시총(sym, price),
            "regular_time": p.get("regular_time") or 0,
            "_demo":       p.get("_demo", False),
            **({"kind": "ETF"} if sym in ETF들 else {}),
        })
    return rows


def _build_us_rows() -> list[dict]:
    """순위를 만들 표를 돌려준다.

    담긴 표가 있으면 그것을, 없으면 지금 있는 시세를 지난 표 위에 쌓는다.

    여기가 '엔비디아가 순위에 안 뜬다' 의 주범이었다. 훑는 쪽
    (refresh_us_rows)은 표를 쌓게 고쳤는데, 사용자가 순위를 열 때 도는
    이 함수는 그대로 새로 만들고 있었다. 그래서 이런 일이 벌어졌다 —

      1. 훑기를 여러 회차 돌려 6,882 종목짜리 표를 쌓아 둔다. 1위 엔비디아.
      2. 15분이 지나 US_ROWS_CK 가 만료된다.
      3. 그때 사용자가 순위를 연다. 이 함수가 price:{sym} 를 주워 담는데,
         보관함이 400칸뿐이라 살아남은 건 마지막 회차 몇백 개뿐이다.
      4. 그 몇백 개가 US_MIN_ROWS(50)보다 많으니 '쓸 만한 표' 로 보고
         6,882줄짜리 표를 덮어써 버린다.
      5. 엔비디아는 한참 전 회차에 훑은 종목이라 그 몇백 개에 없다.
         시가총액 1위가 목록에서 사라진다.

    재현해 보면 그대로다 — 누적 371줄(1위 NVDA)이 60줄로 덮이고 1위가
    엉뚱한 ETF 가 된다.

    쌓기로 바꾸면 만료는 '다시 담을 때가 됐다' 는 뜻일 뿐, 표를 버리라는
    뜻이 아니게 된다. 표는 한 덩어리로 담기므로 보관함 한도와 무관하다."""
    if 담긴표 := cache.get(US_ROWS_CK):
        return 담긴표

    with _표_잠금:
        rows = _표에_쌓기(_us_rows_from_cache())
        if len(rows) >= US_MIN_ROWS:
            cache.set(US_ROWS_CK, rows, US_ROWS_TTL)
    return rows


#: 표를 담아 두는 자리는 US_ROWS_CK 다. 여기서는 그 표에 이번 회차 결과를
#: 덮어쓴다 — 매번 새로 만들지 않는다.
def _표에_쌓기(이번회차: list[dict], 지난표: "list[dict] | None" = None) -> list[dict]:
    """지난 표(안 주면 담아 둔 표)에 이번에 받은 것을 덮어쓴다.

    왜 새로 안 만드는가 —

    _us_rows_from_cache 는 종목마다 price:{sym} 를 캐시에서 읽는다. 그런데
    지난 값 보관함이 400칸뿐인데(STALE_MAX_ITEMS) 종목이 6,884개다. 한 바퀴를
    도는 데 다섯 회차가 걸리므로, 5회차를 훑을 때쯤이면 1회차에 받은 것은
    신선 캐시에서 만료되고 400칸에서도 밀려나 있다.

    그래서 매 회차 표를 새로 만들면 '방금 훑은 1,500개 언저리' 만 남는다.
    시가총액 순위인데 그 1,500개 안에서의 순위가 뜬다 — 종목을 372개에서
    6,884개로 늘리자 오히려 순위가 더 이상해진 이유가 이것이다.

    표 자체는 한 덩어리로 담기므로(항목 하나로 세어진다) 보관함 한도와
    상관없다. 거기에 쌓으면 한 바퀴를 다 돌았을 때 전종목이 모인다.

    오래된 줄은 그대로 둔다. 종가는 안 변하고, 장중이라도 몇십 분 전
    가격이 아예 빠지는 것보다 낫다 — 빠지면 그 종목이 순위에서 사라진다."""
    if 지난표 is None:
        지난표 = cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or []
    모음 = {r["symbol"]: r for r in 지난표 if r.get("symbol")}
    for r in 이번회차:
        sym = r.get("symbol")
        if not sym:
            continue
        옛 = 모음.get(sym)
        # 표에 더 뒤 장의 값이 있으면 지킨다 — 장이 끝나고 나스닥 전종목(마감값)을
        # 넣은 뒤, 몇 시간 묵은 시세 캐시가 그것을 덮어 되돌리지 않게
        if 옛 and (옛.get("regular_time") or 0) > (r.get("regular_time") or 0) > 0:
            continue
        모음[sym] = _아는값_지키기(옛, r)
    return list(모음.values())


#: 0 은 '0' 이 아니라 '모른다' 는 뜻인 항목들.
#
# 시가총액이 0인 회사는 없다. 거래량 0은 있을 수 있지만(거래 정지) 이름이
# 빈 것은 없다. 이런 자리에 0/빈값이 들어오면 값이 아니라 '이번엔 못 받았다'
# 는 뜻이다. 체결 시각도 그렇다 — 시각을 안 주는 곳(yfinance 단건)의 시세가 덮어도
# 알던 시각을 남긴다. 시각이 없는 줄은 DB 에 안 남는다(_전종목_싸기).
_모르면_0으로_오는것 = ("market_cap", "name", "regular_time")


def _아는값_지키기(옛줄: "dict | None", 새줄: dict) -> dict:
    """새로 받은 줄에 빠진 것이 있으면 알던 값을 남긴다.

    엔비디아가 시가총액 순위에서 통째로 사라진 두 번째 원인이 여기다.
    price:{sym} 를 쓰는 곳이 열 군데가 넘는데, 그중 몇은 시가총액을 안 담는다 —

      · 배치 조회가 안 되는 종목의 단건 폴백(_fetch_yf_quote_single_sync)은
        market_cap 을 0 으로 박아 넣는다. fast_info 에 그 값이 없어서다.
      · 종목 상세 화면을 열면 그 응답으로 price:{sym} 를 덮어쓴다. 거기엔
        시가총액이 없을 수 있다.

    그렇게 한 번 0 으로 덮이면, 시가총액 순위는 그 종목을 아예 빼 버린다
    (0 을 '시가총액 0원' 으로 보여 주는 것보다 빼는 게 맞다). 인기 종목일수록
    상세 화면이 자주 열리니, 하필 제일 큰 회사부터 사라진다.

    그래서 덮어쓸 때 이 항목들만 지킨다. 새 값이 있으면 새 값이 이긴다 —
    시가총액은 실제로 변하니까. 새 값이 0/빈값일 때만 알던 값을 남긴다."""
    if not 옛줄:
        return 새줄
    지킬것 = {k: 옛줄[k] for k in _모르면_0으로_오는것
              if not 새줄.get(k) and 옛줄.get(k)}

    # 이름은 빈값으로 안 온다 — 단건 폴백이 name 을 심볼로 채운다
    # ("NVDA"). 빈값 검사로는 안 걸리는데, 목록에는 회사 이름 대신
    # 티커만 뜨게 된다. 이름이 심볼과 같으면 '모른다' 로 본다.
    이름, 심볼 = 새줄.get("name"), 새줄.get("symbol")
    if 이름 and 심볼 and 이름 == 심볼 and 옛줄.get("name") not in (None, "", 심볼):
        지킬것["name"] = 옛줄["name"]

    return {**새줄, **지킬것} if 지킬것 else 새줄
