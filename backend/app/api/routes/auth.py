"""로그인 API(/auth) — 가입, 로그인, 비밀번호 바꾸기, 다른 기기 로그아웃, 탈퇴, 소셜 로그인(구글·네이버·카카오).

토큰은 JWT 하나다(core/security). 관리자는 환경변수 ADMIN_USERNAME 에 적힌 아이디로 로그인할 때 된다 — 그 아이디로는
새로 가입할 수 없으니 가입을 먼저 하고 적는다(docs/deploy.md '관리자 정하기').
"""
import hmac
import logging
import re
import secrets
from datetime import timedelta
from typing import Optional
from urllib.parse import urlencode, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.core.config import settings
from app.core.deps import require_user
from app.core.http import SSL
from app.core.oauth import PROVIDERS, make_username, parse_userinfo
from app.core.rate_limit_key import 제한열쇠
from app.core.security import create_access_token, decode_token, hash_password, verify_password
from app.db.database import get_db
from app.models.user import User

log = logging.getLogger(__name__)

OAUTH_EXCHANGE_TTL = 60  # 교환 코드 유효 시간(초)

# 타이밍 사이드채널 방지용 더미 해시 — 사용자 미존재 시에도 verify_password를 항상 실행
_DUMMY_HASH = "pbkdf2:sha256:260000:dummy:0000000000000000000000000000000000000000000000000000000000000000"

router = APIRouter(prefix="/auth", tags=["인증"])
# 열쇠 범위는 '길(함수)' 단위 — 기본(url)은 주소마다 따로 세어, 주소 속 값(종목·글 번호 등)만 바꾸면 제한이 새로 시작됐다(core/rate_limit_key 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")


# ── Pydantic 스키마 ──────────────────────────────────────────────
def _비밀번호검사(v: str) -> str:
    """가입할 때와 바꿀 때의 규칙은 하나다"""
    if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v) or not re.search(r"[^A-Za-z0-9]", v):
        raise ValueError("비밀번호는 영문자, 숫자, 특수문자를 모두 포함해야 합니다")
    return v


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(..., min_length=8, max_length=100)
    email: Optional[str] = Field(None, max_length=200)
    #: 가입 화면의 두 확인란. 둘 다 표시해야 계정을 만든다(_가입확인)
    over_14: bool = False
    agree_terms: bool = False

    _비밀번호 = field_validator("password")(classmethod(lambda cls, v: _비밀번호검사(v)))

    @field_validator("email")
    @classmethod
    def _이메일꼴(cls, v: Optional[str]) -> Optional[str]:
        """꼴만 본다(그 메일이 정말 본인 것인지는 메일을 보내 봐야 안다). 비우면 없는 것으로"""
        v = (v or "").strip()
        if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("이메일 형식이 올바르지 않습니다")
        return v or None


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=100)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=100)
    new_password: str = Field(..., min_length=8, max_length=100)

    _비밀번호 = field_validator("new_password")(classmethod(lambda cls, v: _비밀번호검사(v)))


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    email: Optional[str] = None
    is_admin: bool = False


class OAuthExchangeRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=200)


class UserResponse(BaseModel):
    id: int
    username: str
    email: Optional[str] = None
    is_active: bool
    is_admin: bool = False
    #: 소셜 로그인 계정이면 공급자 이름. 탈퇴 화면이 비밀번호를 물을지
    #  정한다 — 소셜 계정은 비밀번호를 정한 적이 없다.
    oauth_provider: Optional[str] = None

    model_config = {"from_attributes": True}


# ── 헬퍼 ─────────────────────────────────────────────────────────
def _is_admin_username(username: str) -> bool:
    """이 아이디가 관리자로 정해 둔 아이디인가 — 환경변수 ADMIN_USERNAME(쉼표로 여러 명)"""
    return username in settings.관리자_아이디들()


