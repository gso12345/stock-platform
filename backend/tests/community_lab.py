"""커뮤니티를 실제로 눌러 보는 시험의 준비물 — 빈 마당에 사람을 세우고, 저마다의 토큰으로 API 를 부른다.

    def test_좋아요(마당):
        가, 나 = 마당.사람("개미왕"), 마당.사람()
        글 = 가.글쓰기(title="제목")
        assert 나.하기(f"/posts/{글['id']}/like")["liked"] is True

시험마다 빈 DB 를 따로 쓴다(마당DB). 외래키를 켜고 돌린다 — SQLite 는 기본으로 꺼 두어서, 지우는 순서가 틀려
PostgreSQL 에서만 터지는 문제를 못 잡는다. 휴대폰 알림은 보내지 않고 번호만 `마당.보낸알림` 에 적는다."""
import base64
import os
import shutil
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

from app.core.security import create_access_token
from app.db.database import Base, SessionLocal, engine
from app.main import app
from app.models import community as C
from app.models.user import User

API = "/api/v1/community"
#: 조회수는 사람의 브라우저에서 온 것만 센다
브라우저 = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36"


def 사진(글자: str = "가", 형식: str = "jpeg") -> str:
    """작은 사진 — 글자마다 내용이 다르다. 앞에는 그 형식의 진짜 표시가 있다."""
    return f"data:image/{형식};base64," + base64.b64encode(사진속(글자, 형식)).decode()


def 사진속(글자: str = "가", 형식: str = "jpeg") -> bytes:
    머리 = {"jpeg": b"\xff\xd8\xff\xe0", "png": b"\x89PNG\r\n\x1a\n", "gif": b"GIF89a", "webp": b"RIFF\x00\x00\x00\x00WEBP"}
    return 머리[형식] + 글자.encode() * 8


class 사람:
    """마당에 선 한 사람. 아이디는 화면에 나오면 안 되는 글자라, 시험이 답을 뒤져 찾기 쉽게 길게 짓는다."""

    def __init__(self, 손: TestClient, 번호: "int | None", 아이디: str = ""):
        self.손, self.번호, self.아이디 = 손, 번호, 아이디
        self.머리 = {"User-Agent": 브라우저}
        if 번호:
            self.머리["Authorization"] = f"Bearer {create_access_token({'sub': str(번호)})}"

    def 부르기(self, 방법: str, 길: str, **무엇):
        """기대하는 코드를 정하지 않고 답을 그대로 받는다."""
        머리 = {**self.머리, **무엇.pop("headers", {})}
        return self.손.request(방법, 길 if 길.startswith("/api/") else API + 길, headers=머리, **무엇)

    def 하기(self, 길: str, 몸=None, 기대: int = 200, 방법: str = "POST"):
        답 = self.부르기(방법, 길, **({} if 몸 is None else {"json": 몸}))
        assert 답.status_code == 기대, f"{방법} {길} → {답.status_code} {답.text[:300]}"
        return 답.json() if 답.content else None

    def 받기(self, 길: str, 기대: int = 200, **물음):
        답 = self.부르기("GET", 길, params=물음 or None)
        assert 답.status_code == 기대, f"GET {길} → {답.status_code} {답.text[:300]}"
        return 답.json()

    # ── 자주 하는 일 ──
    def 글쓰기(self, 종목: str = "005930", 시장: str = "KR", 기대: int = 201, **몸) -> dict:
        return self.하기(f"/{시장}/{종목}/posts", {"title": "제목", "body": "본문", **몸}, 기대)

    def 고치기(self, 글: dict, 기대: int = 200, **몸) -> dict:
        return self.하기(f"/{글['market']}/{글['symbol']}/posts/{글['id']}",
                       {"title": 글["title"], "body": 글["body"], **몸}, 기대, "PUT")

    def 지우기(self, 글: dict, 기대: int = 204):
        return self.하기(f"/{글['market']}/{글['symbol']}/posts/{글['id']}", None, 기대, "DELETE")

    def 댓글쓰기(self, 글: int, 내용: str = "댓글", 부모: "int | None" = None, 기대: int = 201) -> dict:
        return self.하기(f"/posts/{글}/comments", {"content": 내용, "parent_id": 부모}, 기대)

    def 피드(self, **물음) -> list[dict]:
        return self.받기("/feed", **물음)["items"]

    def 피드글들(self, **물음) -> list[int]:
        return [g["id"] for g in self.피드(**물음)]


