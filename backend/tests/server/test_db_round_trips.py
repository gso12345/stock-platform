"""DB 까지 오가는 횟수를 줄인 장치들 — 줄이다가 틀리면 안 되는 것.

DB 는 서버와 다른 곳에 있어 한 번 오가는 데 0.1초쯤 든다. 그래서 (1) 방금 쓴 연결에는 '살아 있나' 를 안 묻고, (2) 읽기만
하는 길은 트랜잭션을 안 열고, (3) 로그인한 사람을 1분 들고 있고, (4) 결과를 기다릴 까닭이 없는 일은 답을 보낸 뒤에 한다."""
import threading
import time

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import QueuePool

from app.core import after_answer, user_memory
from app.db import database as D
from app.db import unique_pairs


class Test오래_논_연결만_확인한다:
    """풀러(Supabase)와 중간 장비는 몇 분 논 연결부터 끊는다. 끊긴 줄 모르고 쓰면 그 요청이 500 이다."""

    @pytest.fixture
    def 판(self, tmp_path, monkeypatch):
        엔진 = create_engine(f"sqlite:///{tmp_path}/t.db", poolclass=QueuePool, pool_size=3, max_overflow=0)
        D.논연결_확인(엔진)
        시계, 물음, 산것 = [1_000.0], [], [True]
        monkeypatch.setattr(D.time, "monotonic", lambda: 시계[0])

        def 묻기(_연결):
            물음.append(1)
            return 산것[0]
        monkeypatch.setattr(엔진.dialect, "do_ping", 묻기)
        yield 엔진, 시계, 물음, 산것
        엔진.dispose()

    @staticmethod
    def _쓰기(엔진):
        with 엔진.connect() as c:
            assert c.execute(text("SELECT 1")).scalar() == 1
            return c.connection.dbapi_connection

    def test_방금_쓴_연결은_안_묻는다(self, 판):
        엔진, 시계, 물음, _ = 판
        for _ in range(5):
            self._쓰기(엔진)
            시계[0] += D.논연결 - 1
        assert 물음 == []

    def test_오래_놀았으면_묻는다(self, 판):
        엔진, 시계, 물음, _ = 판
        첫 = self._쓰기(엔진)
        시계[0] += D.논연결 + 1
        assert self._쓰기(엔진) is 첫 and 물음 == [1]

    @pytest.mark.parametrize("어떻게", ["아니라고 한다", "터진다"])
    def test_끊겼으면_새로_이어_준다(self, 판, 어떻게, monkeypatch):
        엔진, 시계, 물음, 산것 = 판
        첫 = self._쓰기(엔진)
        시계[0] += 600
        if 어떻게 == "터진다":
            def 터짐(_):
                물음.append(1)
                raise RuntimeError("SSL connection has been closed unexpectedly")
            monkeypatch.setattr(엔진.dialect, "do_ping", 터짐)
        else:
            산것[0] = False
        assert self._쓰기(엔진) is not 첫, "끊긴 연결을 그대로 줬다"
        assert 물음 == [1], "새로 이은 연결에까지 물었다"

    def test_같이_놀던_다른_연결도_새로_잇는다(self, 판):
        """하나가 끊겼으면 같이 놀던 것도 끊겼다 — 요청마다 하나씩 부딪히지 않게."""
        엔진, 시계, 물음, 산것 = 판
        a, b = 엔진.connect(), 엔진.connect()
        옛것들 = {a.connection.dbapi_connection, b.connection.dbapi_connection}
        a.close(); b.close()
        시계[0] += 600
        산것[0] = False
        with 엔진.connect() as c, 엔진.connect() as d:
            assert not 옛것들 & {c.connection.dbapi_connection, d.connection.dbapi_connection}


