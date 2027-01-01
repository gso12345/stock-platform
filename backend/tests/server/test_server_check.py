"""서버가 살아 있는지 밖에서 보는 작업(.github/workflows/server-check.yml).

예전에는 이 자리에 '깨워 두기' 가 있었다 — 한 번 뜨면 6시간 동안 4분마다 서버를 두드렸다. 서버가 스스로 두드리게 된
뒤로는(services/keep_awake.py) 밖에서 할 일이 둘뿐이다: 잠든 서버를 깨우는 것, 멈춘 것을 주인에게 알리는 것.

서버가 멈춰도 아무도 모르던 때가 있었다(사람이 들어와 보고서야 알았다). 그래서 알림이 정말 가는지를 여기서 돌려 본다.
"""
import pathlib
import re
import shutil
import subprocess

import pytest

yaml = pytest.importorskip("yaml")

_경로 = pathlib.Path(__file__).resolve().parents[3] / ".github" / "workflows" / "server-check.yml"
_글 = _경로.read_text(encoding="utf-8")
_문서 = yaml.safe_load(_글)
# YAML 에서 on: 은 불리언 True 로 읽힌다
_트리거 = _문서.get("on") or _문서.get(True)
_잡 = _문서["jobs"]["look"]
_스크립트 = _잡["steps"][0]["run"]


class Test얼마나_도나:
    """GitHub Actions 는 이 저장소의 시험·배포에 쓰라고 빌려주는 기계다. 내내 붙잡아 두면 계정이 막힐 수 있다.
    비공개 저장소는 한 달 2,000분쯤까지만 무료다."""

    def test_한_번에_몇_분_안쪽이다(self):
        assert _잡["timeout-minutes"] <= 20
        assert len(_문서["jobs"]) == 1 and len(_잡["steps"]) == 1
        assert not re.search(r"\b(while|until)\b", re.sub(r"^\s*#.*$", "", _스크립트, flags=re.M)), "끝을 모르는 되풀이가 있다"

    def test_한_달에_300번을_안_넘는다(self):
        """한 번을 1분으로 친다 — 30분마다 부르면 이것만으로 무료 몫의 7할을 쓴다."""
        하루 = 0
        for 예약 in _트리거["schedule"]:
            분, 시, *날 = 예약["cron"].split()
            assert re.fullmatch(r"[1-9]\d?", 분), f"정각은 GitHub 가 붐벼 잘 빠진다: {분}"
            간격 = re.fullmatch(r"\*/(\d+)", 시)
            assert 간격 and 날 == ["*"] * 3, 예약["cron"]
            하루 += len(range(0, 24, int(간격[1])))
        assert 0 < 하루 * 30 <= 300

    def test_손으로도_돌릴_수_있다(self):
        assert "workflow_dispatch" in _트리거

    def test_서버_주소를_안_넣었으면_돌지_않는다(self):
        """코드에 누구의 서버 주소를 적어 두면, 저장소를 옮기거나 베껴 간 뒤에도 그 서버를 두드린다."""
        assert _잡["if"] == "vars.BACKEND_URL != ''"
        assert _잡["steps"][0]["env"]["BASE"] == "${{ vars.BACKEND_URL }}"
        assert "://" not in _글


class Test스크립트:
    def test_bash_문법이_맞다(self):
        """한 번은 변수 이름을 한글로 썼다. bash 는 ASCII 식별자만 받는다 — `성공=0` 은 'command not found' 로 조용히
        넘어간다."""
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash 없음")
        r = subprocess.run([bash, "-n"], input=_스크립트, text=True, capture_output=True)
        assert r.returncode == 0, r.stderr
        assert not re.findall(r"^\s*([^\x00-\x7F#][^\s=]*)=", _스크립트, flags=re.M)

    def test_깨우는_요청은_넉넉히_기다리고_상태코드까지_본다(self):
        """자고 있던 서버의 첫 답은 1분이 넘게 걸린다. -f 가 없으면 500 이 와도 성공으로 친다."""
        m = re.search(r'curl -sSf --max-time (\d+) [^\n]*"\$BASE/health"', _스크립트)
        assert m and int(m[1]) >= 90
        assert re.search(r'curl -sSf --max-time \d+ [^\n]*"\$BASE/health/db"', _스크립트)


#: 스크립트를 진짜로 돌리되 시계·서버·GitHub 만 흉내 낸다. 시간은 sleep 이 부르는 만큼만 흐른다
_흉내 = r'''
sleep() { SECONDS=$((SECONDS + $1)); }
within() { for r in $1; do if [ "$SECONDS" -ge "${r%-*}" ] && [ "$SECONDS" -lt "${r#*-}" ]; then return 0; fi; done; return 1; }
curl() {
  echo "$*" >> "$ASKED"
  if within "$DOWN"; then return 28; fi
  case "$*" in *"/health/db"*) if within "$DB_DOWN"; then return 22; fi ;; esac
}
gh() {
  if [ -n "$REFUSED" ]; then echo '{"message":"Resource not accessible by integration","status":"403"}'; return 1; fi
  case "$*" in
    *"issues?state=open"*) echo "$OPEN" ;;
    *"/comments"*) echo "댓글 $SECONDS $*" >> "$LOG" ;;
    *"-X PATCH"*) echo "닫기 $SECONDS $*" >> "$LOG" ;;
    *) echo "열기 $SECONDS $*" >> "$LOG"; echo 7 ;;
  esac
}
SECONDS=0
'''


