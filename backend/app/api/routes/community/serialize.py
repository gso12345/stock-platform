"""글·댓글을 답으로 바꾸기 — 종목 이름 붙이기, 댓글 수·좋아요·투표 집계, 보는 사람마다 다른 것 붙이기."""
from typing import Optional

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import Session

from app.models.community import (
    StockComment,
    StockCommentLike,
    StockPost,
    StockPostLike,
    StockPostPollVote,
    UserFollow,
)
from app.services.listings import ticker_service as _종목목록

from ._common import _사진주소, display_name, get_profile
from .content import decode_content


def get_kr_db() -> list[dict]:
    """국내 상장 목록 — **읽는 중이면 기다리지 않는다**.

    ticker_service.get_kr_db 는 목록을 아직 안 읽었으면 그 자리에서 DB 를 읽고, 묵었으면 KRX 까지 나간다(잠금도
    없어 동시에 여럿이 같은 일을 한다). 서버는 시작할 때 뒤에서 목록을 읽는데(init_ticker_db), 그 사이에 들어온
    첫 피드가 이름 하나 찾으려고 그 값을 통째로 치렀다(점검: 재시작 직후 첫 피드가 느렸다). 그동안은 내장
    목록으로 찾고, 다 읽으면 그 목록으로 — 이름을 못 찾으면 화면이 코드를 쓴다."""
    return _종목목록._kr_db or _종목목록.KR_TICKERS_BUILTIN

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
    if market == "KR" or symbol.isdigit():      # 국내 ETF 도 숫자 코드다
        return _kr_name(symbol)
    try:
        from app.services.screening.service import 한글이름
        return 한글이름(symbol)
    except Exception:
        return None


def _enrich_tags(tags: list) -> list:
    result = []
    for t in tags:
        if isinstance(t, dict) and t.get("market") == "KR" and not t.get("name"):
            name = _kr_name(t.get("symbol", ""))
            t = {**t, "name": name} if name else t
        elif isinstance(t, dict) and t.get("market") in ("US", "ETF") and t.get("symbol"):
            # 해외 종목 태그는 한글 이름 — 글을 쓸 때 적힌 이름은 영문(검색 결과)일 수 있다
            from app.services.listings.ticker_service import ko_name
            name = ko_name(str(t["symbol"]))
            t = {**t, "name": name} if name else t
        result.append(t)
    return result


def _댓글수(db: Session, post_ids: list[int]) -> dict[int, int]:
    """글 여러 건의 댓글 수를 한 번에 센다.

    예전에는 raw SQL 의 `post_id = ANY(:ids)` 를 썼다. ANY 는 PostgreSQL
    전용이라 SQLite 에서는 'no such function: ANY' 로 죽는다 — 프로덕션은
    멀쩡한데 로컬에서 글이 하나라도 있으면 피드가 통째로 500 이었다.
    ORM 의 in_() 로 바꾸면 두 곳 다 같은 SQL 로 나간다."""
    if not post_ids:
        return {}
    행 = (
        db.query(StockComment.post_id, func.count(StockComment.id))
          .filter(StockComment.post_id.in_(post_ids),
                  StockComment.is_deleted.isnot(True),
                  StockComment.is_blinded.isnot(True))
          .group_by(StockComment.post_id)
          .all()
    )
    return {r[0]: r[1] for r in 행}

# ── 좋아요 여부 조회 ──────────────────────────────────────────
def _liked_post_ids(db: Session, uid: Optional[int], post_ids: list) -> set:
    """이 목록 중 내가 좋아요한 글의 id만 뽑는다.

    예전에는 글마다 좋아요 행을 통째로 불러와(selectinload) 그 안에서 내 id를
    찾았다. 화면에 필요한 건 '내가 눌렀는가' 한 줄인데, 좋아요 5천 개짜리 글이
    한 페이지에 몇 개만 있어도 수만 행을 읽어 버린다. 개수는 like_count 컬럼에
    이미 있으므로 내 것만 물어보면 된다."""
    if not uid or not post_ids:
        return set()
    rows = db.query(StockPostLike.post_id).filter(
        StockPostLike.user_id == uid, StockPostLike.post_id.in_(post_ids)
    ).all()
    return {r[0] for r in rows}


def _liked_comment_ids(db: Session, uid: Optional[int], comment_ids: list) -> set:
    """댓글도 같은 이유로 내가 누른 것만 조회한다"""
    if not uid or not comment_ids:
        return set()
    rows = db.query(StockCommentLike.comment_id).filter(
        StockCommentLike.user_id == uid, StockCommentLike.comment_id.in_(comment_ids)
    ).all()
    return {r[0] for r in rows}


