"""종목 쪽 표 — 사용자가 만든 것과, 바깥에서 받아 남겨 두는 것.

  사용자의 것   관심종목(watchlist_*), 내 자산(portfolios · portfolio_items · portfolio_trades · portfolio_snapshots),
               전략·백테스트(strategies · backtest_results · portfolio_experiments), 가격 알림, 스크리닝 조건, 퀀트 가중치,
               투자 대가 팔로우
  받아 둔 것    …_cache · …_snapshots · kr_tickers · us_tickers — 지워도 다시 받는다(서버가 다시 떠도 빈 화면이 아니게)
"""
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class WatchlistFolder(Base):
    __tablename__ = "watchlist_folders"

    id       = Column(Integer, primary_key=True, index=True)
    name     = Column(String(100), nullable=False)
    position = Column(Integer, default=0)
    user_id  = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    items    = relationship("WatchlistItem", back_populates="folder", cascade="all, delete-orphan")


class Watchlist(Base):
    __tablename__ = "watchlists"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, default="기본 관심목록")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    items = relationship("WatchlistItem", back_populates="watchlist", cascade="all, delete-orphan")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"

    id           = Column(Integer, primary_key=True, index=True)
    watchlist_id = Column(Integer, ForeignKey("watchlists.id"), nullable=False, index=True)
    folder_id    = Column(Integer, ForeignKey("watchlist_folders.id"), nullable=True, index=True)
    symbol       = Column(String(20), nullable=False, index=True)
    market       = Column(String(10), nullable=False, index=True)   # KR, US, ETF
    name         = Column(String(100))
    memo         = Column(String(200))
    position     = Column(Integer, default=0)
    added_at     = Column(DateTime(timezone=True), server_default=func.now())
    watchlist    = relationship("Watchlist", back_populates="items")
    folder       = relationship("WatchlistFolder", back_populates="items")


class Strategy(Base):
    __tablename__ = "strategies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    version = Column(Integer, default=1)
    market = Column(String(10))  # KR, US, ETF
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    entry_conditions = Column(JSON)
    exit_conditions = Column(JSON)
    stop_loss = Column(Float)
    take_profit = Column(Float)
    #: 이 전략을 무엇으로 돌려 봤나 — 종목(또는 유니버스)·기간·자본·투자비중·거래비용(routes/backtest 의
    #  StrategySaveRequest.run_settings). 결과 화면에서 저장하면 같이 담겨, 불러오면 그 백테스트가 그대로 열린다.
    #  예전에 저장한 전략에는 없다(None) — 그때는 조건만 되살린다
    run_settings = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    backtests = relationship("BacktestResult", back_populates="strategy")


