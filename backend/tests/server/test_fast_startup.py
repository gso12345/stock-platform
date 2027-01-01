"""서버가 빨리 뜨게 — 사용자: "정보 불러오는 속도 너무 느려(콜드스타트가 있는 거 같아)".

Render 무료 서버는 15분 동안 아무도 안 오면 잠들고, 다음에 온 사람이 다시 뜨기를 기다린다. 뜨는 동안 하던 일을 셋으로
줄였다 — ① DB 에 300번 묻던 표 확인을 도장 하나로(app/db/schema_stamp.py) ② pandas·yfinance 따위는 처음 쓸 때
읽기(app/core/lazy_modules.py) ③ 길마다 두세 번 짓던 것을 한 번만(app/api/fast_include.py). 그리고 떠 있는 동안은 스스로
두드려 잠들지 않는다(app/services/keep_awake.py)."""
import ast
import asyncio
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from helpers import 한몸
from sqlalchemy import create_engine, text

import app.main as M
from app.core import activity
from app.core import lazy_modules as L
from app.db import schema_stamp as 도장
from app.services import keep_awake as 깨어있기

앱폴더 = Path(M.__file__).resolve().parent


class Test표_도장:
    def test_다_했으면_다음부터_건너뛴다(self):
        글 = 도장.새로(None, "가" * 32, [])
        assert 도장.맞나(글, "가" * 32)
        assert not 도장.맞나(글, "나" * 32), "코드가 바뀌었는데 건너뛰면 새 칸이 안 생긴다"

    @pytest.mark.parametrize("이상한글", [None, "", "망가짐", "가|나", "가|나|다|라|마"])
    def test_못_읽는_도장은_없는_것과_같다(self, 이상한글):
        assert not 도장.맞나(이상한글, "가")

    def test_못_한_것이_있으면_다음에_바로_다시_한다(self):
        """잠깐 끊겨 못 붙인 칸을 하루 동안 안 붙이면 그 화면이 통째로 안 된다."""
        글 = 도장.새로(None, "가", ["컬럼 추가 실패 users.x: 시간 초과"], 이제=1000)
        assert not 도장.맞나(글, "가", 이제=1001)

    def test_똑같은_것을_두_번_못_하면_하루_쉰다(self):
        """권한이 없는 인덱스 하나 때문에 뜰 때마다 처음부터 다 하지 않는다."""
        첫 = 도장.새로(None, "가", ["인덱스 생성 실패 a.b: 오류 (번호 1)"], 이제=1000)
        둘 = 도장.새로(첫, "가", ["인덱스 생성 실패 a.b: 오류 (번호 2)"], 이제=2000)
        assert 도장.맞나(둘, "가", 이제=2000 + 3600)
        assert not 도장.맞나(둘, "가", 이제=2000 + 도장._다시할때 + 1)
        다른것 = 도장.새로(첫, "가", ["컬럼 추가 실패 c.d: 오류"], 이제=2000)
        assert not 도장.맞나(다른것, "가", 이제=2001), "다른 것을 못 했으면 처음 못 한 것이다"

    def test_표_모양을_정하는_파일이_바뀌면_도장도_바뀐다(self, tmp_path, monkeypatch):
        가짜앱 = tmp_path / "app"
        (가짜앱 / "db").mkdir(parents=True)
        (가짜앱 / "models").mkdir()
        (가짜앱 / "models" / "a.py").write_text("표 = 1")
        (가짜앱 / "main.py").write_text("칸 = 1")
        monkeypatch.setattr(도장, "__file__", str(가짜앱 / "db" / "schema_stamp.py"))
        처음 = 도장.지금()
        assert 도장.지금() == 처음
        (가짜앱 / "models" / "a.py").write_text("표 = 2")
        둘 = 도장.지금()
        (가짜앱 / "main.py").write_text("칸 = 2")
        assert len({처음, 둘, 도장.지금()}) == 3

    def test_표는_모두_models_에_있다(self):
        """다른 곳에 표를 만들면 도장이 그 변화를 모른다 — 배포해도 표가 안 생긴다."""
        밖 = [str(f.relative_to(앱폴더)) for f in 앱폴더.rglob("*.py")
              if f.parent.name != "models" and re.search(r"^class \w+\(Base\)|^\s+__tablename__\s*=",
                                                         f.read_text(encoding="utf-8-sig"), re.M)]
        assert 밖 == []