def _make_token_response(user: User, db: Session) -> TokenResponse:
    """로그인 끝 — 토큰을 만든다. 관리자로 정해 둔 아이디면 이때 권한을 켠다.

    권한은 DB 의 is_admin 하나로만 본다(관리자 길은 늘 DB 를 본다).
    소셜 로그인 계정은 켜지 않는다 — 아이디를 본인이 고르지 않고 별명에서 저절로 만들어지므로, 우연히 같은 아이디가
    된 사람에게 권한이 갈 수 있다. 관리자는 아이디·비밀번호로 가입한 계정으로 정한다."""
    if not user.is_admin and not user.oauth_provider and _is_admin_username(user.username):
        user.is_admin = True
        db.commit()
        db.refresh(user)
    return TokenResponse(
        access_token=create_access_token(data={"sub": str(user.id), "tv": user.token_version or 0}),
        user_id=user.id,
        username=user.username,
        email=user.email,
        is_admin=bool(user.is_admin),
    )


def _가입확인(req: RegisterRequest) -> None:
    """만 14세 이상인가, 약관에 동의했나.

    만 14세 미만은 법정대리인의 동의를 받아야 회원 정보를 받을 수 있다(개인정보 보호법 제22조의2). 그 동의를 받는 길이
    없으므로 가입을 받지 않는다. 화면만 믿지 않고 여기서도 본다 — 표시하지 않고는 어떤 길로도 계정이 생기지 않는다
    (소셜 로그인은 oauth_login 의 agree)."""
    if not req.over_14:
        raise HTTPException(status_code=400, detail="만 14세 이상만 가입할 수 있어요. 확인란이 안 보이면 화면을 새로 고쳐 주세요")
    if not req.agree_terms:
        raise HTTPException(status_code=400, detail="이용약관과 개인정보처리방침에 동의해 주세요")


# ── 엔드포인트 ────────────────────────────────────────────────────
@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/hour")
def register(request: Request, req: RegisterRequest, db: Session = Depends(get_db)):
    """username+비밀번호로 신규 회원가입 후 JWT 토큰 반환"""
    _가입확인(req)
    # 관리자로 정해 둔 아이디(ADMIN_USERNAME)로는 새로 가입할 수 없다 — 가입한 계정을 나중에 관리자로 정하는
    # 차례만 있다(docs/deploy.md '관리자 정하기'). 화면에는 이미 있는 아이디와 같은 말을 한다
    if settings.관리자_아이디인가(req.username):
        log.warning("관리자로 정해 둔 아이디로 가입하려 해서 막음 — 관리자는 먼저 가입한 뒤 ADMIN_USERNAME 에 적어 주세요")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="이미 사용 중인 아이디입니다")
    # username 중복 체크 — 대소문자만 다른 것도 같은 아이디로 본다(남의 아이디를 흉내 내지 못하게)
    if db.query(User.id).filter(func.lower(User.username) == req.username.lower()).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="이미 사용 중인 아이디입니다",
        )
    # email 중복 체크 (입력한 경우에만)
    if req.email:
        if db.query(User).filter(User.email == req.email).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="이미 사용 중인 이메일입니다",
            )
    try:
        user = User(
            username=req.username,
            email=req.email or None,
            hashed_password=hash_password(req.password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    except Exception as e:
        db.rollback()
        err = str(e).lower()
        log.error(f"회원가입 오류: {type(e).__name__}")
        if "unique" in err or "duplicate" in err:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="이미 사용 중인 아이디 또는 이메일입니다")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="서버 오류가 발생했습니다")
    return _make_token_response(user, db)


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
def login(request: Request, req: LoginRequest, db: Session = Depends(get_db)):
    """username+비밀번호 검증 후 JWT 토큰 반환"""
    user = db.query(User).filter(User.username == req.username).first()
    if not user:
        # 친 글자는 남기지 않는다 — 아이디 칸에 비밀번호를 치는 일이 흔하다
        log.warning("로그인 실패: 없는 아이디 — DB가 SQLite(ephemeral)이면 배포 후 계정이 사라집니다")
    pwd_hash = user.hashed_password if user else _DUMMY_HASH
    if not user or not verify_password(req.password, pwd_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="아이디 또는 비밀번호가 올바르지 않습니다",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="탈퇴한 계정입니다" if user.withdrawn_at else "비활성화된 계정입니다",
        )
    return _make_token_response(user, db)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(require_user)):
    """Bearer 토큰으로 현재 로그인된 유저 정보 반환"""
    return current_user