def _숫자와_내좋아요(db: Session, uid: int, post_ids: list) -> dict[int, tuple[int, int, bool]]:
    """글마다 (좋아요 수, 댓글 수, 내가 눌렀나) — 한 번의 질의로.

    '내가 눌렀나' 만 묻던 자리에 숫자 둘을 같이 싣는다. 댓글 수는 _댓글수 와
    같은 조건(지운 것·가린 것 빼고)으로 센다 — 목록과 글 상세의 숫자가 달라지면
    안 된다."""
    if not post_ids:
        return {}
    댓글수 = (select(func.count(StockComment.id))
              .where(StockComment.post_id == StockPost.id,
                     StockComment.is_deleted.isnot(True),
                     StockComment.is_blinded.isnot(True))
              .correlate(StockPost)
              .scalar_subquery())
    내가눌렀나 = (exists().where(StockPostLike.post_id == StockPost.id,
                               StockPostLike.user_id == uid)
                  .correlate(StockPost))
    행 = (db.query(StockPost.id, StockPost.like_count, 댓글수, 내가눌렀나)
            .filter(StockPost.id.in_(post_ids))
            .all())
    return {r[0]: (r[1] or 0, r[2] or 0, bool(r[3])) for r in 행}


def _투표집계(db: Session, uid: int, 투표글: list) -> tuple[dict[int, dict[int, int]], dict[int, int]]:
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


