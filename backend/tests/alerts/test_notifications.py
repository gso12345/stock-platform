"""
알림 — 누구에게 보내고, 언제 보내지 않는가.

알림은 남의 알림함에 글자를 넣는 기능이라, 잘못 만들면 그대로 도배 수단이 된다.
실제로 좋아요를 껐다 켜기만 반복해도 알림이 계속 쌓이는 상태였다(요청 제한은
분당 60회라 그것만으로는 못 막는다). 조용히 뚫리는 종류라 규칙을 못 박아 둔다.

반응을 실제로 눌러 보고 알림함에 무엇이 쌓였는지 본다(community_lab).
"""
import pytest
from helpers import 한몸
from sqlalchemy import text

from app.models.community import Notification

C = 한몸("app.api.routes.community")
종류들 = ("comment", "reply", "post_like", "comment_like", "follow")


@pytest.fixture
def 판(마당):
    """가 의 글과 댓글 — 나 가 여러 가지로 반응한다."""
    가, 나 = 마당.사람("가"), 마당.사람("나")
    글 = 가.글쓰기(title="제목")
    return 가, 나, 글, 가.댓글쓰기(글["id"], "가의 댓글")


def _반응(누구, 종류: str, 판) -> None:
    가, _, 글, 댓글 = 판
    {"comment":      lambda: 누구.댓글쓰기(글["id"], "댓글 내용"),
     "reply":        lambda: 누구.댓글쓰기(글["id"], "답글 내용", 부모=댓글["id"]),
     "post_like":    lambda: 누구.하기(f"/posts/{글['id']}/like"),
     "comment_like": lambda: 누구.하기(f"/comments/{댓글['id']}/like"),
     "follow":       lambda: 누구.하기(f"/users/{가.번호}/follow")}[종류]()


def _알림함(누구) -> list[dict]:
    return 누구.받기("/notifications")["items"]


def _쌓인것(누구) -> list[str]:
    return [n["kind"] for n in _알림함(누구)]


class Test쌓이는_것:
    @pytest.mark.parametrize("종류", 종류들)
    def test_반응이_생기면_한_줄(self, 마당, 판, 종류):
        """반응이 생기는 곳마다 알림을 붙여야 하는데, 한 군데만 빠뜨려도 오류 없이 그 알림만 조용히 오지 않는다."""
        가, 나, 글, 댓글 = 판
        마당.보낸알림.clear()
        _반응(나, 종류, 판)
        (줄,) = _알림함(가)
        assert (줄["kind"], 줄["actor_id"], 줄["actor_name"], 줄["is_read"], 줄["count"]) == (종류, 나.번호, "나", False, 1)
        assert 줄["post_id"] == (None if 종류 == "follow" else 글["id"])
        assert 줄["preview"] == {"comment": "댓글 내용", "reply": "답글 내용", "comment_like": "가의 댓글"}.get(종류)
        assert 가.받기("/notifications/unread-count") == {"count": 1, "capped": False}
        assert 마당.보낸알림 == [줄["id"]], "휴대폰 알림"
        assert _알림함(나) == []

    @pytest.mark.parametrize("종류", 종류들[:-1])
    def test_내_행동은_나에게_알리지_않는다(self, 판, 종류):
        가 = 판[0]
        _반응(가, 종류, 판)
        assert _알림함(가) == []

    def test_답글은_글쓴이와_댓글쓴이에게(self, 마당, 판):
        가, 나, 글, _ = 판
        다 = 마당.사람("다")
        댓글 = 나.댓글쓰기(글["id"], "나의 댓글")
        다.댓글쓰기(글["id"], "답글", 부모=댓글["id"])
        assert _쌓인것(나) == ["reply"] and _쌓인것(가) == ["comment", "comment"]

    def test_답글의_답글은_그_답글을_쓴_사람에게(self, 마당, 판):
        가, 나, 글, 댓글 = 판
        다 = 마당.사람("다")
        답글 = 나.댓글쓰기(글["id"], "나의 답글", 부모=댓글["id"])
        다.댓글쓰기(글["id"], "답글의 답글", 부모=답글["id"])
        assert _쌓인것(나) == ["reply"]

    @pytest.mark.parametrize("종류", ["comment", "reply"])
    def test_댓글_답글은_매번_알린다(self, 판, 종류):
        """댓글은 하나하나가 별개의 사건이라 합치면 안 된다"""
        for _ in range(3):
            _반응(판[1], 종류, 판)
        assert _쌓인것(판[0]) == [종류] * 3

    @pytest.mark.parametrize("종류", ["post_like", "comment_like", "follow"])
    def test_좋아요_팔로우는_껐다_켜도_한_번(self, 판, 종류):
        """껐다 켜기를 반복해 상대 알림함을 채울 수 있었다"""
        assert C._NOTI_ONCE_KINDS == {"post_like", "comment_like", "follow"}
        for _ in range(5):
            _반응(판[1], 종류, 판)
        (줄,) = _알림함(판[0])
        assert 줄["count"] == 1

    def test_긴_미리보기는_잘려서_저장된다(self, 판):
        가, 나, 글, _ = 판
        나.댓글쓰기(글["id"], "가" * 500)
        assert len(_알림함(가)[0]["preview"]) == C._NOTI_PREVIEW_MAX

    def test_알림이_터져도_원래_작업은_살아있다(self, 판, monkeypatch):
        """댓글은 이미 커밋된 뒤에 알림을 남긴다. 알림이 터졌다고 댓글 작성까지 500 이 되면 안 된다"""
        가, 나, 글, _ = 판

        def 터짐(**_):
            raise RuntimeError("DB 장애")
        monkeypatch.setattr("app.api.routes.community.notifications.Notification", type("N", (), {
            "__init__": lambda self, **k: 터짐(), **{c: getattr(Notification, c) for c in (
                "id", "user_id", "actor_id", "kind", "post_id", "comment_id")}}))
        나.댓글쓰기(글["id"])
        나.하기(f"/posts/{글['id']}/like")