# ── 비밀번호 바꾸기 · 다른 기기 로그아웃 ──────────────────────────
def _다른기기_끊기(user: User) -> None:
    """지금까지 나간 토큰을 모두 못 쓰게 한다(core/deps 가 토큰의 tv 와 견준다)"""
    user.token_version = (user.token_version or 0) + 1


@router.post("/password", response_model=TokenResponse)
@limiter.limit("5/minute")
def change_password(request: Request, req: PasswordChangeRequest,
                    current_user: User = Depends(require_user), db: Session = Depends(get_db)):
    """비밀번호를 바꾼다. 다른 기기는 모두 로그아웃되고, 이 기기는 새 토큰을 받아 그대로 쓴다."""
    user = db.query(User).filter(User.id == current_user.id).first()
    if user.oauth_provider:
        raise HTTPException(status_code=400, detail="소셜 로그인 계정은 비밀번호가 없습니다")
    if not verify_password(req.current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="지금 비밀번호가 맞지 않습니다")
    if req.new_password == req.current_password:
        raise HTTPException(status_code=400, detail="지금 비밀번호와 다르게 정해 주세요")
    user.hashed_password = hash_password(req.new_password)
    _다른기기_끊기(user)
    db.commit()
    return _make_token_response(user, db)


@router.post("/logout-others", response_model=TokenResponse)
@limiter.limit("5/minute")
def logout_others(request: Request, current_user: User = Depends(require_user), db: Session = Depends(get_db)):
    """이 기기만 남기고 모두 로그아웃 — 잃어버린 휴대폰, 같이 쓰는 컴퓨터에 남은 로그인을 끊는다."""
    user = db.query(User).filter(User.id == current_user.id).first()
    _다른기기_끊기(user)
    db.commit()
    return _make_token_response(user, db)


# ── 회원 탈퇴 ─────────────────────────────────────────────────────
#: 탈퇴 확인 문구. 화면이 '이 글자를 그대로 쳐 주세요' 라고 보여 준다.
탈퇴확인문구 = "탈퇴합니다"


class WithdrawRequest(BaseModel):
    #: 일반 가입 계정만 필요하다. 소셜 계정은 비밀번호가 없다(무작위 값).
    password: Optional[str] = Field(None, max_length=100)
    confirm: str = Field(..., max_length=20)


