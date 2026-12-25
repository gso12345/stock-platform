"""시장마다 스크리닝 표를 들고 있다가, 묵으면 뒤에서 새로 만든다. 원천도 차례로 새로 받는다.

요청이 오면 들고 있는 표로 곧바로 답한다. 표가 묵었거나(표_수명) 종목별 야후 줄·원천이 새로 왔으면
뒤에서 새로 만든다 — 7천 줄을 합치는 데 0.15 CPU 로 몇 초라 사람을 붙잡지 않는다. 표가 아예 없을 때만
(서버가 막 뜬 뒤 첫 요청) 그 자리에서 만든다.

원천은 사람이 앱을 쓰는 동안 묵은 것부터 하나씩 새로 받는다 — 한 번에 하나, 낮은 우선순위로, 메모리가 빠듯하면
건너뛴다. 아무도 안 쓰는 동안에는 한 번도 못 받은 종목만 마저 받는다(원천_돌리기). 받은 것은 DB 에 남겨 서버가
깨도 곧바로 쓴다(store).

기초 줄 — 바깥에 새로 묻지 않는다. 이미 받아 둔 것을 읽는다:
  국내  종목 목록(KRX — 한글 이름·주식 수)과 시세로 순위 서비스가 만든 전 종목 줄(_build_all_kr_rows)
  미국  순위 서비스의 미국 전 종목 표(나스닥 목록 + 야후 시세) 중 주식만, 업종·산업·국가는 나스닥 분류,
        이름은 한글(네이버 해외 이름 → 코드에 적어 둔 주요 종목) → 영문
"""
from __future__ import annotations

import logging
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from numbers import Real

from app.core.cache import cache
from app.core.cpu import 낮은_우선순위
from app.core.lazy_modules import pd
from app.services.listings.us_listing import _버릴이름인가, 주식아닌이름인가
from app.services.market import yahoo_crumb
from app.services.market.foreign_cap import 국내_ADR
from app.services.screening import sources, store
from app.services.screening.table import (
    덮어쓴표,
    만들기,
    보통주,
    스크리닝표,
    원천표,
    재무있음,
    주식수_고침,
    주식수_채움,
)

log = logging.getLogger(__name__)

#: 이보다 오래된 표는 뒤에서 새로 만든다(그동안은 있던 표로 답한다). 기초 줄 없이 만든 표는 더 일찍 —
#: 서버가 막 떠 종목 목록을 아직 못 읽었을 때 만든 표면, 읽는 대로 전 종목 표로 바꿔야 한다
표_수명 = int(os.getenv("SCREEN_TABLE_TTL_SEC", 300))
기초없는표_수명 = 30
#: 스크리닝을 아무도 안 여는 동안 표를 다시 짓는 간격 — 0.15 CPU 로 몇 초라, 원천이 올 때마다 짓지 않는다(원천_돌리기)
미리짓기_간격 = 1800
#: 국내 지표(네이버)는 종목마다 묻는다 — 이만큼씩, 이 간격으로, 받은 지 이만큼 지난 것부터. KRX 가 로그인을
#: 요구해 막힌 뒤로 국내 PER·PBR·EPS·배당·52주는 주로 여기서 오니, 전 종목(2천7백여 곳)이 한 시간 남짓에 찬다
네이버_한번 = int(os.getenv("SCREEN_NAVER_PER_RUN", 120))
네이버_간격 = int(os.getenv("SCREEN_NAVER_EVERY_SEC", 180))
네이버_수명 = 20 * 3600
#: 1년 시세(야후 spark — 52주 고저·수익률·RSI)와 베타는 시장마다 한 번에 이만큼씩
시세_한번 = int(os.getenv("SCREEN_PX_PER_RUN", 300))
시세_간격 = int(os.getenv("SCREEN_PX_EVERY_SEC", 600))
시세_수명 = 20 * 3600
#: 베타(다섯 해 월별 시세)는 한 달에 한 달치만 바뀐다 — 1년 시세를 다시 받을 때 이보다 묵었으면 같이 다시 센다
베타_수명 = 25 * 86400
큰베타 = 5
#: 재무(야후 — 종목마다 요청 하나). 해외는 시가총액 이만큼까지 — SEC 묶음 자료는 지난 회계연도 것이라 최근 1년 실적·최근 분기
#: 자본을 얹고, 거기 없는 칸(순부채·유동비율·EBITDA)을 채운다. 그 밖은 SEC 에 없는 회사(국제회계기준으로 적는 SAP·소니 …)만
#: 묻는다. 큰 것부터 물어 해외는 열 시간, 국내는 다섯 시간이면 찬다. 석 달에 한 번 바뀌는 값이라 이레마다 다시 본다
재무_한번 = int(os.getenv("SCREEN_FIN_PER_RUN", 100))
재무_간격 = int(os.getenv("SCREEN_FIN_EVERY_SEC", 600))
재무_상위 = int(os.getenv("SCREEN_FIN_TOP", 10000))
재무_수명 = 7 * 86400
#: 예상 EPS·배당(야후 분류별 목록 → 거기 없는 종목은 묶음 호가). 시세로 나누는 값이라 날마다 다시 볼 까닭은 예상치뿐이다
호가_한번, 호가_간격, 호가_수명 = 300, 600, 20 * 3600
#: 분류별 목록을 다시 받기까지 — 다 받았으면, 막혀서 덜 받았으면. ETF 목록은 그날 거래가 많은 차례라 날마다 새 종목이 든다
목록_간격, 목록_쉼 = 19 * 3600, 3600
#: 야후가 예상 EPS 를 안 준 해외 종목(핀허브) — 종목마다 요청 하나. 분당 60번 한도를 종목 상세(한 번 열 때 세 번)와 나눠 쓴다
예상_한번, 예상_간격, 예상_수명 = 20, 50, 3 * 86400
#: ETF 의 PER·총보수·분배금 — 거의 안 바뀐다
정보_한번, 정보_간격, 정보_수명 = 300, 600, 7 * 86400
#: 야후가 총보수를 안 준 해외 ETF(네이버) — 종목마다 요청 하나. 5천9백 곳이 두 시간 반이면 찬다
보수_한번, 보수_간격, 보수_수명 = 200, 300, 14 * 86400
#: 돌아가며 받는 원천이 어느 종목만 못 받았을 때 그 종목을 다시 묻기까지 — 없으면 수명만큼. 이레에 한 번 묻는 재무를 한 번
#: 못 받았다고 이레를 비워 두지 않는다
_다시묻기 = {"us_fin": 6 * 3600, "kr_fin": 6 * 3600, "etf_info": 86400}
#: 돌아가며 받은 것을 DB 에 남기는 때 — 새로 받은 것이 이만큼 쌓였거나 이만큼 지났으면
_남길수, _남길때 = 400, 3600