class Test읽기만_하는_길:
    def _길들(self):
        from app.main import app
        for r in app.routes:
            끝 = getattr(r, "endpoint", None)
            if 끝 is not None and getattr(끝, "읽기만", False):
                yield r

    def test_GET_에만_붙어_있다(self):
        길들 = list(self._길들())
        assert len(길들) >= 15
        assert [r.path for r in 길들 if r.methods - {"GET", "HEAD"}] == []

    def test_그_안에서_쓰지_않는다(self):
        """읽기엔진은 트랜잭션이 없어, 여러 줄을 쓰다 실패하면 앞의 것만 남는다. 여기서 무엇을 쓰면 안 된다."""
        import inspect as 들여다보기
        for r in self._길들():
            본문 = 들여다보기.getsource(r.endpoint)
            for 말 in (".commit(", ".add(", ".add_all(", ".delete(", ".flush(", "INSERT ", "UPDATE ", "DELETE "):
                assert 말 not in 본문, f"{r.path} 에서 {말}"

    def test_읽기만_표시가_있을_때만_읽기엔진(self, monkeypatch):
        받은것 = []

        class 가짜세션:
            def __init__(self, bind=None): 받은것.append(bind)
            def close(self): pass
        monkeypatch.setattr(D, "SessionLocal", 가짜세션)
        monkeypatch.setattr(D, "읽기엔진", "읽기엔진")

        class 연결:
            def __init__(self, 끝): self.scope = {"endpoint": 끝}
        for conn in (None, 연결(None), 연결(lambda: 1), 연결(D.읽기만(lambda: 1))):
            next(D.get_db(conn))
        assert 받은것 == [None, None, None, "읽기엔진"]


class Test로그인한_사람을_들고_있기:
    @pytest.fixture
    def 누구(self, 마당):
        가 = 마당.사람("가")
        user_memory.잊기()                       # 막 가입한 뒤 3초는 안 담는다 — 그 시간이 지난 것으로
        가.받기("/profile/me")
        assert user_memory.꺼내기(가.번호) is not None, "담기지 않았다"
        return 가

    def _고치기(self, 마당, 번호, **칸들):
        from app.models.user import User
        with 마당.db() as s:
            u = s.get(User, 번호)
            for 칸, 값 in 칸들.items():
                setattr(u, 칸, 값)
            s.commit()

    def test_로그아웃하면_그_자리에서_끊긴다(self, 마당, 누구):
        """모든 기기에서 로그아웃·비밀번호 바꾸기는 토큰의 판(token_version)을 올린다."""
        self._고치기(마당, 누구.번호, token_version=1)
        assert user_memory.꺼내기(누구.번호) is None
        누구.받기("/profile/me", 401)
        누구.받기("/feed", 401)

    def test_정지하면_그_자리에서(self, 마당, 누구):
        self._고치기(마당, 누구.번호, is_active=False)
        assert 누구.부르기("GET", "/profile/me").status_code in (401, 403)

    def test_관리자_화면에서_이용_정지해도(self, 마당, 누구):
        관리자 = 마당.사람(관리자=True)
        글 = 마당.사람().글쓰기()
        누구.받기("/profile/me")
        관리자.하기(f"/api/v1/admin/users/{누구.번호}/community-ban", 방법="PATCH")
        누구.댓글쓰기(글["id"], 기대=403)

    def test_탈퇴하면_그_자리에서(self, 마당, 누구):
        from app.models.user import User
        from app.services.account_delete import 회원지우기
        with 마당.db() as s:
            회원지우기(s, s.get(User, 누구.번호))
            s.commit()
        누구.받기("/profile/me", 401)

    def test_막_바뀐_뒤에는_잠깐_안_담는다(self, 마당, 누구):
        """바꾼 쪽이 확정하기 직전에 읽은 옛 줄이 담기면 1분 동안 옛 사람이다."""
        self._고치기(마당, 누구.번호, token_version=0, email="new@example.com")
        누구.받기("/profile/me")
        assert user_memory.꺼내기(누구.번호) is None

    def test_날글로_고쳐도_안다(self, 마당, 누구):
        with 마당.db() as s:
            s.execute(text("UPDATE users SET is_active = :f WHERE id = :i"), {"f": False, "i": 누구.번호})
            s.commit()
        assert user_memory.꺼내기(누구.번호) is None

    def test_다른_표가_바뀌면_그대로_둔다(self, 마당, 누구):
        누구.하기("/profile/me", {"bio": "안녕"}, 200, "PUT")
        assert user_memory.꺼내기(누구.번호) is not None

    def test_1분이_지나면_다시_묻는다(self, 누구, monkeypatch):
        지금 = time.monotonic()
        monkeypatch.setattr(user_memory.time, "monotonic", lambda: 지금 + user_memory.들고있기 + 1)
        assert user_memory.꺼내기(누구.번호) is None

    def test_남의_토큰으로_내_것이_안_나온다(self, 마당, 누구):
        나 = 마당.사람("나")
        user_memory.잊기()
        for _ in range(2):
            assert 누구.받기("/profile/me")["username"] == 누구.아이디 and 나.받기("/profile/me")["username"] == 나.아이디


