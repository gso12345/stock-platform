"""검사 사이에 남는 것을 치운다.

캐시는 한 프로세스에 하나뿐이라 검사끼리 그대로 물려받는다. 대개는
검사 파일마다 자기가 쓴 열쇠를 지워서 넘어갔는데, '빈손 표시'
(`{열쇠}:miss`) 가 생기면서 그 방식이 무너졌다.

빈손 표시는 원래 열쇠와 이름이 다르다. 그래서 `cache.delete("fund:005930")`
로 치운 검사도 `fund:005930:miss` 는 그대로 남긴다. 다음 검사는 조회가
곧장 빈손으로 돌아오는 것을 보고 엉뚱한 데서 원인을 찾게 된다 —
단독으로 돌리면 통과하고 전체로 돌리면 깨진다.

그래서 여기서 한 번에 치운다. 검사 파일마다 열쇠 이름을 외우게 하는
것보다 낫다.
"""
import os

# 시험 4,500개를 한 프로세스에서 이어 돌리면 메모리가 운영 한도(512MB)의 75%를 넘는다. 그러면 '여유가 없으면 무거운 일을
# 건너뛴다'(core/memory.has_headroom)가 켜져, 그 뒤 시험들이 보려는 받기를 건너뛴다(차례가 바뀐 날 GitHub 에서만 깨졌다).
# 시험 프로세스의 크기는 운영 서버와 상관없으니 한도를 넉넉히 둔다. 앱을 들이기 전에 정해야 한다
os.environ["MEMORY_LIMIT_MB"] = "16384"

import pytest
from community_lab import _빈DB, 마당DB, 마당, 왕복  # noqa: F401 — 커뮤니티를 눌러 보는 시험들이 받아 쓰는 준비물
from helpers import 한몸

#: 아래 두 가지는 monkeypatch 를 빌리지 않고 직접 바꾸고 되돌린다. 모든
#: 검사에 붙는(autouse) 것이 monkeypatch 를 받으면, monkeypatch 가 검사의
#: 다른 준비물보다 먼저 서고 나중에 치워진다 — 그러면 검사가 가짜로 바꿔 둔
#: 함수가 다른 준비물의 뒷정리 때까지 살아 있어 엉뚱한 데서 터진다
#: (test_account_withdraw 의 '중간에 터짐' 이 뒷정리의 회원 지우기에서 터졌다).


@pytest.fixture(autouse=True)
def _해외순위_사진_끄기():
    """해외 순위 사진(DB 에 남기는 마지막 순위)과 나스닥 전종목 받기를 검사에서는 끈다.

    켜 두면 순위를 만드는 검사마다 가짜 종목(T0, T1 …)으로 만든 순위를
    검사용 DB 파일(stockplatform.db)에 써 두고, 다음 검사(다음 실행까지)가
    그것을 캐시에 깐다 — 단독으로는 통과하고 전체로 돌리면 깨진다.
    사진을 보는 검사(test_us_ranking_recovery)는 임시 DB 로 직접 켠다."""
    try:
        rs = 한몸("app.services.market.ranking_service")
    except Exception:
        yield
        return
    import time
    이름들 = ("_사진_불러옴", "_순위사진_남기기", "_주식수", "_주식수_불러옴",
             "_나스닥_장", "_나스닥_줄수", "_나스닥_시도때", "_나스닥_실패수", "_한바퀴", "_국내사진", "_국내사진_남기기",
             "_전종목_읽음", "_전종목_남기기", "_이어갈곳", "_확인한것", "_안온수")
    원래 = {k: getattr(rs, k) for k in 이름들}
    rs._사진_불러옴 = True
    rs._순위사진_남기기 = lambda 모두: None
    # 국내 순위 사진도(test_ranking_accuracy 가 임시 DB 로 직접 켠다)
    rs._국내사진 = {**원래["_국내사진"], "불러옴": True}
    rs._국내사진_남기기 = lambda 모두, 기준: None
    # 나스닥 전종목 목록도 — 순위표를 쌓는 검사마다 나스닥에 묻지 않게
    # (바깥에 나갈 수 있는 곳에서 돌리면 2MB 를 받아 공용 DB 에 쓴다)
    rs._주식수, rs._주식수_불러옴, rs._나스닥_시도때 = {}, True, time.time()
    rs._나스닥_장, rs._나스닥_줄수, rs._나스닥_실패수, rs._한바퀴 = None, 0, 0, False
    # 전 종목 표도(test_us_ranking_recovery 가 임시 DB 로 직접 켠다)
    rs._전종목_읽음, rs._전종목_남기기, rs._이어갈곳 = True, lambda rows: False, 0
    rs._확인한것, rs._안온수 = set(), {}
    yield
    for k, v in 원래.items():
        setattr(rs, k, v)


