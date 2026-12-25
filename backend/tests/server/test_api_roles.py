"""표는 이 서버만 쓴다 — 쓰지 않는 역할에는 권한을 두지 않는다(app/db/api_roles.py)."""
import inspect
import os
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text

from app import main as M
from app.db import api_roles


class 가짜엔진:
    """첫 물음에 역할 이름을 돌려주고, 그 뒤 받은 문장을 적어 둔다."""

    def __init__(self, 가진역할, 종류="postgresql"):
        self.가진역할, self.문장, self.dialect = 가진역할, [], SimpleNamespace(name=종류)

    @contextmanager
    def begin(self):
        yield self

    def execute(self, 문장):
        if 문장 is api_roles._가진역할:
            return [(r,) for r in self.가진역할]
        self.문장.append(str(문장))


def test_이미_있는_표와_앞으로_만들_표를_모두_거둔다():
    엔진 = 가짜엔진(["anon", "authenticated"])
    assert api_roles.권한_거두기(엔진) == ["anon", "authenticated"]
    assert 엔진.문장 == [
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated",
        "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated",
    ]


def test_거둘_것이_없으면_묻기만_한다():
    엔진 = 가짜엔진([])
    assert api_roles.권한_거두기(엔진) == [] and 엔진.문장 == []


def test_SQLite_에서는_묻지도_않는다():
    엔진 = 가짜엔진(["anon"], 종류="sqlite")
    assert api_roles.권한_거두기(엔진) == [] and 엔진.문장 == []


def test_서버가_뜬_뒤에_부른다():
    assert "권한_거두기(engine)" in inspect.getsource(M._뒤늦은_손질)


@pytest.mark.skipif(not os.getenv("LAB_DATABASE_URL"), reason="PostgreSQL 이 있어야 한다")
def test_진짜_DB_에서():
    엔진 = create_engine(os.environ["LAB_DATABASE_URL"])
    볼것 = text("SELECT has_table_privilege('anon', 'api_roles_probe', 'SELECT'), has_table_privilege('anon', 'api_roles_probe', 'INSERT'), "
              "has_sequence_privilege('authenticated', 'api_roles_probe_id_seq', 'USAGE')")
    with 엔진.begin() as conn:
        for 역할 in ("anon", "authenticated"):
            conn.execute(text(f"DO $$ BEGIN CREATE ROLE {역할}; EXCEPTION WHEN duplicate_object THEN NULL; END $$"))
        for 것 in ("TABLES", "SEQUENCES"):        # 만들 때마다 저절로 주게 해 둔 DB
            conn.execute(text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON {것} TO anon, authenticated"))
        conn.execute(text("DROP TABLE IF EXISTS api_roles_probe"))
        conn.execute(text("CREATE TABLE api_roles_probe (id serial)"))
        assert conn.execute(볼것).one() == (True, True, True)
    assert api_roles.권한_거두기(엔진) == ["anon", "authenticated"]
    assert api_roles.권한_거두기(엔진) == [], "두 번째에는 거둘 것이 없다"
    with 엔진.begin() as conn:
        assert conn.execute(볼것).one() == (False, False, False), "이미 있던 표"
        conn.execute(text("DROP TABLE api_roles_probe"))
        conn.execute(text("CREATE TABLE api_roles_probe (id serial)"))
        assert conn.execute(볼것).one() == (False, False, False), "그 뒤에 만든 표"
        conn.execute(text("DROP TABLE api_roles_probe"))
    엔진.dispose()