class Test좋아요는_묶어서:
    """글 하나에 좋아요가 서른 개 달리면 알림함이 그 글로만 가득 찼다."""

    def test_같은_글은_한_줄(self, 마당, 판):
        가, 나, 글, 댓글 = 판
        다, 라 = 마당.사람("다"), 마당.사람("라")
        둘째글 = 가.글쓰기()
        for 누구 in (나, 다, 라):
            누구.하기(f"/posts/{글['id']}/like")
        나.하기(f"/posts/{둘째글['id']}/like")
        나.하기(f"/comments/{댓글['id']}/like"); 다.하기(f"/comments/{댓글['id']}/like")
        assert [(n["kind"], n["post_id"], n["count"], n["actor_name"]) for n in _알림함(가)] == [
            ("comment_like", 글["id"], 2, "다"), ("post_like", 둘째글["id"], 1, "나"), ("post_like", 글["id"], 3, "라")]
        assert 가.받기("/notifications/unread-count")["count"] == 3, "종에 뜨는 수가 목록의 줄 수와 다르다"

    def test_읽음과_지우기는_묶음째로(self, 마당, 판):
        가, 나, 글, _ = 판
        다 = 마당.사람("다")
        for 누구 in (나, 다):
            누구.하기(f"/posts/{글['id']}/like"); 누구.댓글쓰기(글["id"])
        묶음 = next(n for n in _알림함(가) if n["kind"] == "post_like")
        가.하기(f"/notifications/{묶음['id']}/read")
        assert {n["kind"]: n["is_read"] for n in _알림함(가)} == {"post_like": True, "comment": False}
        assert 가.받기("/notifications/unread-count")["count"] == 2, "댓글 둘은 그대로 안 읽음"
        # 읽은 뒤 새 사람이 누르면 그 줄이 다시 안 읽음으로
        마당.사람("라").하기(f"/posts/{글['id']}/like")
        묶음 = next(n for n in _알림함(가) if n["kind"] == "post_like")
        assert (묶음["count"], 묶음["is_read"], 묶음["actor_name"]) == (3, False, "라")
        가.하기(f"/notifications/{묶음['id']}", 방법="DELETE")
        assert _쌓인것(가) == ["comment", "comment"]

    def test_쪽_나누기(self, 판):
        가, 나, 글, _ = 판
        for i in range(C._NOTI_PAGE_SIZE + 2):
            with 판_db() as s:
                s.add(Notification(user_id=가.번호, actor_id=나.번호, kind="comment", post_id=글["id"], preview=str(i)))
                s.commit()
        첫, 둘 = 가.받기("/notifications")["items"], 가.받기("/notifications", page=2)["items"]
        assert (len(첫), len(둘)) == (C._NOTI_PAGE_SIZE, 2) and [n["preview"] for n in 둘] == ["1", "0"]


def 판_db():
    from app.db.database import SessionLocal
    return SessionLocal()