@pytest.fixture(autouse=True)
def _야후_쉼_풀기():
    """야후 시세 길의 '쉬는 중' 표시를 검사마다 새로 시작한다.

    한 검사에서 인증 배치나 spark 가 막혀(이 환경은 바깥으로 못 나간다)
    몇 분 쉬기로 하면, 그 뒤 검사들이 가짜로 바꿔 둔 길까지 건너뛴다."""
    def 풀기():
        try:
            pf = 한몸("app.services.market.price_fetcher")
            pf._인증_막힌때 = 0.0
            pf._맨몸_막힌때 = 0.0
            pf._spark_막힌때 = 0.0
            pf._spark_판 = "v7"
            # 열쇠(crumb)도 — DB 에는 안 남긴다(검사용 DB 에 가짜 열쇠가 남으면 다음 검사가 그것을 쓴다)
            from app.services.market import yahoo_crumb as 야후열쇠
            야후열쇠.다시()
            야후열쇠.DB씀 = False
        except Exception:
            pass
    풀기()
    yield
    풀기()


@pytest.fixture(autouse=True)
def _빈손표시_치우기():
    """검사 하나가 끝날 때마다 빈손 표시와 '받는 중' 자국을 지운다."""
    yield
    try:
        from app.core import fetchcache
        from app.core.cache import cache

        fetchcache.잊기()                     # 받는 중 표시
        for 항목 in cache.keys_with_ttl():
            열쇠 = 항목.get("key") if isinstance(항목, dict) else 항목
            if isinstance(열쇠, str) and 열쇠.endswith(":miss"):
                cache.delete(열쇠)
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _요청제한_비우기():
    """요청 제한(slowapi)·종목 바깥 조회 예산·알림 시세 쉼을 검사마다 새로 시작한다.

    제한을 '길' 단위로 세고(key_style=endpoint) 한 사람 전체 상한(분당 600번)을 두면서, 검사들이 같은 손님
    주소(testclient)로 1분 안에 수천 번 부르는 것이 그대로 한 사람 몫으로 쌓인다 — 앞 검사가 쓴 몫 때문에 뒤
    검사가 429 를 받는다(단독으로는 통과하고 전체로 돌리면 깨진다). 바깥 조회 예산(core/external_budget)도 같다.

    종목이 상장됐나 확인(ticker_service.상장_확인)은 끈다 — 검사용 가짜 종목(QZA·FCST1 …)은 목록에 없어, 켜 두면
    바깥 조회를 건너뛰어 검사가 보려는 길이 안 돈다. 상장 확인을 보는 검사는 직접 켠다."""
    _제한_비우기()
    T = None
    try:
        T = 한몸("app.services.listings.ticker_service")
        원래 = T.상장_확인
        T.상장_확인 = False
    except Exception:
        T = None
    yield
    _제한_비우기()
    if T is not None:
        T.상장_확인 = 원래


def _제한_비우기() -> None:
    import sys
    try:
        from slowapi import Limiter
    except Exception:
        return
    for 이름, 모듈 in sys.modules.copy().items():     # 뒤 스레드가 모듈을 읽어 들이는 중일 수 있다 — copy 는 한 번에 베낀다
        if not (이름 == "app" or 이름.startswith("app.")):
            continue
        제한 = getattr(모듈, "limiter", None)
        if isinstance(제한, Limiter):
            try:
                제한.reset()
            except Exception:
                pass
    for 비우기 in (_예산_비우기, _알림쉼_비우기):
        try:
            비우기()
        except Exception:
            pass


def _예산_비우기() -> None:
    from app.core import external_budget as 외부예산
    외부예산.비우기()


def _알림쉼_비우기() -> None:
    import sys
    S = sys.modules.get("app.services.scheduler")
    쉼 = getattr(S, "_알림시세_쉼", None) if S else None
    if 쉼 is not None:
        쉼.clear()


@pytest.fixture(autouse=True)
def _커뮤니티_비우기():
    """커뮤니티가 서버에 들고 있는 것(피드·댓글·사진, 조회수, 로그인한 사람)을 검사마다 새로 시작한다. 검사마다 빈 DB 를
    새로 만들어도 글 번호와 회원 번호는 1부터라, 앞 검사의 1번 글이 뒤 검사에 나온다. 뒤로 넘기는 일(알림 쌓기)도 끈다"""
    _커뮤니티_치우기()
    yield
    _커뮤니티_치우기()


def _커뮤니티_치우기() -> None:
    import sys
    for 이름, 일 in (("app.core.after_answer", "끄기"), ("app.core.community_cache", "비우기"),
                    ("app.api.routes.community.views", "비우기"), ("app.core.user_memory", "잊기")):
        모듈 = sys.modules.get(이름)
        if 모듈 is not None:
            getattr(모듈, 일)()


