"""커뮤니티가 받는 값과 한도. 화면(frontend/src/constants/community.ts)과 같은 숫자를 쓴다."""
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from ._common import _IMAGE_MAX_CHARS
from .photos import 사진최대

_사진 = Annotated[str, StringConstraints(min_length=1, max_length=_IMAGE_MAX_CHARS)]

# ── 첨부물 ────────────────────────────────────────────────────
#
# 첨부물(투표·종목태그·포트폴리오)은 예전에 dict/list 라는 것만 확인하고 내부 구조를
# 전혀 보지 않았다. 그래서 options 자리에 숫자를 넣으면 목록을 만들 때 len()이 터져
# 피드와 모든 종목 커뮤니티가 500으로 죽었다. 자기 글 하나를 정상 API로 수정하는
# 것만으로 가능했고, 같은 목록에 있던 남의 글까지 함께 보이지 않게 됐다.
# 화면이 실제로 만들 수 있는 형태만 받도록 스키마를 고정한다.

class PollIn(BaseModel):
    """투표 — 화면에서는 질문 1개 + 보기 2~4개만 만들 수 있다"""
    model_config = ConfigDict(extra="ignore")
    question: str = Field(..., max_length=100)
    options:  list[str] = Field(..., min_length=2, max_length=4)

    @field_validator("options")
    @classmethod
    def _options_ok(cls, v: list[str]) -> list[str]:
        cleaned = [o.strip() for o in v if isinstance(o, str) and o.strip()]
        if len(cleaned) < 2:
            raise ValueError("투표 보기는 2개 이상 입력해 주세요")
        if any(len(o) > 50 for o in cleaned):
            raise ValueError("투표 보기는 50자 이내로 입력해 주세요")
        return cleaned


# 종목코드는 형식을 강제하지 않는다. 내 자산의 현금 항목은 symbol이 "현금"이라
# 영문·숫자만 허용하면 현금이 들어간 포트폴리오는 공유 자체가 막힌다.
# 여기서 막아야 하는 건 표기 형식이 아니라 '터지거나 화면을 밀어버리는 값'이다.
_SymbolIn = Field(..., min_length=1, max_length=40)


class TagIn(BaseModel):
    """종목 태그 — 글에 붙는 종목 참조"""
    model_config = ConfigDict(extra="ignore")
    symbol: str = _SymbolIn
    market: Literal["KR", "US", "ETF"]
    name:   Optional[str] = Field(None, max_length=100)


class PortfolioItemIn(BaseModel):
    """포트폴리오 첨부 — 화면에서 보유 종목을 골라 붙인다"""
    model_config = ConfigDict(extra="ignore")
    symbol:    str = _SymbolIn
    market:    Literal["KR", "US", "ETF"]
    name:      str = Field("", max_length=100)
    #: 전체에서 차지하는 비중(0~1). 화면이 지금 시세로 셈해 보낸다. 없으면 서버가 아래 금액으로 낸다
    weight:    Optional[float] = Field(None, ge=0, le=1)
    shares:    float = Field(0, ge=0, le=1e12)
    avg_price: float = Field(0, ge=0, le=1e12)
    currency:  Optional[str] = Field(None, max_length=8)
    input_exchange_rate: Optional[float] = Field(None, ge=0, le=1e6)
    current_price:       Optional[float] = Field(None, ge=0, le=1e12)
    asset_class:         Optional[str] = Field(None, max_length=20)


# 본문·제목·댓글 길이 — 작성과 수정이 같은 기준을 쓰도록 한곳에 둔다
_BODY_MAX, _TITLE_MAX, _COMMENT_MAX = 2000, 100, 500
_TAGS_MAX, _PORTFOLIO_MAX = 60, 50


def _check_body(v: str) -> str:
    v = (v or "").strip()
    if not v:
        raise ValueError("내용을 입력해 주세요")
    if len(v) > _BODY_MAX:
        raise ValueError(f"내용은 {_BODY_MAX}자 이내로 입력해 주세요")
    return v


def _check_title(v: str) -> str:
    v = (v or "").strip()
    if len(v) > _TITLE_MAX:
        raise ValueError(f"제목은 {_TITLE_MAX}자 이내로 입력해 주세요")
    return v