@router.delete("/me")
@limiter.limit("5/minute")
def withdraw(request: Request, req: WithdrawRequest,
             current_user: User = Depends(require_user), db: Session = Depends(get_db)):
    """본인 탈퇴 — 계정과 그 사람의 기록을 **그 자리에서 모두 지운다.** 되돌릴 수 없다.

    무엇을 어떤 차례로 지우는지는 관리자 삭제와 같은 한 곳에 있다(services/account_delete). 예전에는 계정만 닫고
    기록은 남겼는데, 쓸 까닭이 없어진 개인정보는 지체 없이 지워야 하고(개인정보 보호법 제21조) 앱 장터 둘도
    '계정만 멈추는 것' 을 삭제로 치지 않는다.

    두 번 막는다.
      · 확인 문구를 그대로 쳐야 한다 — 실수로 누른 단추 하나로 끝나지 않게
      · 일반 계정은 비밀번호를 다시 받는다. 소셜 계정은 비밀번호가 없으므로
        로그인 상태만 본다.

    관리자는 여기서 못 나간다. 마지막 관리자가 나가면 아무도 관리 화면에
    못 들어간다 — 먼저 권한을 내려야 한다.
    """
    if req.confirm.strip() != 탈퇴확인문구:
        raise HTTPException(status_code=400, detail=f"확인 문구 '{탈퇴확인문구}' 를 그대로 입력해 주세요")
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="이미 탈퇴한 계정입니다")
    if user.is_admin:
        raise HTTPException(status_code=400, detail="관리자 계정은 탈퇴할 수 없습니다. 먼저 관리자 권한을 내려 주세요")
    if not user.oauth_provider:
        if not req.password or not verify_password(req.password, user.hashed_password):
            raise HTTPException(status_code=400, detail="비밀번호가 맞지 않습니다")

    from app.services.account_delete import 메모리에서_버리기, 회원지우기
    번호 = user.id
    for 남은횟수 in (1, 0):
        try:
            회원지우기(db, user)
            db.commit()
            break
        except Exception as e:
            db.rollback()       # 하나라도 막히면 아무것도 안 지운 상태로 돌아간다
            # 지우는 사이에 누가 이 사람 글에 댓글을 달면 외래키에 걸린다 — 한 번만 더 해 본다
            if 남은횟수 and isinstance(e, IntegrityError):
                user = db.query(User).filter(User.id == 번호).first()
                continue
            log.error("탈퇴 실패 user_id=%s: %s", 번호, type(e).__name__)
            raise HTTPException(status_code=500, detail="탈퇴를 처리하지 못했습니다. 잠시 후 다시 시도해 주세요")
    메모리에서_버리기(번호)
    log.info("탈퇴 user_id=%s (기록까지 지움)", 번호)
    return {"message": "탈퇴가 완료되었습니다"}


# ── 소셜 로그인 (OAuth 2.0) ────────────────────────────────────────
def _frontend_url() -> str:
    return settings.FRONTEND_URL.split(",")[0].strip()


def _redirect_uri(provider: str) -> str:
    return f"{settings.OAUTH_REDIRECT_BASE}/api/v1/auth/oauth/{provider}/callback"


_내컴퓨터 = ("localhost", "127.0.0.1")

#: 소셜 로그인을 '이 브라우저가 시작했나' 를 확인하는 표(nonce) 쿠키.
#
# 예전 state 는 서버가 서명한 JWT({"oauth_provider": …}) 뿐이라 어느 브라우저에도 묶여 있지 않았다. 공격자가 자기
# 계정으로 로그인을 시작해 받은 콜백 주소(code + state)를 남에게 열게 하면, 그 사람 브라우저가 공격자 계정으로
# 로그인됐다(로그인 CSRF — 그 뒤 그 사람이 적는 관심종목·포트폴리오가 공격자 계정에 쌓인다, 점검). 이제 시작할 때
# 무작위 표를 state 안과 이 브라우저의 쿠키에 같이 두고, 돌아올 때 둘이 같아야 받는다. 쿠키는 한 번 쓰고 지운다.
#   · HttpOnly — 화면 스크립트가 못 읽는다 · SameSite=Lax — 공급자에서 돌아오는 최상위 GET 에는 실린다
#   · 경로는 소셜 로그인 길로만 · 10분(state 와 같다) · 운영(https)에서는 Secure
_표_쿠키 = "oauth_nonce"
_표_경로 = "/api/v1/auth/oauth"
_표_수명 = 600


def _보안쿠키(request: Request) -> bool:
    return settings.APP_ENV == "production" or request.url.scheme == "https"


def _쓸수있나(provider: str, request: Request) -> bool:
    """이 공급자로 **끝까지** 로그인할 수 있게 설정됐는가.

    열쇠(client_id)만 보면 모자란다:
      · 비밀키가 없으면 공급자 화면까지는 가는데 돌아와서 토큰 교환이 실패한다
        (카카오는 비밀키가 선택이라 없어도 된다)
      · 돌아올 주소(OAUTH_REDIRECT_BASE)가 기본값 localhost 로 남아 있으면
        배포된 서버에서 로그인한 사람이 **자기 컴퓨터의 localhost** 로 튕긴다
    셋 중 하나라도 빠지면 버튼을 켜지 않는다 — 눌러서 오류 화면을 보는 것보다
    '준비중' 이 낫다."""
    cfg = PROVIDERS.get(provider)
    if not cfg or not cfg["client_id"]:
        return False
    if not cfg["client_secret"] and provider != "kakao":
        return False
    돌아올곳 = settings.OAUTH_REDIRECT_BASE
    if any(h in 돌아올곳 for h in _내컴퓨터) and (request.url.hostname or "") not in _내컴퓨터:
        return False
    return True