#: 원천 → (DB 열쇠, 새로 받는 간격, 못 받았을 때 다시 묻기까지, 시장)
원천들 = {
    "kr_krx": ("KR_KRX", 12 * 3600, 3600, "KR"),
    "kr_git": ("KR_GIT", 12 * 3600, 3600, "KR"),
    "kr_naver": ("KR_NAVER", 0, 네이버_간격, "KR"),
    "kr_px": ("KR_PX", 0, 시세_간격, "KR"),
    "kr_fin": ("KR_FIN", 0, 재무_간격, "KR"),
    "kr_dart": ("KR_DART", 7 * 86400, 6 * 3600, "KR"),
    "us_sec": ("US_SEC", 7 * 86400, 6 * 3600, "US"),
    #: 한글 이름은 거의 안 바뀌지만 같은 목록의 주식 수는 주식을 쪼갠 날 바뀐다 — 하루 두 번
    "us_ko": ("US_KO", 12 * 3600, 3600, "US"),
    "us_fx": ("US_FX", 12 * 3600, 3600, "US"),
    "us_q": ("US_Q", 0, 호가_간격, "US"),
    "us_fh": ("US_FH", 0, 예상_간격, "US"),
    "us_fin": ("US_FIN", 0, 재무_간격, "US"),
    "us_px": ("US_PX", 0, 시세_간격, "US"),
    #: ETF 의 1년 시세(52주 고저·수익률·RSI)와 베타, PER·총보수·분배금 — 미국·국내 전 ETF
    "etf_px": ("ETF_PX", 0, 시세_간격, "ETF"),
    "etf_info": ("ETF_INFO", 0, 정보_간격, "ETF"),
    "etf_fee": ("ETF_FEE", 0, 보수_간격, "ETF"),
}
#: 받는 법이 바뀌면 판을 올리는 원천 — 통째로 받는 것은 DB 에 남은 판, 돌아가며 받는 것은 줄마다의 판('v')을 본다
_원천판들 = {"us_sec": sources.SEC_판, "us_ko": sources.네이버목록_판, "us_fx": sources.환율_판}
_줄판들 = {"kr_naver": sources.네이버_판, "kr_px": sources.시세_판, "us_px": sources.시세_판, "etf_px": sources.시세_판,
        "us_fin": sources.야후재무_판, "kr_fin": sources.야후재무_판, "us_q": sources.호가_판, "us_fh": sources.예상PER_판,
        "etf_info": sources.ETF정보_판, "etf_fee": sources.ETF보수_판}
#: 종목마다 조금씩 돌아가며 받는 원천 — 칸 → (시장, 한 번에 몇 곳, 받은 지 이만큼 지난 것부터 다시)
돌아가며 = {"kr_naver": ("KR", "네이버_한번", "네이버_수명"), "kr_px": ("KR", "시세_한번", "시세_수명"),
           "us_px": ("US", "시세_한번", "시세_수명"), "etf_px": ("ETF", "시세_한번", "시세_수명"),
           "us_fin": ("US", "재무_한번", "재무_수명"), "kr_fin": ("KR", "재무_한번", "재무_수명"),
           "us_q": ("US", "호가_한번", "호가_수명"), "us_fh": ("US", "예상_한번", "예상_수명"),
           "etf_info": ("ETF", "정보_한번", "정보_수명"), "etf_fee": ("ETF", "보수_한번", "보수_수명")}
#: 묶음으로 묻기 전에 야후의 분류별 목록으로 한꺼번에 받는 원천 → 받는 법(sources). 열쇠 없이 된다
_목록으로 = {"us_q": "미국_목록호가", "etf_info": "미국_ETF목록"}
#: 받는 동안·짓는 동안 잠깐 더 쓰는 메모리(MB) — 운영 크기의 자료로 잰 값에 여유를 조금 더했다(memory.has_headroom).
#: 여기 없는 원천은 몇백 곳씩 나눠 받아 15MB 가 안 된다
_원천_더쓸, 표_더쓸 = {"us_sec": 35}, 25
#: 조금씩 자주 오는 원천은 이만큼 모인 뒤에 표를 새로 짓게 한다 — 스무 곳이 올 때마다(50초) 지으면 약한 서버가 표만 짓는다
_모아짓기 = {"us_fh": 200}
#: 1년 시세 원천 — 베타도 같이 받는다
_시세원천 = ("kr_px", "us_px", "etf_px")
#: 네이버 해외 목록에서 이름 말고 읽는 것 — 주식 수, 1년 주당 배당
_네이버칸 = ("shares", "dps")
#: KRX 가 로그인을 요구하는데 회원 아이디(KRX_ID)가 없으면 다시 물어도 같다 — 이만큼 쉰다
KRX_로그인_쉼 = 12 * 3600
#: 검사에서는 바깥 원천을 받지 않는다(conftest 가 끈다)
원천_받기 = True
#: 표의 종목으로 묻는 원천 — 표가 생기기 전에 맡기면 빈손으로 끝나 쉼(3분·6시간)에 걸린다
_표가_필요 = frozenset({"kr_dart", *돌아가며})

_표: dict[str, 스크리닝표] = {}
_표판: dict[str, tuple] = {}
_짓기잠금: dict[str, threading.Lock] = {}
_새로만드는중: set[str] = set()
#: 미국 전 종목이 차기(나스닥 목록 · 훑기 · DB 에 남긴 표) 전에 지은 표 — "US"·"ETF". 그 기초 줄은 지난 순위와
#: 앞쪽 몇백 곳뿐이다 — 그걸로 지은 표를 수명(5분)대로 들고 있으면 그동안 나머지 5천여 종목이 표에 없다(_이제_찼나)
_목록전_표: set[str] = set()
_상태잠금 = threading.Lock()

#: 원천 → 메모리에 든 값(표는 DataFrame, 한글 이름은 dict)
_원천: dict[str, object] = {}
_원천때: dict[str, float] = {}
_시도때: dict[str, float] = {}
_도는일: set[str] = set()
_원천판 = [0]
_원천_읽음 = [False]
_불러오기잠금 = threading.Lock()
#: 돌아가며 받는 원천마다 [남긴 뒤 새로 받은 수, 마지막으로 남긴 때]
_쌓임: dict[str, list] = {}
#: _모아짓기 원천 → 표를 새로 짓게 한 뒤 받은 수
_모인수: dict[str, int] = {}
#: 목록으로 받는 원천 → 이때부터 목록을 다시 받는다
_목록때: dict[str, float] = {}

_원천일꾼 = ThreadPoolExecutor(max_workers=1, thread_name_prefix="screen-src", initializer=낮은_우선순위)
_표일꾼 = ThreadPoolExecutor(max_workers=1, thread_name_prefix="screen-table", initializer=낮은_우선순위)


def 비우기() -> None:
    """들고 있는 표와 원천을 버린다(검사용)"""
    with _상태잠금:
        _표.clear()
        _표판.clear()
        _목록전_표.clear()
        _원천.clear()
        _원천때.clear()
        _시도때.clear()
        _원천_읽음[0] = False
        _쌓임.clear()
        _모인수.clear()
        _목록때.clear()


def 원천_다시(칸: str) -> None:
    """그 원천이 실패해서 쉬던 것(쉼)을 푼다 — 다음 원천 돌리기(1분마다)에 다시 받는다. SEC 연락처를 바꿨을 때"""
    _시도때.pop(칸, None)


# ── 기초 줄 ────────────────────────────────────────────────
def _국내기초() -> list[dict]:
    from app.services.market.ranking_service.kr import _build_all_kr_rows
    out = []
    for r in _build_all_kr_rows():
        code = str(r.get("symbol") or "").split(".")[0]
        if not code or not r.get("price"):
            continue
        out.append({"symbol": code, "name": r.get("name") or code, "market": "KR",
                    "exchange": r.get("market") or None, "price": r.get("price"),
                    "change_rate": r.get("change_rate"), "volume": r.get("volume"),
                    "market_cap": r.get("market_cap") or None, "currency": "KRW", "country": "대한민국"})
    return out


def 한글이름(sym: str) -> str | None:
    """미국 종목의 한글 이름 — 앱 전체가 같은 이름을 쓰게 한곳(ticker_service.ko_name: 별칭 → 네이버)에 묻는다"""
    from app.services.listings.ticker_service import ko_name
    return ko_name(sym) or (_원천.get("us_ko") or {}).get(sym) or None


