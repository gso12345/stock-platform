"""글·댓글을 답으로 바꾸기 — 종목 이름 붙이기, 투표 집계, 보는 사람마다 다른 것 붙이기."""
from typing import Optional

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import Session

from app.core.names import 보이는이름
from app.models.community import StockComment, StockPost, StockPostLike, StockPostPollVote, StockPostSave
from app.services.listings import ticker_service as _종목목록

from ._common import _COMMENT_VISIBLE, _사진주소
from .blocks import 내가막은칸
from .content import decode_content
from .photos import 사진주소들
from .shared_portfolio import 보일것


def get_kr_db() -> list[dict]:
    """국내 상장 목록 — **읽는 중이면 기다리지 않는다**.

    ticker_service.get_kr_db 는 목록을 아직 안 읽었으면 그 자리에서 DB 를 읽고, 묵었으면 KRX 까지 나간다(잠금도
    없어 동시에 여럿이 같은 일을 한다). 서버는 시작할 때 뒤에서 목록을 읽는데(init_ticker_db), 그 사이에 들어온
    첫 피드가 이름 하나 찾으려고 그 값을 통째로 치렀다(점검: 재시작 직후 첫 피드가 느렸다). 그동안은 내장
    목록으로 찾고, 다 읽으면 그 목록으로 — 이름을 못 찾으면 화면이 코드를 쓴다."""
    return _종목목록.들고있는_국내()

#: (상장 목록의 id, 코드 → 이름) — 목록을 새로 받으면(다른 리스트가 되면) 다시 만든다
_kr_이름표: tuple[int, dict[str, str]] | None = None


def _kr_name(symbol: str) -> str | None:
    """국내 종목코드 → 이름.

    상장 목록은 '005930.KS' 처럼 시장 꼬리를 붙여 두고 코드는 따로(c) 둔다. 예전에는 꼬리 붙은 것과만
    견줘서, 글에 저장된 '005930' 으로는 한 번도 못 찾았다 — 태그 이름도 늘 비어 코드로 나갔다.
    글 스무 개마다 2,900줄을 훑지 않게 코드 → 이름 표를 한 번 만들어 둔다."""
    global _kr_이름표
    코드 = (symbol or "").split(".")[0]
    if not 코드:
        return None
    try:
        목록 = get_kr_db()
        if _kr_이름표 is None or _kr_이름표[0] != id(목록):
            표: dict[str, str] = {}
            for t in 목록:
                c = t.get("c") or (t.get("s") or t.get("symbol") or "").split(".")[0]
                n = t.get("n") or t.get("name")
                if c and n:
                    표.setdefault(c, n)
            _kr_이름표 = (id(목록), 표)
        return _kr_이름표[1].get(코드)
    except Exception:
        return None

def _종목이름(symbol: str, market: str) -> str | None:
    """글 머리에 코드 대신 보여 줄 이름 — 국내는 상장 목록, 해외는 한글 이름.

    피드 카드가 'KR 005930' 처럼 코드만 보여 줘서, 무슨 종목 글인지 알려면
    코드를 외우고 있어야 했다. 이름을 모르면 None — 화면이 코드를 쓴다."""
    if market == "KR" or symbol[:1].isdigit():      # 국내 ETF 도 숫자로 시작한다(069500 · 0167A0). 해외는 글자로 시작한다
        return _kr_name(symbol)
    try:
        from app.services.screening.service import 한글이름
        return 한글이름(symbol)
    except Exception:
        return None


def _이름붙이기(종목들: list) -> list:
    """태그·포트폴리오에 종목 이름을 붙인다 — 이름이 없거나 코드가 그대로 이름 자리에 있으면 상장 목록에서 찾는다.
    해외 종목은 한글 이름을 먼저 쓴다(글을 쓸 때 적힌 이름은 영문 검색 결과일 수 있다)."""
    result = []
    for t in 종목들:
        if isinstance(t, dict) and t.get("symbol"):
            코드 = str(t["symbol"])
            있던이름 = t.get("name") if t.get("name") != 코드 else None
            해외 = t.get("market") in ("US", "ETF") and not 코드[:1].isdigit()
            이름 = (_종목이름(코드, "US") if 해외 else 있던이름 or _종목이름(코드, "KR")) or 있던이름
            t = {**t, "name": 이름} if 이름 else t
        result.append(t)
    return result