@router.get("/oauth/providers")
def oauth_providers(request: Request):
    """지금 켜진 소셜 로그인 — 화면은 여기 있는 것만 누를 수 있게 한다"""
    return {"providers": [p for p in PROVIDERS if _쓸수있나(p, request)]}


@router.get("/oauth/{provider}/login")
@limiter.limit("20/minute")
def oauth_login(request: Request, provider: str, agree: bool = False):
    """소셜 로그인 시작 — 공급자 인증 페이지로 리다이렉트.

    agree=1 은 가입 화면에서 만 14세 이상·약관 동의를 표시하고 누른 것이다. 처음 오는 사람은 이것이 있어야 계정이
    생긴다 — 없으면(로그인 화면에서 바로 누르면) 가입 화면으로 보내 먼저 확인받는다(_콜백_처리)."""
    cfg = PROVIDERS.get(provider)
    if not _쓸수있나(provider, request):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="지원하지 않는 로그인 방식입니다")

    # 돌아올 곳(OAUTH_REDIRECT_BASE)의 호스트가 지금 주소와 다르면 그 호스트의 시작 주소로 한 번 옮긴다(hop=1).
    # 표 쿠키는 돌아올 곳의 호스트에 심어야 콜백 때 브라우저가 실어 보낸다 — 화면이 다른 주소(프록시)로 시작을
    # 불러도 그렇다. hop=1 이면 다시 옮기지 않는다(무한 왕복 방지). 옮겨 갈 곳은 설정값이라 열린 리다이렉트가 아니다
    돌아올_호스트 = (urlparse(settings.OAUTH_REDIRECT_BASE).hostname or "").lower()
    if (돌아올_호스트 and 돌아올_호스트 != (request.url.hostname or "").lower()
            and request.query_params.get("hop") != "1"):
        return RedirectResponse(
            f"{settings.OAUTH_REDIRECT_BASE.rstrip('/')}/api/v1/auth/oauth/{provider}/login?hop=1"
            + ("&agree=1" if agree else ""))

    표 = secrets.token_urlsafe(24)
    state = create_access_token(data={"oauth_provider": provider, "nonce": 표, **({"agree": 1} if agree else {})},
                                expires_delta=timedelta(seconds=_표_수명))
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": _redirect_uri(provider),
        "response_type": "code",
        "state": state,
    }
    if cfg["scope"]:
        params["scope"] = cfg["scope"]
    응답 = RedirectResponse(f"{cfg['authorize_url']}?{urlencode(params)}")
    응답.set_cookie(_표_쿠키, 표, max_age=_표_수명, path=_표_경로, httponly=True,
                    secure=_보안쿠키(request), samesite="lax")
    return 응답


@router.get("/oauth/{provider}/callback")
@limiter.limit("20/minute")
def oauth_callback(
    request: Request,
    provider: str,
    code: str = "",
    state: str = "",
    error: str = "",
    db: Session = Depends(get_db),
):
    """소셜 로그인 콜백 — 코드 교환 후 사용자 조회/생성하고 프론트엔드로 토큰과 함께 리다이렉트.
    표(nonce) 쿠키는 성공이든 실패든 지운다 — 한 번만 쓴다"""
    응답 = _콜백_처리(request, provider, code, state, error, db)
    응답.delete_cookie(_표_쿠키, path=_표_경로, httponly=True, secure=_보안쿠키(request), samesite="lax")
    return 응답


