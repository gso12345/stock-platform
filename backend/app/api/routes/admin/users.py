"""회원 — 목록·상세, 이용 정지, 커뮤니티 정지, 관리자 내리기, 지우기, 담은 종목."""
import json
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.models.user import User

from ._common import limiter, require_admin, 관리기록

log = logging.getLogger(__name__)
router = APIRouter()



@router.get("/users")
def get_users(
    status: str = Query(default="all", pattern="^(all|active|inactive|admin)$"),
    page:   int = Query(1, ge=1, le=100_000),
    limit:  int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    q = db.query(User).order_by(User.id.desc())
    if status == "active":
        q = q.filter(User.is_active == True)
    elif status == "inactive":
        q = q.filter(User.is_active == False)
    elif status == "admin":
        # 관리자만 — 모르는 관리자가 있는지 한눈에 본다
        q = q.filter(User.is_admin == True)  # noqa: E712
    total = q.count()
    users = q.offset((page - 1) * limit).limit(limit).all()
    return {
        "total": total,
        "items": [
            {
                "id":                  u.id,
                "username":            u.username,
                "email":               u.email,
                "is_active":           u.is_active,
                #: 탈퇴한 때 — 정지(관리자가 닫음)와 탈퇴(본인이 닫음)를 가른다
                "withdrawn_at":        u.withdrawn_at.isoformat() if u.withdrawn_at else None,
                "is_admin":            u.is_admin,
                "is_community_banned": bool(getattr(u, "is_community_banned", False)),
                "created_at":          str(u.created_at) if u.created_at else None,
            }
            for u in users
        ]
    }


@router.patch("/users/{user_id}/active")
@limiter.limit("30/minute")
def toggle_active(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 계정은 변경할 수 없습니다")
    # 동료 관리자를 정지시킬 수 있으면 서로 잠글 수 있다
    if user.is_admin:
        raise HTTPException(status_code=400, detail="관리자 계정은 변경할 수 없습니다")
    user.is_active = not user.is_active
    db.commit()
    관리기록(db, current, "user.active", "user", user.id,
             f"{user.username} → {'활성' if user.is_active else '정지'}")
    return {"id": user.id, "is_active": user.is_active}


@router.patch("/users/{user_id}/community-ban")
@limiter.limit("30/minute")
def toggle_community_ban(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """커뮤니티 차단/해제 — 로그인 자체는 유지, 커뮤니티 쓰기만 차단"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 계정은 변경할 수 없습니다")
    if user.is_admin:
        raise HTTPException(status_code=400, detail="관리자 계정은 변경할 수 없습니다")
    current_val = bool(getattr(user, "is_community_banned", False))
    user.is_community_banned = not current_val
    db.commit()
    관리기록(db, current, "user.community_ban", "user", user.id,
             f"{user.username} → {'차단' if user.is_community_banned else '해제'}")
    return {"id": user.id, "is_community_banned": user.is_community_banned}


@router.delete("/users/{user_id}/admin")
@limiter.limit("10/minute")
def revoke_admin(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """관리자 권한 내리기.

    권한은 환경변수 ADMIN_USERNAME 에 적힌 아이디가 로그인할 때 켜지고, 거기서 이름을 빼도 DB 에 남는다 — 그 남은
    것을 여기서 내린다. 서버 주인(환경변수를 고칠 수 있는 사람)이 정한 관리자끼리 서로 밀어내지 못하게:
      · 지금 ADMIN_USERNAME 에 적힌 관리자만 내릴 수 있다
      · ADMIN_USERNAME 에 적힌 사람은 못 내린다 — 거기서 먼저 뺀다(안 빼면 다시 로그인할 때 도로 켜진다)"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if not user.is_admin:
        raise HTTPException(status_code=400, detail="관리자가 아닙니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 권한은 내릴 수 없습니다")
    정한관리자 = settings.관리자_아이디들()
    if current.username not in 정한관리자:
        raise HTTPException(status_code=403, detail="서버 설정(ADMIN_USERNAME)에 적힌 관리자만 할 수 있습니다")
    if user.username in 정한관리자:
        raise HTTPException(status_code=400, detail="서버 설정(ADMIN_USERNAME)에서 이 아이디를 먼저 빼 주세요")
    user.is_admin = False
    db.commit()
    관리기록(db, current, "user.admin_off", "user", user.id, f"{user.username} → 관리자 권한 내림")
    return {"id": user.id, "is_admin": False}


@router.delete("/users/{user_id}")
@limiter.limit("10/minute")
def delete_user(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """계정 삭제.

    예전에는 db.delete(user) 한 줄이었다. 그런데 users.id 를 참조하는 표가
    열 개가 넘는데(글·댓글·좋아요·팔로우·투표·프로필·신고·알림·관심종목·
    포트폴리오) User 쪽에는 cascade 선언이 없다. 프로덕션(PostgreSQL)에서는
    외래키 위반으로 500 이 나고, SQLite 에서는 주인 없는 행이 남는다.
    화면에 이 버튼이 없어서 아무도 안 밟았을 뿐이다.

    사람이 남긴 글까지 통째로 지우는 것은 되돌릴 수 없는 일이라, 기본은
    '비활성화' 를 권한다(계정 정지). 그래도 지워야 할 때가 있으므로
    (탈퇴 요청·스팸 계정) 딸린 것을 순서대로 정리하고 지운다.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 계정은 삭제할 수 없습니다")
    # 동료 관리자를 지울 수 있으면 한 사람이 나머지를 다 밀어낼 수 있다
    if user.is_admin:
        raise HTTPException(status_code=400, detail="관리자 계정은 삭제할 수 없습니다. 먼저 권한을 내려 주세요")

    이름 = user.username
    try:
        # 순서·범위는 한 곳(services/account_delete)에서만 정한다 —
        # 본인 탈퇴도 같은 함수를 쓴다
        from app.services.account_delete import 가린아이디, 메모리에서_버리기, 회원지우기
        지운수 = 회원지우기(db, user)
        db.commit()
        메모리에서_버리기(user_id)
    except Exception as e:
        db.rollback()
        log.error("계정 삭제 실패 user_id=%s: %s: %s", user_id, type(e).__name__, e)
        raise HTTPException(status_code=500, detail="삭제하지 못했습니다. 계정 정지를 대신 사용해 주세요")

    관리기록(db, current, "user.delete", "user", user_id,
             f"{가린아이디(이름)} · 함께 지운 것 {지운수}")
    return {"message": "삭제 완료", "deleted": 지운수}


@router.get("/users/{user_id}/detail")
def get_user_detail(user_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """유저 상세 정보 (통계 + 최근 게시글)"""
    from app.models.community import StockPost
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    row = db.execute(text("""
        SELECT
            (SELECT COUNT(*) FROM stock_posts    WHERE user_id = :uid AND is_deleted IS NOT TRUE) AS post_cnt,
            (SELECT COUNT(*) FROM stock_comments WHERE user_id = :uid AND is_deleted IS NOT TRUE) AS comment_cnt,
            (SELECT COUNT(*) FROM reports        WHERE reporter_id = :uid)                        AS report_sent,
            (SELECT COUNT(*) FROM user_follows   WHERE follower_id  = :uid)                      AS following_cnt,
            (SELECT COUNT(*) FROM user_follows   WHERE following_id = :uid)                      AS follower_cnt
    """), {"uid": user_id}).fetchone()
    recent_posts = (
        db.query(StockPost)
        .filter(StockPost.user_id == user_id, StockPost.is_deleted.isnot(True))
        .order_by(StockPost.created_at.desc())
        .limit(5)
        .all()
    )
    posts_list = []
    for p in recent_posts:
        try:
            cd = json.loads(p.content)
            title = (cd.get("title") or cd.get("body") or "")[:100]
        except Exception:
            title = str(p.content)[:100]
        posts_list.append({
            "id": p.id, "symbol": p.symbol, "market": p.market,
            "title": title, "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return {
        "id":                  user.id,
        "username":            user.username,
        "email":               user.email,
        "is_active":           user.is_active,
        "withdrawn_at":        user.withdrawn_at.isoformat() if user.withdrawn_at else None,
        "is_admin":            user.is_admin,
        "is_community_banned": bool(getattr(user, "is_community_banned", False)),
        "created_at":          str(user.created_at) if user.created_at else None,
        "post_count":          row[0] or 0,
        "comment_count":       row[1] or 0,
        "report_sent_count":   row[2] or 0,
        "following_count":     row[3] or 0,
        "follower_count":      row[4] or 0,
        "recent_posts":        posts_list,
    }


@router.get("/users/{user_id}/items")
def get_user_items(
    user_id: int,
    kind: Literal["posts", "comments", "reports", "followers", "following"] = Query(...),
    limit:  int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """유저 상세의 숫자를 눌렀을 때 나오는 실제 내용.

    예전에는 '게시글 12 · 댓글 30 · 신고 보냄 3' 처럼 숫자만 있었다. 그런데
    관리자가 이 화면을 여는 이유는 대개 '이 사람이 무슨 글을 썼길래' 를
    확인하려는 것이라, 숫자만 봐서는 다음 행동을 정할 수 없었다.

    삭제·블라인드된 것도 보여 준다 — 관리자에게는 그게 오히려 봐야 할
    대상이다. 대신 상태를 함께 준다.
    """
    if not db.query(User.id).filter(User.id == user_id).first():
        raise HTTPException(404, "사용자를 찾을 수 없습니다")

    def _제목(내용: str) -> str:
        """글 본문은 JSON 으로 저장돼 있다(제목·본문·이미지)."""
        try:
            cd = json.loads(내용)
            return (cd.get("title") or cd.get("body") or "")[:120]
        except Exception:
            return str(내용)[:120]

    if kind == "posts":
        총 = db.execute(text("SELECT COUNT(*) FROM stock_posts WHERE user_id = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text("""
            SELECT id, symbol, market, content, is_deleted, is_blinded,
                   like_count, comment_count, created_at
            FROM stock_posts WHERE user_id = :u
            ORDER BY created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["id"], "symbol": r["symbol"], "market": r["market"],
            "text": _제목(r["content"]),
            "deleted": bool(r["is_deleted"]), "blinded": bool(r["is_blinded"]),
            "likes": r["like_count"] or 0, "comments": r["comment_count"] or 0,
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    elif kind == "comments":
        총 = db.execute(text("SELECT COUNT(*) FROM stock_comments WHERE user_id = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text("""
            SELECT c.id, c.post_id, c.content, c.is_deleted, c.is_blinded,
                   c.like_count, c.created_at, p.symbol, p.market
            FROM stock_comments c
            LEFT JOIN stock_posts p ON p.id = c.post_id
            WHERE c.user_id = :u
            ORDER BY c.created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["id"], "post_id": r["post_id"],
            "symbol": r["symbol"], "market": r["market"],
            "text": str(r["content"] or "")[:120],
            "deleted": bool(r["is_deleted"]), "blinded": bool(r["is_blinded"]),
            "likes": r["like_count"] or 0,
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    elif kind == "reports":
        총 = db.execute(text("SELECT COUNT(*) FROM reports WHERE reporter_id = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text("""
            SELECT id, post_id, comment_id, reason, status, created_at
            FROM reports WHERE reporter_id = :u
            ORDER BY created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["id"], "post_id": r["post_id"], "comment_id": r["comment_id"],
            "text": r["reason"] or "", "status": r["status"] or "pending",
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    else:
        # 팔로워는 나를 따르는 사람, 팔로잉은 내가 따르는 사람
        내칸, 상대칸 = (("following_id", "follower_id") if kind == "followers"
                        else ("follower_id", "following_id"))
        총 = db.execute(text(f"SELECT COUNT(*) FROM user_follows WHERE {내칸} = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text(f"""
            SELECT f.{상대칸} AS uid, u.username, u.is_active, u.created_at
            FROM user_follows f
            LEFT JOIN users u ON u.id = f.{상대칸}
            WHERE f.{내칸} = :u
            ORDER BY f.created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["uid"], "username": r["username"] or f"(탈퇴 {r['uid']})",
            "is_active": bool(r["is_active"]) if r["is_active"] is not None else None,
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    return {"kind": kind, "total": 총, "items": items}