def _미국기초() -> list[dict]:
    from app.services.listings.ticker_service import get_us_db
    from app.services.market.ranking_service import US_ROWS_CK, 나스닥_분류, 나스닥_상장해
    표 = cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or []
    목록 = {t["s"]: t for t in get_us_db() if t.get("s")}
    분류 = 나스닥_분류()
    상장해 = 나스닥_상장해()
    out = []
    for r in 표:
        sym = r.get("symbol")
        if not sym or not r.get("price") or r.get("_demo"):
            continue
        t = 목록.get(sym)
        if t is not None and t.get("m") == "ETF":
            continue                        # 주식만 — ETF 는 ETF 탭
        if t is None and sym not in 분류:
            continue                        # 목록에도 나스닥 주식 목록에도 없다(지수·환율 등)
        업종, 산업, 나라 = 분류.get(sym, ("", "", ""))
        영문 = r.get("name") if r.get("name") not in (None, "", sym) else (t or {}).get("n")
        한글 = 한글이름(sym)
        if 주식아닌이름인가(영문, 한글):
            continue                        # 상장 목록에서 뺀 채권·우선주가 나스닥 업종 목록에는 있다
        out.append({"symbol": sym, "name": 한글 or 영문 or sym, "name_en": 영문, "market": "US",
                    "exchange": (t or {}).get("x"), "price": r.get("price"),
                    "change_rate": r.get("change_rate"), "volume": r.get("volume"),
                    "market_cap": r.get("market_cap") or None, "currency": "USD",
                    "sector": 업종 or None, "industry": 산업 or None, "country": 나라 or None,
                    "ipo_year": 상장해.get(sym),
                    #: 나스닥 목록의 이름('… American Depositary Shares') — 한 회사의 여러 종류를 묶을 때 예탁증서를
                    #  가린다(table._종류_묶기). 영문 이름(야후)은 'Banco Bradesco S.A.' 로만 와서 우선주 ADR 인지 모른다
                    "_상장이름": (t or {}).get("n")})
    return out


#: 국내 ETF 목록(네이버)을 들고 있는 시간(초) — 기초 줄은 표를 지을 때마다(표_수명) 읽는다
국내ETF_수명 = 600
_국내ETF_열쇠 = "screen:kr_etf"


def _국내ETF줄들() -> dict[str, dict]:
    if (있음 := cache.get(_국내ETF_열쇠)) is not None:
        return 있음
    if 원천_받기 and (받음 := sources.국내_ETF()):
        cache.set(_국내ETF_열쇠, 받음, 국내ETF_수명)
        return 받음
    return cache.get_stale(_국내ETF_열쇠) or {}


def _ETF기초() -> list[dict]:
    """ETF 탭의 기초 줄 — 미국 상장 ETF 전부(나스닥 목록의 ETF + 순위표가 받아 둔 시세)와 국내 상장 ETF 전부(네이버
    목록). 사용자: "스크리닝에 안나오는 종목들 나오도록 해줘" — 예전엔 손으로 적은 23곳(야후 줄)뿐이었다.
    거래대금 큰 차례로 둔다 — 순자산(시가총액 칸)을 모르는 미국 ETF(종목별 야후 줄이 없는 것)는 표의 기본 차례(순자산
    순)에서 맨 뒤에 이 차례로 선다. 순자산은 거래가 많은 주요 ETF 부터 종목별 야후 줄(yf_service.스크리닝_종목들)로 찬다"""
    from app.services.listings.ticker_service import get_us_db
    from app.services.market.ranking_service import US_ROWS_CK
    목록 = {t["s"]: t for t in get_us_db() if t.get("s") and t.get("m") == "ETF"}
    out = []
    for r in cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or []:
        sym = r.get("symbol")
        t = 목록.get(sym)
        if t is None or not r.get("price") or r.get("_demo"):
            continue
        영문 = r.get("name") if r.get("name") not in (None, "", sym) else t.get("n")
        out.append({"symbol": sym, "name": 한글이름(sym) or 영문 or sym, "name_en": 영문, "market": "ETF",
                    "exchange": t.get("x"), "price": r.get("price"), "change_rate": r.get("change_rate"),
                    "volume": r.get("volume"), "currency": "USD", "country": "미국",
                    "_거래대금": float(r.get("amount") or 0)})
    out += [dict(줄) for 줄 in _국내ETF줄들().values()]
    out.sort(key=lambda 줄: -(줄.get("_거래대금") or 0))
    return out


def 기초줄(시장: str) -> list[dict]:
    """그 시장의 전 종목 기초 줄(시세·시가총액·이름). 못 만들면 빈 것 — 그래도 종목별 야후 줄로는 나온다"""
    try:
        if 시장 == "KR":
            return _국내기초()
        if 시장 == "US":
            return _미국기초()
        if 시장 == "ETF":
            return _ETF기초()
    except Exception as e:
        log.warning("스크리닝 %s 기초 줄 실패: %s", 시장, type(e).__name__)
    return []


# ── 원천 ────────────────────────────────────────────────────
def _넣기(칸: str, 값: dict, 때: float) -> None:
    줄들 = 값.get("rows") or {}
    if 칸 == "us_ko":
        _원천[칸] = dict(줄들)
        # 같은 목록의 주식 수·배당 — 스크리닝 표가 시가총액과 배당수익률에 쓴다(table._주식수_맞추기)
        _원천["us_nv"] = pd.DataFrame({k: pd.Series(값.get(k) or {}, dtype=float) for k in _네이버칸})
        from app.services.listings.ticker_service import set_ko_names
        set_ko_names(_원천[칸])            # 관심종목·검색·종목 상세·투자 대가도 같은 한글 이름을 쓴다
    elif 칸 in 돌아가며:
        # 이번에 받은 줄만 온다 — 들고 있던 표에 갈아 끼운다(DB 에서 읽을 때는 통째로)
        새 = store.표로(값) if "cols" in 값 else 원천표(칸, 줄들)
        if 새 is not None:
            _원천[칸] = 덮어쓴표(_원천.get(칸), 새)
    else:
        _원천[칸] = 원천표(칸, 줄들)
    _원천때[칸] = 때
    _모인수[칸] = _모인수.get(칸, 0) + len(줄들)
    if _모인수[칸] >= _모아짓기.get(칸, 0):
        _모인수[칸] = 0
        _원천판[0] += 1


def _원천_불러오기() -> None:
    """서버가 뜬 뒤 처음 한 번 — DB 에 남겨 둔 원천을 메모리로. 상태 잠금(_상태잠금)은 쥐지 않는다 — DB 를 읽는 동안
    한종목(관심종목 표가 이벤트 루프에서 부른다)이 그 잠금을 기다리며 서버를 붙잡지 않게. 같이 부른 쪽은 다 읽을
    때까지 기다린다(빈 원천으로 표를 짓지 않게)"""
    if _원천_읽음[0]:
        return
    with _불러오기잠금:
        if _원천_읽음[0]:
            return
        try:
            for 칸, (열쇠, *_나머지) in 원천들.items():
                값, 때 = store.읽기(열쇠)
                if 값:
                    _넣기(칸, 값, float(값.get("at") or 때))
                    # 옛 받는 법으로 받은 것 — 쓰기는 하되 곧바로 새로 받는다(안 그러면 간격(SEC 7일)만큼 기다린다)
                    if 칸 in _원천판들 and 값.get("v") != _원천판들[칸]:
                        _원천때[칸] = 0.0
        finally:
            _원천_읽음[0] = True          # 못 읽었어도 한 번만 — 요청마다 DB 를 다시 두드리지 않게


def _원천_모음() -> dict:
    """표를 지을 재료 — 원천마다의 표와, 줄마다의 지금 판(옛 판으로 받은 줄은 아직 안 물은 것으로 친다 — table.물은것), 열쇠가 없어
    안 받는 원천"""
    from app.core.config import settings
    return {**{k: _원천.get(k) for k in ("us_nv", *(칸 for 칸 in 원천들 if 칸 != "us_ko"))}, "줄판": _줄판들,
            "끈것": () if settings.FINNHUB_API_KEY else ("us_fh",)}