def _콜백_처리(request: Request, provider: str, code: str, state: str, error: str, db: Session) -> RedirectResponse:
    frontend = _frontend_url()
    cfg = PROVIDERS.get(provider)
    if not cfg or not cfg["client_id"]:
        return RedirectResponse(f"{frontend}/login?oauth_error=unsupported")
    if error or not code:
        return RedirectResponse(f"{frontend}/login?oauth_error=denied")

    payload = decode_token(state)
    if not payload or payload.get("oauth_provider") != provider:
        return RedirectResponse(f"{frontend}/login?oauth_error=invalid_state")
    # 이 브라우저가 시작한 로그인인가 — state 안의 표와 시작할 때 심은 쿠키가 같아야 한다(_표_쿠키 참고)
    표 = str(payload.get("nonce") or "")
    쿠키 = request.cookies.get(_표_쿠키) or ""
    if not 표 or not 쿠키 or not hmac.compare_digest(표.encode(), 쿠키.encode()):
        return RedirectResponse(f"{frontend}/login?oauth_error=invalid_state")

    token_data = {
        "grant_type": "authorization_code",
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": _redirect_uri(provider),
        "code": code,
    }
    if provider == "naver":
        token_data["state"] = state

    try:
        with httpx.Client(timeout=10, verify=SSL) as client:
            token_resp = client.post(cfg["token_url"], data=token_data, headers={"Accept": "application/json"})
            token_resp.raise_for_status()
            access_token = token_resp.json().get("access_token")
            if not access_token:
                raise ValueError("토큰 발급 실패")

            userinfo_resp = client.get(cfg["userinfo_url"], headers={"Authorization": f"Bearer {access_token}"})
            userinfo_resp.raise_for_status()
            info = userinfo_resp.json()
    except Exception as e:
        log.error(f"OAuth 콜백 오류 ({provider}): {type(e).__name__}")
        return RedirectResponse(f"{frontend}/login?oauth_error=provider_error")

    oauth_id, email, display_name = parse_userinfo(provider, info)
    if not oauth_id:
        return RedirectResponse(f"{frontend}/login?oauth_error=no_user_info")

    user = db.query(User).filter(User.oauth_provider == provider, User.oauth_id == oauth_id).first()
    if not user:
        if email and db.query(User).filter(User.email == email).first():
            return RedirectResponse(f"{frontend}/login?oauth_error=email_exists")
        if not payload.get("agree"):
            return RedirectResponse(f"{frontend}/register?oauth_error=need_agree")
        try:
            user = User(
                username=make_username(db, provider, display_name),
                email=email,
                hashed_password=hash_password(secrets.token_urlsafe(32)),
                oauth_provider=provider,
                oauth_id=oauth_id,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        except Exception as e:
            db.rollback()
            log.error(f"OAuth 회원가입 오류 ({provider}): {type(e).__name__}")
            return RedirectResponse(f"{frontend}/login?oauth_error=signup_failed")

    if not user.is_active:
        return RedirectResponse(
            f"{frontend}/login?oauth_error={'withdrawn' if user.withdrawn_at else 'inactive'}")

    token_resp = _make_token_response(user, db)
    exchange_code = secrets.token_urlsafe(32)
    cache.set(f"oauth_exchange:{exchange_code}", token_resp.model_dump(), OAUTH_EXCHANGE_TTL)
    return RedirectResponse(f"{frontend}/oauth/callback?{urlencode({'code': exchange_code})}")


@router.post("/oauth/exchange", response_model=TokenResponse)
@limiter.limit("20/minute")
def oauth_exchange(request: Request, body: OAuthExchangeRequest):
    """소셜 로그인 1회용 교환 코드를 실제 토큰으로 교환 (URL에 토큰 노출 방지)"""
    ck = f"oauth_exchange:{body.code}"
    data = cache.get(ck)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="유효하지 않거나 만료된 코드입니다")
    cache.delete(ck)
    return TokenResponse(**data)
