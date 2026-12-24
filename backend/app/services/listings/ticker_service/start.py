"""서버가 뜰 때 뒤에서 두 목록을 읽는다."""
import logging
import threading

from .kr import _load_kr_from_pykrx
from .us import load_us_tickers

log = logging.getLogger(__name__)


# 서버 시작 시 백그라운드로 종목 목록 로드
def init_ticker_db():
    def _둘다():
        _load_kr_from_pykrx()
        # 미국은 국내 뒤에 한다. 같이 하면 재시작 직후 CPU 0.15개를 둘이
        # 나눠 쓰면서 첫 요청이 다 느려진다. 미국 쪽은 대부분 DB 읽기 한 번이다.
        try:
            load_us_tickers()
        except Exception as e:
            log.warning(f"미국 종목 목록 로드 실패: {type(e).__name__}: {e}")

    t = threading.Thread(target=_둘다, daemon=True)
    t.start()
    log.info("종목 DB 백그라운드 로드 시작")