def _재무_안물을곳(표: 스크리닝표, 있던: dict) -> set:
    """재무를 따로 묻지 않을 미국 종목 — 시가총액 상위(재무_상위) 밖인데 SEC 나 종목별 야후 줄·형제 주식으로 표가 이미 찬 곳
    (제가 받아 채운 것은 수명이 지나면 다시 묻는다), 국내 원주로 채우는 ADR, 주식이 아닌 것(우선주·워런트 — 회사의 재무가 그
    종목의 값이 아니다)"""
    sec = _원천.get("us_sec")
    찬곳 = set(재무있음(sec) if sec is not None else ()) | {s for s in 재무있음(표.df) if s not in 있던}
    return set(국내_ADR) | (찬곳 - set(표.df.index[:재무_상위])) | _주식아님(표)         # 표는 시가총액 큰 차례다


def _주식아님(표: 스크리닝표) -> set:
    이름들 = 표.df["name_en"] if "name_en" in 표.df.columns else {}
    return {s for s, 이름 in 이름들.items() if isinstance(이름, str) and _버릴이름인가(이름)}


def _야후가_준곳(칸: str, 원: str, 표: 스크리닝표, 있던: dict) -> set:
    """그 칸을 야후에서 이미 받은 종목 — 대신 묻는 원천(핀허브 예상 PER·네이버 총보수)은 여기 없는 곳만 묻는다. 있던 — 대신 묻는
    원천이 물어본 종목(표의 값이 야후 것이 아니라 제가 채운 것일 수 있다)"""
    def 아는곳(df) -> set:
        return set(df.index[df[칸].notna()]) if df is not None and 칸 in df.columns else set()
    return (아는곳(표.df) - set(있던)) | 아는곳(_원천.get(원))


def _나라없음(표: 스크리닝표) -> set:
    return set(표.df.index[표.df["country"].isna()]) if "country" in 표.df.columns else set()


def _예상_받기(심볼들: list[str], 표: 스크리닝표) -> dict[str, dict]:
    """핀허브의 예상 PER — 나라를 모르는 종목은 나라도. 한 번 안 나라는 그대로 둔다(안 이으면 다음에 받을 때 도로 빈다)"""
    있던 = _원천.get("us_fh")
    안것 = 있던["country"].dropna().to_dict() if 있던 is not None and "country" in 있던.columns else {}
    받음 = sources.미국_예상PER(표.df["price"].reindex(심볼들).dropna().to_dict(), _나라없음(표) - set(안것))
    for s in 받음.keys() & 안것.keys():
        받음[s]["country"] = 안것[s]
    return 받음


def _재무_받기(심볼들: list[str], 표: 스크리닝표) -> dict[str, dict]:
    """미국 종목들의 야후 재무. SEC 에 있는 회사의 줄은 가장 최근 값과 네 해 흐름만 남긴다(흐름은 SEC 것이 덜 찬 회사에 쓴다 —
    table.원천_흐름). 나스닥 목록에 업종이 없는 종목은 업종도 같이 묻는다"""
    sec = _원천.get("us_sec")
    있는 = set(재무있음(sec)) if sec is not None else set()
    받음 = {s: {**sources.최근값만(줄), **{k: 줄[k] for k in ("fin_years", "rev_hist", "ni_hist") if k in 줄},
                "at": 줄["at"]} if s in 있는 else 줄
          for s, 줄 in sources.야후_연간재무(심볼들).items()}
    # 한 번 물어 안 것은 그대로 둔다 — 표의 업종이 여기서 온 것이라, 안 이으면 다음에 받을 때 도로 빈다
    있던 = _원천.get("us_fin")
    안것 = ({} if 있던 is None or "sector" not in 있던.columns else
          있던.loc[있던["sector"].notna(), [k for k in ("sector", "industry") if k in 있던.columns]].to_dict("index"))
    업종 = 표.df["sector"].reindex(list(받음)) if "sector" in 표.df.columns else {}
    새것 = sources.미국_업종([s for s in 받음 if s not in 안것 and not isinstance(업종.get(s), str)])
    for s in 받음:
        if v := 새것.get(s) or 안것.get(s):
            받음[s] = {**받음[s], **{k: x for k, x in v.items() if isinstance(x, str)}}
    return 받음


def _베타_잇기(받음: dict[str, dict], 있던: pd.DataFrame | None, 묻기) -> None:
    """1년 시세로 받은 줄들에 베타를 붙인다 — 받은 지 베타_수명이 안 된 것은 있던 값을 그대로, 나머지는 묻는다(묻기: {종목} →
    {종목: {beta, months}}). 못 받으면 있던 값을 두고 다음에 다시 묻는다. 유난히 큰 값은 그 안에도 다시 묻는다 — 감자·병합 뒤의 월별
    시세가 아직 안 고쳐져 튄 것일 수 있다"""
    지금 = time.time()
    옛 = {}
    if 있던 is not None and "beta_at" in 있던.columns:
        칸들 = [k for k in ("beta", "months", "beta_at") if k in 있던.columns]
        옛 = {s: {k: v for k, v in 줄.items() if v == v}
             for s, 줄 in 있던.loc[있던.index.isin(list(받음)), 칸들].to_dict("index").items()}
    물을 = [s for s in 받음 if 지금 - (줄 := 옛.get(s, {})).get("beta_at", 0.0) > 베타_수명 or abs(줄.get("beta") or 0.0) > 큰베타]
    새것 = 묻기(물을) if 물을 else {}
    for s in 받음:
        받음[s] = {**받음[s], **({**새것[s], "beta_at": 지금} if s in 새것 else 옛.get(s, {}))}


def _시세_받기(칸: str, 고를: list[str], 표: 스크리닝표) -> dict[str, dict]:
    """1년 시세의 지표와 베타 — 국내는 야후 종목(005930.KS·247540.KQ)으로 묻는다. ETF 표는 미국·국내가 섞여 있다(국내 ETF 는
    코스피에 상장돼 있다)"""
    if 칸 == "us_px":
        국내 = {}
    elif 칸 == "etf_px":
        시장칸 = 표.df["market"].astype(str).to_dict() if "market" in 표.df.columns else {}
        국내 = {c: "KOSPI" for c in 고를 if 시장칸.get(c) == "KR"}
    else:
        거래소 = 표.df["exchange"].to_dict()
        국내 = {c: 거래소[c] for c in 고를}
    해외 = [c for c in 고를 if c not in 국내]
    받음 = {**(sources.국내_시세흐름(국내) if 국내 else {}), **(sources.미국_시세흐름(해외) if 해외 else {})}

    def 묻기(심볼들: list[str]) -> dict[str, dict]:
        국 = {c: 국내[c] for c in 심볼들 if c in 국내}
        해 = [c for c in 심볼들 if c not in 국내]
        return {**(sources.국내_베타(국) if 국 else {}), **(sources.미국_베타(해) if 해 else {})}
    if 받음:
        _베타_잇기(받음, _원천.get(칸), 묻기)
    return 받음


def _종목들_받기(칸: str, 고를: list[str], 표: 스크리닝표) -> dict[str, dict]:
    if 칸 in _시세원천:
        return _시세_받기(칸, 고를, 표)
    if 칸 == "kr_naver":
        return sources.국내_네이버(고를)
    if 칸 == "kr_fin":
        거래소 = 표.df["exchange"].to_dict()
        return sources.국내_연간재무({c: 거래소[c] for c in 고를})
    if 칸 == "us_q":
        return sources.미국_묶음호가(고를)
    if 칸 == "us_fh":
        return _예상_받기(고를, 표)
    if 칸 == "etf_info":
        국내것 = _국내ETF들(표)
        국내, 해외 = [c for c in 고를 if c in 국내것], [c for c in 고를 if c not in 국내것]
        해외받음 = sources.미국_ETF정보(해외) if 해외 else {}
        return type(해외받음)({**(sources.국내_ETF정보(국내) if 국내 else {}), **해외받음})
    if 칸 == "etf_fee":
        거래소 = 표.df["exchange"].to_dict() if "exchange" in 표.df.columns else {}
        return sources.미국_ETF보수({c: x if isinstance(x := 거래소.get(c), str) else "" for c in 고를})
    return _재무_받기(고를, 표)