class Test멈추면_알리는가:
    """이슈를 열면 GitHub 가 주인에게 메일을 보낸다."""

    @pytest.fixture
    def 돌리기(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash 없음")

        def 돌린다(**형편):
            (tmp_path / "run.sh").write_text(_흉내 + _스크립트, encoding="utf-8")
            기록, 물은것 = tmp_path / "log", tmp_path / "asked"
            for f in (기록, 물은것):
                f.write_text("", encoding="utf-8")
            환경 = {"PATH": "/usr/bin:/bin", "LOG": str(기록), "ASKED": str(물은것), "BASE": "https://server.test/",
                    "TITLE": "서버에 문제가 생겼어요", "GITHUB_REPOSITORY": "me/app", "GITHUB_REPOSITORY_OWNER": "me",
                    "DOWN": "", "DB_DOWN": "", "OPEN": "", "REFUSED": "", **형편}
            # GitHub 는 -e 로 돌린다 — 조건문 밖에서 하나만 실패해도 거기서 끝난다
            r = subprocess.run([bash, "-e", str(tmp_path / "run.sh")], env=환경, text=True, capture_output=True, timeout=60)
            self.물은것 = 물은것.read_text(encoding="utf-8").splitlines()
            return r, [줄.split(" ", 2) for 줄 in 기록.read_text(encoding="utf-8").splitlines()]
        return 돌린다

    def test_멀쩡하면_두_번_묻고_끝난다(self, 돌리기):
        r, 한일 = 돌리기()
        assert r.returncode == 0 and 한일 == [], r.stdout + r.stderr
        assert [줄.split()[-1] for 줄 in self.물은것] == ["https://server.test/health", "https://server.test/health/db"]

    def test_새로_올리는_1_2분은_안_알린다(self, 돌리기):
        r, 한일 = 돌리기(DOWN="0-150")
        assert r.returncode == 0 and 한일 == []

    def test_몇_분째_멈추면_주인에게_알린다(self, 돌리기):
        r, 한일 = 돌리기(DOWN="0-99999")
        assert [일[0] for 일 in 한일] == ["열기"], 한일
        assert int(한일[0][1]) >= 240, "너무 이르게 알린다"
        assert "assignees[]=me" in 한일[0][2] and "응답하지 않아요" in 한일[0][2]
        assert r.returncode == 0, "빨갛게 끝내면 돌 때마다 메일이 한 통씩 더 간다"

    def test_DB_만_안_닿아도_알린다(self, 돌리기):
        한일 = 돌리기(DB_DOWN="0-99999")[1]
        assert [일[0] for 일 in 한일] == ["열기"] and "DB 에 닿지 못해요" in 한일[0][2]

    def test_이미_알린_고장은_또_알리지_않는다(self, 돌리기):
        r, 한일 = 돌리기(OPEN="12", DOWN="0-99999")
        assert 한일 == [] and r.returncode == 0

    def test_돌아오면_적고_닫는다(self, 돌리기):
        한일 = 돌리기(OPEN="12")[1]
        assert [일[0] for 일 in 한일] == ["댓글", "닫기"]
        assert "issues/12" in 한일[1][2] and "state=closed" in 한일[1][2]

    def test_알림도_못_보냈으면_실패로_끝낸다(self, 돌리기):
        """거절당하면 gh 는 번호 자리에 오류 글을 내놓는다. 그것을 번호로 알면 알린 줄 알고 초록으로 끝난다."""
        r, _ = 돌리기(REFUSED="1", DOWN="0-99999")
        assert r.returncode == 1 and "알림도 못 보냈어요" in r.stdout
        assert 돌리기(REFUSED="1")[0].returncode == 0, "멀쩡한데 이슈를 못 본다고 실패로 끝내지 않는다"

    def test_이슈를_열_권한이_있다(self):
        assert _문서["permissions"] == {"contents": "read", "issues": "write"}
        assert "github.token" in _잡["steps"][0]["env"]["GH_TOKEN"]

    def test_DB_를_보는_주소가_있고_고장이면_503_이다(self):
        from fastapi.testclient import TestClient
        from sqlalchemy.exc import OperationalError

        from app.db.database import get_db
        from app.main import app

        assert TestClient(app).get("/health/db").json() == {"status": "healthy"}

        class 끊긴DB:
            def execute(self, *_):
                raise OperationalError("SELECT 1", {}, Exception("연결 안 됨"))

        app.dependency_overrides[get_db] = lambda: 끊긴DB()
        try:
            r = TestClient(app, raise_server_exceptions=False).get("/health/db")
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 503 and "연결 안 됨" not in r.text