class Test답을_보낸_뒤에:
    @pytest.fixture(autouse=True)
    def _끄기(self):
        yield
        after_answer.끄기()

    def test_켜지_않으면_그_자리에서(self):
        한것 = []
        after_answer.뒤에서(lambda: 한것.append(threading.current_thread()))
        assert 한것 == [threading.current_thread()]

    def test_켜면_뒤에서_넘긴_차례대로(self):
        after_answer.켜기(); after_answer.켜기()
        한것, 막기 = [], threading.Event()
        after_answer.뒤에서(막기.wait, 5)
        for i in range(5):
            after_answer.뒤에서(lambda i=i: 한것.append((i, threading.current_thread().name)))
        assert 한것 == [], "기다리지 않고 돌아와야 한다"
        막기.set()
        after_answer.끄기()
        assert [i for i, _ in 한것] == list(range(5)) and len({이름 for _, 이름 in 한것}) == 1

    def test_하나가_터져도_다음_일은_한다(self):
        after_answer.켜기()
        한것 = []
        after_answer.뒤에서(lambda: 1 / 0)
        after_answer.뒤에서(한것.append, 1)
        after_answer.끄기()
        assert 한것 == [1]
        after_answer.뒤에서(한것.append, 2)
        assert 한것 == [1, 2], "끈 뒤에 넘긴 일이 사라졌다"

    def test_알림도_뒤에서_쌓인다(self, 마당):
        가, 나 = 마당.사람("가"), 마당.사람("나")
        글 = 가.글쓰기()
        after_answer.켜기()
        나.하기(f"/posts/{글['id']}/like")
        나.댓글쓰기(글["id"])
        after_answer.끄기()
        assert [n["kind"] for n in 가.받기("/notifications")["items"]] == ["comment", "post_like"]


class Test한_사람에_한_줄:
    """제약 없이 만들어진 옛 표에서는 'ON CONFLICT DO NOTHING' 이 아무것도 막지 못한다."""

    @pytest.fixture
    def 옛표(self, tmp_path):
        엔진 = create_engine(f"sqlite:///{tmp_path}/t.db")
        with 엔진.begin() as c:
            for 표, 가, 나 in unique_pairs.두칸:
                c.execute(text(f"CREATE TABLE {표} (id INTEGER PRIMARY KEY, {가} INTEGER, {나} INTEGER, 값 INTEGER)"))
                c.execute(text(f"INSERT INTO {표} ({가}, {나}, 값) VALUES (1, 2, 10), (1, 2, 20), (1, 3, 30), (2, 2, 40)"))
        yield 엔진
        엔진.dispose()

    def test_겹친_줄은_처음_것만_남기고_붙인다(self, 옛표):
        assert unique_pairs.붙이기(옛표) == len(unique_pairs.두칸)
        with 옛표.begin() as c:
            for 표, 가, 나 in unique_pairs.두칸:
                assert [r[0] for r in c.execute(text(f"SELECT 값 FROM {표} ORDER BY id"))] == [10, 30, 40], 표
                assert c.execute(text(f"INSERT INTO {표} ({가}, {나}) VALUES (1, 2) ON CONFLICT DO NOTHING")).rowcount == 0
        assert unique_pairs.붙이기(옛표) == 0, "이미 있으면 아무 일도 안 한다"

    def test_하나가_안_돼도_나머지는_한다(self, 옛표):
        with 옛표.begin() as c:
            c.execute(text("DROP TABLE user_blocks"))
            c.execute(text("CREATE VIEW user_blocks AS SELECT 1 AS id, 1 AS blocker_id, 1 AS blocked_id"))
        assert unique_pairs.붙이기(옛표) == len(unique_pairs.두칸) - 1

    def test_모델에는_모두_적혀_있다(self, tmp_path):
        from app.db.database import Base
        엔진 = create_engine(f"sqlite:///{tmp_path}/n.db")
        Base.metadata.create_all(엔진)
        assert unique_pairs.없는것(엔진) == []
        assert {표 for 표, _, _ in unique_pairs.두칸} <= set(inspect(엔진).get_table_names())
        엔진.dispose()