def _국내ETF들(표: 스크리닝표) -> set:
    return set(표.df.index[표.df["market"] == "KR"]) if "market" in 표.df.columns else set()


def _안물을것(칸: str, 표: 스크리닝표, 있던: dict) -> set:
    """그 원천에 묻지 않을 종목 — 이미 다른 데서 오거나 거기 없는 것"""
    df = 표.df
    if 칸 == "us_fin":
        return _재무_안물을곳(표, 있던)
    if 칸 == "us_fh":
        return (_야후가_준곳("forward_eps", "us_q", 표, 있던) - _나라없음(표)) | _주식아님(표)
    if 칸 == "etf_fee":
        return _야후가_준곳("expense_ratio", "etf_info", 표, 있던) | _국내ETF들(표)
    if 칸 == "etf_info":
        # 야후 열쇠가 쉬는 동안에는 국내 ETF(네이버)만 — 안 그러면 앞의 해외 ETF 가 차례마다 뽑혀 국내 것이 뒤에서 기다린다
        return set(df.index) - _국내ETF들(표) if yahoo_crumb.쉬는중인가() else set()
    if 칸 == "us_px":
        # 종목별 야후 줄(주요 종목)이 RSI 와 베타를 둘 다 주면 1년 시세를 따로 묻지 않는다(그 줄이 52주 고저·수익률도 준다)
        if not {"rsi", "beta"} <= set(df.columns):
            return set()
        찬것 = df["rsi"].notna() & df["beta"].notna()
        return {s for s in df.index[찬것] if s not in 있던}
    if 칸 in ("kr_px", "kr_fin"):
        # 거래소를 모르는 종목은 야후 이름을 못 짓는다. 우선주의 재무는 보통주 줄에서 온다(table)
        거래소 = df["exchange"].to_dict() if "exchange" in df.columns else {}
        return {c for c in df.index if 거래소.get(c) not in sources.야후꼬리
                or (칸 == "kr_fin" and 보통주(c) in df.index)}
    return set()


def _목록_받기(칸: str, 표: 스크리닝표) -> dict[str, dict]:
    """야후의 분류별 목록에서 우리 표에 있는 종목만 → {종목: 줄}. 목록에 없는 종목은 '값이 없다' 가 아니다 — 묶음으로 따로 묻는다"""
    받음 = getattr(sources, _목록으로[칸])()
    _목록때[칸] = time.time() + (목록_쉼 if not 받음 or isinstance(받음, sources.덜받음) else 목록_간격)
    있는 = set(표.df.index)
    return {s: 줄 for s, 줄 in 받음.items() if s in 있는}


def _돌아가며_받기(칸: str, 빈것만: bool = False) -> dict | None:
    """표에서 시가총액 큰 것부터, 받은 지 오래된 것 몇 곳씩 → 이번에 받은 줄만. 물었는데 안 온 종목은 있던 값 그대로 때만 새로 적는다.
    빈것만 — 묵은 것은 두고, 한 번도 안 물었거나 옛 받는 법으로 받은 것만"""
    시장, 한번, 수명 = 돌아가며[칸]
    한번, 수명 = globals()[한번], globals()[수명]
    표 = _표.get(시장)
    if 표 is None or not len(표):
        return None
    있던표 = _원천.get(칸)
    있던, 판들 = ({} if 있던표 is None or k not in 있던표.columns else 있던표[k].to_dict() for k in ("at", "v"))
    지금, 판 = time.time(), _줄판들.get(칸)
    판칸 = {} if 판 is None else {"v": 판}          # 판도 남긴다 — 안 남기면 옛 판 줄로 남아 맨 앞에 다시 뽑힌다(멈춤)

    def 받을까(c: str) -> bool:
        # 받은 지 오래된 것 — 또는 옛 받는 법으로 받은 줄(판이 다르다: 네이버 연간 실적이 없는 줄)
        return (c not in 있던 or (판 is not None and 판들.get(c) != 판)
                or (not 빈것만 and 지금 - float(있던[c] or 0) > 수명))
    받을것 = [c for c in 표.df.index if 받을까(c)]
    # 전 종목이 차기 전의 표(_목록전_표)로는 안 받는다 — 나중에 든 종목이 다음 목록(열아홉 시간 뒤)까지 빈다. 몇 곳 안 남았으면 묶음으로
    # 묻는 것이 빠르지만, 야후가 열쇠를 안 주는 동안에는 목록(날마다 드는 종목이 다르다)으로만 찬다
    if (칸 in _목록으로 and (len(받을것) > 한번 or (받을것 and yahoo_crumb.쉬는중인가())) and 시장 not in _목록전_표 and 지금 >= _목록때.get(칸, 0.0)
            and (목록것 := _목록_받기(칸, 표))):
        _쌓임.setdefault(칸, [0, 0.0])[0] += len(목록것)
        return {"at": 지금, "rows": {c: {**줄, **판칸} for c, 줄 in 목록것.items()}}
    안물음 = _안물을것(칸, 표, 있던)
    고를 = [c for c in 받을것 if c not in 안물음][:한번]
    if not 고를:
        return None
    받음 = _종목들_받기(칸, 고를, 표)
    if not 받음:
        return None
    # 물었는데 안 온 종목도 받은 때를 남긴다(있던 값은 둔다) — 안 남기면 그 종목은 늘 '오래된 것' 이라 차례마다
    # 맨 앞에 다시 뽑힌다. 그런 종목(네이버·야후가 모르는 종목)이 한 번에 묻는 수만큼 쌓이면 돌아가며 받기가 멈춘다.
    # 묻다가 막혔으면(덜받음) 남기지 않는다 — 못 물어본 종목이 '자료 없음' 으로 보이고 하루씩 뒤로 밀린다
    못받음 = [] if isinstance(받음, sources.덜받음) else [c for c in 고를 if c not in 받음]
    옛줄 = ({} if 있던표 is None else
           {c: {k: v for k, v in 줄.items() if v is not None and v == v}
            for c, 줄 in 있던표.loc[있던표.index.isin(못받음)].to_dict("index").items()})
    _쌓임.setdefault(칸, [0, 0.0])[0] += len(받음)
    return {"at": 지금, "rows": {**{c: {**옛줄.get(c, {}), "at": 지금 - 수명 + _다시묻기.get(칸, 수명), **판칸} for c in 못받음},
                               **{c: {**줄, **판칸} for c, 줄 in 받음.items()}}}


def _네이버_잇기(새: dict | None) -> dict | None:
    """네이버 해외 목록은 72쪽이라 어느 쪽부터 못 받을 수 있다 — 이번에 안 온 종목은 지난번 것을 그대로 둔다(안 그러면 그
    종목들이 다음에 받을 때까지 영문 이름과 옛 주식 수로 돌아간다)"""
    if not 새:
        return 새
    옛 = _원천.get("us_nv")
    있던 = {k: 옛[k].dropna().to_dict() if 옛 is not None else {} for k in _네이버칸}
    return {**새, "rows": {**(_원천.get("us_ko") or {}), **새["rows"]},
            **{k: {**있던[k], **(새.get(k) or {})} for k in _네이버칸}}


def _받기(칸: str, 빈것만: bool = False) -> dict | None:
    if 칸 == "kr_krx":
        return sources.국내_KRX()
    if 칸 == "kr_git":
        return sources.국내_GitHub()
    if 칸 in 돌아가며:
        return _돌아가며_받기(칸, 빈것만)
    if 칸 == "kr_dart":
        표 = _표.get("KR")
        return sources.국내_DART(list(표.df.index)) if 표 is not None else None
    if 칸 == "us_sec":
        return sources.미국_SEC()
    if 칸 == "us_ko":
        return _네이버_잇기(sources.미국_한글이름())
    if 칸 == "us_fx":
        return sources.환율들()
    return None


