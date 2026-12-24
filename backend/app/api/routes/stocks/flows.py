"""수급(외국인·기관·개인)과 ETF 구성.

원래 stocks.py 한 파일에 있던 것을 탭 단위로 가른 조각이다.
공용 폴백·시한 처리는 _common 에 있다.
"""
import asyncio

from fastapi import Path, Query, Request

from app.core.cache import cache
from app.services.listings.krx_listing import KRX로그인필요
from app.services.listings.ticker_service import get_display_name

from ._common import _SYMBOL_PATTERN, _run, limiter, log, router_새로

router = router_새로()

@router.get("/KR/{symbol}/supply-demand")
# 10/분이던 것을 30/분으로 — 국내 종목을 넘겨 보며 수급 탭을 여는 사람(1분에 20종목)이 막혔다
@limiter.limit("30/minute")
async def get_supply_demand(request: Request, symbol: str = Path(..., pattern=_SYMBOL_PATTERN), days: int = Query(default=30, ge=1, le=365)):
    """수급 데이터 (외국인/기관/개인) — pykrx"""
    from datetime import datetime, timedelta
    ck = f"supply:{symbol}:{days}"
    if c := cache.get(ck):
        return c
    def _fetch():
        try:
            from app.core import pykrx_light
            pkrx = pykrx_light.stock()
            code = symbol.replace(".KS","").replace(".KQ","")
            end   = datetime.today().strftime("%Y%m%d")
            start = (datetime.today() - timedelta(days=days+10)).strftime("%Y%m%d")
            df = pkrx.get_market_trading_value_by_date(start, end, code)
            if df is None or df.empty:
                return []
            df = df.tail(days)
            rows = []
            for idx, row in df.iterrows():
                rows.append({
                    "date":        str(idx.date()),
                    "foreign":     int(row.get("외국인합계", row.get("외국인", 0)) or 0),
                    "institution": int(row.get("기관합계", row.get("기관", 0)) or 0),
                    "individual":  int(row.get("개인", 0) or 0),
                    "total":       int(row.get("전체", 0) or 0),
                })
            return rows
        except Exception:
            return []
    result = await _run(_fetch)
    cache.set(ck, result, 600)
    return result


