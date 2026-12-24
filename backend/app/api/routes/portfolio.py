"""내 자산 API(/portfolio) — 포트폴리오 묶음, 보유 종목, 사고판 기록, 자산 그래프, 배당 달력, 보유 종목 뉴스.

셈은 services/portfolio 가 한다. 여기는 받은 값 확인과 내 것인지 확인, 저장을 맡는다.
"""
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import inputs as 한도
from app.core.deps import require_user
from app.db.database import get_db
from app.models.stock import Portfolio, PortfolioItem, PortfolioTrade
from app.models.user import User
from app.services.listings.ticker_service import get_display_name
from app.services.market.cached_prices import 받아둔시세 as _받아둔시세  # noqa: F401 — 예전 이름
from app.services.portfolio import trades as 매매

log = logging.getLogger(__name__)

router = APIRouter(prefix="/portfolio", tags=["포트폴리오"])

# 프로세스 내에서 이미 repair를 수행한 user_id를 기억해 중복 실행 방지
_repaired_users: set[int] = set()
_MAX_REPAIRED = 10000


class PortfolioRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


class ReorderRequest(BaseModel):
    order: list[int] = Field(..., max_length=한도.포트폴리오_최대)


class PortfolioItemRequest(BaseModel):
    portfolio_id: Optional[int] = Field(None, ge=1)
    symbol: str = Field(..., min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.\-가-힣]+$")
    market: str = Field(..., pattern="^(KR|US|ETF)$")
    name: Optional[str] = Field("", max_length=100)
    shares: 한도.수량
    avg_price: 한도.금액
    currency: str = Field("KRW", pattern="^(KRW|USD)$")
    input_exchange_rate: Optional[한도.환율] = None
    purchase_date: 한도.날짜 = None
    note: Optional[str] = Field(None, max_length=200)
    asset_class: Optional[str] = Field(None, pattern="^(국내주식|해외주식|채권|금|현금|커버드콜)$")


class 담을보유(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.\-가-힣]+$")
    market: str = Field(..., pattern="^(KR|US|ETF)$")
    name: Optional[str] = Field("", max_length=100)
    shares: 한도.수량
    avg_price: 한도.금액
    #: 안 주면 시장으로 — 국내 원, 미국·ETF 달러
    currency: Optional[str] = Field(None, pattern="^(KRW|USD)$")
    input_exchange_rate: Optional[한도.환율] = None
    asset_class: Optional[str] = Field(None, pattern="^(국내주식|해외주식|채권|금|현금|커버드콜)$")


class 보유한꺼번에담기(BaseModel):
    """여러 보유 종목을 한 포트폴리오에 — 피드에 공유된 포트폴리오를 담는다. portfolio_id 와 new_portfolio_name 중
    하나만(둘 다 없으면 첫 포트폴리오)"""
    portfolio_id: Optional[int] = Field(None, ge=1)
    new_portfolio_name: Optional[str] = Field(None, min_length=1, max_length=100)
    items: list[담을보유] = Field(..., min_length=1, max_length=50)


def _ensure_portfolio(db: Session, user_id: int) -> Portfolio:
    """사용자의 첫 포트폴리오를 반환, 없으면 기본 포트폴리오를 생성"""
    pf = db.query(Portfolio).filter(Portfolio.user_id == user_id).order_by(Portfolio.position).first()
    if not pf:
        pf = Portfolio(name="기본 포트폴리오", user_id=user_id)
        try:
            db.add(pf)
            db.commit()
            db.refresh(pf)
        except IntegrityError:
            db.rollback()
            pf = db.query(Portfolio).filter(Portfolio.user_id == user_id).order_by(Portfolio.position).first()
    return pf