def _check_comment(v: str) -> str:
    v = (v or "").strip()
    if not v:
        raise ValueError("내용을 입력해 주세요")
    if len(v) > _COMMENT_MAX:
        raise ValueError(f"댓글은 {_COMMENT_MAX}자 이내로 입력해 주세요")
    return v


class PostCreate(BaseModel):
    title:     str = ""
    body:      str = ""
    content:   str = ""  # backwards compat: old frontend sends {content}
    image:     str = Field("", max_length=_IMAGE_MAX_CHARS)      # 예전 화면은 사진 하나를 여기로 보낸다
    #: 사진들(data:image/…) — 보일 차례대로
    images:    list[_사진] = Field(default_factory=list, max_length=사진최대)
    poll:      Optional[PollIn] = None
    # 직접 붙이는 태그는 화면에서 5개까지지만, 포트폴리오 공유는 보유 종목
    # 수만큼 태그가 자동으로 붙는다. 5로 잡으면 종목이 많은 사람은 공유가 막힌다.
    tags:      list[TagIn] = Field(default_factory=list, max_length=_TAGS_MAX)
    portfolio: Optional[list[PortfolioItemIn]] = Field(None, max_length=_PORTFOLIO_MAX)
    #: 수량·평균단가까지 보일까. 고르지 않으면 비중만 담는다(shared_portfolio)
    portfolio_amounts: bool = False

    @model_validator(mode="before")
    @classmethod
    def _compat_content(cls, data):
        if isinstance(data, dict) and not data.get("body", "").strip() and data.get("content", "").strip():
            data = dict(data)
            data["body"] = data["content"]
        return data

    _body  = field_validator("body")(classmethod(lambda cls, v: _check_body(v)))
    _title = field_validator("title")(classmethod(lambda cls, v: _check_title(v)))

class CommentCreate(BaseModel):
    content:   str
    parent_id: Optional[int] = None
    _content = field_validator("content")(classmethod(lambda cls, v: _check_comment(v)))

class ProfileUpdate(BaseModel):
    nickname:     Optional[str] = None
    avatar_color: Optional[int] = None
    bio:          Optional[str] = None
    avatar_url:   Optional[str] = Field(None, max_length=_IMAGE_MAX_CHARS)


# ── 게시글 수정 ────────────────────────────────────────────────
class PostUpdate(BaseModel):
    """수정에도 작성과 동일한 제한을 건다.
    예전에는 검증이 하나도 없어서 '정상 작성 → 즉시 수정'만으로 글자수 제한을
    우회할 수 있었다 (본문 100만자 저장이 실제로 가능했다)."""
    title: str = ""
    body:  str = ""
    tags:  Optional[list[TagIn]] = Field(None, max_length=_TAGS_MAX)
    poll:  Optional[PollIn] = None
    image: Optional[str] = Field(None, max_length=_IMAGE_MAX_CHARS)      # 예전 화면(posts._새사진목록)
    #: 고친 뒤의 사진들 — 남길 사진은 받은 주소 그대로, 새 사진은 data:image/…. 보일 차례대로. 없으면 사진은 그대로 둔다
    images: Optional[list[_사진]] = Field(None, max_length=사진최대)

    _body  = field_validator("body")(classmethod(lambda cls, v: _check_body(v)))
    _title = field_validator("title")(classmethod(lambda cls, v: _check_title(v)))


# ── 좋아요·저장 ───────────────────────────────────────────────
class LikeIn(BaseModel):
    """켜려는지 끄려는지. 화면이 보이는 상태를 함께 보내면 두 번 눌려도 어긋나지 않는다."""
    liked: bool


class SaveIn(BaseModel):
    saved: bool


# ── 댓글 수정 ─────────────────────────────────────────────────
class CommentUpdate(BaseModel):
    content: str
    _content = field_validator("content")(classmethod(lambda cls, v: _check_comment(v)))


class NotificationSettingsIn(BaseModel):
    """켜진 종류만 받는다. 화면의 스위치와 그대로 대응한다."""
    model_config = ConfigDict(extra="ignore")
    comment:      bool = True
    reply:        bool = True
    post_like:    bool = True
    comment_like: bool = True
    follow:       bool = True
    dm:           bool = True


# ── 신고 ─────────────────────────────────────────────────────────────────────

class ReportIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=200)