@router.get("/ETF/{symbol}/holdings")
# 10/분이던 것을 30/분으로 — ETF 를 넘겨 보며 구성 종목 탭을 여는 사람이 막혔다
@limiter.limit("30/minute")
async def get_etf_holdings(request: Request, symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """ETF 보유비중 — 국내는 네이버(못 받으면 KRX), 미국은 야후·네이버 해외를 함께 묻는다.
    왜 이렇게 바뀌었는지는 services/market/etf_holdings.py 머리말에 있다(KRX 로그인·영문 섞인 국내 코드·
    운영 서버에서 막힌 야후 상세)."""
    from app.services.market import etf_holdings as 보유

    ck = f"etf_holdings:{symbol}"
    if c := cache.get(ck):
        return c

    def _fetch():
        """미국 ETF — yfinance funds_data(상위 종목 + 섹터 비중). 국내 ETF 는 여기로 오지 않는다"""
        try:
            from app.core.lazy_modules import yf
            ticker = yf.Ticker(symbol)
            result: dict = {"holdings": [], "sector_weights": []}

            def _to_pct(v) -> float:
                """fraction(0-1) 또는 이미 퍼센트(>1)인 값을 % 단위로 통일"""
                try:
                    f = float(v or 0)
                    return f * 100 if abs(f) <= 1.5 else f
                except Exception:
                    return 0.0

            # funds_data.top_holdings (올바른 속성명)
            # sector_weightings는 Dict[str, float] — DataFrame 아님
            try:
                fd = ticker.funds_data
                if fd is not None:
                    th = getattr(fd, "top_holdings", None)
                    if th is not None and hasattr(th, "iterrows") and not th.empty:
                        rows = []
                        for sym_idx, row in th.iterrows():
                            rows.append({
                                "symbol": str(sym_idx) if sym_idx else "",
                                "name": str(row.get("Name", sym_idx) or sym_idx),
                                "pct": _to_pct(row.get("Holding Percent", 0)),
                                "value": 0.0,
                            })
                        result["holdings"] = sorted(rows, key=lambda x: x["pct"], reverse=True)[:25]

                    sw = getattr(fd, "sector_weightings", None)
                    if sw and isinstance(sw, dict):
                        result["sector_weights"] = sorted(
                            [{"sector": k, "pct": _to_pct(v)} for k, v in sw.items()],
                            key=lambda x: x["pct"], reverse=True
                        )
            except Exception:
                pass

            # 폴백: info dict
            if not result["holdings"]:
                try:
                    info = ticker.info
                    raw = info.get("holdings") or []
                    if raw:
                        result["holdings"] = sorted([
                            {
                                "symbol": h.get("symbol", ""),
                                "name": h.get("holdingName", ""),
                                "pct": _to_pct(h.get("holdingPercent", 0)),
                                "value": 0.0,
                            }
                            for h in raw
                        ], key=lambda x: x["pct"], reverse=True)

                    if not result["sector_weights"]:
                        for d in (info.get("sectorWeightings") or []):
                            for k, v in d.items():
                                result["sector_weights"].append({"sector": k, "pct": _to_pct(v)})
                        result["sector_weights"].sort(key=lambda x: x["pct"], reverse=True)
                except Exception:
                    pass

            if result["holdings"] or result["sector_weights"]:
                result["source"] = "야후 파이낸스"
            return result
        except Exception:
            return {"holdings": [], "sector_weights": []}

    def _fetch_kr_holdings() -> dict:
        """국내 ETF 구성종목 — KRX 에 직접 묻는다. 네이버가 못 줄 때만 온다.

        KRX 는 이제 로그인한 세션에만 자료를 준다 — 로그인 없이 물으면 'LOGOUT' 으로 답한다(krx_listing.
        KRX로그인필요). 그 답을 알아보고 바로 그만둔다. 다시 열릴 수도 있어 길은 남겨 둔다.

        처음에는 pykrx 를 썼는데 응답을 못 읽고 죽었다:
            UnicodeDecodeError: 'utf-8' codec can't decode byte 0xea ...
                                unexpected end of data
        pykrx 는 이 조회를 http:// 로 하고 자체 세션을 쓴다. 그쪽으로 오는
        응답이 중간에 끊겨(한글 한 글자가 잘린 채) 들어온 것이다.

        같은 데이터를 이 앱은 이미 다른 곳에서 잘 받고 있다 — krx_listing 이
        https 로, 브라우저처럼 보이는 헤더를 달아 종목 목록을 받아 온다.
        그 방식을 그대로 쓴다.

        KRX 는 종목을 6자리 코드가 아니라 ISIN 으로 받으므로 두 번 묻는다.
          1) MDCSTAT04601  ETF 전종목 기본정보 → 6자리 ↔ ISIN (하루 캐시)
          2) MDCSTAT05001  PDF(구성종목)      → 종목·비중·금액
        """
        import httpx

        from app.core.http import SSL

        # 영문이 섞인 새 코드(0193W0)도 국내다 — 숫자만 보면 놓친다
        code = 보유.국내코드(symbol)
        if not code:
            return {"holdings": [], "sector_weights": []}

        URL = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
        HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://data.krx.co.kr/contents/MDC/MDI/outerLoader/index.cmd",
        }

        def _행들(payload: dict, client: httpx.Client) -> list[dict]:
            """KRX 는 결과 배열의 이름이 화면마다 다르다(output/block1/OutBlock_1)."""
            r = client.post(URL, headers=HEADERS, data=payload, timeout=10)
            if r.text.lstrip()[:6].upper() == "LOGOUT":
                raise KRX로그인필요(payload.get("bld", ""))
            r.raise_for_status()
            j = r.json()
            for k in ("output", "block1", "OutBlock_1"):
                if isinstance(j.get(k), list):
                    return j[k]
            return []

        try:
            with httpx.Client(follow_redirects=True, verify=SSL) as client:
                # 1) 6자리 → ISIN. 전 종목을 한 번에 받아 하루 동안 재사용한다
                isin_map = cache.get("krx_etf_isin") or {}
                if not isin_map:
                    for row in _행들({"bld": "dbms/MDC/STAT/standard/MDCSTAT04601"}, client):
                        짧은 = str(row.get("ISU_SRT_CD") or "").strip()
                        긴 = str(row.get("ISU_CD") or "").strip()
                        if 짧은 and 긴:
                            isin_map[짧은] = 긴
                    if isin_map:
                        cache.set("krx_etf_isin", isin_map, 86400)

                isin = isin_map.get(code)
                if not isin:
                    log.warning("ETF ISIN 없음 %s — 상장 ETF 목록에 없다", code)
                    return {"holdings": [], "sector_weights": [],
                            "reason": "상장 ETF 목록에서 못 찾음"}

                # 2) PDF. 전 영업일 기준으로 올라오므로 어제부터 며칠 물러간다
                from datetime import datetime, timedelta
                어제 = datetime.today() - timedelta(days=1)
                행 = []
                for 뒤로 in range(0, 5):
                    ymd = (어제 - timedelta(days=뒤로)).strftime("%Y%m%d")
                    행 = _행들({"bld": "dbms/MDC/STAT/standard/MDCSTAT05001",
                               "date": ymd, "isin": isin}, client)
                    if 행:
                        break

            if not 행:
                log.warning("ETF 구성종목 없음 %s — KRX 가 빈 표를 준다", code)
                return {"holdings": [], "sector_weights": [],
                        "reason": "한국거래소에 아직 공시된 구성내역이 없습니다"}

            def _수(v) -> float:
                try:
                    return float(str(v).replace(",", "").strip() or 0)
                except Exception:
                    return 0.0

            rows = []
            for it in 행:
                비중 = _수(it.get("COMPST_RTO"))
                if 비중 <= 0:
                    continue          # 현금·원화예금 등
                구성코드 = str(it.get("COMPST_ISU_CD") or "").strip()
                rows.append({
                    # 눌러서 갈 곳은 라우트 끝의 보유.잇기 가 우리 종목 DB 로 가린다(해외 구성종목은 ISIN 이 온다)
                    "symbol": 구성코드,
                    # 이름을 KRX 가 같이 준다 — 종목마다 따로 물을 필요가 없다
                    "name": str(it.get("COMPST_ISU_NM") or 구성코드).strip(),
                    "pct": 비중,
                    "value": _수(it.get("COMPST_AMT")),
                })
            rows.sort(key=lambda x: x["pct"], reverse=True)
            log.info("ETF 구성종목 %s: %d개", code, len(rows))
            return {"holdings": rows[:25], "sector_weights": [], "source": "한국거래소"}

        except KRX로그인필요:
            log.warning("ETF 구성종목 조회 실패 %s: KRX 가 로그인을 요구한다(LOGOUT)", code)
            return {"holdings": [], "sector_weights": [],
                    "reason": "한국거래소는 로그인해야 구성내역을 줍니다"}
        except Exception as e:
            # 조용히 빈 값을 주면 화면에는 '데이터가 없습니다' 만 뜨고
            # 무엇이 잘못됐는지 알 길이 없다
            log.warning("ETF 구성종목 조회 실패 %s: %s: %s", code, type(e).__name__, e)
            return {"holdings": [], "sector_weights": [],
                    "reason": "한국거래소에서 자료를 받지 못했습니다"}

    빈결과 = {"holdings": [], "sector_weights": []}

    async def _받기(fn) -> dict:
        """야후가 늦으면 15초에서 잘린다. 예전에는 그 자리에서 예외가 그대로
           올라가 500 이 났고, 화면에는 '불러올 수 없습니다' 가 떴다 — 사실은
           '아직 못 받았다' 인데. 그래서 단계마다 따로 감싸고, 늦거나 터지면
           빈 결과로 넘어간다."""
        try:
            return await _run(fn)
        except Exception:
            return dict(빈결과)

    코드 = 보유.국내코드(symbol)
    if 코드:
        # 국내 — 네이버가 먼저(로그인이 필요 없다). 못 받으면 KRX. 둘 다 못 받으면 네이버의 이유를 보인다
        result = await _받기(lambda: 보유.네이버_국내(코드))
        if not result.get("holdings"):
            krx = await _받기(_fetch_kr_holdings)
            if krx.get("holdings"):
                # 네이버가 섹터 비중만 줬으면 그것은 둔다(KRX 는 섹터를 주지 않는다)
                result = {**krx, "sector_weights": result.get("sector_weights") or krx.get("sector_weights") or []}
    else:
        # 미국 — 야후와 네이버를 함께 묻는다(운영 서버에서는 야후 상세가 막혀 있다). 야후가 주면 야후
        # (형식을 확인한 원천이고 섹터 비중도 준다), 아니면 네이버
        야후, 네이버 = await asyncio.gather(_받기(_fetch), _받기(lambda: 보유.네이버_해외(symbol)))
        result = 야후 if 야후.get("holdings") else {**네이버, "sector_weights": 야후.get("sector_weights") or []}
        if not (result.get("holdings") or result.get("sector_weights")) and not result.get("reason"):
            result["reason"] = "구성종목을 받지 못했습니다"

    result["holdings"] = 보유.잇기(result.get("holdings") or [])
    for r in result["holdings"]:
        # 미국 구성 종목은 한글 이름(별칭 → 네이버) — 야후 이름은 영문이다. 국내 ETF 가 담은 미국 주식도
        if r.get("market") == "US" and r.get("symbol"):
            r["name"] = get_display_name(r["symbol"], "US", r.get("name") or r["symbol"])
    if not 코드 and not result.get("sector_weights") and result["holdings"]:
        # 미국 ETF 인데 섹터 비중을 못 받았다(운영에서는 야후 상세가 막혀 늘 그렇다) — 받은 종목을 업종으로 묶는다.
        # ETF 전체가 아니라 받은 종목만이라고 알린다(sector_basis) — 사용자: "ETF 종목상세탭 섹터별 비중이 안나와"
        try:
            from app.services.market.ranking_service import 나스닥_분류
            if 섹터 := 보유.보유로_섹터(result["holdings"], 나스닥_분류() or {}):
                result["sector_weights"] = 섹터
                result["sector_basis"] = "holdings"
        except Exception as e:
            log.warning("ETF 섹터 묶기 실패 %s: %s", symbol, type(e).__name__)
    result.setdefault("sector_weights", [])
    # 데이터가 있으면 1시간, 없으면 5분 캐시 (재시도 빠르게)
    cache.set(ck, result, 3600 if (result["holdings"] or result["sector_weights"]) else 300)
    return result
