"""전체 상장 종목 목록 — 검색, 종목 이름, 상장된 종목인지 확인.

  builtin        코드에 적어 둔 것 — 한국어 별칭, 주요 미국 종목, 국내 주요 종목
  korean_names   미국 종목의 한글 이름
  kr             국내 상장 종목 목록
  us             미국 상장 종목 목록
  search         종목 검색
  listed         상장 목록에 있는 종목인가 — 가짜 종목으로 바깥을 두드리지 않게
  start          서버가 뜰 때 뒤에서 두 목록 읽기

국내 목록은 이 순서로 찾는다.

  0. PostgreSQL(kr_tickers)  — 외부 호출도 라이브러리도 없다
  1. KRX 직접 조회           — httpx 요청 두 번, 약 0MB
  2. pykrx                   — 약 3.7MB (matplotlib 은 pykrx_light 로 차단)
  3. FinanceDataReader       — 약 120MB, 앞의 둘이 다 막혔을 때만
  4. 내장 목록 115개         — 여기까지 오면 사실상 서비스 불능

DB를 맨 앞에 둔 이유는 두 가지다.

  · 평소 재시작에서 외부 호출이 필요 없다.
  · 갱신이 실패해도 지난 목록이 남는다. 예전에는 세 단계가 전부 실패하면 코드에 적어둔 115개로 조용히 떨어졌고,
    프로덕션이 실제로 그 상태였다 — 그 목록에 없는 종목은 검색도 시세 조회도 되지 않았다.

미국은 같은 순서로 DB → NASDAQ Trader → 내장 128개다.
"""
from .korean_names import get_display_name, ko_name, ko_search_names, ko_version, set_ko_names, with_ko_name
from .kr import get_fdr_price, get_kr_db, kr_status, refresh_kr_tickers_if_stale, 들고있는_국내
from .listed import 상장됐나
from .search import search_stocks
from .start import init_ticker_db
from .us import ensure_us_db, get_us_db, refresh_us_tickers_if_stale, us_status

__all__ = [
    "set_ko_names", "ko_name", "ko_search_names", "ko_version", "get_display_name", "with_ko_name", "kr_status",
    "refresh_kr_tickers_if_stale", "get_fdr_price", "get_kr_db", "들고있는_국내", "us_status",
    "refresh_us_tickers_if_stale", "get_us_db", "ensure_us_db", "search_stocks", "상장됐나", "init_ticker_db",
]
