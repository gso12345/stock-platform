"""
화면과 서버의 입력 길이 제한이 같은 값인지.

화면은 본문을 5000자까지 받아들이는데 서버는 2000자에서 거부했다. 2500자를 쓰고
등록을 누르면 "게시글 작성에 실패했습니다"만 뜨고, 쓴 내용이 왜 막혔는지 알 수
없었다. 두 숫자가 각자 파일에 흩어져 있어서 생긴 일이라, 어긋나면 여기서 걸린다.

화면 쪽 글을 직접 읽는다(helpers.화면글). 언어가 달라 타입으로는 묶을 수 없고,
어긋나도 오류가 나지 않아 사람이 알아채기 어려운 종류이기 때문이다.
"""
import re

import pytest
from helpers import 한몸, 화면글

C = 한몸("app.api.routes.community")


def _frontend_limits() -> dict:
    src = 화면글("constants/community.ts")
    return {m.group(1): int(m.group(2))
            for m in re.finditer(r"export const (\w+)\s*=\s*(\d+);", src)}


@pytest.fixture(scope="module")
def 화면():
    return _frontend_limits()


@pytest.mark.parametrize("이름, 서버값", [
    ("BODY_MAX",            lambda: C._BODY_MAX),
    ("TITLE_MAX",           lambda: C._TITLE_MAX),
    ("COMMENT_MAX",         lambda: C._COMMENT_MAX),
    ("PHOTO_MAX",           lambda: C.사진최대),
])
def test_길이_제한이_서버와_같다(화면, 이름, 서버값):
    assert 이름 in 화면, f"{이름}이 프런트엔드 상수에서 사라졌다"
    assert 화면[이름] == 서버값(), (
        f"{이름}: 화면 {화면[이름]}자 / 서버 {서버값()}자 — "
        "화면에서 통과한 글이 서버에서 거부된다"
    )


def test_메시지_길이가_서버와_같다(화면):
    """화면이 1,000자 넘게 받으면 보내기를 눌렀을 때야 거부된다 — 쓴 글이 왜 안 가는지 모른다"""
    from app.api.routes import dm as D
    assert 화면.get("DM_MAX") == D.메시지_최대


def test_사진을_다_붙인_글이_요청_한도_안에_든다(화면):
    """서버는 요청 하나를 1MB 까지 받는다(core/body_limit). 화면은 사진 여러 장을 합쳐 그 안에 들게 줄여 보낸다 —
    나머지(본문 2,000자·태그·투표·포트폴리오)가 쓸 자리도 남긴다."""
    from app.core.body_limit import 본문최대
    m = re.search(r"PHOTOS_MAX_CHARS\s*=\s*([\d_]+)", 화면글("utils/image.ts"))
    assert m, "PHOTOS_MAX_CHARS 를 찾지 못했다"
    assert int(m.group(1).replace("_", "")) + 100_000 <= 본문최대


def test_투표_보기_개수가_서버와_같다(화면):
    from app.api.routes.community.schemas import PollIn
    한도 = PollIn.model_fields["options"].metadata
    최소 = next(getattr(m, "min_length") for m in 한도 if hasattr(m, "min_length"))
    최대 = next(getattr(m, "max_length") for m in 한도 if hasattr(m, "max_length"))
    assert 화면["POLL_OPTION_MIN_COUNT"] == 최소
    assert 화면["POLL_OPTION_MAX_COUNT"] == 최대


def test_알림_종류가_화면과_같다():
    """서버에만 종류를 추가하면 설정에서 끌 수 없는 알림이 생기고,
    화면에만 추가하면 켜도 오지 않는 스위치가 생긴다. 둘 다 오류가 나지 않는다."""
    src = 화면글("constants/notifications.ts")
    m = re.search(r"NOTIFICATION_KINDS:\s*NotificationKind\[\]\s*=\s*\[(.*?)\]", src, re.S)
    assert m, "NOTIFICATION_KINDS를 찾지 못했다"
    화면 = [x.strip().strip('"') for x in m.group(1).split(",") if x.strip()]
    assert 화면 == list(C._NOTI_KINDS), f"화면 {화면} / 서버 {list(C._NOTI_KINDS)}"

    # 각 종류의 문구도 빠짐없이 있어야 한다 — 없으면 알림이 엉뚱한 문구로 표시된다
    for kind in C._NOTI_KINDS:
        assert re.search(rf"\b{kind}:\s*\{{", src), f"{kind}의 문구가 화면에 없다"


def test_화면이_줄인_사진_한_장이_서버_한도_안에_든다(화면):
    """화면은 사진 여러 장을 합쳐 요청 하나에 들게 줄인다(utils/image.ts) — 한 장은 그것을 장수로 나눈 만큼이다.
    서버의 한 장 한도보다 크면, 글을 다 쓰고 등록할 때 실패한다."""
    m = re.search(r"PHOTOS_MAX_CHARS\s*=\s*([\d_]+)", 화면글("utils/image.ts"))
    assert m, "PHOTOS_MAX_CHARS 를 찾지 못했다"
    assert int(m.group(1).replace("_", "")) // 화면["PHOTO_MAX"] <= C._IMAGE_MAX_CHARS


def test_별명이_없을_때의_이름이_화면과_같다():
    """내 정보에서 별명을 지우면 화면이 미리 보여 주는 이름 — 저장한 뒤 다른 이름이 되면 안 된다"""
    from app.core.names import 보이는이름
    m = re.search(r"번호이름 = .*?`([^`]+)`", 화면글("hooks/useMyProfile.ts"))
    assert m, "번호이름을 찾지 못했다"
    assert m.group(1).replace("${번호}", "12") == 보이는이름(12, None)