def _숫자와_내것(db: Session, uid: int, post_ids: list) -> dict[int, tuple[int, int, bool, bool, bool]]:
    """글마다 (좋아요 수, 댓글 수, 내가 눌렀나, 내가 저장했나, 글쓴이를 내가 막았나) — 한 번의 질의로.

    '내가 눌렀나' 만 묻던 자리에 숫자 둘을 같이 싣는다. 댓글 수는 목록과 같은 조건(지운 것·가린 것 빼고)으로 센다 —
    목록과 글 상세의 숫자가 달라지면 안 된다."""
    if not post_ids:
        return {}
    댓글수 = (select(func.count(StockComment.id))
              .where(StockComment.post_id == StockPost.id, *_COMMENT_VISIBLE)
              .correlate(StockPost)
              .scalar_subquery())
    내가눌렀나 = (exists().where(StockPostLike.post_id == StockPost.id, StockPostLike.user_id == uid)
                  .correlate(StockPost))
    저장했나 = (exists().where(StockPostSave.post_id == StockPost.id, StockPostSave.user_id == uid)
                .correlate(StockPost))
    행 = (db.query(StockPost.id, StockPost.like_count, 댓글수, 내가눌렀나, 저장했나,
                   내가막은칸(uid, StockPost.user_id).correlate(StockPost))
            .filter(StockPost.id.in_(post_ids))
            .all())
    return {r[0]: (r[1] or 0, r[2] or 0, bool(r[3]), bool(r[4]), bool(r[5])) for r in 행}


def _투표집계(db: Session, uid: Optional[int], 투표글: list) -> tuple[dict[int, dict[int, int]], dict[int, int]]:
    """({글: {항목: 표 수}}, {글: 내가 고른 항목}) — 한 번의 질의로.

    '내가 어디에 투표했나' 만 묻던 자리에 항목별 표 수를 같이 싣는다."""
    if not 투표글:
        return {}, {}
    표: dict[int, dict[int, int]] = {}
    내투표: dict[int, int] = {}
    for 글, 항목, 수, 내것 in (
        db.query(StockPostPollVote.post_id, StockPostPollVote.option_index,
                 func.count(StockPostPollVote.id),
                 func.sum(case((StockPostPollVote.user_id == uid, 1), else_=0)))
          .filter(StockPostPollVote.post_id.in_(투표글))
          .group_by(StockPostPollVote.post_id, StockPostPollVote.option_index)
          .all()
    ):
        표.setdefault(글, {})[항목] = 수
        if 내것:
            내투표[글] = 항목
    return 표, 내투표


def _투표답(투표: dict, 표: dict[int, int], 내투표: Optional[int]) -> dict:
    보기 = 투표.get("options") or []
    return {"question": 투표.get("question", ""),
            "options":  보기,
            "counts":   [표.get(i, 0) for i in range(len(보기))],
            # 총계는 모든 표(범위를 벗어난 옛 표 포함)
            "total":    sum(표.values()),
            "my_vote":  내투표}


def _개인화(db: Session, uid: Optional[int], 공통: dict) -> dict:
    """캐시에서 꺼낸 공통 목록에 '나에게만 해당하는 것'을 덧칠한다.

    사람마다 다른 건 다섯 가지뿐이다 — 좋아요를 눌렀는지, 저장했는지, 내 글인지, 어느 항목에 투표했는지, 내가 막은
    사람의 글인지(그 글은 뺀다). 나머지는 누가 보든 같으므로 캐시에서 그대로 쓴다.

    숫자(좋아요·댓글·투표 수)는 여기서 새로 센다. 캐시는 15분을 사는데 숫자가
    바뀔 때는 캐시를 버리지 않는다. 그래서 좋아요를 누르고 목록을 새로 받으면
    하트는 빨간데 숫자는 누르기 전 값(0이면 '좋아요' 글자)으로 돌아갔고, 투표는
    내가 고른 칸이 0% 로 보였다. '내가 눌렀나·어디 투표했나' 를 묻던 질의에
    숫자를 같이 실어서, DB 왕복 횟수는 예전과 같다.

    비로그인이면 덧칠할 것이 없어 DB 를 아예 보지 않는다 — 누를 수 없으니
    숫자가 조금 늦어도 '눌렀는데 되돌아가는' 일은 없다."""
    items = 공통.get("items") or []
    if not uid or not items:
        return 공통

    숫자 = _숫자와_내것(db, uid, [it["id"] for it in items])
    # 투표가 붙은 글에만 묻는다
    표, 내투표 = _투표집계(db, uid, [it["id"] for it in items if it.get("poll")])

    새items = []
    for it in items:
        새 = {**it, "liked": False, "saved": False, "is_mine": it.get("user_id") == uid}
        # 캐시에 담긴 뒤 지워진 글이면 행이 없다 — 숫자는 캐시 값 그대로 둔다
        if it["id"] in 숫자:
            새["like_count"], 새["comment_count"], 새["liked"], 새["saved"], 막음 = 숫자[it["id"]]
            if 막음:
                continue
        if it.get("poll"):
            새["poll"] = _투표답(it["poll"], 표.get(it["id"], {}), 내투표.get(it["id"]))
        새items.append(새)
    return {**공통, "items": 새items}


