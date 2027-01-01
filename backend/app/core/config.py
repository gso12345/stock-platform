"""설정 — 환경변수(또는 backend/.env)를 읽는 곳. 무엇이 있는지는 docs/configuration.md."""
import hashlib
import logging
import os

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)

_PLACEHOLDER = "your-secret-key-change-this"

#: 아무것도 안 적었을 때의 주소 — 내 컴퓨터
_내컴퓨터_화면 = "http://localhost:5173"
_내컴퓨터_서버 = "http://localhost:8000"

#: 운영(production·staging)에서 환경변수 SECRET_KEY 가 없을 때 처음 남기는 말. 운영은 뜰 때(main.lifespan) DB 의
#  system_settings.jwt_secret 키를 읽어 그것으로 서명한다 — 그러니 이때는 '아직 모른다' 이지 '위조 위험' 이 아니다.
#  예전엔 여기서 곧장 아래 경고(_SECRET_KEY_안내)를 error 로 남겨, 실제로는 DB 키로 돌고 있는데도 '파생 키로 서명
#  중' 이라고 읽혔다. 무엇으로 서명하는지는 뜬 뒤 한 번 더 남기고(main.lifespan), 관리자 화면(/admin/system 의
#  jwt_key_source)에서도 본다. DB 를 못 읽어 정말 파생 키로 돌 때만 아래 경고를 error 로 남긴다.
_SECRET_KEY_DB대기 = (
    "환경변수 SECRET_KEY 가 없습니다. 서버가 뜰 때 DB(system_settings.jwt_secret)의 키를 읽어 그것으로 서명합니다 — "
    "DB 를 못 읽으면 DATABASE_URL 에서 파생한 키로 서명하게 되니 뜬 뒤의 'JWT 서명 키' 로그를 확인해 주세요."
)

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

        그래서 프로덕션은 뜰 때 DB(system_settings.jwt_secret)의 무작위 키로 바꿔
        끼운다(main.lifespan). 파생한 키는 DB 를 못 읽었을 때만 남고, 그때는 오류로
        알린다(_SECRET_KEY_안내).
        """
        if self.secret_key_from_env():
            return self.SECRET_KEY

        if self.APP_ENV in ("production", "staging"):
            # 막지(raise) 않는다 — 운영은 뜰 때 DB(system_settings.jwt_secret)의 키로 바꿔 끼우므로, 여기서
            # 막으면 멀쩡히 DB 키로 돌던 서비스가 통째로 안 뜬다. 무엇으로 서명하는지는 뜬 뒤(main.lifespan)
            # 한 번 더 남기고, DB 를 못 읽어 정말 이 파생 키로 돌면 그때 _SECRET_KEY_안내 를 error 로 남긴다.
            log.warning(_SECRET_KEY_DB대기)

        seed = f"stock-platform-{self.DATABASE_URL}"
        return "sp-" + hashlib.sha256(seed.encode()).hexdigest()

    def secret_key_from_env(self) -> bool:
        """환경변수(또는 .env)로 SECRET_KEY 를 넣었나 — 기본값 그대로면 거짓"""
        return bool(self.SECRET_KEY) and self.SECRET_KEY != _PLACEHOLDER

    def 관리자_아이디들(self) -> set[str]:
        """ADMIN_USERNAME 에 적힌 아이디들"""
        return {a.strip() for a in self.ADMIN_USERNAME.split(",") if a.strip()}

    def 관리자_아이디인가(self, 아이디: str) -> bool:
        """새 계정에 줄 수 없는 아이디인가 — 대소문자만 다른 것도 막는다(관리자 흉내)"""
        return 아이디.lower() in {a.lower() for a in self.관리자_아이디들()}

    #: 화면 주소 — 이 주소에서 온 요청만 받는다(CORS). 여럿이면 쉼표로. 배포한 서버에는 꼭 넣는다(없으면 화면이 자료를 못 받는다)
    FRONTEND_URL: str = _내컴퓨터_화면
    #: development · staging · production. 비워 두면 DB 로 정한다 — SQLite(내 컴퓨터의 기본값)면 개발, 그 밖이면 운영.
    #  적어야만 운영이 되면, 적는 것을 잊은 서버가 개발 방식으로 뜬다. 내 컴퓨터에서 PostgreSQL 을 쓰면 development 라고 적는다
    APP_ENV: str = ""

    # ── 한국투자증권 KIS API ─────────────────────────────
    KIS_APP_KEY:    str = ""
    KIS_APP_SECRET: str = ""
    KIS_IS_REAL:    bool = False   # False = 모의투자, True = 실거래

    # ── Finnhub (미국 주식 실시간) ──────────────────────
    FINNHUB_API_KEY: str = ""

    # ── OpenDART (국내 공시/재무제표) ───────────────────
    DART_API_KEY: str = ""
    # 국내 분기 순이익·자본(2016년~) — GitHub Actions 가 DART 재무정보 일괄다운로드로 주마다 만들어 올린 종목별 파일
    # (.github/workflows/kr-quarterly.yml · services/fundamentals/dart_bulk·kr_quarterly). {code} 자리에 종목코드.
    # 비우면 배포한 저장소의 data-kr-quarterly 가지에서 받는다(_국내분기_주소)
    KR_QUARTERLY_URL: str = ""

    # ── KRX 정보데이터시스템 회원 (국내 전 종목 PER·PBR·배당·업종) ───
    # KRX 는 이제 로그인한 세션에만 자료를 준다(안 하면 'LOGOUT'). 넣으면 스크리닝이 로그인해서 받는다
    KRX_ID: str = ""
    KRX_PW: str = ""

    # ── SEC(미국 상장사 재무) — 자동 요청은 '회사·서비스 이름 + 연락받을 이메일' 을 User-Agent 에 적어야 받는다.
    # 비우면 관리자 화면 › 시스템에 넣은 이메일을 쓴다. 둘 다 없으면 SEC 가 '신고 안 된 자동화 도구' 라며 막는다 —
    # 예: "Integral me@example.com"
    SEC_USER_AGENT: str = ""

    # ── FMP - Financial Modeling Prep (해외 재무) ───────
    FMP_API_KEY: str = ""

    # ── 한국은행 ECOS (기준금리/국고채) ─────────────────────
    BOK_API_KEY: str = "sample"   # 무료 가입 후 발급 키 입력, 기본값은 sample

    # ── 관리자 ────────────────────────────────────────────
    # 관리자로 쓸 아이디(쉼표로 여러 명). **가입을 먼저 하고** 그 아이디를 여기에 적은 뒤 다시 로그인한다 — 여기 적힌
    # 아이디로는 새로 가입할 수 없다
    ADMIN_USERNAME: str = ""

    # ── 소셜 로그인 (OAuth) ───────────────────────────────
    #: 로그인을 마치고 돌아올 서버 주소. 비워 두면 배포한 서버의 주소를 쓴다(_돌아올_주소)
    OAUTH_REDIRECT_BASE: str = _내컴퓨터_서버
    GOOGLE_CLIENT_ID:     str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    NAVER_CLIENT_ID:      str = ""
    NAVER_CLIENT_SECRET:  str = ""
    KAKAO_CLIENT_ID:      str = ""
    KAKAO_CLIENT_SECRET:  str = ""

    @model_validator(mode="after")
    def _환경_정하기(self):
        if not self.APP_ENV:
            self.APP_ENV = "development" if self.DATABASE_URL.startswith("sqlite") else "production"
        return self

    @model_validator(mode="after")
    def _돌아올_주소(self):
        """OAUTH_REDIRECT_BASE 를 비워 두면 이 서버의 바깥 주소로 한다(Render 가 RENDER_EXTERNAL_URL 로 알려 준다).
        적어 두면 서버를 새로 만들 때 옛 주소가 따라와, 로그인한 사람이 옛 서버로 돌아간다."""
        바깥 = (os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
        if self.OAUTH_REDIRECT_BASE in ("", _내컴퓨터_서버) and 바깥.startswith("https://"):
            self.OAUTH_REDIRECT_BASE = 바깥
        return self

    @model_validator(mode="after")
    def _국내분기_주소(self):
        """KR_QUARTERLY_URL 을 비워 두면 배포한 저장소에서 받는다 — 어느 저장소인지는 Render 가 RENDER_GIT_REPO_SLUG
        ('주인/저장소')로 알려 준다. 저장소를 옮겨도 고칠 것이 없고, 코드에 누구의 저장소인지 적지 않아도 된다.
        모르는 곳(내 컴퓨터·다른 배포처)에서는 빈 채로 둔다 — 국내 분기는 야후가 주는 최근 것만 나온다"""
        저장소 = (os.getenv("RENDER_GIT_REPO_SLUG") or "").strip()
        if not self.KR_QUARTERLY_URL and 저장소:
            self.KR_QUARTERLY_URL = (f"https://raw.githubusercontent.com/{저장소}"
                                     "/data-kr-quarterly/kr_quarterly/{code}.json")
        return self

    # .env 에 여기 없는 이름이 있어도 멈추지 않는다 — 코드 곳곳이 os.getenv 로 바로 읽는 조절값도 같은 파일에 적는다
    # (app/__init__.py 가 환경변수로 옮긴다)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

if settings.SECRET_KEY == _PLACEHOLDER:
    if settings.APP_ENV in ("production", "staging"):
        # 기동 로그 맨 앞에서도 보이게 한다 — 다만 운영은 뜰 때 DB 키로 바꿔 끼우므로 '위조 위험' 경고(error)는
        # DB 를 못 읽었을 때만 main.lifespan 이 남긴다(_SECRET_KEY_DB대기 참고)
        log.warning("[보안] %s", _SECRET_KEY_DB대기)
    else:
        log.warning("SECRET_KEY가 기본값입니다. 개발 환경이므로 DATABASE_URL로부터 임시 키를 만듭니다.")


def 앱주소() -> str:
    """사람이 여는 화면의 주소(https) — FRONTEND_URL 은 CORS 용으로 여럿을 쉼표로 잇는다(로컬·배포).
    캘린더 일정의 '예측 보러 가기'·웹 푸시의 연락처처럼 바깥에 적는 곳은 배포 주소 하나여야 한다."""
    후보 = [u.strip() for u in (settings.FRONTEND_URL or "").split(",") if u.strip()]
    return next((u for u in 후보 if u.startswith("https://")), 후보[0] if 후보 else "").rstrip("/")
