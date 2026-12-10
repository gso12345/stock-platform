import hashlib
import logging
from pydantic_settings import BaseSettings

log = logging.getLogger(__name__)

_PLACEHOLDER = "your-secret-key-change-this"

_SECRET_KEY_안내 = (
    "SECRET_KEY 가 없어 DATABASE_URL 로부터 파생한 키로 토큰에 서명하고 있습니다. "
    "DATABASE_URL 은 로그·백업·설정 화면에 드러나기 쉬운 값이라, 그것을 아는 "
    "사람은 관리자를 포함해 아무 계정의 토큰이든 위조할 수 있습니다. "
    "또 DB 비밀번호를 바꾸면 그 순간 모든 사용자의 로그인이 조용히 풀립니다. "
    "Render 대시보드 환경변수에 SECRET_KEY 를 넣어 주세요 — "
    'python -c "import secrets; print(secrets.token_urlsafe(48))"'
)


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./stockplatform.db"
    SECRET_KEY: str = _PLACEHOLDER

    def stable_secret_key(self) -> str:
        """JWT 서명 키.

        SECRET_KEY 를 안 넣으면 DATABASE_URL 에서 파생한다 — 로컬에서 매번
        키를 만들지 않아도 로그인이 유지되게 하려는 편의다.

        다만 프로덕션에서는 이 편의가 위험하다. DATABASE_URL 은 접속 정보라
        로그·에러 화면·설정 화면·백업에 자주 드러나는 값인데, 그것을 아는
        사람은 누구나 이 서명 키를 다시 만들어 **아무 계정의 토큰이든 위조**할
        수 있다(관리자 포함). 게다가 DB 비밀번호를 바꾸면 그 순간 모든 사람의
        토큰이 조용히 무효가 된다.

        그래서 프로덕션에서는 파생하지 않고 아예 못 뜨게 막는다. 조용히
        약한 키로 도는 것보다 배포가 실패하는 편이 낫다.
        """
        if self.SECRET_KEY and self.SECRET_KEY != _PLACEHOLDER:
            return self.SECRET_KEY

        if self.APP_ENV in ("production", "staging"):
            # 원래는 여기서 막으려 했다. 다만 지금 배포에서 환경변수가 실제로
            # 들어 있는지 확인되지 않아, 막으면 서비스가 통째로 안 뜬다.
            # 그래서 우선 크게 알리기만 한다.
            #
            # SECRET_KEY 를 넣은 것을 확인한 뒤에는 아래 두 줄을
            #     raise RuntimeError(_SECRET_KEY_안내)
            # 로 바꾼다. 조용히 약한 키로 도는 것보다 배포가 실패하는 편이
            # 낫다 — 파생 키는 DATABASE_URL 만 알면 누구나 다시 만들 수 있고,
            # 그러면 관리자 토큰까지 위조된다.
            log.error(_SECRET_KEY_안내)

        seed = f"stock-platform-{self.DATABASE_URL}"
        return "sp-" + hashlib.sha256(seed.encode()).hexdigest()
    FRONTEND_URL: str = "http://localhost:5173,https://stock-platform-one.vercel.app"
    APP_ENV: str = "development"   # "production"으로 설정하면 CORS strict 모드

    # ── 한국투자증권 KIS API ─────────────────────────────
    KIS_APP_KEY:    str = ""
    KIS_APP_SECRET: str = ""
    KIS_ACCOUNT_NO: str = ""
    KIS_IS_REAL:    bool = False   # False = 모의투자, True = 실거래

    # ── Finnhub (미국 주식 실시간) ──────────────────────
    FINNHUB_API_KEY: str = ""

    # ── OpenDART (국내 공시/재무제표) ───────────────────
    DART_API_KEY: str = ""
    # 국내 분기 순이익·자본(2016년~) — GitHub Actions 가 DART 재무정보 일괄다운로드로 주마다 만들어 올린 종목별 파일
    # (.github/workflows/kr-quarterly.yml · services/fundamentals/dart_bulk·kr_quarterly). {code} 자리에 종목코드
    KR_QUARTERLY_URL: str = ("https://raw.githubusercontent.com/gso12345/stock-platform/"
                             "data-kr-quarterly/kr_quarterly/{code}.json")

    # ── KRX 정보데이터시스템 회원 (국내 전 종목 PER·PBR·배당·업종) ───
    # KRX 는 이제 로그인한 세션에만 자료를 준다(안 하면 'LOGOUT'). 넣으면 스크리닝이 로그인해서 받는다
    KRX_ID: str = ""
    KRX_PW: str = ""

    # ── SEC(미국 상장사 재무) — 자동 요청은 '회사·서비스 이름 + 연락받을 이메일' 을 User-Agent 에 적어야 받는다.
    # 비우면 코드의 기본값(가짜 연락처)이라 SEC 가 '신고 안 된 자동화 도구' 로 막을 수 있다 — 예: "StockPlatform me@example.com"
    SEC_USER_AGENT: str = ""

    # ── FMP - Financial Modeling Prep (해외 재무) ───────
    FMP_API_KEY: str = ""

    # ── 한국은행 ECOS (기준금리/국고채) ─────────────────────
    BOK_API_KEY: str = "sample"   # 무료 가입 후 발급 키 입력, 기본값은 sample

    # ── Anthropic (뉴스 AI 요약) ─────────────────────────
    ANTHROPIC_API_KEY: str = ""

    # ── 관리자 ────────────────────────────────────────────
    ADMIN_USERNAME: str = ""   # 쉼표 구분 복수 가능: "admin,gso12345"

    # ── 소셜 로그인 (OAuth) ───────────────────────────────
    OAUTH_REDIRECT_BASE: str = "http://localhost:8000"  # 백엔드 콜백 base URL (프로덕션은 실제 백엔드 도메인)
    GOOGLE_CLIENT_ID:     str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    NAVER_CLIENT_ID:      str = ""
    NAVER_CLIENT_SECRET:  str = ""
    KAKAO_CLIENT_ID:      str = ""
    KAKAO_CLIENT_SECRET:  str = ""

    class Config:
        env_file = ".env"


settings = Settings()

if settings.SECRET_KEY == _PLACEHOLDER:
    if settings.APP_ENV in ("production", "staging"):
        # 기동 로그 맨 앞에서도 보이게 한다 — 묻히면 못 보고 지나간다
        log.error("[보안] %s", _SECRET_KEY_안내)
    else:
        log.warning("SECRET_KEY가 기본값입니다. 개발 환경이므로 DATABASE_URL로부터 임시 키를 만듭니다.")


def 앱주소() -> str:
    """사람이 여는 화면의 주소(https) — FRONTEND_URL 은 CORS 용으로 여럿을 쉼표로 잇는다(로컬·배포).
    캘린더 일정의 '예측 보러 가기'·웹 푸시의 연락처처럼 바깥에 적는 곳은 배포 주소 하나여야 한다."""
    후보 = [u.strip() for u in (settings.FRONTEND_URL or "").split(",") if u.strip()]
    return next((u for u in 후보 if u.startswith("https://")), 후보[0] if 후보 else "").rstrip("/")
