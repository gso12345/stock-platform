"""글 본문 — 사진·포트폴리오를 본문에 담는 형식과, 검색에 쓰는 납작한 사본."""
import json
import logging
from typing import Optional

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.community import StockPost

from ._common import _SAFE_AVATAR_TYPES

log = logging.getLogger(__name__)


# ── 컨텐츠 인코딩/디코딩 ──────────────────────────────────────
def _plain(v):
    """첨부물을 JSON에 담을 수 있는 순수 dict/list로 되돌린다.

    첨부물은 검증을 위해 Pydantic 모델로 받지만 저장은 JSON 문자열이라
    모델 객체 그대로는 json.dumps가 터진다. 읽어올 때는 이미 dict이므로
    양쪽 어느 형태로 들어와도 같은 결과가 나오게 한다."""
    if isinstance(v, BaseModel):
        return v.model_dump()
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


def _이미지쪼개기(data_uri: str) -> tuple[str | None, bytes | None]:
    """'data:image/jpeg;base64,...' 를 (형식, 원본바이트) 로 나눈다.

    이미지를 본문(content) 안에 두면 피드 한 페이지를 읽을 때 이미지 스무
    장이 SELECT 에 딸려 온다. 컬럼으로 빼서 목록 조회에서 아예 안 읽게
    한다. base64 는 3바이트를 4글자로 부풀리므로 원본 바이트로 넣는다.

    못 쪼개면 (None, None) — 부르는 쪽이 예전처럼 content 에 넣는다."""
    import base64
    if not data_uri or not data_uri.startswith("data:image/"):
        return None, None
    try:
        머리, 본체 = data_uri.split(",", 1)
        형식 = 머리.split(";")[0][5:]
        if 형식 not in _SAFE_AVATAR_TYPES:
            return None, None
        return 형식, base64.b64decode(본체, validate=True)
    except Exception:
        return None, None


def encode_content(title: str, body: str, image: str = "", poll: Optional[dict] = None, tags: Optional[list] = None,
                   portfolio: Optional[list] = None, images: Optional[list[str]] = None,
                   portfolio_amounts: bool = False) -> str:
    """image — 사진 표(stock_post_images)가 생기기 전의 글에만 남아 있는 칸. 새 글은 images 에 사진 이름만 적는다."""
    담을것 = {
        "v":         1,
        "title":     title.strip(),
        "body":      body.strip(),
        "image":     image,
        "poll":      _plain(poll) or None,
        "tags":      _plain(tags) or [],
        "portfolio": _plain(portfolio) or None,
    }
    if images:
        담을것["images"] = images
    if portfolio_amounts and 담을것["portfolio"]:
        담을것["portfolio_amounts"] = True
    return json.dumps(담을것, ensure_ascii=False)

def decode_content(raw: str) -> dict:
    try:
        d = json.loads(raw)
        if d.get("v") == 1:
            return {
                "title":     d.get("title", ""),
                "body":      d.get("body", raw),
                "image":     d.get("image", ""),
                "poll":      d.get("poll"),
                "tags":      d.get("tags", []),
                "portfolio": d.get("portfolio"),
                "images":    [k for k in (d.get("images") or []) if isinstance(k, str)],
                "portfolio_amounts": bool(d.get("portfolio_amounts")),
            }
    except Exception:
        pass
    return {"title": "", "body": raw, "image": "", "poll": None, "tags": [], "portfolio": None,
            "images": [], "portfolio_amounts": False}

# ── 검색용 납작한 사본 ────────────────────────────────────────
# content 는 JSON 이라 DB 가 안을 들여다볼 수 없다. 매번 꺼내 파싱해서
# 거르면 글이 늘수록 그대로 느려지고, 인덱스도 못 태운다. 그래서 검색에
# 걸릴 만한 것들만 소문자로 이어 붙여 따로 둔다.
#
# 이미지·투표 결과·포트폴리오 스냅샷은 넣지 않는다. 사람이 검색창에 칠
# 만한 말이 아니고, 넣으면 컬럼만 무거워진다.
_SEARCH_MAX = 4000
# 검색어 길이 — 길수록 캐시 칸만 늘고 LIKE 도 느려진다
_SEARCH_Q_MAX = 50


def 검색문장(title: str, body: str, symbol: str = "", tags: Optional[list] = None) -> str:
    조각 = [title or "", body or "", symbol or ""]
    for t in (tags or []):
        d = t if isinstance(t, dict) else getattr(t, "__dict__", {}) or {}
        조각.append(str(d.get("symbol") or ""))
        조각.append(str(d.get("name") or ""))
    # 종목코드는 대문자로 저장되고 사람은 소문자로 친다. 한쪽으로 맞춘다
    return " ".join(x for x in 조각 if x).lower()[:_SEARCH_MAX]


def 글에서_검색문장(post) -> str:
    """이미 저장된 글에서 뽑아낸다 — 채워 넣기(backfill)와 수정에 쓴다."""
    parsed = decode_content(post.content or "")
    return 검색문장(parsed.get("title", ""), parsed.get("body", ""),
                    post.symbol or "", parsed.get("tags") or [])


def 검색문장_채우기(db: Session, 한번에: int = 200) -> int:
    """search_text 가 빈 옛 글을 채운다. 시작할 때 한 번 돈다.

    안 채우면 컬럼을 만든 이후에 쓴 글만 검색되고, 그 전 글은 통째로
    안 걸린다 — 검색이 되긴 되므로 한참 뒤에야 알아챈다.

    한 번에 다 하지 않는다. 0.15 CPU / 512MB 짜리 서버라 수천 건을 한꺼번에
    올리면 그동안 앱이 안 뜬다. 한 묶음만 하고 나머지는 다음 시작 때 이어서
    한다 — 어차피 옛 글이라 급하지 않다.
    """
    try:
        대상 = (db.query(StockPost)
                  .filter(StockPost.search_text.is_(None),
                          StockPost.is_deleted.isnot(True))
                  .limit(한번에).all())
        if not 대상:
            return 0
        for p in 대상:
            p.search_text = 글에서_검색문장(p)
        db.commit()
        return len(대상)
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        log.exception("검색문장 채우기 실패")
        return 0


def 시작할때_검색문장_채우기() -> int:
    """서버가 뜰 때 한 묶음 채운다. main 은 이것만 부르면 된다.

    세션 여닫는 것까지 여기서 하는 이유 — main 쪽에 두면 그 코드가 커다란
    try 블록 안에 들어가, import 하나만 어긋나도 조용히 넘어간다. 실제로는
    한 건도 안 채우면서 로그에는 아무 말도 안 남는 상태가 된다.
    """
    from app.db.database import SessionLocal
    db = SessionLocal()
    try:
        return 검색문장_채우기(db)
    finally:
        db.close()
