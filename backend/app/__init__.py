"""이 패키지가 로드되는 순간이 앱에서 가장 이른 시점이다.

무거운 라이브러리(pandas·yfinance·FinanceDataReader…)는 전부 이 아래에서
import 되므로, 여기서 계측을 켜야 각각이 메모리를 얼마나 늘리는지 잴 수 있다.
실패해도 앱은 그대로 뜬다 — 계측은 어디까지나 부가 기능이다.
"""
try:
    from app.core.libmem import install as _install_libmem
    _install_libmem()
except Exception:  # pragma: no cover
    pass

# backend/.env 를 환경변수로 옮긴다. 열쇠는 core/config 가 읽지만, 조절값(IDLE_PAUSE_SEC …)은 쓰는 파일이 os.getenv 로
# 바로 읽는다. 이미 있는 환경변수가 먼저고, 파일이 없으면(운영) 아무 일도 하지 않는다
from dotenv import load_dotenv

load_dotenv(".env")