class 놀이터:
    def __init__(self, 손: TestClient):
        self.손 = 손
        self.보낸알림: list[int] = []
        self.손님 = 사람(손, None)

    def 사람(self, 별명: "str | None" = None, 관리자: bool = False, 나이: timedelta = timedelta(days=30)) -> 사람:
        """나이 — 가입한 지 얼마나 됐나."""
        s = SessionLocal()
        try:
            u = User(username=f"login{uuid.uuid4().hex[:12]}", hashed_password="x", is_admin=관리자,
                     created_at=datetime.now(timezone.utc) - 나이)
            s.add(u)
            s.commit()
            if 별명:
                s.add(C.UserProfile(user_id=u.id, nickname=별명))
                s.commit()
            return 사람(self.손, u.id, u.username)
        finally:
            s.close()

    def db(self):
        """시험이 직접 들여다볼 때. with 로 연다."""
        return SessionLocal()


def _외래키켜기(연결, _줄) -> None:
    연결.execute("PRAGMA foreign_keys=ON")


@pytest.fixture(scope="session")
def _빈DB(tmp_path_factory):
    """표만 있는 DB 파일 — 시험마다 베껴 쓴다(표 예순 개를 매번 만들지 않게)."""
    길 = tmp_path_factory.mktemp("마당") / "빈.db"
    엔진 = create_engine(f"sqlite:///{길}")
    Base.metadata.create_all(bind=엔진)
    엔진.dispose()
    return 길


@pytest.fixture
def 마당DB(_빈DB, tmp_path, monkeypatch):
    """이 시험만 쓰는 빈 DB. 앱이 여는 세션이 모두 여기로 온다 — 다른 시험이 남긴 글이 안 섞이고, 개발용 DB 를 안 건드린다.

    환경변수 LAB_DATABASE_URL 이 있으면 그 DB 를 비워 가며 쓴다. PostgreSQL 에서만 드러나는 것(동시에 누르기, 문장의
    차이)을 볼 때 — 이름이 lab 으로 끝나는 DB 만 받는다."""
    from app.api.routes.community import feed
    from app.db import database as D
    주소 = os.getenv("LAB_DATABASE_URL")
    if 주소:
        엔진 = create_engine(주소, pool_size=20)
        assert (엔진.url.database or "").endswith("lab"), "시험용 DB 가 아니다"
        Base.metadata.create_all(bind=엔진)
        with 엔진.begin() as c:
            c.exec_driver_sql("TRUNCATE " + ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables) + " CASCADE")
        읽기 = 엔진.execution_options(isolation_level="AUTOCOMMIT")
    else:
        shutil.copy(_빈DB, tmp_path / "마당.db")
        읽기 = 엔진 = create_engine(f"sqlite:///{tmp_path}/마당.db", connect_args={"check_same_thread": False})
        event.listen(엔진, "connect", _외래키켜기)
    monkeypatch.setattr(D, "engine", 엔진)
    for 모듈 in (D, feed):
        monkeypatch.setattr(모듈, "읽기엔진", 읽기)
    SessionLocal.configure(bind=엔진)
    yield 엔진
    SessionLocal.configure(bind=engine)
    엔진.dispose()


@pytest.fixture
def 왕복(마당DB):
    """이 DB 로 나간 물음을 차례대로 적는다 — 하나가 곧 DB 까지 한 번 오가는 것이다."""
    나간것: list[str] = []

    def 적기(_연결, _커서, sql, *_):
        나간것.append(sql)
    event.listen(마당DB, "before_cursor_execute", 적기)
    yield 나간것
    event.remove(마당DB, "before_cursor_execute", 적기)


@pytest.fixture
def 마당(마당DB, monkeypatch):
    from app.services import push_service
    놀이 = 놀이터(TestClient(app))
    monkeypatch.setattr(push_service, "알림_보내기", lambda 번호들: 놀이.보낸알림.extend(번호들))
    monkeypatch.setattr(push_service, "메시지_알리기", lambda 번호: None)
    return 놀이
