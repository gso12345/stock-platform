"""내가 쓴 글·좋아요한 글·저장한 글 모아 보기 — 본인만 본다."""
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import JSONResponse
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.core.deps import require_user
from app.db.database import get_db, 읽기만
from app.models.community import StockPost, StockPostLike, StockPostSave

from .blocks import 내가막은칸
from .load import 글목록

router = APIRouter()


@router.get("/me/{which}")
@읽기만
def list_my_posts(
    which: Literal["posts", "likes", "saved"] = Path(...),
    page:  int = Query(1, ge=1, le=100_000),
    limit: int = Query(20, ge=1, le=50),
    db:    Session = Depends(get_db),
    current_user=Depends(require_user),
):
    """피드와 같은 꼴. 좋아요·저장은 누른 차례대로(가장 최근 것부터) — 옛 글을 방금 저장했으면 맨 위에 있다."""
    나 = current_user.id
    조건, 붙일표, 차례 = [StockPost.user_id == 나], None, ()
    if which != "posts":
        표 = StockPostLike if which == "likes" else StockPostSave
        붙일표 = (표, and_(표.post_id == StockPost.id, 표.user_id == 나))
        조건, 차례 = [~내가막은칸(나, StockPost.user_id).correlate(StockPost)], (표.id.desc(),)
    글들, 전체 = 글목록(db, *조건, 차례=차례, 붙일표=붙일표, 건너뛰기=(page - 1) * limit, 몇개=limit, uid=나)
    return JSONResponse({"total": 전체, "page": page, "items": 글들})