class Test알림_설정:
    """설정을 화면에서만 걸러내면, 끈 알림도 DB에 계속 쌓이고 안 읽은 개수에
    잡힌다. 배지에 숫자가 떠서 눌렀더니 아무것도 없는 상태가 된다."""

    @pytest.mark.parametrize("종류", 종류들)
    def test_끈_종류는_아예_만들지_않는다(self, 마당, 판, 종류):
        가, 나, *_ = 판
        마당.보낸알림.clear()
        assert 가.하기("/notifications/settings", {종류: False}, 200, "PUT") == {k: k != 종류 for k in C._NOTI_KINDS}
        assert 가.받기("/notifications/settings")[종류] is False
        _반응(나, 종류, 판)
        assert _알림함(가) == [] and 마당.보낸알림 == [], f"{종류}를 껐는데도 알림이 쌓인다"
        _반응(나, "comment" if 종류 != "comment" else "follow", 판)
        assert len(_알림함(가)) == 1, "끄지 않은 종류까지 안 온다"

    @pytest.mark.parametrize("저장값", [None, "", "   ", ",,"])
    def test_설정한_적_없으면_전부_켜진_상태다(self, 판, 저장값):
        """기존 사용자에게 값을 채워 넣지 않아도 되도록 '끈 것'만 저장한다"""
        가, 나, *_ = 판
        with 판_db() as s:
            s.execute(text("UPDATE user_profiles SET noti_disabled = :v WHERE user_id = :u"), {"v": 저장값, "u": 가.번호})
            s.commit()
        assert all(가.받기("/notifications/settings").values())
        _반응(나, "post_like", 판)
        assert _쌓인것(가) == ["post_like"]

    def test_설정_항목이_화면과_같은_여섯_가지다(self):
        # dm(1:1 메시지)은 알림 목록에 안 쌓이고 휴대폰 알림만 — 그래도 끌 수 있어야 한다
        from app.api.routes.community.schemas import NotificationSettingsIn
        assert set(C._NOTI_KINDS) == set(NotificationSettingsIn.model_fields)
        assert set(C._NOTI_KINDS) == {"comment", "reply", "post_like", "comment_like", "follow", "dm"}
        assert all(getattr(NotificationSettingsIn(), k) for k in C._NOTI_KINDS), "기본은 모두 켜짐"

    def test_설정_저장에도_요청_제한이_있다(self):
        키 = "app.api.routes.community.notifications.update_notification_settings"
        assert C.limiter._route_limits.get(키), "설정 저장에 요청 제한이 없다"


class Test남의_것과_내_것:
    def test_로그인해야_한다(self, 마당):
        for 방법, 길 in (("GET", ""), ("GET", "/unread-count"), ("GET", "/settings"), ("PUT", "/settings"), ("POST", "/read-all"),
                       ("POST", "/1/read"), ("DELETE", "/read"), ("DELETE", "/1")):
            답 = 마당.손님.부르기(방법, "/notifications" + 길, **({"json": {}} if 방법 == "PUT" else {}))
            assert 답.status_code == 401, (방법, 길)

    def test_남의_알림은_못_읽음_처리하고_못_지운다(self, 마당, 판):
        """id 만 바꿔 부르는 것으로 되면 안 된다. 좋아요는 묶음째로 다루므로, 같은 글에 달린 남의 묶음에도 닿으면 안 된다."""
        가, 나, 글, _ = 판
        _반응(나, "post_like", 판); _반응(나, "comment", 판)
        번호들 = [n["id"] for n in _알림함(가)]
        for 번호 in 번호들:
            나.하기(f"/notifications/{번호}/read", 기대=404)
            나.하기(f"/notifications/{번호}", 방법="DELETE", 기대=404)
        나.하기("/notifications/read-all"); 나.하기("/notifications/read", 방법="DELETE")
        assert [n["is_read"] for n in _알림함(가)] == [False, False]
        가.하기("/notifications/99999999", 방법="DELETE", 기대=404)

    def test_모두_읽음과_읽은_것_지우기(self, 판):
        """안 읽은 것까지 쓸어 버리면 못 본 알림이 통째로 사라진다."""
        가, 나, *_ = 판
        _반응(나, "comment", 판); _반응(나, "follow", 판)
        가.하기(f"/notifications/{_알림함(가)[0]['id']}/read")
        assert 가.하기("/notifications/read", 방법="DELETE") == {"ok": True, "deleted": 1}
        assert _쌓인것(가) == ["comment"]
        가.하기("/notifications/read-all")
        assert 가.받기("/notifications/unread-count")["count"] == 0
        assert 가.하기("/notifications/read", 방법="DELETE")["deleted"] == 1 and _알림함(가) == []

    def test_읽은것_지우기가_id_경로보다_위에_있다(self):
        """/notifications/read 가 /notifications/{noti_id} 아래에 있으면 "read" 가 noti_id 로 먹혀 422 가 난다."""
        경로들 = [r.path[r.path.index("/notifications"):] for r in C.router.routes
                if "notifications" in getattr(r, "path", "") and "DELETE" in getattr(r, "methods", set())]
        assert 경로들.index("/notifications/read") < 경로들.index("/notifications/{noti_id}"), 경로들