def _남기기(칸: str, 값: dict) -> None:
    """돌아가며 받는 원천은 조금씩 쌓이니 가끔만 남긴다 — 받을 때마다 수천 곳을 통째로 DB 에 쓰지 않게"""
    열쇠 = 원천들[칸][0]
    if 칸 in 돌아가며:
        지금 = time.time()
        쌓임 = _쌓임.setdefault(칸, [0, 0.0])
        if 쌓임[0] < _남길수 and 지금 - 쌓임[1] < _남길때:
            return
        쌓임[:] = [0, 지금]
        if (표 := _원천.get(칸)) is not None:
            store.남기기(열쇠, {"at": 값.get("at") or 지금, **store.칸별로(표)})
        return
    store.남기기(열쇠, 값)


def _일_맡기기(칸: str, 빈것만: bool = False) -> None:
    with _상태잠금:
        if 칸 in _도는일:
            return
        _도는일.add(칸)
        _시도때[칸] = time.time()

    def 일():
        try:
            from app.core import memory
            if not memory.has_headroom(f"스크리닝 원천({칸})", 더쓸mb=_원천_더쓸.get(칸, 15)):
                return
            값 = _받기(칸, 빈것만)
            if 값:
                _넣기(칸, 값, float(값.get("at") or time.time()))
                _남기기(칸, 값)
        except Exception as e:
            log.warning("스크리닝 원천 %s 실패: %s", 칸, type(e).__name__)
        finally:
            _도는일.discard(칸)

    try:
        _원천일꾼.submit(일)
    except Exception:
        _도는일.discard(칸)


def 원천_돌리기(빈것만: bool = False) -> None:
    """스케줄러가 1분마다 — 사람이 스크리닝을 안 열어도 원천(국내 연간 실적·1년 시세·SEC …)이 돌아가며 찬다.
    예전엔 스크리닝·관심종목을 열 때만 돌아, 서버가 깨어 있어도 국내 연간 실적이 몇 시간째 그대로였다(사용자:
    "국내주식 스크리닝에 안나오는 지표가 있어").

    표도 여기서 짓는다 — 없으면 곧바로(DB 에 남긴 원천을 읽고 지은 뒤 원천을 맡긴다), 있으면 새로 온 것이 있을 때
    미리짓기_간격에 한 번. 예전엔 있는 표는 누가 열 때만 새로 지어, 새벽 배포 뒤 아침에 처음 연 사람이 두 시간 전의 덜 찬
    표를 봤다(운영: 해외 4,478종목에 킴벌리클라크 PBR 41.56 — 3분 뒤에 다시 지은 표는 5,858종목에 11.51). 새로 든 종목의
    재무도 표가 새로 서야 물을 수 있다(표의 종목으로 묻는다).

    빈것만 — 아무도 앱을 안 쓰는 동안: 원천에서 **한 번도 못 받은 종목**만 마저 받는다. 묵은 값을 새로 받는 것은 사람이 쓸
    때 하니, 다 채우면 저절로 조용해진다"""
    if not 원천_받기:
        return
    from app.core import memory
    for 시장 in ("KR", "US", "ETF"):
        표 = _표.get(시장)
        if 표 is not None and not _그사이_왔나(시장, 표):
            _원천_챙기기(시장, 빈것만)
        elif (표 is not None or 시장 != "ETF") and memory.has_headroom(f"스크리닝 표({시장}) 미리 짓기", 더쓸mb=표_더쓸):
            # 기다리는 사람이 없다 — 메모리가 빠듯하면 사람이 열 때 짓는다. ETF 표는 누가 ETF 탭을 연 뒤에만 짓는다
            _뒤에서_새로(시장, 빈것만)


_DART_알림 = [False]


def _DART_키없음_알리기() -> None:
    """DART 키가 없으면 국내 재무(DART)를 아예 안 묻는다 — 예전엔 말없이 건너뛰어 관리자 화면(바깥 원천)에도 안
    보였다(사용자: "국내주식 스크리닝은 안나오는 지표가 너무 많아"). 프로세스마다 한 번만 남긴다"""
    if _DART_알림[0]:
        return
    _DART_알림[0] = True
    from app.core import health
    health.record_fail(sources.이름_DART, "DART_API_KEY 가 없어 묻지 않음 — Render 환경변수에 OpenDART 인증키"
                                        "(opendart.fss.or.kr, 무료)를 넣으면 켜진다. 그동안 국내 매출·이익은 네이버 연간 실적으로 채운다")


def _원천_챙기기(시장: str, 빈것만: bool = False) -> None:
    """그 시장의 원천 중 묵은 것을 뒤에서 새로 받게 맡긴다(한 번에 하나씩 차례로). 빈것만 — 통째로 받는 원천은 못 받은
    것(옛 받는 법으로 받은 것은 때가 0 이다)만, 돌아가며 받는 원천은 못 받은 종목만"""
    if not 원천_받기:
        return
    from app.core.config import settings
    지금 = time.time()
    for 칸, (_열쇠, 간격, 쉼, 그시장) in 원천들.items():
        if 그시장 != 시장 or (빈것만 and 칸 not in 돌아가며 and _원천때.get(칸)):
            continue
        if 칸 == "kr_dart" and not settings.DART_API_KEY:
            _DART_키없음_알리기()
            continue
        if 칸 == "us_fh" and not settings.FINNHUB_API_KEY:
            continue
        if 칸 in _표가_필요 and _표.get(그시장) is None:
            continue
        if 칸 == "kr_krx" and sources.KRX_로그인막힘[0] and not settings.KRX_ID:
            쉼 = max(쉼, KRX_로그인_쉼)
        if 지금 - _원천때.get(칸, 0.0) < 간격 or 지금 - _시도때.get(칸, 0.0) < 쉼:
            continue
        _일_맡기기(칸, 빈것만)


# ── 표 ──────────────────────────────────────────────────────
def _잠금(시장: str) -> threading.Lock:
    with _상태잠금:
        return _짓기잠금.setdefault(시장, threading.Lock())


def _풍부(시장: str, 새로: bool = True) -> tuple[list, tuple]:
    from app.services.market.yf_service import yf_service
    풍부 = yf_service.스크리닝_전체(시장, 새로)
    return 풍부, (yf_service.스크리닝_찍은때(시장), len(풍부), _원천판[0])


def _원주_줄들(기초: list[dict]) -> dict:
    """미국 표가 쓰는 국내 원주 줄 — SEC 연간 공시가 아직 없는 국내 회사 ADR(SK하이닉스 SKHY → 000660). 국내 표가
    아직 없으면(서버가 막 떴다) 그 회사의 줄만 짓는다 — 0.15 CPU 서버라 전 종목을 짓지는 않는다. 예전엔 누가 국내 종목을
    볼 때까지 비워 둬서, 배포한 뒤 한동안 SK하이닉스 ADR 의 성장률이 비고 배당이 야후의 0.02%(원화 배당 ÷ 달러 시세)였다"""
    국내 = _표.get("KR")
    if 국내 is None:
        있는 = {r.get("symbol") for r in 기초}
        if not (코드들 := {코드 for adr, (코드, _비율) in 국내_ADR.items() if adr in 있는}):
            return {}

        def 그회사만(줄들: list[dict]) -> list[dict]:
            return [r for r in 줄들 if str(r.get("symbol") or "").split(".")[0] in 코드들]
        국내 = 만들기("KR", 그회사만(기초줄("KR")), 그회사만(_풍부("KR", 새로=False)[0]), _원천_모음())
    return {adr: 줄 for adr, (코드, _비율) in 국내_ADR.items() if (줄 := 국내.한줄(코드))}


def _전종목_왔나() -> bool:
    from app.services.market.ranking_service import 전종목_채움
    return 전종목_채움()


def _이제_찼나(시장: str) -> bool:
    """전 종목 목록이 오기 전에 지은 표인데 그사이 목록이 왔나 — 다시 지으면 전 종목이 선다"""
    return 시장 in _목록전_표 and _전종목_왔나()


