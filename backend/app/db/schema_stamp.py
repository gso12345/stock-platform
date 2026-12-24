"""표 도장 — DB 의 표·칸·인덱스가 지금 코드와 맞는지 물음 한 번으로 안다.

서버는 뜰 때마다 표 쉰 개가 있는지 하나씩 묻고, 칸과 인덱스를 하나씩 확인해 붙였다(main._표_준비). 운영과 같은
PostgreSQL 로 세어 보니 포트가 열리기 전에 DB 에 300번을 물었다 — 거의 모두 '이미 있다' 를 다시 확인하는 일이다. 무료
서버는 쉬다가 깰 때마다 새로 뜨므로, 그때마다 사람이 그만큼을 더 기다렸다(사용자: "콜드스타트가 있는 거 같아").

그래서 표 준비를 끝내면 '이 코드로 준비했다' 는 도장을 DB 에 찍어 두고, 다음에 뜰 때 도장이 같으면 건너뛴다. 도장은 표
모양을 정하는 파일(models/*.py · main.py)의 내용으로 만든다 — 그중 하나라도 바뀌어 배포되면 도장이 달라져 표 준비가
다시 돈다. 따로 번호를 올릴 필요가 없다(올리기를 잊을 수도 없다)."""
from __future__ import annotations

import hashlib
import logging
import time
from pathlib import Path

from sqlalchemy import bindparam, text

log = logging.getLogger(__name__)

#: system_settings 의 도장 칸
칸 = "schema_stamp"
#: 똑같은 것을 두 번 내리 못 했으면(권한이 없는 인덱스 등) 이만큼 쉬었다 다시 해 본다 — 한 가지가 늘 실패한다고 뜰
#: 때마다 처음부터 다 할 수는 없다. 처음 못 한 것은 잠깐 끊긴 것일 수 있어 다음에 뜰 때 바로 다시 한다
_다시할때 = 24 * 3600


def 지금() -> str:
    """지금 코드의 도장. 파일 내용만 본다 — 같은 코드면 어느 서버에서나 같다."""
    앱 = Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for f in [*sorted((앱 / "models").glob("*.py")), 앱 / "main.py"]:
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:32]


def 읽기(engine, 칸들) -> dict[str, str]:
    """system_settings 의 여러 칸을 한 번에. 표가 아직 없거나(새 DB) 못 읽으면 빈 dict."""
    물음 = text("SELECT key, value FROM system_settings WHERE key IN :ks").bindparams(bindparam("ks", expanding=True))
    try:
        with engine.connect() as conn:
            return {k: v for k, v in conn.execute(물음, {"ks": list(칸들)}).fetchall()}
    except Exception as e:
        log.info("뜰 때 설정을 못 읽음(새 DB 면 정상): %s", type(e).__name__)
        return {}


def _지문(못한것: list) -> str:
    """무엇을 못 했나 — 오류 글은 매번 조금씩 달라 앞부분(콜론 앞)만 본다. 다 했으면 빈 글."""
    if not 못한것:
        return ""
    return hashlib.sha256("\n".join(sorted(str(x).split(":")[0] for x in 못한것)).encode()).hexdigest()[:12]


def 새로(찍힌것: "str | None", 도장: str, 못한것: list, 이제: "float | None" = None) -> str:
    """DB 에 적을 글 — '코드|못한 것|두 번째인가|언제'."""
    지문 = _지문(못한것)
    또 = bool(지문) and str(찍힌것 or "").startswith(f"{도장}|{지문}|")
    return f"{도장}|{지문}|{int(또)}|{int(이제 or time.time())}"


def 맞나(찍힌것: "str | None", 도장: str, 이제: "float | None" = None) -> bool:
    """이 코드로 표 준비를 이미 마쳤나."""
    try:
        옛도장, 지문, 또, 언제 = str(찍힌것 or "").split("|")
        if 옛도장 != 도장:
            return False
        return not 지문 or (또 == "1" and (이제 or time.time()) - int(언제) < _다시할때)
    except ValueError:
        return False


def 찍기(engine, 찍힌것: "str | None", 도장: str, 못한것: list) -> None:
    """표 준비를 마쳤다고 적는다. 못 적어도 서버는 뜬다 — 다음에 뜰 때 다시 준비할 뿐이다."""
    try:
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO system_settings (key, value) VALUES (:k, :v) "
                              "ON CONFLICT (key) DO UPDATE SET value = excluded.value"),
                         {"k": 칸, "v": 새로(찍힌것, 도장, 못한것)})
    except Exception as e:
        log.warning("표 도장을 못 찍음: %s", type(e).__name__)