def _repair_orphan_items(db: Session, user_id: int) -> None:
    """startup 마이그레이션이 실패했거나 아직 실행되지 않은 경우를 대비한 안전장치.
    portfolio_id가 비어있는(다중 포트폴리오 도입 이전) 보유 종목을 기본 포트폴리오로 편입한다.
    같은 프로세스 내에서는 user_id당 최초 1회만 실행한다."""
    if user_id in _repaired_users:
        return
    if len(_repaired_users) > _MAX_REPAIRED:
        _repaired_users.clear()
    _repaired_users.add(user_id)
    has_orphan = db.query(PortfolioItem).filter(
        PortfolioItem.user_id == user_id, PortfolioItem.portfolio_id.is_(None)
    ).first()
    if not has_orphan:
        return
    pf = _ensure_portfolio(db, user_id)
    db.query(PortfolioItem).filter(
        PortfolioItem.user_id == user_id, PortfolioItem.portfolio_id.is_(None)
    ).update({"portfolio_id": pf.id})
    db.commit()


def _보유자리(db: Session, user_id: int, 더할수: int = 1) -> None:
    수 = db.query(func.count(PortfolioItem.id)).filter(PortfolioItem.user_id == user_id).scalar() or 0
    한도.자리있나(수, 한도.보유종목_최대, "보유 종목은", 더할수)


def _valid_portfolio_id(db: Session, portfolio_id: int, user_id: int) -> bool:
    return db.query(Portfolio).filter(
        Portfolio.id == portfolio_id, Portfolio.user_id == user_id,
    ).first() is not None


def _to_dict(item: PortfolioItem) -> dict:
    return {
        "id":                item.id,
        "portfolioId":       item.portfolio_id,
        "symbol":            item.symbol,
        "market":            item.market,
        "name":              get_display_name(item.symbol, item.market, item.name or item.symbol),
        "shares":            item.shares,
        "avgPrice":          item.avg_price,
        "currency":          item.currency,
        "inputExchangeRate": item.input_exchange_rate,
        "purchaseDate":      item.purchase_date,
        "note":              item.note,
        "assetClass":        item.asset_class,
    }


#: 공개 포트폴리오에서 남에게 안 보내는 칸 — 나만 보려고 적은 것이다
_나만보는칸 = ("note", "purchaseDate")


def _공개줄(item: PortfolioItem) -> dict:
    return {k: v for k, v in _to_dict(item).items() if k not in _나만보는칸}


def _portfolio_to_dict(pf: Portfolio, count: int) -> dict:
    return {"id": pf.id, "name": pf.name, "position": pf.position, "count": count, "is_public": pf.is_public or False}


