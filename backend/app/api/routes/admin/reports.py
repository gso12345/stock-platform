"""신고 — 목록, 가리기·되돌리기·지우기·넘기기, 처리 취소."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from app.core import community_cache
from app.db.database import get_db
from app.models.user import User

from ._common import require_admin, 관리기록

router = APIRouter()



@router.get("/reports")
def list_reports(
    status: str = Query(default="pending", pattern="^(pending|resolved|dismissed|all)$"),
    page:  int  = Query(1, ge=1, le=100_000),
    limit: int  = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.models.community import DmMessage, Report, StockComment, StockPost
    q = db.query(Report).options(selectinload(Report.reporter))
    if status != "all":
        q = q.filter(Report.status == status)
    total = q.count()
    reports = q.order_by(Report.created_at.desc()).offset((page - 1) * limit).limit(limit).all()

    # 배치 조회로 N+1 제거
    post_ids    = list({r.post_id    for r in reports if r.post_id})
    comment_ids = list({r.comment_id for r in reports if r.comment_id})
    message_ids = list({r.message_id for r in reports if getattr(r, "message_id", None)})

    posts_map: dict = {}
    comments_map: dict = {}
    messages_map: dict = {}
    author_ids: set = set()

    if post_ids:
        for p in db.query(StockPost).filter(StockPost.id.in_(post_ids)).all():
            posts_map[p.id] = p
            author_ids.add(p.user_id)
    if comment_ids:
        for c in db.query(StockComment).filter(StockComment.id.in_(comment_ids)).all():
            comments_map[c.id] = c
            author_ids.add(c.user_id)
    #: 1:1 메시지 — 신고된 **그 메시지만** 본다(대화의 다른 메시지는 안 싣는다)
    if message_ids:
        for m in db.query(DmMessage).filter(DmMessage.id.in_(message_ids)).all():
            messages_map[m.id] = m
            author_ids.add(m.sender_id)

    users_map: dict = {}
    if author_ids:
        for u in db.query(User).filter(User.id.in_(author_ids)).all():
            users_map[u.id] = u

    result = []
    for r in reports:
        post_title = post_body = post_author = None
        comment_preview = comment_author = None
        post_is_blinded = comment_is_blinded = False
        post_is_deleted = comment_is_deleted = False
        message_preview = message_author = None
        message_is_blinded = message_is_deleted = False

        if r.post_id and r.post_id in posts_map:
            post = posts_map[r.post_id]
            post_is_blinded = bool(post.is_blinded)
            post_is_deleted = bool(post.is_deleted)
            try:
                cd = json.loads(post.content)
                post_title = (cd.get("title") or "")[:200]
                post_body  = (cd.get("body") or "")[:300]
            except Exception:
                post_body = str(post.content)[:300]
            author = users_map.get(post.user_id)
            post_author = author.username if author else "—"

        if r.comment_id and r.comment_id in comments_map:
            comment = comments_map[r.comment_id]
            comment_is_blinded = bool(comment.is_blinded)
            comment_is_deleted = bool(comment.is_deleted)
            comment_preview = str(comment.content)[:300]
            author = users_map.get(comment.user_id)
            comment_author = author.username if author else "—"

        if getattr(r, "message_id", None) and r.message_id in messages_map:
            msg = messages_map[r.message_id]
            message_is_blinded = bool(msg.is_blinded)
            message_is_deleted = bool(msg.is_deleted)
            message_preview = str(msg.body or "")[:300]
            author = users_map.get(msg.sender_id)
            message_author = author.username if author else "—"

        result.append({
            "id":                 r.id,
            "reporter_id":        r.reporter_id,
            "reporter":           r.reporter.username if r.reporter else "—",
            "post_id":            r.post_id,
            "comment_id":         r.comment_id,
            "post_title":         post_title,
            "post_body":          post_body,
            "post_author":        post_author,
            "comment_preview":    comment_preview,
            "comment_author":     comment_author,
            "post_is_blinded":    post_is_blinded,
            "comment_is_blinded": comment_is_blinded,
            "post_is_deleted":    post_is_deleted,
            "comment_is_deleted": comment_is_deleted,
            "message_id":         getattr(r, "message_id", None),
            "message_preview":    message_preview,
            "message_author":     message_author,
            "message_is_blinded": message_is_blinded,
            "message_is_deleted": message_is_deleted,
            "reason":             r.reason,
            "status":             r.status,
            #: 처리할 때 무엇을 했나 — 화면이 '처리 취소' 확인 문구를 고른다
            "action":             _처리한것(db, r) if r.status != "pending" else None,
            #: 신고가 모여 저절로 가려진 것의 신고 — '기각' 하면 다시 보인다
            "auto_hidden":        r.status == "pending" and r.action == "auto",
            "created_at":         r.created_at.isoformat() if r.created_at else None,
        })
    return {"total": total, "items": result}


@router.patch("/reports/{report_id}/blind")
def blind_content(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """신고된 게시글·댓글·메시지를 블라인드 처리"""
    from app.models.community import Report, StockComment, StockPost
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if report.post_id:
        post = db.query(StockPost).filter(StockPost.id == report.post_id).first()
        if post:
            post.is_blinded = True
    if report.comment_id:
        comment = db.query(StockComment).filter(StockComment.id == report.comment_id).first()
        if comment:
            comment.is_blinded = True
    msg = _신고메시지(db, report)
    if msg:
        msg.is_blinded = True
    report.status = "resolved"
    report.action = "blind"
    저절로표시_떼기(db, report.post_id, report.comment_id)
    db.commit()
    _대상_비우기(db, report)
    관리기록(db, current, "report.blind", "report", report_id, _대상글(report))
    return {"message": "블라인드 처리 완료", "report_id": report_id}


@router.patch("/reports/{report_id}/unblind")
def unblind_content(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """블라인드 처리된 게시글·댓글·메시지를 복구"""
    from app.models.community import Report, StockComment, StockPost
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if report.post_id:
        post = db.query(StockPost).filter(StockPost.id == report.post_id).first()
        if post:
            post.is_blinded = False
    if report.comment_id:
        comment = db.query(StockComment).filter(StockComment.id == report.comment_id).first()
        if comment:
            comment.is_blinded = False
    msg = _신고메시지(db, report)
    if msg:
        msg.is_blinded = False
    report.status = "dismissed"
    report.action = "dismiss"
    남은신고_닫기(db, report.post_id, report.comment_id)
    db.commit()
    _대상_비우기(db, report)
    관리기록(db, current, "report.unblind", "report", report_id, _대상글(report))
    return {"message": "블라인드 복구 완료", "report_id": report_id}


@router.patch("/reports/{report_id}/dismiss")
def dismiss_report(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """신고 기각. 신고가 모여 저절로 가려진 것이면 다시 보이게 하고, 같은 대상에 남은 신고도 같이 닫는다."""
    from app.models.community import Report, StockComment, StockPost
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    저절로가려짐 = report.status == "pending" and report.action == "auto"
    if 저절로가려짐:
        for 모델, 번호 in ((StockPost, report.post_id), (StockComment, report.comment_id)):
            if 번호:
                db.query(모델).filter(모델.id == 번호).update({모델.is_blinded: False}, synchronize_session=False)
        남은신고_닫기(db, report.post_id, report.comment_id)
    report.status = "dismissed"
    report.action = "dismiss"
    db.commit()
    if 저절로가려짐:
        _대상_비우기(db, report)
    관리기록(db, current, "report.dismiss", "report", report_id, "저절로 가려진 것을 다시 보이게" if 저절로가려짐 else "")
    return {"message": "신고 기각 완료", "report_id": report_id}


@router.delete("/reports/{report_id}/content", status_code=204)
def delete_reported_content(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """신고된 게시글·댓글을 삭제 처리.

    1:1 메시지는 지우지 않는다 — 블라인드로 가린다. 메시지의 '삭제' 표시는 보낸 사람이 스스로 지운 것과 같은 칸이라,
    관리자가 지운 뒤 '처리 취소' 하면 보낸 사람이 지운 메시지까지 되살아난다. 가리면 두 사람 모두에게 안 보이니 할 일은 같다."""
    from app.models.community import Report, StockComment, StockPost
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if getattr(report, "message_id", None) and not report.post_id and not report.comment_id:
        raise HTTPException(400, "메시지는 블라인드로 가려 주세요")
    if report.post_id:
        post = db.query(StockPost).filter(StockPost.id == report.post_id).first()
        if post:
            post.is_deleted = True
    if report.comment_id:
        comment = db.query(StockComment).filter(StockComment.id == report.comment_id).first()
        if comment:
            comment.is_deleted = True
    report.status = "resolved"
    report.action = "delete"
    저절로표시_떼기(db, report.post_id, report.comment_id)
    db.commit()
    _대상_비우기(db, report)
    관리기록(db, current, "report.delete_content", "report", report_id, _대상글(report))


# ── 같은 대상에 들어온 다른 신고 ──────────────────────────────
def 남은신고_닫기(db: Session, 글: int | None, 댓글: int | None) -> None:
    """관리자가 다시 보이게 했다 — 아직 처리 안 한 신고를 기각으로 닫는다. 남겨 두면 신고 하나만 더 들어와도 또 가려진다."""
    _남은신고(db, 글, 댓글, {"status": "dismissed", "action": "dismiss"})


def 저절로표시_떼기(db: Session, 글: int | None, 댓글: int | None) -> None:
    """관리자가 직접 가리거나 지웠다 — 남은 신고를 기각해도 다시 보이지 않게 '저절로 가려짐' 표시를 뗀다."""
    _남은신고(db, 글, 댓글, {"action": None})


def _남은신고(db: Session, 글: int | None, 댓글: int | None, 바꿀것: dict) -> None:
    from app.models.community import Report
    for 칸, 번호 in ((Report.post_id, 글), (Report.comment_id, 댓글)):
        if 번호:
            db.query(Report).filter(칸 == 번호, Report.status == "pending").update(바꿀것, synchronize_session=False)


def _대상_비우기(db: Session, report) -> None:
    """가리거나 다시 보이게 한 것이 피드와 댓글에 바로 나타나게. commit 한 뒤에 부른다."""
    from app.models.community import StockComment
    if report.post_id:
        community_cache.글_비우기(report.post_id)
    if report.comment_id:
        글 = db.query(StockComment.post_id).filter(StockComment.id == report.comment_id).scalar()
        if 글:
            community_cache.댓글_비우기(글)


def _신고메시지(db: Session, report):
    """신고가 가리키는 1:1 메시지(없으면 None)"""
    if not getattr(report, "message_id", None):
        return None
    from app.models.community import DmMessage
    return db.query(DmMessage).filter(DmMessage.id == report.message_id).first()


def _대상글(report) -> str:
    """관리 기록에 남길 대상 — 메시지 신고면 메시지 번호까지"""
    글 = f"글 {report.post_id} · 댓글 {report.comment_id}"
    return 글 + (f" · 메시지 {report.message_id}" if getattr(report, "message_id", None) else "")


#: 관리 기록의 이름 → 신고 처리 종류. action 칸이 생기기 전에 처리한 신고를 위해
_기록으로본처리 = {"report.blind": "blind", "report.delete_content": "delete",
                  "report.dismiss": "dismiss", "report.unblind": "dismiss"}


def _처리한것(db: Session, report) -> str | None:
    """이 신고를 처리할 때 무엇을 했나.

    action 칸이 있으면 그것. 칸이 생기기 전에 처리한 신고는 관리 기록에서
    찾는다. 둘 다 없으면 None — 모르는 것을 짐작해서 되돌리지 않는다."""
    if getattr(report, "action", None):
        return report.action
    from app.models.admin_log import AdminLog
    기록 = (db.query(AdminLog)
            .filter(AdminLog.target_type == "report", AdminLog.target_id == str(report.id),
                    AdminLog.action.in_(list(_기록으로본처리)))
            .order_by(AdminLog.created_at.desc()).first())
    if 기록:
        return _기록으로본처리.get(기록.action)
    return _상태로본처리(db, report)


def _상태로본처리(db: Session, report) -> str | None:
    """기록이 아예 없는 옛 신고 — 글의 상태로 짐작한다. '처리됨' 일 때만.

    짐작해도 되는 근거: 게시글을 **숨김 삭제(is_deleted)** 하는 곳은 신고의
    '콘텐츠 삭제' 하나뿐이다. 작성자가 지우거나 커뮤니티 탭에서 지우면 줄
    자체가 사라진다(되살릴 것도 없다). 그러니 처리된 신고의 글이 숨김
    삭제돼 있으면 신고로 지운 것이다. 블라인드도 관리자만 거는 것이라
    풀어도 관리자가 한 일을 되돌리는 것이다.

    관리 기록은 2026-08-23 부터 남았다. 그 전에 처리한 신고가 이 길로 온다."""
    if report.status != "resolved":
        return None
    from app.models.community import StockComment, StockPost
    대상들 = []
    if report.post_id:
        대상들.append(db.query(StockPost).filter(StockPost.id == report.post_id).first())
    if report.comment_id:
        대상들.append(db.query(StockComment).filter(StockComment.id == report.comment_id).first())
    #: 메시지는 넣지 않는다 — 메시지 신고는 처음부터 action 을 남기고(이 길로 안 온다), 메시지의 삭제 표시는
    #  보낸 사람이 지운 것이라 '신고로 지웠다' 는 짐작이 틀린다
    대상들 = [x for x in 대상들 if x is not None]
    if any(x.is_deleted for x in 대상들):
        return "delete"
    if any(x.is_blinded for x in 대상들):
        return "blind"
    return None


@router.patch("/reports/{report_id}/reopen")
def reopen_report(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """처리한 신고를 **취소**하고 다시 '대기' 로 돌린다.

    처리할 때 한 일을 되돌린다 — 블라인드는 풀고, 삭제한 글은 되살린다
    (삭제는 is_deleted 표시라 되살릴 수 있다). 기각은 상태만 돌린다.

    다만 **이 신고가 한 일만** 되돌린다.
      · 같은 글이 다른 신고로도 블라인드·삭제돼 있으면 글은 그대로 둔다 —
        그 신고는 여전히 처리된 상태다
      · 무엇을 했는지 기록이 없는 옛 신고는 글의 상태로 짐작한다
        (_상태로본처리 — 숨김 삭제는 신고 처리로만 생긴다)"""
    from app.models.community import DmMessage, Report, StockComment, StockPost
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if report.status == "pending":
        raise HTTPException(400, "아직 처리하지 않은 신고입니다")

    한것 = _처리한것(db, report)
    되돌린것: list[str] = []
    남긴것: list[str] = []
    칸 = {"blind": "is_blinded", "delete": "is_deleted"}.get(한것 or "")
    if 칸:
        for 종류, 모델, 번호, 열 in (("글", StockPost, report.post_id, Report.post_id),
                                    ("댓글", StockComment, report.comment_id, Report.comment_id),
                                    # 메시지는 블라인드만 되돌린다 — '삭제' 로는 처리되지 않는다(delete_reported_content 가
                                    # 거절). 메시지의 삭제 표시는 보낸 사람이 스스로 지운 것이라 여기서 되살리면 안 된다
                                    ("메시지", DmMessage, getattr(report, "message_id", None), Report.message_id)):
            if not 번호:
                continue
            대상 = db.query(모델).filter(모델.id == 번호).first()
            if not 대상 or not getattr(대상, 칸):
                continue
            다른신고 = [r for r in db.query(Report).filter(
                열 == 번호, Report.id != report.id, Report.status == "resolved").all()
                if _처리한것(db, r) == 한것]
            if 다른신고:
                남긴것.append(f"{종류} #{번호} (신고 #{다른신고[0].id} 로도 처리됨)")
                continue
            setattr(대상, 칸, False)
            되돌린것.append(f"{종류} #{번호} {'블라인드 해제' if 한것 == 'blind' else '복구'}")

    report.status = "pending"
    report.action = None
    db.commit()
    if 되돌린것:
        _대상_비우기(db, report)
    관리기록(db, current, "report.reopen", "report", report_id,
             f"취소한 처리 {한것 or '모름'} · 되돌림 {되돌린것 or '없음'}"
             + (f" · 그대로 둠 {남긴것}" if 남긴것 else ""))
    return {"message": "처리를 취소했습니다", "report_id": report_id,
            "undone": 되돌린것, "kept": 남긴것, "action": 한것}