@pytest.fixture
def 빈서버(tmp_path, monkeypatch):
    """새 DB 로 뜨는 서버. 뒤에서 도는 일은 끈다."""
    엔진 = create_engine(f"sqlite:///{tmp_path}/뜨기.db")
    monkeypatch.setattr(M, "engine", 엔진)
    monkeypatch.setattr(M, "start_background_tasks", lambda *a, **k: None)
    monkeypatch.setattr(M, "_뒤늦은_손질", lambda: 손질.append(1))
    from app.core import security
    monkeypatch.setattr(security, "SECRET_KEY", security.SECRET_KEY)
    monkeypatch.setattr(security, "키_출처", security.키_출처)
    손질: list = []
    준비 = []
    진짜 = M._표_준비

    def 세기():
        준비.append(1)
        return 진짜()
    monkeypatch.setattr(M, "_표_준비", 세기)

    def 뜨고_꺼지기():
        async def 한번():
            async with M.lifespan(M.app):
                return security.SECRET_KEY
        return asyncio.run(한번())
    yield 뜨고_꺼지기, 준비, 손질, 엔진
    엔진.dispose()


class Test뜨기:
    def test_두_번째부터는_표_준비를_건너뛴다(self, 빈서버):
        뜨기, 준비, 손질, 엔진 = 빈서버
        키1 = 뜨기()
        assert len(준비) == 1, "새 DB 에서는 표를 만들어야 한다"
        키2 = 뜨기()
        assert len(준비) == 1, "표 모양이 같은데 또 준비했다"
        assert 키1 == 키2 and 키1.startswith("sp-"), "서명 키가 바뀌면 모두 로그아웃된다"
        assert len(손질) == 2, "뒤늦은 손질은 뜰 때마다 한다"

    def test_표와_칸을_실제로_만든다(self, 빈서버):
        뜨기, 준비, 손질, 엔진 = 빈서버
        뜨기()
        with 엔진.connect() as c:
            assert c.execute(text("SELECT count(*) FROM users")).scalar() == 0
            assert c.execute(text("SELECT count(*) FROM ranking_snapshots")).scalar() == 0
            assert 도장.맞나(c.execute(text("SELECT value FROM system_settings WHERE key = :k"),
                                    {"k": 도장.칸}).scalar(), 도장.지금())

    def test_코드가_바뀌면_다시_준비한다(self, 빈서버, monkeypatch):
        뜨기, 준비, *_ = 빈서버
        뜨기()
        monkeypatch.setattr(도장, "지금", lambda: "새코드")
        뜨기()
        뜨기()
        assert len(준비) == 2

    def test_못_한_것이_있으면_다음에_다시(self, 빈서버, monkeypatch):
        뜨기, *_ = 빈서버
        부른 = []
        monkeypatch.setattr(M, "_표_준비", lambda: (부른.append(1), ["컬럼 추가 실패 users.x: 끊김"])[1])
        뜨기(), 뜨기(), 뜨기()
        assert len(부른) == 2, "처음 못 한 것은 다시 하고, 두 번 내리 같으면 쉰다"

    def test_DB_에_못_닿아도_뜬다(self, 빈서버, monkeypatch, tmp_path):
        뜨기, *_ = 빈서버
        monkeypatch.setattr(M, "engine", create_engine(f"sqlite:///{tmp_path}/없는폴더/x.db"))
        뜨기()

    def test_옛_자료_손질은_포트가_열린_뒤에(self):
        """뜰 때 하는 일(yield 앞)에 옛 자료 손질이 다시 들어오면 깨어날 때마다 그만큼 더 기다린다."""
        import inspect
        글 = inspect.getsource(M._표_준비)
        for 이름 in ("시작할때_검색문장_채우기()", "옛기록_옮기기()", "기본 포트폴리오"):
            assert 이름 not in 글
            assert 이름 in inspect.getsource(M._뒤늦은_손질)


