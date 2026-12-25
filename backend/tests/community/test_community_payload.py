"""
응답과 요청의 무게 — 첨부 이미지 상한, 오류 메시지, 좋아요 조회 방식.

셋 다 "동작은 하는데 규모가 커지면 무너지는" 종류라 테스트가 없으면
고쳐 놓아도 다음 수정에서 조용히 되돌아간다.
"""
import inspect

import pytest
from fastapi import HTTPException
from helpers import 원문, 한몸
from pydantic import ValidationError

from app.api.routes.community._common import _IMAGE_MAX_CHARS, _validate_uploaded_image
from app.api.routes.community.schemas import PostCreate, PostUpdate, ProfileUpdate

C = 한몸("app.api.routes.community")

작은사진 = "data:image/jpeg;base64,/9j/" + "A" * 200_000     # 화면이 실제로 만드는 크기(앞 넉 자가 JPEG 표시다)
# 상한이 터무니없이 커지면 아래에서 그 크기만큼 문자열을 만들다 테스트가 멈춘다.
# 상한 자체가 의미 있는 범위인지 먼저 확인하고 그 안에서만 큰 값을 만든다
_상한_최대 = 4_000_000
큰사진 = "data:image/jpeg;base64,/9j/" + "A" * (min(_IMAGE_MAX_CHARS, _상한_최대) + 1)


class Test첨부_이미지_크기:
    def test_상한이_의미_있는_범위에_있다(self):
        # 화면이 만드는 크기(약 200KB)보다는 크고, 피드 응답을 망칠 만큼
        # 크지는 않아야 한다
        assert 300_000 < _IMAGE_MAX_CHARS <= _상한_최대, (
            f"이미지 상한이 {_IMAGE_MAX_CHARS}자다 — 사실상 제한이 없거나 너무 빡빡하다"
        )

    def test_화면이_만드는_크기는_통과한다(self):
        # 800px·품질 0.7 JPEG는 보통 200KB 안쪽이다
        assert _validate_uploaded_image(작은사진) == 작은사진
        assert PostCreate(body="사진 글", image=작은사진).image == 작은사진

    def test_상한을_넘는_사진은_막는다(self):
        # 글 이미지에는 상한이 아예 없었다. API를 직접 부르면 수십 MB짜리 글을
        # 만들 수 있었고, 그 글은 목록에 뜨는 것만으로 모든 사용자의 피드
        # 응답에 그대로 실려 나간다
        with pytest.raises(HTTPException) as e:
            _validate_uploaded_image(큰사진)
        assert e.value.status_code == 422

    @pytest.mark.parametrize("모델, 필드", [
        (PostCreate,    "image"),
        (PostCreate,    "images"),
        (PostUpdate,    "image"),
        (PostUpdate,    "images"),
        (ProfileUpdate, "avatar_url"),
    ])
    def test_스키마_단계에서도_걸린다(self, 모델, 필드):
        # 검증 함수까지 가기 전에 막아야 거대한 본문을 파싱하지 않는다
        with pytest.raises(ValidationError):
            모델(**{"body": "x", 필드: [큰사진] if 필드 == "images" else 큰사진})

    def test_글과_프로필이_같은_상한을_쓴다(self):
        # 예전에는 프로필 사진에만 상한이 있었다
        한도 = ProfileUpdate.model_fields["avatar_url"].metadata
        assert any(getattr(m, "max_length", None) == _IMAGE_MAX_CHARS for m in 한도)


class Test오류_메시지:
    def test_DB_오류_원문이_사용자에게_가지_않는다(self):
        # 예전에는 예외 원문을 그대로 돌려줘 테이블·컬럼 구조가 노출됐다
        src = inspect.getsource(C.create_post)
        assert "type(e).__name__" not in src
        assert "str(e)" not in src
        assert "log.exception" in src, "원인을 서버 로그에도 안 남기면 디버깅이 불가능해진다"


class Test좋아요_조회:
    def test_목록은_좋아요_행을_통째로_읽지_않는다(self):
        # 좋아요 5천 개짜리 글이 한 페이지에 몇 개만 있어도 수만 행을 읽었다.
        # 화면에 필요한 건 '내가 눌렀는가' 한 줄뿐이다
        전체 = 원문("app.api.routes.community")
        assert "selectinload(StockPost.likes)" not in 전체
        assert "selectinload(StockComment.likes)" not in 전체

    def test_손님과_빈_목록은_질의조차_하지_않는다(self):
        class _NoQuery:
            def query(self, *a, **k): raise AssertionError("물을 것이 없는데 물었다")
        공통 = {"items": [{"id": 1, "user_id": 2, "poll": None}]}
        assert C._개인화(_NoQuery(), None, 공통) is 공통
        assert C._개인화(_NoQuery(), 7, {"items": []}) == {"items": []}
        assert C._숫자와_내것(_NoQuery(), 7, []) == {}
        assert C._투표집계(_NoQuery(), 7, []) == ({}, {})
        assert C._덧칠(_NoQuery(), None, 1, [{"id": 1}]) == [{"id": 1}] and C._덧칠(_NoQuery(), 7, 1, []) == []