class BacktestResult(Base):
    __tablename__ = "backtest_results"

    id = Column(Integer, primary_key=True, index=True)
    strategy_id = Column(Integer, ForeignKey("strategies.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    symbol = Column(String(20), nullable=False)
    market = Column(String(10))
    start_date = Column(String(10))
    end_date = Column(String(10))
    initial_capital = Column(Float, default=10000000)

    # 성과 지표
    total_return = Column(Float)
    annual_return = Column(Float)
    mdd = Column(Float)         # 최대낙폭
    sharpe_ratio = Column(Float)
    win_rate = Column(Float)
    total_trades = Column(Integer)

    # 상세 데이터 (JSON)
    equity_curve = Column(JSON)
    trades = Column(JSON)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    strategy = relationship("Strategy", back_populates="backtests")


class Portfolio(Base):
    __tablename__ = "portfolios"

    id         = Column(Integer, primary_key=True, index=True)
    name       = Column(String(100), nullable=False, default="기본 포트폴리오")
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    position   = Column(Integer, default=0)
    is_public  = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    items      = relationship("PortfolioItem", back_populates="portfolio", cascade="all, delete-orphan")


class PortfolioItem(Base):
    __tablename__ = "portfolio_items"

    id                  = Column(Integer, primary_key=True, index=True)
    user_id             = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    portfolio_id        = Column(Integer, ForeignKey("portfolios.id"), nullable=True, index=True)
    symbol              = Column(String(20), nullable=False)
    market              = Column(String(10), nullable=False)   # KR, US, ETF
    name                = Column(String(100))
    shares              = Column(Float, nullable=False)
    avg_price           = Column(Float, nullable=False)
    currency            = Column(String(3), nullable=False, default="KRW")
    input_exchange_rate = Column(Float, nullable=True)
    purchase_date       = Column(String(10), nullable=True)
    note                = Column(String(200), nullable=True)
    asset_class         = Column(String(10), nullable=True)  # 국내주식/해외주식/채권/금 — 비어있으면 자동 분류
    created_at          = Column(DateTime(timezone=True), server_default=func.now())
    updated_at          = Column(DateTime(timezone=True), onupdate=func.now())
    portfolio           = relationship("Portfolio", back_populates="items")


class PortfolioTrade(Base):
    """사고판 기록 — 사용자: "할 수 있는 것은 모두 해줘"(매매 기록·실현 손익·해외주식 양도세).

    보유(portfolio_items)는 '지금 몇 주를 평단 얼마에' 만 들고 있다. 그래서 일부를 팔면 수량을 손으로
    고쳐야 했고, 판 이익은 어디에도 안 남았다 — 해외주식 양도세를 가늠할 길이 없었다.

    · 판 줄에는 그때의 평단·매수 환율과 실현 손익(원)을 같이 남긴다. 나중에 보유를 고치거나 지워도
      그해의 실현 손익이 바뀌지 않게 — 그날 판 값은 그날 정해진다.
    · 보유·포트폴리오를 지워도 기록은 남는다(외래키를 안 건다). 판 뒤 보유가 0 이 되면 보유는
      지워지지만, 그해 세금을 셀 때는 그 줄이 있어야 한다.
    """
    __tablename__ = "portfolio_trades"
    __table_args__ = (
        Index("ix_portfolio_trades_user_date", "user_id", "trade_date"),
    )

    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    portfolio_id = Column(Integer, nullable=True)
    item_id      = Column(Integer, nullable=True)
    symbol       = Column(String(20), nullable=False)
    market       = Column(String(10), nullable=False)
    name         = Column(String(100))
    currency     = Column(String(3), nullable=False, default="KRW")
    side         = Column(String(4), nullable=False)          # buy | sell
    shares       = Column(Float, nullable=False)
    price        = Column(Float, nullable=False)              # 주당, 종목의 돈(원·달러)
    fx           = Column(Float, nullable=True)               # 그날 환율(원/달러) — 원화면 비운다
    fee          = Column(Float, nullable=False, default=0)   # 수수료·세금, 종목의 돈
    avg_cost     = Column(Float, nullable=True)               # 판 줄 — 그때 평단(종목의 돈)
    avg_fx       = Column(Float, nullable=True)               # 판 줄 — 산 때 환율(평균)
    realized     = Column(Float, nullable=True)               # 판 줄 — 실현 손익(원)
    trade_date   = Column(String(10), nullable=False)
    note         = Column(String(200), nullable=True)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())


class FundamentalsCache(Base):
    """PER/PBR/ROE 등 밸류에이션 지표 DB 캐시"""
    __tablename__ = "fundamentals_cache"
    __table_args__ = (UniqueConstraint("symbol", "market", name="uq_fund_sym_mkt"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class FinancialsCache(Base):
    """재무제표 (손익계산서·현금흐름·재무상태) DB 캐시"""
    __tablename__ = "financials_cache"
    __table_args__ = (UniqueConstraint("symbol", "market", name="uq_fin_sym_mkt"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class AnalystCache(Base):
    """투자의견/목표주가/컨센서스 분포 DB 캐시 — Render 재시작으로 메모리 캐시가
    비워져도 직전 데이터를 바로 복구할 수 있도록 영속 저장"""
    __tablename__ = "analyst_cache"
    __table_args__ = (UniqueConstraint("symbol", "market", name="uq_analyst_sym_mkt"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class QuantMetricsCache(Base):
    """퀀트 점수용 원시 지표(collect_quant_metrics 결과) DB 캐시.

    메모리 캐시는 서버가 잠들 때마다 비워진다. 그러면 퀀트 비교 화면은
    종목마다 재무 두 번·2년치 가격을 다시 모아야 했다 — 30종목이면 DB
    세션 120번에 가격 30벌이다. 계산해 둔 지표를 남겨 두면 깨어난 뒤에도
    한 번 읽어서 곧바로 답하고, 새 값은 뒤에서 받는다."""
    __tablename__ = "quant_metrics_cache"
    __table_args__ = (UniqueConstraint("symbol", "market", name="uq_qmetrics_sym_mkt"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, nullable=False)


class RankingSnapshot(Base):
    """시장별 마지막 순위(일곱 가지, 각 100위까지) — ranking_service 참고.

    해외 순위표는 메모리에만 있어서, 서버가 잠들었다 깨거나 야후 시세가
    막히면 해외 순위 카드가 통째로 비었다('아직 순위가 만들어지지 않았어요').
    마지막으로 제대로 만든 순위를 남겨 두고, 새로 만들 때까지 그것을
    '언제 기준' 과 함께 보여 준다."""
    __tablename__ = "ranking_snapshots"

    market     = Column(String(10), primary_key=True)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, nullable=False)


class IpoSnapshot(Base):
    """공모주 기록 — 종목마다 수요예측·청약·상장 결과를 합친 것(ipo_service 참고).

    자료 원천의 목록은 앞쪽 몇 쪽만 다시 받는다. 지난 공모주는 여기 남아
    있어야 '비슷했던 과거 공모주' 로 견줄 수 있다."""
    __tablename__ = "ipo_snapshots"

    key        = Column(String(20), primary_key=True)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, nullable=False)


class GuruSnapshot(Base):
    """투자 대가 13F — 대가마다 최근 두 분기를 견준 것(key 'guru:buffett' …)과 CUSIP→티커 표(key 'tickers').
    서버가 다시 떠도 SEC 에 다시 묻지 않고 바로 보여 준다(services/market/gurus/store.py)."""
    __tablename__ = "guru_snapshots"

    key        = Column(String(40), primary_key=True)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, nullable=False)


class GuruFollow(Base):
    """투자 대가 팔로우 — 그 대가의 새 13F 공시가 나오면 알림(notifications kind='guru_filing')을 받는다.
    대가는 코드에 박힌 목록(services/market/gurus.대가들)의 id 다"""
    __tablename__ = "guru_follows"
    __table_args__ = (UniqueConstraint("user_id", "guru_id", name="uq_guru_follow"),)

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    guru_id    = Column(String(40), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ScreeningSnapshot(Base):
    """스크리닝 대상 전체(시장별)의 마지막 결과 — yf_service.스크리닝_전체 참고.

    스크리닝은 시장 하나에 300종목 넘게 야후에 묻는다(0.15 CPU 에서 수십 초).
    서버가 잠들었다 깨면 메모리가 비어 그걸 처음부터 다시 했다. 마지막
    결과를 남겨 두고 그것으로 곧바로 답한 뒤, 새 결과는 뒤에서 받는다."""
    __tablename__ = "screening_snapshots"

    market     = Column(String(10), primary_key=True)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, nullable=False)


class ForecastsCache(Base):
    """컨센서스 추정치(매출/EPS 등 연간·분기) DB 캐시"""
    __tablename__ = "forecasts_cache"
    __table_args__ = (UniqueConstraint("symbol", "market", name="uq_fcst_sym_mkt"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class MetricsHistoryCache(Base):
    """재무지표 연간·분기 추이 DB 캐시.

    이 화면 하나가 야후에 재무제표 6종(손익·재무상태·현금흐름의 연간·분기)을
    한꺼번에 물어본다. 종목상세에서 가장 무거운 호출인데 메모리 캐시만
    쓰고 있어서, 프로세스가 재시작되면(무료 플랜에서는 자주 있다) 그
    6번을 처음부터 다시 했다.

    옆 동네(forecasts_cache·analyst_cache)는 이미 DB 에 남기고 있다.
    재무제표는 분기에 한 번 바뀌므로 하루 지난 값도 충분히 쓸 만하다."""
    __tablename__ = "metrics_history_cache"
    __table_args__ = (UniqueConstraint("symbol", "market", name="uq_mhist_sym_mkt"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class EarningsCache(Base):
    """실적 발표 기록·다음 발표일 DB 캐시.

    실적 탭은 메모리 캐시만 쓰고 있어서 무료 플랜이 재시작될 때마다 야후·네이버에
    처음부터 다시 물었다. 실적은 분기에 한 번 바뀌므로 옆 동네(analyst_cache·
    forecasts_cache)처럼 DB 에 남겨 두면 재시작 뒤 첫 사람도 바로 받는다."""
    __tablename__ = "earnings_cache"
    __table_args__ = (UniqueConstraint("symbol", "market", name="uq_earn_sym_mkt"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class DisclosuresCache(Base):
    """국내 공시 목록 DB 캐시 (OpenDART)"""
    __tablename__ = "disclosures_cache"
    __table_args__ = (UniqueConstraint("symbol", name="uq_disc_sym"),)

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class DartCorpMapCache(Base):
    """DART 전체 기업코드(corp_code) 매핑 DB 캐시 — 매번 수 MB ZIP을 재다운로드하지
    않도록 영속 저장 (재시작 후에도 즉시 사용 가능)"""
    __tablename__ = "dart_corp_map_cache"

    id         = Column(Integer, primary_key=True)
    data       = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class QuantScoreWeight(Base):
    """사용자별 퀀트 점수 팩터 가중치 설정 (value/quality/momentum/growth/risk)"""
    __tablename__ = "quant_score_weights"

    id              = Column(Integer, primary_key=True, index=True)
    user_id         = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True, index=True)
    weights         = Column(JSON, nullable=False)
    enabled_metrics = Column(JSON, nullable=True)  # {"value": ["per","pbr"], "quality": [...]} — 없으면 전체 지표 사용
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    updated_at      = Column(DateTime(timezone=True), onupdate=func.now())


class QuantPercentileCache(Base):
    """시장별(KR/US/ETF) 퀀트 지표 백분위 분포 캐시 — 상대평가 점수 계산용.
    일배치로 갱신되며, 요청 시점에는 이 캐시를 조회(이분 탐색)만 한다."""
    __tablename__ = "quant_percentile_cache"
    __table_args__ = (UniqueConstraint("market", name="uq_quant_pct_market"),)

    id         = Column(Integer, primary_key=True, index=True)
    market     = Column(String(10), nullable=False)
    data       = Column(JSON, nullable=False)  # {metric_key: [sorted_value, ...]}
    fetched_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class ScreeningPreset(Base):
    __tablename__ = "screening_presets"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    market = Column(String(10))
    filters = Column(JSON)
    sort_by = Column(String(50))
    sort_order = Column(String(4), default="desc")
    #: 보기 저장 — 보이는 칸들. 예전에 저장한 것은 비어 있다(화면 기본 칸)
    columns = Column(JSON, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class KrTicker(Base):
    """국내 상장 종목 목록 — 예전에는 파이썬 변수로만 들고 있었다.

    그 방식의 문제는 재시작마다 외부(FinanceDataReader/pykrx)에서 2,800개를
    다시 긁어야 한다는 것이었다. 그게 실패하면 코드에 적어둔 115개로 조용히
    떨어졌고, 화면에는 종목이 줄어든 것으로만 보였다. 실제로 프로덕션이
    그 상태였다 — 115개 밖의 종목은 검색도 시세 조회도 되지 않았다.

    목록을 여기 두면 갱신이 실패해도 지난 목록이 남는다. 그리고 평소
    재시작에는 DB만 읽으므로 FinanceDataReader 를 아예 안 불러도 된다.
    """
    __tablename__ = "kr_tickers"

    symbol      = Column(String(30), primary_key=True)           # 005930.KS, 00680K.KS
    code        = Column(String(20), nullable=False, index=True)  # 005930, 00680K
    name        = Column(String(100), nullable=False, index=True)
    # KRX 가 주는 시장 이름은 'KOSPI'·'KOSDAQ'·'KONEX' 만이 아니다.
    # 'KOSDAQ GLOBAL'(13자)이 있어서 처음에 10자로 잡았다가 저장이 통째로
    # 실패했다. 로컬은 SQLite 라 길이 제한을 무시해서 못 잡았고, PostgreSQL 에
    # 올린 뒤 관리자 화면의 '저장 실패' 표시로 알았다
    market      = Column(String(30), nullable=False)
    # 목록을 받아올 때 시세도 같이 오므로 함께 저장한다. 따로 받으면
    # 종목당 요청 한 번이라 0.15 CPU 에서는 감당이 안 된다.
    price       = Column(Float, nullable=True)
    change      = Column(Float, nullable=True)
    change_rate = Column(Float, nullable=True)
    volume      = Column(Float, nullable=True)
    market_cap  = Column(Float, nullable=True)
    # 상장주식수. KRX 가 목록과 함께 주는데 여기 담지 않고 있었다.
    #
    # 시가총액은 '현재가 × 상장주식수' 로 직접 계산한다. 남이 준 시총 값은
    # 전일 종가 기준인 데다, 예전에 표의 옆 칸을 잘못 읽어 시가총액 순위에서
    # 삼성전자가 사라진 적이 있어 안 쓰기로 했다.
    #
    # 그런데 이 값이 파이썬 변수에만 있었다. 평소 재시작은 DB 만 읽으므로
    # (그게 이 표를 만든 이유다) 재시작 직후에는 2,800 종목 전부 주식수가
    # 0 이 됐고, 계산이 안 되니 안 쓰기로 한 그 값으로 되돌아갔다.
    # 더 나쁜 것은 실시간 시세가 있는 종목이었다 — 그쪽 응답에는 시총이
    # 아예 없어서 0 이 되고, 순위에서 통째로 빠졌다. 사람이 많이 보는
    # 종목일수록 사라지는 셈이라 삼성전자가 가장 먼저 없어졌다.
    shares      = Column(Float, nullable=True)
    open        = Column(Float, nullable=True)
    high        = Column(Float, nullable=True)
    low         = Column(Float, nullable=True)
    updated_at  = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class UsTicker(Base):
    """미국 상장 종목 목록 — kr_tickers 와 같은 이유로 DB에 둔다.

    미국 종목은 코드에 적어둔 128개가 전부였다. Finnhub 검색 경로가 있긴
    했지만 API 키가 있어야 하고, 없으면 조용히 128개로 떨어졌다.

    여기 두면 재시작에 외부 호출이 필요 없고, 갱신이 실패해도 지난 목록이
    남는다. 시세는 담지 않는다 — 국내와 달리 목록과 시세를 같은 곳에서
    받지 않고, 미국 시세는 야후 배치로 따로 온다.
    """
    __tablename__ = "us_tickers"

    symbol     = Column(String(20), primary_key=True)            # AAPL, BRK-B
    name       = Column(String(120), nullable=False, index=True)
    # NASDAQ / NYSE / NYSE ARCA / AMEX / BATS / IEX
    exchange   = Column(String(20), nullable=False)
    # 'US' 또는 'ETF' — 검색 필터가 이걸로 나뉜다
    market     = Column(String(10), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PriceAlert(Base):
    """가격 알림 — "삼성전자 8만원 되면 알려줘".

    자산 앱에 사람을 다시 오게 하는 가장 큰 힘인데 이 자리가 비어 있었다.
    알림 화면은 진작 있었지만 커뮤니티 반응(댓글·좋아요)만 받았다.

    ── 설계에서 신경 쓴 것 ──

    · 새 알림 파이프라인을 안 만든다. 조건이 맞으면 기존 notifications
      테이블에 kind="price_alert" 로 한 줄 넣는다. 종·읽지않음·목록이
      이미 다 돌아가므로 그것만으로 끝난다.

    · 한 번 울리면 스스로 꺼진다(is_active=False). 8만원을 넘나드는
      동안 계속 울리면 알림 화면이 그 종목 하나로 뒤덮인다.
      다시 받고 싶으면 사용자가 켠다 — 그게 '알림을 봤다' 는 뜻이다.

    · 확인은 이미 받아 둔 시세 캐시(price:{symbol})만 읽는다. 알림
      때문에 새로 조회하지 않는다. 0.15 CPU 서버라 그만한 여유가 없고,
      어차피 시세는 주기 갱신이 계속 받아 오고 있다.
    """
    __tablename__ = "price_alerts"
    __table_args__ = (
        # 확인할 때마다 '켜져 있는 것 전부' 를 훑으므로 그 조합이 가장 잦다
        UniqueConstraint("user_id", "symbol", "direction", "target",
                         name="uq_price_alert_once"),
    )

    id        = Column(Integer, primary_key=True, index=True)
    user_id   = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    symbol    = Column(String(20), nullable=False, index=True)
    market    = Column(String(10), nullable=False)          # KR, US, ETF
    name      = Column(String(100))                          # 알림 문구에 쓴다
    #: "above" = 이 값 이상이 되면, "below" = 이 값 이하가 되면
    direction = Column(String(5), nullable=False)
    target    = Column(Float, nullable=False)
    #: 만든 시점의 값. "8만원에 걸었는데 그때 얼마였지" 를 알 수 있게 남긴다
    made_at_price = Column(Float)
    is_active = Column(Boolean, default=True, nullable=False, server_default="true", index=True)
    fired_at  = Column(DateTime(timezone=True), nullable=True)
    #: 울릴 때의 값. 알림 문구에 그대로 쓴다
    fired_price = Column(Float)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PortfolioSnapshot(Base):
    """내 자산이 하루하루 얼마였는지. 자산 그래프의 재료다.

    지금까지 화면은 '오늘 얼마인가' 만 말했다. 자산 앱에서 정작 보고
    싶은 것은 '지난달보다 늘었나' 인데, 그걸 받쳐 줄 기록이 아무 데도
    없었다 — 매일 화면을 열어 숫자를 적어 두지 않는 한 알 수 없었다.

    ── 설계에서 신경 쓴 것 ──

    · 하루 한 줄이다. (user_id, day) 를 한 벌로 못 박아서, 하루에
      몇 번을 돌든 그날 값은 한 번만 남는다.

    · 날짜는 한국 날짜(KST)다. 쓰는 사람이 한국에 있고, UTC 로 적으면
      밤 9시 이후에 찍힌 값이 '내일' 로 들어간다.

    · 값은 이미 받아 둔 시세 캐시로만 계산한다. 그래프 때문에 시세를
      새로 받지 않는다 — 0.15 CPU 서버라 그만한 여유가 없다.

    · 시세를 하나도 못 구한 날은 아예 안 적는다. 매입금액을 그대로
      적으면 '그날 자산이 원금과 같았다' 는 거짓말이 그래프에 남는다.
      빈 날은 그냥 비워 두는 편이 정직하다.
    """
    __tablename__ = "portfolio_snapshots"
    __table_args__ = (
        #: 하루에 **포트폴리오마다** 한 줄. 0 은 '전체'다.
        #
        #  예전에는 (user_id, day) 한 벌이었다 — 사람마다 하루 한 줄만
        #  남겼다는 뜻이고, 그래서 '이 포트폴리오만 어떻게 움직였나' 를
        #  물어볼 수가 없었다. 포트폴리오를 나눠 쓰는 사람에게는 그게
        #  자산 흐름을 보는 이유의 절반이다(연금 따로, 단기 따로).
        UniqueConstraint("user_id", "portfolio_id", "day", name="uq_pf_snapshot_pf_day"),
    )

    id      = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    #: 어느 포트폴리오인가. **0 은 전체**(사람 단위 합계)다.
    #
    #  NULL 이 아니라 0 을 쓰는 이유 — 유니크 제약에서 NULL 은 서로
    #  다른 값으로 쳐서, PostgreSQL 에서는 NULL 줄이 몇 개든 들어간다.
    #  하루에 '전체' 줄이 여럿 생기면 그래프가 톱니처럼 튄다.
    #
    #  이 열을 더하기 전에 쌓인 줄은 전부 0 이 된다(server_default).
    #  그 줄들이 곧 '전체' 였으므로 뜻이 그대로 맞는다.
    portfolio_id = Column(Integer, nullable=False, server_default="0", default=0, index=True)
    #: "2026-08-26" — 한국 날짜
    day     = Column(String(10), nullable=False, index=True)
    #: 원화 환산 평가금액·매입금액. 화면의 합계와 같은 방법으로 낸다
    total_value = Column(Float, nullable=False)
    total_cost  = Column(Float, nullable=False)
    #: 시세를 실제로 구한 종목 수 / 시세가 있어야 하는 종목 수.
    #  한두 종목이 빠진 날인지 아닌지를 나중에 알 수 있어야 한다
    filled  = Column(Integer, default=0)
    priced  = Column(Integer, default=0)
    #: 서버가 자던 날을 나중에 메운 줄인가.
    #
    #  메운 줄은 **기둥으로 쓰지 않는다.** 메우기 규칙이 바뀌면 다시
    #  계산해야 하는데, 메운 줄이 다음 메우기의 기준이 되면 옛 규칙으로
    #  낸 값이 그대로 굳는다. 실제로 그렇게 한 번 굳었다 — 지금 보유
    #  목록으로 과거 금액을 통째로 계산하던 판이 남아, 그 뒤에 종목을
    #  더 담은 사람의 그래프가 그 구간만 위로 떠 있었다.
    #
    #  그래서 메우기는 매번 자기가 메운 줄을 지우고 다시 넣는다.
    #  실제로 그날 찍힌 줄만 기둥이 된다.
    backfilled = Column(Integer, nullable=False, server_default="0", default=0)
    made_at = Column(DateTime(timezone=True), server_default=func.now())


class PortfolioExperiment(Base):
    """자산배분 백테스트 한 건 — 화면의 '내 실험 목록'.

    기존 Strategy·BacktestResult 로는 담을 수 없다. 그쪽은 **한 종목에
    건 매매 신호**를 위한 모양이라 symbol 이 한 칸이고, 여러 자산·비중·
    적립·리밸런싱을 넣을 자리가 아예 없다. 억지로 JSON 에 밀어넣으면
    조회도 못 하고 뜻도 안 통한다.

    설정만 담고 **결과는 안 담는다.** 결과를 저장하면 —
      · equity_curve 가 8년치면 한 건에 수십 KB 다. 무료 DB 용량이 금방 찬다
      · 시세가 정정되면 저장된 값과 다시 돌린 값이 달라져, 어느 쪽이
        맞는지 알 수 없는 상태가 된다
    설정은 몇백 바이트고, 그것만 있으면 언제든 같은 결과를 다시 낸다.
    """
    __tablename__ = "portfolio_experiments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)

    #: 표시 통화 — KRW / USD
    currency = Column(String(3), nullable=False, default="KRW")
    initial_amount = Column(Float, nullable=False)
    start_date = Column(String(10), nullable=False)
    end_date = Column(String(10), nullable=False)

    #: [{symbol, market, name, weight}] — 비중은 합이 1 이 되게 저장한다
    assets = Column(JSON, nullable=False)

    contribution_period = Column(String(10), default="none")   # none/monthly/quarterly/yearly
    contribution_amount = Column(Float, default=0)
    rebalance_period = Column(String(10), default="none")
    #: 배당을 재투자해 '토탈 리턴' 으로 잴까
    total_return = Column(Boolean, default=True)

    #: 나머지 설정도 **다 담는다.**
    #
    #  결과를 저장하지 않고 설정만 담는 것이 이 표의 방침이다(위 설명).
    #  그 방침이 성립하려면 설정이 **빠짐없이** 있어야 한다 — 하나라도
    #  빠지면 불러와 다시 돌렸을 때 저장할 때와 다른 수가 나오고,
    #  사용자는 자기가 저장한 실험이 바뀌었다고 느낀다. 오류도 안 나고
    #  경고도 없으니 눈으로는 못 찾는다.
    rebalance_day = Column(Integer, default=1)
    #: 퍼센트로 담는다(0.1 이면 0.1%) — 화면이 주는 단위 그대로.
    cost_rate = Column(Float, default=0)
    benchmark = Column(String(20), default="none")
    equal_weight = Column(Boolean, default=False)
    extended = Column(Boolean, default=False)
    #: 현금에 붙는 연 이율(%). 0 이면 '현금은 안 불어난다' 는 가정이다.
    cash_rate = Column(Float, default=0)
    #: 샤프를 잴 때 뺀 무위험수익률(%). 이것도 설정이라 같이 담는다 —
    #  안 담으면 불러왔을 때 샤프만 다른 수가 나온다.
    risk_free_rate = Column(Float, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