class Test처음_쓸_때_읽기:
    def test_앱을_읽어도_큰_라이브러리는_안_읽는다(self):
        """하나만 다시 맨 바깥에서 import 해도 예전처럼 느려진다. 새 파이썬에서 본다."""
        나온 = subprocess.run(
            [sys.executable, "-c",
             "import sys, app.main\n"
             "print([x for x in ('numpy','pandas','yfinance','feedparser','bs4','lxml','FinanceDataReader') if x in sys.modules])"],
            capture_output=True, text=True, timeout=60)
        assert 나온.returncode == 0, 나온.stderr[-600:]
        assert 나온.stdout.strip().splitlines()[-1] == "[]"

    def test_yfinance_는_한_문으로만(self):
        """바로 import 하면 요청 시한(야후세션_시한_걸기)도 안 걸리고 저장소(야후저장소_준비)도 안 열리고 열쇠도 안 아낀 채 읽힌다.
        읽은 바로 뒤에 하는 그 일들(yf.읽은뒤 에 건 함수) 안에서만 바로 import 한다."""
        def 야후문들(뿌리):
            return [n for n in ast.walk(뿌리)
                    if any(x.split(".")[0] == "yfinance" for x in
                           ([a.name for a in n.names] if isinstance(n, ast.Import)
                            else [n.module or ""] if isinstance(n, ast.ImportFrom) else []))]
        나무들 = {f.relative_to(앱폴더).as_posix(): ast.parse(f.read_text(encoding="utf-8-sig")) for f in 앱폴더.rglob("*.py")}
        야후 = 나무들["services/market/yf_service/session.py"]
        읽은뒤 = {n.args[0].id for n in ast.walk(야후) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute) and n.func.attr == "읽은뒤"}
        assert 읽은뒤 == {"야후세션_시한_걸기", "야후저장소_준비", "야후열쇠_걸기"}
        허락 = {id(n) for 이름 in ("services/market/yf_service/session.py", "services/market/yahoo_crumb.py") for f in ast.walk(나무들[이름])
                if isinstance(f, ast.FunctionDef) and f.name in 읽은뒤 for n in 야후문들(f)}
        assert len(허락) == 5
        assert [f"{이름}:{n.lineno}" for 이름, 나무 in 나무들.items() for n in 야후문들(나무) if id(n) not in 허락] == []

    def test_여럿이_동시에_처음_써도_할_일은_한_번_쓰기_전에(self, monkeypatch, tmp_path):
        (tmp_path / "느린시험모듈.py").write_text("import time\ntime.sleep(0.2)\n값 = 1\n")
        monkeypatch.syspath_prepend(str(tmp_path))
        모듈, 한일, 본값 = L.느린모듈("느린시험모듈"), [], []

        def 할일():
            time.sleep(0.05)
            sys.modules["느린시험모듈"].값 = 2
            한일.append(모듈.값)               # 할 일이 그 모듈을 다시 불러도 끝없이 돌지 않는다
        모듈.읽은뒤(할일)
        try:
            들 = [threading.Thread(target=lambda: 본값.append(모듈.값)) for _ in range(8)]
            [t.start() for t in 들], [t.join(5) for t in 들]
            assert 본값 == [2] * 8, "할 일이 끝나기 전의 모듈을 내줬다"
            assert 한일 == [2]
            모듈.읽은뒤(lambda: 한일.append("뒤"))
            assert 한일 == [2, "뒤"], "이미 읽었으면 바로 한다"
        finally:
            sys.modules.pop("느린시험모듈", None)

    def test_바꿔_끼우면_진짜_모듈에_끼운다(self, monkeypatch):
        import feedparser
        진짜 = feedparser.parse
        with monkeypatch.context() as m:
            m.setattr(L.feedparser, "parse", lambda *a: "가짜")
            assert feedparser.parse("x") == "가짜" == L.feedparser.parse("x")
        assert feedparser.parse is 진짜 and L.feedparser.parse is 진짜


class Test길_붙이기:
    def test_표준_방법과_똑같다(self):
        """주소·차례·꼬리표·문서가 하나라도 다르면 안 된다."""
        from fastapi import APIRouter, FastAPI
        from fastapi.routing import APIRoute

        from app.api.routes import (
            admin,
            alerts,
            auth,
            backtest,
            clienterr,
            community,
            dashboard,
            dm,
            gurus,
            ipo,
            portfolio,
            push,
            screening,
            search,
            stocks,
            watchlist,
        )
        종목 = APIRouter(prefix="/stocks", tags=["종목"])
        for 조각 in (stocks.price, stocks.quant, stocks.metrics, stocks.news, stocks.analyst, stocks.flows, stocks.valuation):
            종목.include_router(조각.router)
        표준 = FastAPI(title=M.app.title, description=M.app.description, version=M.app.version)
        for r in (auth.router, search.router, dashboard.router, 종목, screening.router, backtest.router, watchlist.router,
                  portfolio.router, admin.router, community.router, dm.router, clienterr.router, alerts.router,
                  ipo.router, gurus.router, push.router):
            표준.include_router(r, prefix="/api/v1")

        def 길들(a):
            return [(r.path, sorted(r.methods), r.name, r.tags, r.status_code, r.unique_id, r.description,
                     r.path_regex.pattern, sorted(r.param_convertors), r.endpoint)
                    for r in a.routes if isinstance(r, APIRoute) and r.path.startswith("/api/v1")]

        def 문서(a):
            길 = {k: v for k, v in a.openapi()["paths"].items() if k.startswith("/api/v1")}
            return re.sub(r"Body_\w+", "Body", json.dumps(길, ensure_ascii=False, sort_keys=True))
        assert len(길들(표준)) > 200
        assert 길들(표준) == 길들(M.app)
        assert 문서(표준) == 문서(M.app)

    def test_시험에서_의존성을_바꿔_끼울_수_있다(self):
        """dependency_overrides 는 앱에 묶인다 — 베낀 길도 이 앱의 것을 봐야 한다."""
        from fastapi.testclient import TestClient

        from app.core.deps import get_current_user
        M.app.dependency_overrides[get_current_user] = lambda: (_ for _ in ()).throw(RuntimeError("바꿔낀것"))
        try:
            with pytest.raises(RuntimeError, match="바꿔낀것"):
                TestClient(M.app).get("/api/v1/watchlist/")
        finally:
            M.app.dependency_overrides.pop(get_current_user, None)


