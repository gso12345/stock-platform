"""글 사진 — 받아서 확인하고, 사진 표에 넣고, 주소로 내준다.

사진은 글 본문(content) 밖의 표(stock_post_images)에 원본 바이트로 둔다. 본문에는 사진의 이름(key)만 차례로 적는다 —
목록을 읽을 때 사진을 안 읽는다. 화면에는 주소를 보내고, 사진은 브라우저가 화면에 들어올 때 따로 받는다.

사진 표가 생기기 전의 글은 사진이 하나고, 글 표의 칸(image_data)이나 본문 안에 있다. 그대로 두고 읽기만 하다가, 글쓴이가
사진을 고치면 그때 새 표로 옮긴다."""
import base64
import re
import secrets
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import insert, text
from sqlalchemy.orm import Session

from app.models.community import StockPostImage

from ._common import _validate_uploaded_image

#: 글 하나에 붙일 수 있는 사진 수 — 화면(constants/community.ts 의 PHOTO_MAX)과 같다
사진최대 = 4

_열쇠꼴 = re.compile(r"/images/([A-Za-z0-9_-]{8,32})(?:\?.*)?$")


def 사진주소들(글: int, 담긴글: dict, 칸에있나: bool = False) -> list[str]:
    """화면에 보내는 사진 주소 — API 주소 기준의 상대 경로다(화면이 앞에 API 주소를 붙인다). 담긴글은 decode_content 의 답."""
    if 담긴글.get("images"):
        return [f"/community/posts/{글}/images/{k}" for k in 담긴글["images"]]
    if 칸에있나 or 담긴글.get("image"):
        return [f"/community/posts/{글}/image"]
    return []


def 쪼개기(값: str) -> tuple[str, bytes]:
    """'data:image/jpeg;base64,…' → (형식, 바이트). 사진이 아니면 422."""
    _validate_uploaded_image(값, "첨부 이미지")
    머리, _, 본체 = 값.partition(",")
    try:
        return 머리.split(";")[0][5:], base64.b64decode(본체, validate=True)
    except Exception:
        raise HTTPException(422, "사진을 읽을 수 없어요. 다른 사진으로 해 주세요") from None


def 올린사진(값들: list[str]) -> list[tuple[str, bytes]]:
    if len(값들) > 사진최대:
        raise HTTPException(422, f"사진은 {사진최대}장까지 붙일 수 있어요")
    return [쪼개기(v) for v in 값들]


def 새이름() -> str:
    return secrets.token_urlsafe(12)


def 넣기(db: Session, 글: int, 사진들: list[tuple[str, str, bytes]]) -> None:
    """[(이름, 형식, 바이트), …] 를 한 번에 넣는다. commit 은 부르는 쪽이 한다."""
    if 사진들:
        db.execute(insert(StockPostImage), [
            {"post_id": 글, "key": 이름, "mime": 형식, "data": 바이트} for 이름, 형식, 바이트 in 사진들])


def 고치기(db: Session, 글: int, 담긴글: dict, 칸에있나: bool, 새목록: list[str]) -> Optional[list[str]]:
    """글의 사진을 새목록대로 맞춘다 — 남길 사진은 주소로, 새 사진은 data 로 온다. 순서도 새목록대로다.

    본문에 적을 이름들을 돌려준다. 바뀐 것이 없으면 None(사진 표가 생기기 전의 글이면 그대로 둔다).
    commit 은 부르는 쪽이 한다."""
    if len(새목록) > 사진최대:
        raise HTTPException(422, f"사진은 {사진최대}장까지 붙일 수 있어요")
    있던주소 = 사진주소들(글, 담긴글, 칸에있나)
    if [_꼬리(v) for v in 새목록] == [_꼬리(v) for v in 있던주소]:
        return None
    있던이름 = list(담긴글.get("images") or [])
    옛사진 = None if 있던이름 or not 있던주소 else 있던주소[0]
    이름들: list[str] = []
    새것: list[tuple[str, str, bytes]] = []
    for 값 in 새목록:
        if 값.startswith("data:"):
            형식, 바이트 = 쪼개기(값)
        elif 옛사진 and _꼬리(값) == _꼬리(옛사진):
            형식, 바이트 = _옛사진_읽기(db, 글, 담긴글)
        else:
            맞음 = _열쇠꼴.search(값)
            if not 맞음 or 맞음.group(1) not in 있던이름:
                raise HTTPException(422, "사진을 다시 골라 주세요")
            if 맞음.group(1) not in 이름들:
                이름들.append(맞음.group(1))
            continue
        이름들.append(새이름())
        새것.append((이름들[-1], 형식, 바이트))
    for 이름 in set(있던이름) - set(이름들):
        db.execute(text("DELETE FROM stock_post_images WHERE post_id = :p AND key = :k"), {"p": 글, "k": 이름})
    넣기(db, 글, 새것)
    return 이름들


def _꼬리(주소: str) -> str:
    """앞에 API 주소가 붙어 와도 같은 사진으로 본다."""
    if 주소.startswith("data:"):
        return 주소
    i = 주소.find("/community/posts/")
    return (주소[i:] if i >= 0 else 주소).split("?")[0]


def _옛사진_읽기(db: Session, 글: int, 담긴글: dict) -> tuple[str, bytes]:
    줄 = db.execute(text("SELECT image_mime, image_data FROM stock_posts WHERE id = :p"), {"p": 글}).first()
    if 줄 is not None and 줄[1]:
        return 줄[0] or "image/jpeg", bytes(줄[1])
    return 쪼개기(담긴글.get("image") or "")
