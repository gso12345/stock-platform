"""종목 묶음 — 국내 시가총액 상위(보통주만), 코드에 종목 이름 붙이기."""
import logging

log = logging.getLogger(__name__)


def _종목이름들(심볼들: list[str], 시장: str) -> dict[str, str]:
    """유니버스 결과 줄에 붙일 이름 — 'AIG' 만 보고는 무슨 회사인지 모른다. 이미 읽어 둔 종목 DB 에서만
    찾는다(여기서 새로 받지 않는다 — get_kr_db() 는 비어 있으면 바깥에서 받아 온다). 못 찾으면 코드 그대로."""
    try:
        from app.services.listings import ticker_service as ts
        if 시장 == "KR":
            표 = {str(r.get("c") or "").upper(): r.get("n") for r in (ts._kr_db or ts.KR_TICKERS_BUILTIN)}
            return {s: 표.get(s.split(".")[0].upper()) or s for s in 심볼들}
        표 = {str(r.get("s") or "").upper(): r.get("n") for r in ts.get_us_db()}
        #: 한국어 별칭(애플·엔비디아…)이 있으면 그걸로 — 앱의 다른 화면과 같은 이름
        return {s: ts.get_display_name(s, "US", 표.get(s.upper()) or s) for s in 심볼들}
    except Exception:
        return {s: s for s in 심볼들}


#: 국내 시가총액 상위 몇 종목을 묶음으로 쓰나
국내상위수 = 100


def _보통주인가(r: dict) -> bool:
    """우선주(코드 끝이 0 이 아님)·스팩·리츠는 뺀다 — 우선주는 보통주와 같은 회사가 두 번 들고, 스팩·리츠는 성격이 다르다"""
    코드 = str(r.get("symbol") or "").split(".")[0]
    이름 = str(r.get("name") or "")
    return len(코드) == 6 and 코드.endswith("0") and not any(x in 이름.upper() for x in ("스팩", "리츠", "SPAC", "REIT"))


def _국내상위(n: int = 국내상위수) -> list[str]:
    """오늘 시가총액 상위 n 보통주 — 순위표(ranking_service)가 들고 있는 전 종목 시세에서. 그 표가 아직 비었으면
    (서버가 막 떠 종목 목록을 못 읽었을 때) 유니버스의 국내 목록(코스피 30 · 코스닥 15)으로"""
    from app.services.market.yf_service.symbols import KOSDAQ_SYMBOLS, KOSPI_SYMBOLS
    try:
        from app.services.market.ranking_service.kr import _build_all_kr_rows
        줄들 = _build_all_kr_rows()
    except Exception as e:
        log.info("국내 시가총액 순위 실패: %s", type(e).__name__)
        줄들 = []
    고른 = [r["symbol"] for r in sorted(줄들, key=lambda x: x.get("market_cap") or 0, reverse=True)
           if (r.get("market_cap") or 0) > 0 and _보통주인가(r)][:n]
    return 고른 if len(고른) >= 30 else list(dict.fromkeys(KOSPI_SYMBOLS + KOSDAQ_SYMBOLS))