def _짓기(시장: str, 풍부: list, 판: tuple) -> 스크리닝표:
    원천 = _원천_모음()
    if 시장 in ("US", "ETF"):
        # 서버가 막 떴으면 지난 프로세스가 채워 둔 전 종목 표부터 깐다(프로세스당 한 번) — 안 그러면 처음 연 사람은 몇백
        # 종목짜리 표를 본다
        from app.services.market.ranking_service import 해외_전종목_깔기
        해외_전종목_깔기()
    # 기초 줄을 읽기 **전에** 본다 — 짓는 사이에 목록이 오면 한 번 더 짓는다
    목록전 = 시장 in ("US", "ETF") and not _전종목_왔나()
    기초 = 기초줄(시장)
    if 시장 == "US":
        from app.services.listings.ticker_service import get_us_db
        from app.services.market.ranking_service import 나스닥_주식수
        원천["kr_adr"] = _원주_줄들(기초)
        원천["us_shares"] = 나스닥_주식수()          # 해외 회사 시가총액의 닻(table._시총_달러로)
        # 상장 명단 전체 — 기초 줄은 뜬 뒤 차례로 차므로 형제 주식(유홀 B)의 줄이 아직 없을 수 있다(table._주식수_맞추기)
        원천["us_names"] = {t["s"]: t.get("n") for t in get_us_db() if t.get("s")}
    새것 = 만들기(시장, 기초, 풍부, 원천)
    _표[시장], _표판[시장] = 새것, 판
    (_목록전_표.add if 목록전 else _목록전_표.discard)(시장)
    if 시장 == "US":
        _시총바꿈_남기기(새것)
    return 새것


이름_시총 = "스크리닝 · 해외 회사 시가총액(나라 돈 → 달러)"
이름_주식수 = "스크리닝 · 해외 종목 주식 수(나스닥 ↔ 네이버)"


def _시총바꿈_남기기(표: 스크리닝표) -> None:
    """관리자 화면(바깥 원천)에 어느 해외 종목의 시가총액을 고쳤는지 — 야후가 어느 회사를 그 나라 돈으로 주는지, 나스닥이
    어느 회사의 주식 수를 옛것으로 주는지는 운영에서만 보인다(검사 환경은 바깥에 못 나간다)"""
    from app.core import health
    수바꿈 = {s: 까닭 for s, 까닭 in 표.시총바꿈.items() if 까닭 in (주식수_고침, 주식수_채움)}
    바꿈 = {s: 까닭 for s, 까닭 in 표.시총바꿈.items() if s not in 수바꿈}
    글 = " · ".join(f"{s}({까닭})" for s, 까닭 in list(바꿈.items())[:12])
    health.record_ok(이름_시총, None, f"{len(바꿈)}곳 고침 — {글}" + (" …" if len(바꿈) > 12 else "")
                     if 바꿈 else "고친 곳 없음(모두 달러로 옴)")
    if 수바꿈:
        고침 = 표.df["market_cap"].reindex([s for s, 까닭 in 수바꿈.items() if 까닭 == 주식수_고침])
        글 = " · ".join(고침.sort_values(ascending=False).index[:12])
        health.record_ok(이름_주식수, None, f"{len(고침)}곳을 네이버 주식 수로 고침 — {글}" + (" …" if len(고침) > 12 else "")
                         + f" · 나스닥이 안 적은 {len(수바꿈) - len(고침)}곳은 네이버 것으로 채움")


def 해외시총_주식수() -> dict[str, float]:
    """미국 표가 시가총액을 바로잡은 종목 → 주식 수(바로잡은 시가총액 ÷ 시세 — 비운 곳은 0). 대시보드 해외 순위가 지금
    시세에 곱해 같은 값을 쓴다. 표가 없으면 빈 것"""
    표 = _표.get("US")
    if 표 is None or not 표.시총바꿈 or "market_cap" not in 표.df.columns:
        return {}
    줄들 = 표.df.loc[표.df.index.intersection(list(표.시총바꿈)), ["market_cap", "price"]].astype(float)
    줄들 = 줄들[줄들["price"] > 0]
    return (줄들["market_cap"].where(줄들["market_cap"] > 0, 0.0) / 줄들["price"]).to_dict()


def _뒤에서_새로(시장: str, 빈것만: bool = False) -> None:
    """그 시장의 표를 뒤에서 새로 짓고, 지은 표로 원천을 맡긴다. 빈것만 — 아무도 앱을 안 쓰는 동안(원천_돌리기): 종목별
    야후 줄은 있는 것으로 짓고 원천은 못 받은 것만"""
    with _상태잠금:
        if 시장 in _새로만드는중:
            return
        _새로만드는중.add(시장)

    def 일():
        try:
            # 표() 를 안 거치고 맡겨진 때(한종목 — 관심종목·종목 상세·퀀트)도 DB 에 남긴 원천으로 짓는다. 예전엔
            # 서버가 막 뜬 뒤 관심종목이 먼저 물으면 SEC·KRX 없이 지어, 스크리닝을 누가 열 때까지 PER·EPS 가 비었다
            _원천_불러오기()
            풍부, 판 = _풍부(시장, not 빈것만)
            with _잠금(시장):
                _짓기(시장, 풍부, 판)
        except Exception as e:
            log.warning("스크리닝 %s 표 새로 만들기 실패: %s", 시장, type(e).__name__)
        finally:
            _새로만드는중.discard(시장)
        # 표가 생겼으니 표의 종목으로 묻는 원천(1년 시세·예상 PER)과 묵은 원천을 맡긴다 — 스크리닝 화면을 아무도
        # 안 열어도 돌아가며 받기가 멈추지 않게
        try:
            _원천_챙기기(시장, 빈것만)
        except Exception as e:
            log.warning("스크리닝 %s 원천 맡기기 실패: %s", 시장, type(e).__name__)

    try:
        _표일꾼.submit(일)
    except Exception:
        _새로만드는중.discard(시장)


def 표(시장: str) -> 스크리닝표:
    """그 시장의 표.

    · 있으면 그 표로 곧바로 답한다. 종목별 야후 줄이나 원천이 새로 왔거나(판이 바뀌었다) 오래됐으면
      (표_수명 — 기초 줄의 시세가 바뀐다) 뒤에서 새로 만든다 — 7천 줄을 합치는 데 0.15 CPU 로 몇 초다
    · 기초 줄 없이 야후 줄만으로 만든 표(ETF, 또는 종목 목록을 아직 못 읽었을 때)는 몇백 줄이라 판이
      바뀌면 그 자리에서 — 시장을 처음 받는 동안 받은 줄부터 곧바로 보여야 한다(화면이 3초마다 묻는다)
    · 없으면(서버가 막 뜬 뒤 첫 요청) 그 자리에서 만든다
    · 묵은 원천은 표를 꺼낸 뒤에 맡긴다 — 서버가 막 떠 표가 없을 때 먼저 맡기면 표의 종목으로 묻는
      원천(국내 예상 PER·재무)이 빈손으로 끝난다"""
    _원천_불러오기()
    try:
        return _표_꺼내기(시장)
    finally:
        _원천_챙기기(시장)


#: 시장 → 연간 재무 원천(전 종목 일괄) — 종목 상세 재무제표도 같은 숫자를 쓴다
_재무원천 = {"US": (("us_sec", "SEC"), ("us_fin", "야후")), "KR": (("kr_dart", "DART"), ("kr_naver", "네이버"))}