def test_개수는_상한까지만_센다(판):
    """알림이 수만 건 쌓인 계정에서 매번 전체를 세면 부담이 크고, 화면에는 어차피 99+ 로만 보인다"""
    가, 나, 글, _ = 판
    with 판_db() as s:
        s.add_all([Notification(user_id=가.번호, actor_id=나.번호, kind="comment", post_id=글["id"]) for _ in range(120)])
        s.commit()
    assert 가.받기("/notifications/unread-count") == {"count": 99, "capped": True}


def test_알림_모델에_조회용_인덱스가_있다():
    # 안 읽은 개수는 화면이 떠 있는 내내 주기적으로 물어본다
    names = {ix.name for ix in Notification.__table__.indexes}
    assert "ix_notifications_user_unread" in names


def test_경로_파라미터_이름은_전부_ASCII다():
    """이 프로젝트는 함수·변수 이름을 한글로 쓴다. 그런데 **경로 안의
    파라미터 이름**만은 안 된다.

    실제로 사고가 났다. alerts.py 에 `/{알림id}` 로 적혀 있어서 시세
    알림의 끄기·고치기·지우기가 **전부 404** 였다. Starlette 의 경로
    컴파일러는 파라미터 이름에 [A-Za-z_][A-Za-z0-9_]* 만 받는다 —
    한글이면 이름을 못 읽어서 `/alerts/1` 이 매칭되지 않는다.

    조용히 망가지는 방식이 나빴다.
      · 라우트 목록에는 멀쩡히 뜬다
      · 응답이 우리가 쓴 '없는 알림입니다' 가 아니라 FastAPI 기본
        '{"detail":"Not Found"}' 라, 로그만 봐서는 원인이 안 보인다
      · 화면은 낙관 갱신으로 먼저 지워 놓고 404 를 받아 되돌리므로,
        사용자에게는 **'지웠는데 다시 살아난다'** 로 보인다

    그래서 소스를 훑어 못 박는다. 새 라우트에 한글 파라미터를 쓰면
    여기서 걸린다.
    """
    import pathlib
    import re

    뿌리 = pathlib.Path(__file__).resolve().parents[2] / "app"
    걸린것 = []
    for f in sorted(뿌리.rglob("*.py")):
        본문 = f.read_text(encoding="utf-8")
        for m in re.finditer(
            r'@\w+\.(get|post|put|patch|delete)\(\s*[\'"]([^\'"]*)[\'"]', 본문
        ):
            길 = m.group(2)
            for 이름 in re.findall(r"\{([^}:]+)", 길):
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", 이름):
                    줄 = 본문[: m.start()].count("\n") + 1
                    걸린것.append(f"{f.name}:{줄} {m.group(1).upper()} {길}")
    assert 걸린것 == [], (
        "경로 파라미터 이름에 ASCII 가 아닌 글자가 있습니다. "
        "Starlette 가 못 읽어서 그 라우트는 404 가 됩니다:\n  " + "\n  ".join(걸린것)
    )


def test_실제로_매칭되는지_경로표로_확인한다():
    """소스를 읽는 것만으로는 부족하다. 정말 매칭되는지 컴파일해 본다.

    파라미터가 하나뿐인 라우트를 골라, 그 자리에 1 을 넣은 주소가
    그 라우트에 걸리는지 본다."""
    import re

    from starlette.routing import compile_path

    from app.main import app

    안걸리는것 = []
    for r in app.routes:
        길 = getattr(r, "path", "")
        이름들 = re.findall(r"\{([^}:]+)", 길)
        if len(이름들) != 1:
            continue
        정규, _, 변환 = compile_path(길)
        if not 변환:
            안걸리는것.append(f"{길} — 파라미터를 못 읽음")
            continue
        시험 = re.sub(r"\{[^}]+\}", "1", 길)
        if not 정규.match(시험):
            안걸리는것.append(f"{길} — {시험} 가 안 걸림")
    assert 안걸리는것 == [], "매칭 안 되는 라우트:\n  " + "\n  ".join(안걸리는것)
