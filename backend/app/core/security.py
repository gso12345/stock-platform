"""비밀번호 해시(PBKDF2-SHA256)와 로그인 토큰(JWT) 만들기·읽기."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from jwt.exceptions import PyJWTError

from app.core.config import settings

SECRET_KEY = settings.stable_secret_key()
#: 지금 서명 키가 어디서 왔나 — "env"(환경변수 SECRET_KEY) · "db"(system_settings.jwt_secret — 운영은 뜰 때
#  main.lifespan 이 이것으로 바꿔 끼운다) · "derived"(DATABASE_URL 파생 — 그 값을 아는 사람은 토큰을 위조할 수
#  있다). 관리자 화면(/admin/system 의 jwt_key_source)이 보여 준다.
키_출처 = "env" if settings.secret_key_from_env() else "derived"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 30  # 30일

_ITERATIONS = 260_000
_ALGO = "sha256"


def hash_password(password: str) -> str:
    """PBKDF2-SHA256으로 비밀번호 해시 (표준 라이브러리, 외부 의존성 없음)"""
    salt = secrets.token_hex(32)
    key = hashlib.pbkdf2_hmac(_ALGO, password.encode("utf-8"), salt.encode(), _ITERATIONS)
    return f"pbkdf2:{_ALGO}:{_ITERATIONS}:{salt}:{key.hex()}"


def verify_password(plain: str, hashed: str) -> bool:
    """해시 검증"""
    try:
        parts = hashed.split(":")
        if len(parts) != 5 or parts[0] != "pbkdf2":
            return False
        _, algo, iterations, salt, stored = parts
        key = hashlib.pbkdf2_hmac(algo, plain.encode("utf-8"), salt.encode(), int(iterations))
        return hmac.compare_digest(key.hex(), stored)
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """JWT 액세스 토큰 생성"""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta if expires_delta else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode["exp"] = expire
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    """JWT 토큰 디코딩 — 유효하지 않으면 None 반환"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except PyJWTError:
        return None