def _개인화(db: Session, uid: Optional[int], 공통: dict, 팔로우: bool = True) -> dict:
    """캐시에서 꺼낸 공통 목록에 '나에게만 해당하는 것'을 덧칠한다.

    사람마다 다른 건 네 가지뿐이다 — 좋아요를 눌렀는지, 내 글인지,
    그 사람을 팔로우 중인지, 어느 항목에 투표했는지. 나머지는 누가 보든
    같으므로 캐시에서 그대로 쓴다.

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

    post_ids = [it["id"] for it in items]
    user_ids = {it.get("user_id") for it in items if it.get("user_id")}

    숫자 = _숫자와_내좋아요(db, uid, post_ids)
    following: set = set()
    others = [u for u in user_ids if u != uid] if 팔로우 else []
    if others:
        following = {
            r[0] for r in db.query(UserFollow.following_id).filter(
                UserFollow.follower_id == uid, UserFollow.following_id.in_(others)
            ).all()
        }
    # 투표가 붙은 글에만 묻는다
    표, 내투표 = _투표집계(db, uid, [it["id"] for it in items if it.get("poll")])

    새items = []
    for it in items:
        새 = {**it,
              "liked":        False,
              "is_mine":      it.get("user_id") == uid}
        if 팔로우:
            새["is_following"] = it.get("user_id") in following
        # 캐시에 담긴 뒤 지워진 글이면 행이 없다 — 숫자는 캐시 값 그대로 둔다
        if it["id"] in 숫자:
            새["like_count"], 새["comment_count"], 새["liked"] = 숫자[it["id"]]
        if it.get("poll"):
            칸들 = 표.get(it["id"], {})
            새["poll"] = {**it["poll"],
                          "counts":  [칸들.get(i, 0) for i in range(len(it["poll"].get("options") or []))],
                          # _ser_post 와 같이 — 총계는 모든 표(범위를 벗어난 옛 표 포함)
                          "total":   sum(칸들.values()),
                          "my_vote": 내투표.get(it["id"])}
        새items.append(새)
    return {**공통, "items": 새items}


# ── 직렬화 ────────────────────────────────────────────────────
def _ser_post(post: StockPost, uid: Optional[int], db: Session,
              profiles_map: Optional[dict] = None,
              comment_counts: Optional[dict] = None,
              following_ids: Optional[set] = None,
              poll_votes_map: Optional[dict] = None,
              liked_ids: Optional[set] = None,
              이미지빼기: bool = False,
              users_map: Optional[dict] = None) -> dict:
    """이미지빼기 — 목록에서는 이미지를 빼고 '있다'는 표시만 보낸다.

    이미지가 base64 로 본문(content) 안에 들어 있어서, 피드 20개를 부르면
    이미지 20장이 통째로 같이 온다. 화면에서는 높이 192px 로 잘라 보여줄
    뿐인데 원본을 다 받는 셈이라, 글 목록 하나에 수 MB 가 오갔다.
    목록은 가볍게 보내고, 이미지는 카드가 화면에 들어올 때 따로 받는다
    (/community/posts/{id}/image). 브라우저가 그걸 캐시하므로 다시 볼 때는
    아예 요청이 안 나간다."""
    liked = (post.id in liked_ids) if liked_ids is not None else (
        any(lk.user_id == uid for lk in post.likes) if uid else False
    )
    parsed = decode_content(post.content)
    #: users_map — 피드가 작성자·프로필을 한 번에 물어 넘긴다. 없으면 예전처럼 글에서 읽는다
    작성자 = users_map.get(post.user_id) if users_map is not None else post.user
    profile = profiles_map.get(post.user_id) if profiles_map is not None else (
        get_profile(db, post.user_id) if 작성자 else None
    )

    # 투표 집계 — poll_votes_map이 있으면 DB 재조회 없이 사용
    poll_data = None
    if parsed.get("poll"):
        votes = poll_votes_map.get(post.id, []) if poll_votes_map is not None else (
            db.query(StockPostPollVote).filter(StockPostPollVote.post_id == post.id).all()
        )
        options = parsed["poll"].get("options", [])
        counts = [0] * len(options)
        for v in votes:
            if 0 <= v.option_index < len(counts):
                counts[v.option_index] += 1
        my_vote = next((v.option_index for v in votes if uid and v.user_id == uid), None)
        poll_data = {
            "question": parsed["poll"].get("question", ""),
            "options":  options,
            "counts":   counts,
            "total":    len(votes),
            "my_vote":  my_vote,
        }

    return {
        "id":            post.id,
        "symbol":        post.symbol,
        "market":        post.market,
        "name":          _종목이름(post.symbol, post.market),
        "user_id":       post.user_id,
        "username":      display_name(작성자, profile),
        "avatar_color":  profile.avatar_color if profile else 0,
        "avatar_url":    _사진주소(profile),
        "title":         parsed["title"],
        "body":          parsed["body"],
        "image":         "" if 이미지빼기 else parsed.get("image", ""),
        # 목록에서는 이미지를 안 보내므로, 자리를 잡아 두려면 있는지는 알아야 한다
        # 컬럼이 먼저다. 옛 글은 아직 본문 안에 있으므로 그때만 파싱값을 본다
        "has_image":     bool(getattr(post, "has_image", False) or parsed.get("image")),
        "poll":          poll_data,
        "tags":          _enrich_tags(parsed.get("tags", [])),
        "portfolio":     parsed.get("portfolio"),
        "like_count":    getattr(post, "like_count", 0) or 0,
        "comment_count": comment_counts.get(post.id, 0) if comment_counts is not None else 0,
        "view_count":    getattr(post, "view_count", 0) or 0,
        "liked":         liked,
        "created_at":    post.created_at.isoformat(),
        "is_mine":       post.user_id == uid if uid else False,
        "is_following":  (post.user_id in following_ids) if following_ids is not None and uid and post.user_id != uid else False,
    }

def _ser_comment(c: StockComment, uid: Optional[int], db: Session, profiles_map: Optional[dict] = None,
                 liked_ids: Optional[set] = None) -> dict:
    liked = (c.id in liked_ids) if liked_ids is not None else (
        any(lk.user_id == uid for lk in c.likes) if uid else False
    )
    profile = profiles_map.get(c.user_id) if profiles_map is not None else (get_profile(db, c.user_id) if c.user else None)
    replies = []
    if c.replies:
        # 최상위 댓글은 질의에서 블라인드를 걸렀지만 답글은 관계로 딸려와
        # 그대로 노출되고 있었다
        for r in sorted([x for x in c.replies if not x.is_deleted and not x.is_blinded],
                        key=lambda x: x.created_at):
            rp = profiles_map.get(r.user_id) if profiles_map is not None else (get_profile(db, r.user_id) if r.user else None)
            r_liked = (r.id in liked_ids) if liked_ids is not None else (
                any(lk.user_id == uid for lk in r.likes) if uid else False
            )
            replies.append({
                "id":           r.id,
                "parent_id":    c.id,
                "user_id":      r.user_id,
                "username":     display_name(r.user, rp),
                "avatar_color": rp.avatar_color if rp else 0,
                "avatar_url":   _사진주소(rp),
                "content":      r.content,
                "like_count":   r.like_count,
                "liked":        r_liked,
                "created_at":   r.created_at.isoformat(),
                "is_mine":      r.user_id == uid if uid else False,
                "replies":      [],
            })
    return {
        "id":           c.id,
        "parent_id":    c.parent_id,
        "user_id":      c.user_id,
        "username":     display_name(c.user, profile),
        "avatar_color": profile.avatar_color if profile else 0,
        "avatar_url":   _사진주소(profile),
        "content":      c.content,
        "like_count":   c.like_count,
        "liked":        liked,
        "created_at":   c.created_at.isoformat(),
        "is_mine":      c.user_id == uid if uid else False,
        "replies":      replies,
    }
