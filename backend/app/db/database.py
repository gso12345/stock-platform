"""DB 연결 — 엔진, 세션(SessionLocal), 라우트용 `get_db`. DATABASE_URL 이 없으면 SQLite 파일을 쓴다.

── DB 까지 오가는 횟수 ─────────────────────────────────────

DB 는 서버와 다른 곳에 있어 한 번 오가는 데 0.1초쯤 든다. 물음 하나만 하는 요청도 네 번을 오갔다 — 연결이 살아 있나
묻기, BEGIN, 물음, ROLLBACK. 물음 말고는 줄일 수 있다.

  · 연결 확인은 **한동안 논 연결만** 한다(논연결_확인). 방금 쓴 연결은 살아 있다
  · 읽기만 하는 길은 트랜잭션을 열지 않는다(읽기만 · 읽기엔진) — BEGIN 과 ROLLBACK 이 없다"""
import os
import time

from fastapi.requests import HTTPConnection
from sqlalchemy import create_engine, event, exc
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

is_sqlite = settings.DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
#: hide_parameters — DB 오류 글에 넣으려던 값(메모·이메일 등)이 실려 기록과 관리자 화면에 남지 않게 한다
engine_kwargs = {"connect_args": connect_args, "hide_parameters": True}

if not is_sqlite:
    #: 연결 수를 줄인다(10+10 → 5+5).
    #
    #  Render 는 배포할 때 새 서버를 띄운 뒤 옛 서버를 내린다. 그 사이 두 서버가
    #  함께 연결을 잡으면 20+20 = 40 개까지 가는데, Supabase 무료 풀러의 연결
    #  한도가 그보다 작다. 배포 직후 관리자 통계·피드 같은 **서로 무관한 조회가
    #  같은 초에 한꺼번에 OperationalError** 로 떨어진 것이 이 모양이다.
    #  0.15 CPU 서버가 연결 20 개를 동시에 쓸 일도 없다.
    engine_kwargs.update({
        "pool_size": int(os.getenv("DB_POOL_SIZE", 5)),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", 5)),
        #: 연결을 기다리는 한도. 기본 30초면 화면이 30초 멈춘 뒤에야 실패한다
        "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT", 10)),
        "pool_recycle": 1800,   # 30분마다 연결 재생성
    })

engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

#: 이만큼(초) 넘게 논 연결은 쓰기 전에 살아 있나 묻는다. 풀러(Supabase)와 중간 장비는 몇 분 논 연결부터 끊는다
논연결 = float(os.getenv("DB_IDLE_PING_SEC", 30))


def 논연결_확인(엔진) -> None:
    """빌려주기 전에 — 오래 논 연결만 살아 있나 묻고, 끊겼으면 새로 이어 준다(SQLAlchemy 의 pool_pre_ping 은 빌릴 때마다
    묻는다)."""
    @event.listens_for(엔진, "checkin")
    def _돌려받음(연결, 줄) -> None:
        줄.info["돌려받은때"] = time.monotonic()

    @event.listens_for(엔진, "checkout")
    def _빌려줌(연결, 줄, _대리) -> None:
        때 = 줄.info.get("돌려받은때")
        if 때 is None or time.monotonic() - 때 <= 논연결:
            return
        try:
            살았나 = 엔진.dialect.do_ping(연결)
        except Exception:
            살았나 = False
        if not 살았나:
            # 풀에 있던 다른 연결도 같이 끊겼을 것이다 — 모두 새로 잇게 하고, 이번에는 새 연결로 다시 빌려준다
            raise exc.InvalidatePoolError("오래 논 연결이 끊겨 있었습니다")


if not is_sqlite:
    논연결_확인(engine)

#: 읽기만 하는 길이 쓰는 엔진 — 같은 연결 풀을 쓰되 트랜잭션을 열지 않는다. SQLite 는 한 파일이라 나눌 까닭이 없다
읽기엔진 = engine if is_sqlite else engine.execution_options(isolation_level="AUTOCOMMIT")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def 읽기만(f):
    """길(엔드포인트)에 붙이는 표시 — DB 에 아무것도 쓰지 않는다. 붙이면 읽기엔진을 쓰고, 로그인한 사람도 잠깐 들고 있는
    것을 쓴다(core/deps). `@router.get(...)` 바로 아래에 붙인다."""
    f.읽기만 = True
    return f


def 읽기만하는길인가(conn: "HTTPConnection | None") -> bool:
    return bool(conn is not None and getattr(conn.scope.get("endpoint"), "읽기만", False))


def get_db(conn: HTTPConnection = None):
    db = SessionLocal(bind=읽기엔진) if 읽기만하는길인가(conn) else SessionLocal()
    try:
        yield db
    finally:
        db.close()