# ── 포트폴리오 CRUD ─────────────────────────────────────────────
@router.get("/portfolios")
def get_portfolios(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    _repair_orphan_items(db, current_user.id)
    portfolios = (
        db.query(Portfolio)
        .filter(Portfolio.user_id == current_user.id)
        .order_by(Portfolio.position, Portfolio.id)
        .all()
    )
    if not portfolios:
        portfolios = [_ensure_portfolio(db, current_user.id)]
    counts: dict[int, int] = {}
    rows = (
        db.query(PortfolioItem.portfolio_id, func.count(PortfolioItem.id))
        .filter(PortfolioItem.portfolio_id.in_([p.id for p in portfolios]))
        .group_by(PortfolioItem.portfolio_id)
        .all()
    )
    counts = dict(rows)
    return [_portfolio_to_dict(p, counts.get(p.id, 0)) for p in portfolios]


@router.post("/portfolios", status_code=201)
def create_portfolio(
    req: PortfolioRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    max_pos = db.query(Portfolio).filter(Portfolio.user_id == current_user.id).count()
    한도.자리있나(max_pos, 한도.포트폴리오_최대, "포트폴리오는")
    pf = Portfolio(name=req.name, user_id=current_user.id, position=max_pos)
    db.add(pf)
    db.commit()
    db.refresh(pf)
    return _portfolio_to_dict(pf, 0)


@router.put("/portfolios/reorder")
def reorder_portfolios(
    req: ReorderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """포트폴리오 순서 일괄 저장 (본인 소유 포트폴리오만 수정)"""
    # "/portfolios/{portfolio_id}"보다 먼저 등록해야 함 — 그렇지 않으면 "reorder"가
    # portfolio_id로 파싱되어 422 에러가 나고 이 라우트에 도달하지 못함
    owned_ids = {
        pid for (pid,) in db.query(Portfolio.id)
        .filter(Portfolio.id.in_(req.order), Portfolio.user_id == current_user.id)
        .all()
    }
    db.bulk_update_mappings(Portfolio, [
        {"id": portfolio_id, "position": position}
        for position, portfolio_id in enumerate(req.order)
        if portfolio_id in owned_ids
    ])
    db.commit()
    return {"message": "순서 저장 완료"}


@router.put("/portfolios/{portfolio_id}")
def update_portfolio(
    portfolio_id: int,
    req: PortfolioRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    pf = db.query(Portfolio).filter(
        Portfolio.id == portfolio_id, Portfolio.user_id == current_user.id,
    ).first()
    if not pf:
        raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
    pf.name = req.name
    db.commit()
    return _portfolio_to_dict(pf, len(pf.items))


@router.delete("/portfolios/{portfolio_id}")
def delete_portfolio(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    pf = db.query(Portfolio).filter(
        Portfolio.id == portfolio_id, Portfolio.user_id == current_user.id,
    ).first()
    if not pf:
        raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
    remaining = db.query(Portfolio).filter(Portfolio.user_id == current_user.id).count()
    if remaining <= 1:
        raise HTTPException(status_code=400, detail="최소 1개의 포트폴리오는 유지해야 합니다")
    db.delete(pf)
    db.commit()
    return {"message": "삭제 완료"}


# ── 자산 그래프 ──────────────────────────────────────────────
@router.get("/history")
def 자산흐름(
    # 상한이 365 였다. 화면에 '전체' 칩을 넣으면서 풀었다 —
    # 366 이상은 라우트 본문에 닿기도 전에 422 로 거절돼서, 사용자에게는
    # '눌렀는데 아무 일도 안 일어남' 으로 보인다.
    # 넉넉히 열되 무한은 아니다. day 에 인덱스가 있고(models/stock.py)
    # 한 사람당 하루 한 줄이라 10년치라도 3,650줄이 넘지 않는다.
    days: int = Query(90, ge=7, le=3650),
    #: 어느 포트폴리오인가. 안 주면 전체(사람 단위 합계).
    #
    #  기록 자체는 오늘부터 포트폴리오마다 따로 남는다. 이 열이 생기기
    #  전에 쌓인 줄은 전부 '전체' 라, 특정 포트폴리오를 고르면 그래프가
    #  짧게 시작한다 — 화면이 그 사실을 적는다.
    portfolio_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """내 자산이 하루하루 얼마였는지.

    기록은 서버가 15분마다 '오늘 치가 없는 사람' 만 한 줄씩 남긴다
    (portfolio_snapshot.찍기). 그래서 앱을 안 연 날은 비어 있다 —
    없는 날을 억지로 채우지 않고 그대로 비워서 내보낸다. 이어 그리는
    것은 화면이 할 일이고, 서버가 지어낸 값을 섞으면 안 된다.

    오늘 치는 여기서 즉석으로 계산해 얹는다. 15분을 기다려야 오늘
    점이 생기면, 방금 종목을 담은 사람에게는 그래프가 고장 나 보인다.
    """
    from datetime import timedelta as _td

    from app.models.stock import PortfolioSnapshot
    from app.services.portfolio import portfolio_snapshot as PS

    if portfolio_id is not None and not _valid_portfolio_id(db, portfolio_id, current_user.id):
        raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
    칸 = portfolio_id or 0                  # 0 은 '전체' 줄

    부터 = (datetime.now(PS.KST) - _td(days=days)).strftime("%Y-%m-%d")
    """어느 칸의 줄인지 **반드시** 걸러야 한다.

    스냅샷이 사람마다 하루 한 줄이던 때는 이 조건이 없어도 됐다.
    포트폴리오별 줄이 생기면서, 안 거르면 같은 날이 여러 줄 나온다 —
    전체 줄과 포트폴리오 줄이 나란히 서서 그래프가 톱니처럼 튄다."""
    rows = (db.query(PortfolioSnapshot)
            .filter(PortfolioSnapshot.user_id == current_user.id,
                    PortfolioSnapshot.portfolio_id == 칸,
                    PortfolioSnapshot.day >= 부터)
            .order_by(PortfolioSnapshot.day)
            .all())
    points = [{"day": r.day, "value": r.total_value, "cost": r.total_cost,
               "filled": r.filled or 0, "priced": r.priced or 0} for r in rows]

    날 = PS.오늘()
    if not points or points[-1]["day"] != 날:
        환율 = PS._환율()
        내것질의 = db.query(PortfolioItem).filter(PortfolioItem.user_id == current_user.id)
        if portfolio_id is not None:
            내것질의 = 내것질의.filter(PortfolioItem.portfolio_id == portfolio_id)
        내것 = 내것질의.all()
        if 환율 > 0 and 내것:
            합 = PS.합계내기(내것, 환율)
            """오늘 점도 **다 채워졌을 때만** 얹는다.

            예전에는 '하나도 못 받았을 때' 만 걸렀다. 그래서 세 종목 중
            하나만 받은 순간에 그래프 오른쪽 끝이 뚝 떨어졌다가, 잠시 뒤
            다시 물어보면 제자리로 돌아왔다 — 같은 날의 수익률이 볼
            때마다 달라 보이는 이유가 이것이다.

            못 받았으면 오늘 점을 아예 안 붙인다. 그래프가 어제에서
            끝나는 것이 틀린 값을 보여 주는 것보다 낫다."""
            if 합["priced"] > 0 and 합["filled"] >= 합["priced"]:
                points.append({"day": 날, "value": round(합["value"], 2),
                               "cost": round(합["cost"], 2),
                               "filled": 합["filled"], "priced": 합["priced"]})
    return {"points": points, "days": days, "portfolio_id": portfolio_id}


# ── 배당 달력 ────────────────────────────────────────────────
@router.get("/dividends")
def 배당달력(
    portfolio_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """내가 **가진** 종목이 언제 얼마를 주는가.

    전 종목을 뒤지지 않는다 — 보유 종목만 본다. 그래야 조회 수가
    사람마다 수십 건으로 묶인다.

    portfolio_id 를 주면 그 포트폴리오 것만. 안 주면 전체.

    ── 왜 관심종목을 안 넣나 ──

    처음에는 관심종목도 같이 넣었다. '살까 말까 하는 종목의 배당일도
    궁금하지 않겠나' 는 생각이었는데, 실제로 써 보면 달력이 안 가진
    종목으로 뒤덮인다. 받을 돈도 못 적는다(수량이 0이다). 배당 달력을
    보는 이유는 '내가 언제 얼마를 받나' 이므로 가진 것만 센다.

    한 요청에 새로 받아 오는 종목 수에도 상한이 있다(dividend_service).
    처음 몇 번은 목록이 조금씩 길어지는 대신, 화면이 30초를 기다리는
    일이 없다. 아직 못 받은 수는 pending 으로 같이 내보낸다.
    """
    from app.services.portfolio import dividend_service as DV

    질의 = db.query(PortfolioItem).filter(PortfolioItem.user_id == current_user.id)
    if portfolio_id is not None:
        if not _valid_portfolio_id(db, portfolio_id, current_user.id):
            raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
        질의 = 질의.filter(PortfolioItem.portfolio_id == portfolio_id)

    후보: dict[tuple, dict] = {}
    for it in 질의.all():
        if (it.asset_class or "") == "현금":
            continue                     # 현금에는 배당이 없다
        열쇠 = (it.symbol, it.market)
        칸 = 후보.setdefault(열쇠, {"symbol": it.symbol, "market": it.market,
                                     "name": get_display_name(it.symbol, it.market, it.name or it.symbol),
                                     "shares": 0.0})
        # 같은 종목을 한 포트폴리오에 여러 줄로 담았으면 수량을 합친다
        칸["shares"] += float(it.shares or 0)

    return DV.달력(list(후보.values()))


# ── 보유 종목 뉴스 ───────────────────────────────────────────
@router.get("/news")
def 보유뉴스(
    portfolio_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """내 종목 얘기를 한 자리에.

    종목 상세마다 뉴스가 있지만, 열 종목을 가진 사람은 '내 종목에 무슨
    일이 있었나' 를 보려고 화면을 열 번 드나들어야 했다.

    ── 외부 호출을 한 번도 안 한다 ──

    종목마다 구글뉴스나 yfinance 를 부르면 스무 종목 = 외부 호출 스무
    번이다. 0.15 CPU 에서 그건 화면이 30초를 기다린다는 뜻이다. 대신
    이미 받아 둔 것만 쓴다 — 스케줄러가 5분마다 채우는 종합 뉴스
    캐시와, 누가 종목 상세를 열어 남긴 종목 뉴스 캐시.

    그래서 쓸수록 좋아지고, 아직 기사를 못 찾은 종목은 missing 으로
    그대로 알려 준다(자세한 것은 services/portfolio/portfolio_news.py).
    """
    from app.services.portfolio import portfolio_news as PN

    질의 = db.query(PortfolioItem).filter(PortfolioItem.user_id == current_user.id)
    if portfolio_id is not None:
        if not _valid_portfolio_id(db, portfolio_id, current_user.id):
            raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
        질의 = 질의.filter(PortfolioItem.portfolio_id == portfolio_id)

    후보: dict[tuple, dict] = {}
    for it in 질의.all():
        if (it.asset_class or "") == "현금":
            continue                     # 현금에는 뉴스가 없다
        후보.setdefault((it.symbol, it.market), {
            "symbol": it.symbol,
            "market": it.market,
            # 국내 기사 매칭은 한글 종목명으로 한다 — 표시 이름이 곧 검색어다
            "name": get_display_name(it.symbol, it.market, it.name or it.symbol),
        })

    return PN.모으기(list(후보.values()))


# ── 종목 CRUD ────────────────────────────────────────────────
@router.get("/items")
def get_items(
    portfolio_id: Optional[int] = None,
    view_all: bool = False,
    #: 받아 둔 시세를 같이 실어 보낼까(_받아둔시세 참고).
    #
    #  기본은 끔이다. 켜면 응답이 목록이 아니라 {items, prices} 가 된다 —
    #  안 켠 곳은 예전 그대로 목록을 받는다.
    with_prices: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    _repair_orphan_items(db, current_user.id)

    def 내보내기(줄들: list[dict], items: list[PortfolioItem]):
        if not with_prices:
            return 줄들
        return {"items": 줄들, "prices": _받아둔시세(items)}

    if view_all:
        items = (
            db.query(PortfolioItem)
            .filter(PortfolioItem.user_id == current_user.id)
            .order_by(PortfolioItem.created_at)
            .all()
        )
        pf_names = {
            p.id: p.name
            for p in db.query(Portfolio).filter(Portfolio.user_id == current_user.id).all()
        }
        return 내보내기(
            [{**_to_dict(i), "portfolioName": pf_names.get(i.portfolio_id, "")} for i in items],
            items,
        )

    if portfolio_id is not None:
        if not _valid_portfolio_id(db, portfolio_id, current_user.id):
            raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
        pf_id = portfolio_id
    else:
        pf_id = _ensure_portfolio(db, current_user.id).id

    items = (
        db.query(PortfolioItem)
        .filter(PortfolioItem.user_id == current_user.id, PortfolioItem.portfolio_id == pf_id)
        .order_by(PortfolioItem.created_at)
        .all()
    )
    return 내보내기([_to_dict(i) for i in items], items)


@router.post("/items", status_code=201)
def create_item(
    req: PortfolioItemRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    if req.portfolio_id is not None:
        if not _valid_portfolio_id(db, req.portfolio_id, current_user.id):
            raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
        pf_id = req.portfolio_id
    else:
        pf_id = _ensure_portfolio(db, current_user.id).id
    _보유자리(db, current_user.id)

    try:
        item = PortfolioItem(
            user_id=current_user.id,
            portfolio_id=pf_id,
            symbol=req.symbol,
            market=req.market,
            name=req.name or "",
            shares=req.shares,
            avg_price=req.avg_price,
            currency=req.currency,
            input_exchange_rate=req.input_exchange_rate,
            purchase_date=req.purchase_date,
            note=req.note,
            asset_class=req.asset_class,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        return _to_dict(item)
    except Exception as e:
        db.rollback()
        log.error("포트폴리오 추가 실패 user=%s: %s", current_user.id, type(e).__name__)
        raise HTTPException(status_code=500, detail="저장 중 오류가 발생했습니다")


@router.post("/items/bulk", status_code=201)
def create_items_bulk(
    req: 보유한꺼번에담기,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """여러 보유 종목을 한 포트폴리오에 한 번에 담는다 — 사용자: "피드 공유 포트폴리오 관심종목이나 내 포트폴리오에 추가".
    새 포트폴리오를 만들어 담을 수도 있다(남의 수량·평단이 내 실제 자산 합계에 섞이지 않게 — 화면의 기본값). 그
    포트폴리오에 이미 있는 종목(과 요청 안에서 겹친 것)은 건너뛰고 skipped 로 알려 준다 — 같은 종목이 두 줄로 생기면 평단·
    수익률이 둘로 갈린다. 새 포트폴리오와 종목을 한 번에 저장한다(중간에 실패하면 빈 포트폴리오가 남지 않게)"""
    if req.portfolio_id is not None and req.new_portfolio_name:
        raise HTTPException(status_code=400, detail="담을 포트폴리오를 하나만 골라 주세요")
    try:
        _보유자리(db, current_user.id, len(req.items))
        if req.new_portfolio_name:
            차례 = db.query(Portfolio).filter(Portfolio.user_id == current_user.id).count()
            한도.자리있나(차례, 한도.포트폴리오_최대, "포트폴리오는")
            pf = Portfolio(name=req.new_portfolio_name.strip() or "새 포트폴리오", user_id=current_user.id, position=차례)
            db.add(pf)
            db.flush()
        elif req.portfolio_id is not None:
            if not _valid_portfolio_id(db, req.portfolio_id, current_user.id):
                raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
            pf = db.get(Portfolio, req.portfolio_id)
        else:
            pf = _ensure_portfolio(db, current_user.id)
        있는것 = {s for (s,) in db.query(PortfolioItem.symbol).filter(PortfolioItem.portfolio_id == pf.id)}
        담음: list[PortfolioItem] = []
        건너뜀: list[str] = []
        for it in req.items:
            if it.symbol in 있는것:
                건너뜀.append(it.symbol)
                continue
            있는것.add(it.symbol)
            item = PortfolioItem(
                user_id=current_user.id, portfolio_id=pf.id, symbol=it.symbol, market=it.market,
                name=it.name or "", shares=it.shares, avg_price=it.avg_price,
                currency=it.currency or ("KRW" if it.market == "KR" else "USD"),
                input_exchange_rate=it.input_exchange_rate, asset_class=it.asset_class,
            )
            db.add(item)
            담음.append(item)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        log.error("포트폴리오 한꺼번에 담기 실패 user=%s: %s", current_user.id, type(e).__name__)
        raise HTTPException(status_code=500, detail="저장 중 오류가 발생했습니다")
    db.refresh(pf)
    for item in 담음:
        db.refresh(item)
    수 = db.query(PortfolioItem).filter(PortfolioItem.portfolio_id == pf.id).count()
    return {"portfolio": _portfolio_to_dict(pf, 수), "added": [_to_dict(i) for i in 담음], "skipped": 건너뜀}


@router.put("/items/{item_id}")
def update_item(
    item_id: int,
    req: PortfolioItemRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    item = (
        db.query(PortfolioItem)
        .filter(PortfolioItem.id == item_id, PortfolioItem.user_id == current_user.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="항목을 찾을 수 없습니다")
    if req.portfolio_id is not None and req.portfolio_id != item.portfolio_id:
        if not _valid_portfolio_id(db, req.portfolio_id, current_user.id):
            raise HTTPException(status_code=404, detail="포트폴리오를 찾을 수 없습니다")
        item.portfolio_id = req.portfolio_id
    item.symbol = req.symbol
    item.market = req.market
    item.name = req.name or ""
    item.shares = req.shares
    item.avg_price = req.avg_price
    item.currency = req.currency
    item.input_exchange_rate = req.input_exchange_rate
    item.purchase_date = req.purchase_date
    item.note = req.note
    item.asset_class = req.asset_class
    db.commit()
    return _to_dict(item)


# ── 사고판 기록 ─────────────────────────────────────────────────
class 매매요청(BaseModel):
    """보유 하나를 더 사거나 판다. 가격·수수료는 그 종목의 돈(원·달러), 환율은 원/달러"""
    side: str = Field(..., pattern="^(buy|sell)$")
    shares: 한도.수량
    price: 한도.금액
    fx: Optional[float] = Field(None, gt=0, lt=100_000)
    fee: 한도.금액 = 0
    trade_date: 한도.날짜 = None
    note: Optional[str] = Field(None, max_length=200)


def _매매줄(t: PortfolioTrade) -> dict:
    return {
        "id": t.id, "portfolioId": t.portfolio_id, "itemId": t.item_id,
        "symbol": t.symbol, "market": t.market, "currency": t.currency,
        # 담을 때 적힌 이름(영문일 수 있다) 대신 지금의 한글 이름 — 해외 종목은 별칭 → 네이버
        "name": get_display_name(t.symbol, t.market, t.name or t.symbol),
        "side": t.side, "shares": t.shares, "price": t.price, "fx": t.fx, "fee": t.fee or 0,
        "avgCost": t.avg_cost, "avgFx": t.avg_fx, "realized": t.realized,
        "tradeDate": t.trade_date, "note": t.note,
        "overseas": 매매.해외인가(t.symbol, t.market),
    }


@router.post("/items/{item_id}/trade", status_code=201)
def trade_item(
    req: 매매요청,
    item_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """더 사기·팔기 — 보유 수량·평단을 고치고, 사고판 기록을 남긴다. 다 팔면 보유는 지운다(기록은 남는다)."""
    item = (
        db.query(PortfolioItem)
        .filter(PortfolioItem.id == item_id, PortfolioItem.user_id == current_user.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="항목을 찾을 수 없습니다")
    if item.currency == "USD" and not req.fx:
        raise HTTPException(status_code=422, detail="달러 종목은 환율을 넣어 주세요")
    기록수 = db.query(func.count(PortfolioTrade.id)).filter(PortfolioTrade.user_id == current_user.id).scalar() or 0
    한도.자리있나(기록수, 한도.매매기록_최대, "사고판 기록은")
    날 = req.trade_date or datetime.now().strftime("%Y-%m-%d")
    fx = req.fx if item.currency == "USD" else None
    try:
        if req.side == "sell":
            값 = 매매.매도(item.shares, item.avg_price, item.input_exchange_rate, item.currency,
                         req.shares, req.price, fx, req.fee)
        else:
            값 = 매매.매수(item.shares, item.avg_price, item.input_exchange_rate, item.currency,
                         req.shares, req.price, fx, req.fee)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    기록 = PortfolioTrade(
        user_id=current_user.id, portfolio_id=item.portfolio_id, item_id=item.id,
        symbol=item.symbol, market=item.market,
        name=get_display_name(item.symbol, item.market, item.name or item.symbol),
        currency=item.currency, side=req.side, shares=req.shares, price=req.price, fx=fx, fee=req.fee,
        trade_date=날, note=req.note,
    )
    남음 = True
    if req.side == "sell":
        기록.avg_cost, 기록.avg_fx, 기록.realized = 값["avg_cost"], 값["avg_fx"], 값["realized"]
        if 값["남은수"] <= 0:
            db.delete(item)
            남음 = False
        else:
            item.shares = 값["남은수"]
    else:
        item.shares, item.avg_price = 값["shares"], 값["avg_price"]
        if item.currency == "USD":
            item.input_exchange_rate = 값["input_exchange_rate"]
    db.add(기록)
    db.commit()
    db.refresh(기록)
    return {"trade": _매매줄(기록), "item": _to_dict(item) if 남음 else None}


@router.get("/trades")
def list_trades(
    year: Optional[int] = Query(None, ge=1990, le=2200),
    portfolio_id: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """그해 사고판 기록과 실현 손익·해외주식 양도세 어림. 해를 안 주면 올해.

    years — 기록이 있는 해들(고르는 칸). 양도세는 사람마다(계좌·포트폴리오를 가리지 않고) 한 해를 합쳐
    내므로, summary 의 세금은 포트폴리오를 골라도 **그 사람 전체**로 센다."""
    해 = year or datetime.now().year
    q = db.query(PortfolioTrade).filter(PortfolioTrade.user_id == current_user.id)
    해들 = sorted({int(d[:4]) for (d,) in q.with_entities(PortfolioTrade.trade_date).all() if d}, reverse=True)
    그해 = q.filter(PortfolioTrade.trade_date >= f"{해}-01-01", PortfolioTrade.trade_date <= f"{해}-12-31")
    전체줄 = 그해.order_by(PortfolioTrade.trade_date.desc(), PortfolioTrade.id.desc()).all()
    보일줄 = [t for t in 전체줄 if portfolio_id is None or t.portfolio_id == portfolio_id]
    판것 = [{"symbol": t.symbol, "market": t.market, "realized": t.realized} for t in 전체줄 if t.side == "sell"]
    return {"year": 해, "years": 해들 or [해], "items": [_매매줄(t) for t in 보일줄],
            "summary": 매매.한해_요약(판것)}


@router.delete("/trades/{trade_id}")
def delete_trade(
    trade_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """기록만 지운다 — 보유 수량은 그대로다(잘못 넣은 기록을 지울 때. 수량은 종목 고치기로)"""
    n = (db.query(PortfolioTrade)
         .filter(PortfolioTrade.id == trade_id, PortfolioTrade.user_id == current_user.id)
         .delete(synchronize_session=False))
    db.commit()
    if not n:
        raise HTTPException(status_code=404, detail="기록을 찾을 수 없습니다")
    return {"message": "삭제 완료"}


@router.get("/public/{user_id}")
def get_public_portfolios(
    user_id: int,
    #: 받아 둔 시세를 같이 실어 보낼까(_받아둔시세 참고).
    #  내 자산과 같은 이유다 — 안 그러면 화면이 목록을 받은 **뒤에야**
    #  무엇의 시세를 물어볼지 알아서, 왕복이 두 번이 된다.
    with_prices: bool = False,
    db: Session = Depends(get_db),
):
    portfolios = (
        db.query(Portfolio)
        .filter(Portfolio.user_id == user_id, Portfolio.is_public.is_(True))
        .order_by(Portfolio.position, Portfolio.id)
        .all()
    )
    """종목을 **한 번에** 가져온다.

    예전에는 포트폴리오마다 따로 물었다. 다섯 개를 공개한 사람이면
    질의가 여섯 번이다. 로컬 SQLite 에서는 티가 안 나는데, 실제 DB 는
    질의마다 왕복이 붙어서 그 자리가 그대로 대기가 된다."""
    pf_ids = [pf.id for pf in portfolios]
    담긴것: dict[int, list[PortfolioItem]] = {i: [] for i in pf_ids}
    전체: list[PortfolioItem] = []
    if pf_ids:
        전체 = (
            db.query(PortfolioItem)
            .filter(PortfolioItem.portfolio_id.in_(pf_ids))
            .order_by(PortfolioItem.created_at)
            .all()
        )
        for it in 전체:
            담긴것.setdefault(it.portfolio_id, []).append(it)

    result = [{
        "id": pf.id,
        "name": pf.name,
        "items": [_공개줄(i) for i in 담긴것.get(pf.id, [])],
    } for pf in portfolios]

    if not with_prices:
        return result
    return {"portfolios": result, "prices": _받아둔시세(전체)}


@router.put("/{portfolio_id}/visibility")
def set_portfolio_visibility(
    portfolio_id: int = Path(...),
    is_public: bool = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    pf = db.query(Portfolio).filter(Portfolio.id == portfolio_id, Portfolio.user_id == current_user.id).first()
    if not pf:
        raise HTTPException(404, "포트폴리오를 찾을 수 없습니다")
    pf.is_public = is_public
    db.commit()
    return {"id": pf.id, "is_public": pf.is_public}


@router.delete("/items/{item_id}")
def delete_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    item = (
        db.query(PortfolioItem)
        .filter(PortfolioItem.id == item_id, PortfolioItem.user_id == current_user.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="항목을 찾을 수 없습니다")
    db.delete(item)
    db.commit()
    return {"message": "삭제 완료"}