class Test깨어있기:
    def test_Render_에서만_돈다(self, monkeypatch):
        monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
        assert 깨어있기.주소() is None
        monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://x.onrender.com/")
        assert 깨어있기.주소() == f"https://x.onrender.com{깨어있기.길}"
        monkeypatch.setattr(깨어있기, "간격", 0.0)
        assert 깨어있기.주소() is None, "SELF_PING_SEC=0 이면 끈다"

    def test_두드리면_주기_갱신도_안_쉰다(self, monkeypatch):
        """/health 만 두드리면 서버는 깨어 있는데 지수·환율·뉴스 갱신은 쉰다 — 처음 온 사람이 몇 시간 전 값을 본다."""
        from fastapi.testclient import TestClient

        from app.api.routes import dashboard
        from app.services.scheduler.periodic import IDLE_PAUSE_SEC
        assert 깨어있기.간격 < IDLE_PAUSE_SEC
        monkeypatch.setattr(dashboard, "get_us_rates", lambda: [{"name": "VIX"}])
        activity._last_request_at -= 1000
        앞 = activity.today_visitor_count()
        r = TestClient(M.app).get(깨어있기.길, headers={"User-Agent": "stockplatform-keepawake"})
        assert r.status_code == 200, "없는 길이면 404 도 활동으로 세어져 고장이 안 보인다"
        assert activity.seconds_since_last_request() < 60
        assert activity.today_visitor_count() == 앞, "스스로 두드린 것을 방문자로 센다"

    def _돌려(self, monkeypatch, 마지막요청, 결과들, 몇초):
        """가짜 시계로 돌린다 — 두드린 때들을 돌려준다."""
        시계, 두드림 = [0.0], []

        class 끝(Exception):
            pass

        async def 쉬기(초):
            시계[0] += 초
            if 시계[0] > 몇초:
                raise 끝

        async def 두드리기(url):
            두드림.append(round(시계[0]))
            return 결과들.pop(0) if 결과들 else True
        monkeypatch.setattr(깨어있기, "time", type("T", (), {"monotonic": staticmethod(lambda: 시계[0])}))
        monkeypatch.setattr(깨어있기.asyncio, "sleep", 쉬기)
        monkeypatch.setattr(깨어있기, "두드리기", 두드리기)
        monkeypatch.setattr(activity, "seconds_since_last_request", lambda: 시계[0] - 마지막요청(시계[0]))
        with pytest.raises(끝):
            asyncio.run(깨어있기.깨어있기_루프("https://x/길"))
        return 두드림

    def test_아무도_안_오면_15분이_비기_전에_두드린다(self, monkeypatch):
        두드림 = self._돌려(monkeypatch, lambda 지금: 0.0, [], 7200)
        사이 = [b - a for a, b in zip([0, *두드림], 두드림)]
        assert 두드림 and max(사이) < 900, 두드림

    def test_사람이_오는_동안은_안_두드린다(self, monkeypatch):
        두드림 = self._돌려(monkeypatch, lambda 지금: 지금 - (지금 % 240), [], 7200)
        assert 두드림 == []

    def test_한_번_못_닿아도_15분_안에_다시_한다(self, monkeypatch):
        두드림 = self._돌려(monkeypatch, lambda 지금: 0.0, [False, False, True], 2000)
        assert 두드림[2] - 0 < 900, 두드림


class Test쓰레기_청소:
    def test_뜰_때_읽은_것은_다시_훑지_않는다(self):
        import gc

        from app.core import memory
        try:
            assert memory.얼리기() > 50_000
            assert len(gc.get_objects()) < 5_000, "얼린 뒤에도 청소가 살아 있는 것을 거의 다 훑는다"
        finally:
            gc.unfreeze()

    def test_시작_프리페치가_라이브러리를_읽은_뒤에_얼린다(self):
        import inspect
        scheduler = 한몸("app.services.scheduler")
        글 = inspect.getsource(scheduler.run_startup_prefetch)
        assert 글.index("refresh_us_indices()") < 글.index("memory.얼리기") < 글.index("startup_jobs = []")
