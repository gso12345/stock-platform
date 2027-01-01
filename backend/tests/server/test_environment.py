"""어디서 뜨든 알맞은 방식으로 — APP_ENV 를 안 적어도 서버에 올라가 있으면 운영이다."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import Settings

BACKEND = Path(__file__).resolve().parents[2]
운영DB = "postgresql://u:p@db.example:5432/postgres"


class Test환경_정하기:
    @pytest.mark.parametrize("주소, 적은것, 나올것", [
        ("sqlite:///./x.db", "", "development"),
        (운영DB, "", "production"),
        (운영DB, "development", "development"),
        (운영DB, "staging", "staging"),
        ("sqlite:///./x.db", "production", "production"),
    ])
    def test_비워_두면_DB_로_정하고_적으면_적은_대로(self, monkeypatch, 주소, 적은것, 나올것):
        monkeypatch.delenv("APP_ENV", raising=False)
        assert Settings(_env_file=None, DATABASE_URL=주소, APP_ENV=적은것).APP_ENV == 나올것

    def test_환경변수로도_같다(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", 운영DB)
        monkeypatch.delenv("APP_ENV", raising=False)
        assert Settings(_env_file=None).APP_ENV == "production"


class Test서버를_옮겨도:
    """새 계정에 새로 올렸을 때 옛 서버·옛 화면을 가리키지 않는다"""

    @pytest.fixture(autouse=True)
    def 빈_환경(self, monkeypatch):
        for 이름 in ("FRONTEND_URL", "OAUTH_REDIRECT_BASE", "RENDER_EXTERNAL_URL"):
            monkeypatch.delenv(이름, raising=False)

    def test_기본값에_남의_주소가_없다(self):
        주소들 = [(이름, 칸.default) for 이름, 칸 in Settings.model_fields.items() if "http" in str(칸.default)]
        assert 주소들 and all("localhost" in 값 and "https://" not in 값 for _, 값 in 주소들), 주소들

    def test_소셜_로그인이_돌아올_곳은_비워_두면_이_서버다(self, monkeypatch):
        assert Settings(_env_file=None).OAUTH_REDIRECT_BASE == "http://localhost:8000"
        monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://new.onrender.com/")
        assert Settings(_env_file=None).OAUTH_REDIRECT_BASE == "https://new.onrender.com"
        assert Settings(_env_file=None, OAUTH_REDIRECT_BASE="").OAUTH_REDIRECT_BASE == "https://new.onrender.com"
        assert Settings(_env_file=None, OAUTH_REDIRECT_BASE="https://api.example.com").OAUTH_REDIRECT_BASE == "https://api.example.com"


def _앱에_묻기(글: str, **환경) -> str:
    """앱을 새 프로세스에서 들여와 묻는다 — 운영인지는 들여올 때 한 번 정해진다"""
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", 글], cwd=BACKEND, capture_output=True, text=True, timeout=60,
                       env={**{k: v for k, v in os.environ.items() if k not in ("APP_ENV", "FRONTEND_URL")}, **환경})
    assert r.returncode == 0, r.stderr[-800:]
    return r.stdout.strip().splitlines()[-1]


class Test운영에서_닫는_것:
    묻기 = ("from app import main as m; "
          "print(m.app.docs_url, m.app.redoc_url, m.app.openapi_url, any('localhost' in o for o in m._allowed_origins), "
          "len(m._allowed_origins) > 0)")

    def test_API_설명서와_내_컴퓨터_주소는_운영에서_닫힌다(self, tmp_path):
        assert _앱에_묻기(self.묻기, DATABASE_URL=f"sqlite:///{tmp_path}/a.db", APP_ENV="production",
                     FRONTEND_URL="http://localhost:5173,https://app.example.com") == "None None None False True"

    def test_화면_주소를_안_넣은_운영은_까닭을_남긴다(self, tmp_path):
        """화면에서 온 요청을 모두 막으므로 사이트가 통째로 빈 것처럼 보인다 — 로그의 한 줄이 아니면 알 길이 없다."""
        글 = ("import logging; 적힌것 = []; logging.Logger.error = lambda 나, 글, *a, **k: 적힌것.append(str(글)); "
             "from app import main as m; print(m._allowed_origins, sum('FRONTEND_URL' in x for x in 적힌것))")
        assert _앱에_묻기(글, DATABASE_URL=f"sqlite:///{tmp_path}/d.db", APP_ENV="production") == "[] 1"

    def test_내_컴퓨터에서는_열려_있다(self, tmp_path):
        assert _앱에_묻기(self.묻기, DATABASE_URL=f"sqlite:///{tmp_path}/b.db") == "/docs /redoc /openapi.json True True"

    def test_띄우면_실시간_연결의_상한도_걸린다(self, tmp_path):
        글 = ("from app import main; from uvicorn.protocols.websockets.websockets_impl import WebSocketProtocol as w; "
             "print(hasattr(w.__init__, '__wrapped__'))")
        assert _앱에_묻기(글, DATABASE_URL=f"sqlite:///{tmp_path}/c.db") == "True"