@pytest.fixture(autouse=True)
def _해외_한글이름_되돌리기():
    """미국 종목 한글 이름(ticker_service — 네이버 원천)을 검사마다 처음 것으로 되돌린다. 스크리닝 원천을 보는 검사가
    가짜 이름({"AAA": "에이"})을 넣으면(_넣기 → set_ko_names) 그 뒤 검사들이 그 이름을 보게 된다 — 단독으로는 통과하고
    전체로 돌리면 깨진다"""
    try:
        T = 한몸("app.services.listings.ticker_service")
    except Exception:
        yield
        return
    이름, 검색, 읽음 = T._ko_names, T._ko_검색, T._ko_읽음[0]
    yield
    if T._ko_names is not 이름:
        T._ko_names, T._ko_검색 = 이름, 검색
        T._ko_판[0] += 1                # 이름을 담아 둔 화면 캐시(투자 대가)가 되돌린 이름으로 다시 짓게
    T._ko_읽음[0] = 읽음


@pytest.fixture(autouse=True)
def _대가_야후분할_끄기():
    """투자 대가 분할 증거의 야후 묻기(야후분할)는 검사에서 하지 않는다 — 바깥에 나갈 수 있는 곳(CI)에서는 받기를
    부르는 검사마다 야후에 몇 십 번씩 묻는다. 묻는 일을 보는 검사는 가짜를 직접 넣는다"""
    try:
        G = 한몸("app.services.market.gurus")
    except Exception:
        yield
        return
    원래 = G.야후분할
    G.야후분할 = lambda *a, **k: None
    yield
    G.야후분할 = 원래


@pytest.fixture(autouse=True)
def _국내분기_받기_끄기():
    """국내 분기 재무(DART 일괄 → GitHub 가지의 종목별 파일)를 검사에서는 받지 않는다 — 국내 가치 위치를 부르는 검사마다
    바깥(raw.githubusercontent.com)에 나가, 나갈 수 있는 곳(CI)에서는 그날 올라간 자료로 답이 바뀐다. 받는 일을 보는
    검사(test_kr_quarterly)는 가짜 주소를 직접 넣는다"""
    from app.core.config import settings
    원래 = settings.KR_QUARTERLY_URL
    settings.KR_QUARTERLY_URL = ""
    yield
    settings.KR_QUARTERLY_URL = 원래


@pytest.fixture(autouse=True)
def _국내금리_새주소_끄기():
    """국내 금리 1순위(네이버 시장지표 API)를 검사에서는 묻지 않는다 — 바깥에 나갈 수 있는 곳(CI)에서는 그날의 진짜
    금리가 와서, 옛 원천·쉼표·고정값을 보는 검사가 그 길에 닿지 못한다. 새 주소를 보는 검사(test_kr_rates_naver_api)는
    진짜 함수를 따로 들고 있다가 직접 부른다"""
    try:
        M = 한몸("app.services.market.market_extras")
    except Exception:
        yield
        return
    원래 = M._fetch_kr_rates_네이버지표
    M._fetch_kr_rates_네이버지표 = lambda: ([], None)
    yield
    M._fetch_kr_rates_네이버지표 = 원래


@pytest.fixture(autouse=True)
def _야후재무_받기_끄기():
    """야후 재무 시계열·월별 종가(services/market/yahoo_financials)도 검사에서는 바깥에 묻지 않는다(= 못 받은 것).
    그 답을 보는 검사는 _받기 를 직접 가짜로 바꾼다"""
    try:
        from app.services.market import yahoo_financials as Y
    except Exception:
        yield
        return
    원래 = Y._받기

    def 막힘(*a, **k):
        raise OSError("검사에서는 야후에 묻지 않는다")
    Y._받기 = 막힘
    yield
    Y._받기 = 원래


@pytest.fixture(autouse=True)
def _스크리닝_원천_끄기():
    """스크리닝 원천(KRX·SEC·네이버·DART)은 검사에서 받지 않는다 — 바깥에 나가면 느리고, 받은 것이
    검사용 DB 에 남아 다음 검사의 표에 섞인다. 들고 있는 시장 표도 검사마다 버린다
    (원천을 보는 검사는 test_screening_all_stocks 이 가짜 원천으로 직접 켠다)."""
    try:
        from app.services.screening import service as S
    except Exception:
        yield
        return
    원래 = S.원천_받기
    S.원천_받기 = False
    S.비우기()
    yield
    S.원천_받기 = False
    _스크리닝_일꾼_비우기(S)
    S.원천_받기 = 원래
    S.비우기()


def _스크리닝_일꾼_비우기(S) -> None:
    """뒤에서 도는 표·원천 일을 끝까지 기다린다 — 표를 지은 뒤 원천을 맡기고(그 원천이 오면 표를 또 짓는다) 미국 표가
    국내 표를 맡기니(SK하이닉스 ADR) 한 번으로는 안 끝날 수 있다. 안 기다리면 다음 검사 중에 끝나 그 검사의 표·원천에 섞인다"""
    for _ in range(3):
        try:
            S._표일꾼.submit(lambda: None).result(timeout=10)
            S._원천일꾼.submit(lambda: None).result(timeout=10)
        except Exception:
            return