# ── 직렬화 ────────────────────────────────────────────────────
def _ser_post(글, uid: Optional[int], 프로필=None, *, 댓글수: int = 0, 표: Optional[dict] = None,
              내투표: Optional[int] = None, 좋아요: bool = False, 저장: bool = False,
              팔로우: Optional[bool] = None) -> dict:
    """글 한 줄(load.글목록 의 질의 줄) → 답.

    사진은 싣지 않고 주소(images)만 보낸다 — 사진이 본문에 들어 있던 때는 글 스무 개를 부르면 사진 스무 장이 통째로
    따라와 목록 하나에 수 MB 가 오갔다. 사진은 화면에 들어올 때 브라우저가 따로 받는다."""
    담긴글 = decode_content(글.content)
    사진들 = 사진주소들(글.id, 담긴글, bool(글.has_image))
    포트폴리오 = 보일것(담긴글)
    답 = {
        "id":            글.id,
        "symbol":        글.symbol,
        "market":        글.market,
        "name":          _종목이름(글.symbol, 글.market),
        "user_id":       글.user_id,
        "username":      보이는이름(글.user_id, 프로필.nickname if 프로필 else None),
        "avatar_color":  프로필.avatar_color if 프로필 else 0,
        "avatar_url":    _사진주소(프로필),
        "title":         담긴글["title"],
        "body":          담긴글["body"],
        "images":        사진들,
        # 예전 화면이 열려 있는 동안 보는 칸 — 사진은 /community/posts/{id}/image 로 받는다
        "image":         "",
        "has_image":     bool(사진들),
        "poll":          _투표답(담긴글["poll"], 표 or {}, 내투표) if 담긴글.get("poll") else None,
        "tags":          _이름붙이기(담긴글.get("tags") or []),
        "portfolio":     _이름붙이기(포트폴리오) if 포트폴리오 else None,
        "portfolio_amounts": bool(포트폴리오 and 담긴글.get("portfolio_amounts")),
        "like_count":    글.like_count or 0,
        "comment_count": 댓글수,
        "view_count":    글.view_count or 0,
        "liked":         좋아요,
        "saved":         저장,
        "created_at":    글.created_at.isoformat(),
        "is_mine":       글.user_id == uid if uid else False,
    }
    if 팔로우 is not None:
        답["is_following"] = 팔로우
    return 답


def _ser_comment(줄, 프로필, 부모: Optional[int] = None) -> dict:
    """댓글 한 줄 → 답. 보는 사람마다 다른 것(liked·is_mine)은 비워 둔다 — 여럿이 같이 보는 답이다(comments._덧칠)."""
    return {
        "id":           줄.id,
        "parent_id":    부모,
        "user_id":      줄.user_id,
        "username":     보이는이름(줄.user_id, 프로필.nickname if 프로필 else None),
        "avatar_color": 프로필.avatar_color if 프로필 else 0,
        "avatar_url":   _사진주소(프로필),
        "content":      줄.content,
        "like_count":   줄.like_count or 0,
        "liked":        False,
        "created_at":   줄.created_at.isoformat(),
        "is_mine":      False,
        "replies":      [],
    }