def 재무_원천줄(시장: str, 종목: str) -> dict | None:
    """그 종목의 연간 재무 원천 한 줄(미국 SEC → 야후 연간 재무 · 국내 DART → 네이버 연간 실적) → {칸: 숫자, '_출처': 원천
    이름}. 해마다의 값은 'rev@2025' 꼴이고, '_끝해' 는 그해(순이익·현금흐름 따위 해 없는 칸이 그해 것이다 — 그 종목에 그해
    매출이 없어도. 네이버·야후는 종목마다 제 마지막 해). 종목 상세 재무제표가 종목별 원천(야후·FMP·DART 단일)을 못 받았을 때
    스크리닝과 같은 숫자로 채운다. 없으면 None"""
    원들 = _재무원천.get(시장)
    if not 원들:
        return None
    _원천_불러오기()                         # 서버가 막 떠 스크리닝을 아무도 안 열었어도 DB 에 남긴 원천으로
    코드, 남은 = 종목.split(".")[0] if 시장 == "KR" else 종목, None
    for 칸, 출처 in 원들:
        df = _원천.get(칸)
        if df is None or 코드 not in df.index:
            continue
        원줄 = df.loc[코드]
        #: Real — 빈칸이 하나도 없는 정수 칸은 numpy 정수로 와서 int 가 아니다(예전엔 그 칸이 통째로 빠졌다)
        줄 = {k: float(v) for k, v in 원줄.items() if isinstance(v, Real) and math.isfinite(v)}
        if isinstance(원줄.get("fin_fx"), str) and 원줄["fin_fx"]:
            줄["fin_fx"] = 원줄["fin_fx"]          # 달러로 바꾸기 전의 장부 돈(TSMC 'TWD')
        if 칸 in ("kr_naver", "us_fin"):
            # 네이버 줄은 지표(PER·52주)만 있고 연간 실적은 아직 없을 수 있다 — 그러면 재무가 아니다. 야후는 재무제표가 없는
            # 종목(펀드)
            if "fin_year" not in 줄:
                continue
            줄["_끝해"] = int(줄.pop("fin_year"))
        else:
            해들 = [int(c.split("@", 1)[1]) for c in df.columns if isinstance(c, str) and c.split("@", 1)[-1].isdigit()]
            if 해들:
                줄["_끝해"] = max(해들)
        줄["_출처"] = 출처
        if 칸 == "us_sec" and not 줄.keys() & {"revenue", "earnings"}:
            남은 = 줄                          # 자산·배당 따위만 있다 — 야후 것이 있으면 그것을(table._재무_잇기 와 같다)
            continue
        return 줄
    return 남은


def 달러환율(돈: str) -> float | None:
    """돈 1 = 몇 달러 — 스크리닝이 해외 회사의 재무를 바꾸려고 들고 있는 환율(반나절마다, DB 에 남는다). 모르면 None"""
    _원천_불러오기()
    df = _원천.get("us_fx")
    if df is None or "usd" not in df.columns or 돈 not in df.index:
        return None
    v = df.at[돈, "usd"]
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) and v > 0 else None


def 지금표(시장: str) -> 스크리닝표 | None:
    """지금 들고 있는 표 — 없어도 짓지 않는다(퀀트 분포가 다 찬 표로만 짓는다 — quant_percentile_service)"""
    return _표.get(시장)


def 표_짓게(시장: str) -> None:
    """그 시장의 표가 없으면 뒤에서 짓게 맡긴다(있거나 짓는 중이면 그냥 둔다). ETF 표는 누가 ETF 탭을 열 때만
    짓는다 — 그래서 ETF 의 퀀트 점수는 전 ETF 분포가 없어 순위 없이 점수 구간으로만 등급이 났다(운영: SPY·QQQ).
    ETF 의 퀀트 점수를 물은 것도 그 표를 지을 만한 까닭이다. 메모리가 빠듯하면 짓지 않는다"""
    if not 원천_받기 or 시장 in _표 or 시장 not in ("KR", "US", "ETF"):
        return
    from app.core import memory
    if memory.has_headroom(f"스크리닝 표({시장}) 짓기 — 퀀트 분포", 더쓸mb=표_더쓸):
        _뒤에서_새로(시장)


def 표가_있나(시장: str) -> bool:
    """그 시장의 표를 들고 있나 — 없으면 뒤에서 짓는 중이다(_찾을표·표 가 맡긴다)"""
    return 시장 in _표


def 표가_반쪽(시장: str) -> bool:
    """그 시장의 표가 기초 줄(전 종목 목록) 없이 지은 것인가 — 서버가 막 떠 목록을 아직 못 읽었을 때. 곧 다시 짓는다.
    ETF 표는 늘 기초 줄이 없다(야후 줄만) — 반쪽이 아니다"""
    표 = _표.get(시장)
    return 표 is not None and 시장 != "ETF" and not 표.기초수


def 지금_표인가(시장: str, 표: 스크리닝표) -> bool:
    """이 표가 지금의 표이고 뒤에서 새로 만드는 중도 아닌가 — 아니면 이 표로 낸 답은 곧 낡는다(라우트가 안 남긴다)"""
    return _표.get(시장) is 표 and 시장 not in _새로만드는중


def _묵었나(시장: str, 표: 스크리닝표) -> bool:
    """한 종목을 찾을 표(_찾을표)가 낡았나 — 원천이 새로 왔거나(원천판), 전 종목 목록이 이제 왔거나, 오래됐다(표_수명)"""
    판 = _표판.get(시장)
    return ((판 is not None and 판[2] != _원천판[0]) or _이제_찼나(시장)
            or time.time() - 표.만든때 > 표_수명)


def _그사이_왔나(시장: str, 표: 스크리닝표) -> bool:
    """스크리닝을 아무도 안 여는 동안 — 표를 지은 뒤 원천이나 해외 목록에 새로 온 것이 있나(미리짓기_간격에 한 번만 본다)"""
    if time.time() - 표.만든때 < 미리짓기_간격:
        return False
    판 = _표판.get(시장)
    return 판 is None or 판[2] != _원천판[0] or _이제_찼나(시장)


def _찾을표(시장: str) -> 스크리닝표 | None:
    """한 종목을 찾을 표. 표가 아직 없으면 그 자리에서 만들지 않는다(퀀트 요청을 붙잡지 않게) — 뒤에서 만들게 맡기고 None.
    표가 낡았으면 있던 표로 곧바로 답하고 뒤에서 새로 — 스크리닝 화면을 아무도 안 열어도 관심종목·종목 상세가
    새로 온 원천(SEC·KRX…)을 보게"""
    if 시장 not in ("KR", "US", "ETF"):
        return None
    있음 = _표.get(시장)
    if (있음 is None or _묵었나(시장, 있음)) and 원천_받기:
        _뒤에서_새로(시장)
    return 있음


def 한종목(시장: str, 종목: str) -> dict | None:
    """그 종목의 표 한 줄(원천을 합친 값 + 전년 대비 성장률) — 퀀트가 비는 품질·성장 지표를 여기서 채운다"""
    표 = _찾을표(시장)
    return None if 표 is None else 표.한줄(종목.split(".")[0] if 시장 == "KR" else 종목)


def 보일종목(시장: str, 종목: str) -> dict | None:
    """그 종목의 줄을 스크리닝 화면에 보이는 꼴로(0 이하인 배수는 빼고, 빈 칸의 까닭 why 를 붙여) — 관심종목 표가 쓴다"""
    표 = _찾을표(시장)
    return None if 표 is None else 표.보일줄(종목.split(".")[0] if 시장 == "KR" else 종목)


def _표_꺼내기(시장: str) -> 스크리닝표:
    풍부, 판 = _풍부(시장)
    있음 = _표.get(시장)
    if 있음 is not None and (있음.기초수 or _표판.get(시장) == 판):
        수명 = 표_수명 if 있음.기초수 else min(표_수명, 기초없는표_수명)
        if _표판.get(시장) != 판 or _이제_찼나(시장) or time.time() - 있음.만든때 > 수명:
            _뒤에서_새로(시장)
        return 있음
    with _잠금(시장):
        if (있음 := _표.get(시장)) is not None and (있음.기초수 or _표판.get(시장) == 판):
            return 있음
        return _짓기(시장, 풍부, 판)
