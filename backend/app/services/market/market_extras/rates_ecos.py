"""한국은행 ECOS 에서 받는 금리 — 열쇠(BOK_API_KEY)가 있어야 한다."""
import logging

import httpx

from app.core.cache import cache
from app.core.config import settings
from app.core.http import SSL

from .diagnosis import _응답_남기기, 금리쉼표

log = logging.getLogger(__name__)


def _fetch_bok_rates_ecos() -> "tuple[dict | None, list]":
    """한국은행 ECOS Open API — 기준금리(월별) + 국고채 수익률(일별).

    API 키: settings.BOK_API_KEY (기본값 'sample' 은 대부분의 통계가 막혀 있다).

    국고채 항목 코드를 외워 적지 않는다. 예전에는 010190000·010300000·
    010400000 을 3·5·10년으로 적어 두었는데, 아래 시장금리표(_ecos_항목목록)
    를 만들 때 이미 '맞는지 확인할 방법이 없다' 고 적어 둔 그 코드다.
    키를 넣는 순간 다른 금리(회사채 등)가 '국고채' 이름으로 뜰 수 있다.
    표의 항목 이름에서 코드를 찾고, 받은 줄의 이름(ITEM_NAME1)이 정말
    국고채 그 만기인지 확인한 뒤에만 쓴다."""
    import datetime
    원천 = "ECOS 기준금리·국고채"
    api_key = getattr(settings, "BOK_API_KEY", "sample") or "sample"
    base_url = f"https://ecos.bok.or.kr/api/StatisticSearch/{api_key}/json/kr"

    today = datetime.date.today()
    end_date  = today.strftime("%Y%m%d")
    start_date = (today - datetime.timedelta(days=14)).strftime("%Y%m%d")
    end_month  = today.strftime("%Y%m")
    start_month = (today - datetime.timedelta(days=180)).strftime("%Y%m")

    bok_base = None
    bok_bonds: list = []

    try:
        r = httpx.get(
            f"{base_url}/1/5/722Y001/M/{start_month}/{end_month}/0101000/",
            timeout=8, verify=SSL,
        )
        rows = _ecos_줄들(r, 원천)
        if rows:
            val = float(rows[-1].get("DATA_VALUE") or 0)
            if val > 0:
                bok_base = {
                    "name": "한국 기준금리", "value": round(val, 3),
                    "change": 0.0, "change_rate": 0.0,
                    "unit": "%", "is_rate": True,
                }
                cache.set("extra:kr_base_rate", bok_base, 86400)
    except Exception as e:
        _응답_남기기(원천, f"연결 실패({type(e).__name__})")

    항목 = _ecos_항목목록()
    for 화면이름, 표이름, 예비코드 in _ECOS_국고채:
        코드 = 항목.get(표이름) or 예비코드
        if (한줄 := _ecos_한줄(코드, 화면이름, start_date, end_date,
                               원천=원천, 이름확인=("국고채", 표이름[3:]))):
            bok_bonds.append(한줄)

    return bok_base, bok_bonds


#: 한국은행 ECOS '시장금리(일별)' 통계표. 콜금리·CD·CP·회사채가 한 표에 있다.
_ECOS_시장금리 = "817Y002"

#: 국고채 세 줄 — (화면 이름, 시장금리표의 항목 이름, 항목목록을 못 받았을 때의 코드).
#: 코드는 항목목록이 비었을 때만 쓰고, 그때도 받은 줄의 이름이 맞아야 쓴다.
_ECOS_국고채 = [
    ("국고채 3년",  "국고채(3년)",  "010200000"),
    ("국고채 5년",  "국고채(5년)",  "010200001"),
    ("국고채 10년", "국고채(10년)", "010210000"),
]


def _ecos_줄들(r, 원천: str) -> list:
    """ECOS 응답 → 줄 목록. 없으면 왜 없는지 남긴다.

    ECOS 는 키가 틀리거나 자료가 없어도 HTTP 200 을 준다 — 대신 본문에
    {"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다."}}
    같은 것을 싣는다. 그걸 안 보면 '빈손' 만 남는다."""
    if r.status_code != 200:
        _응답_남기기(원천, f"HTTP {r.status_code}")
        return []
    try:
        j = r.json()
    except Exception:
        _응답_남기기(원천, "JSON 아님")
        return []
    rows = (j.get("StatisticSearch") or {}).get("row") or []
    if not rows:
        결과 = j.get("RESULT") or (j.get("StatisticSearch") or {}).get("RESULT") or {}
        _응답_남기기(원천, f"ECOS {결과.get('CODE', '?')} {결과.get('MESSAGE', '자료 없음')}".strip())
    return rows


_ECOS_항목_CK = f"extra:ecos_items:{_ECOS_시장금리}"


def _ecos_주소() -> str:
    키 = getattr(settings, "BOK_API_KEY", "sample") or "sample"
    return f"https://ecos.bok.or.kr/api/StatisticSearch/{키}/json/kr"


def _ecos_항목목록() -> dict:
    """시장금리표가 담고 있는 항목의 '이름 → 코드' 를 받아 온다.

    코드를 외워 적지 않는 이유가 있다. 이 파일 위쪽 국고채 코드
    (010190000 등)는 누가 언젠가 적어 넣은 것인데, 맞는지 확인할 방법이
    지금은 없다. 코드를 잘못 적으면 오류가 아니라 '빈 결과' 가 조용히
    돌아온다 — 그러면 왜 안 나오는지 찾는 데 한참 걸린다. VKOSPI 를
    지수 이름으로 찾게 바꾼 것과 같은 이유다.

    ECOS 에 '이 표에 무슨 항목이 있느냐' 고 먼저 묻고, 돌아온 이름에서
    콜금리·회사채를 골라낸다. 이름은 사람이 읽는 것이라 잘 안 바뀐다.
    하루에 한 번만 물어본다.
    """
    if (c := cache.get(_ECOS_항목_CK)) is not None:
        return c
    키 = getattr(settings, "BOK_API_KEY", "sample") or "sample"
    표: dict = {}
    try:
        r = httpx.get(
            f"https://ecos.bok.or.kr/api/StatisticItemList/{키}/json/kr"
            f"/1/500/{_ECOS_시장금리}/",
            timeout=8, verify=SSL,
        )
        if r.status_code == 200:
            j = r.json()
            for row in (j.get("StatisticItemList") or {}).get("row") or []:
                이름, 코드 = row.get("ITEM_NAME"), row.get("ITEM_CODE")
                if 이름 and 코드:
                    표[str(이름)] = str(코드)
            if not 표:
                결과 = j.get("RESULT") or {}
                _응답_남기기("ECOS 시장금리표",
                             f"항목목록 ECOS {결과.get('CODE', '?')} {결과.get('MESSAGE', '비어 있음')}")
        else:
            _응답_남기기("ECOS 시장금리표", f"항목목록 HTTP {r.status_code}")
    except Exception as e:
        _응답_남기기("ECOS 시장금리표", f"항목목록 연결 실패({type(e).__name__})")
        log.debug("ECOS 항목목록 실패: %s", type(e).__name__)
    # 빈손이어도 담아 둔다 — 5분마다 다시 묻지 않게. 다만 짧게.
    cache.set(_ECOS_항목_CK, 표, 86400 if 표 else 600)
    return 표


def _ecos_한줄(코드: str, 이름: str, 시작: str, 끝: str,
              원천: str = "ECOS 시장금리표", 이름확인: tuple = ()) -> "dict | None":
    """항목 하나의 최근 값과 전일 대비.

    이름확인 — 받은 줄의 항목 이름(ITEM_NAME1)에 이 말들이 다 들어 있어야
    쓴다. 코드가 틀려 다른 금리가 오면 그 이름이 다르므로 버려진다."""
    try:
        r = httpx.get(f"{_ecos_주소()}/1/5/{_ECOS_시장금리}/D/{시작}/{끝}/{코드}/",
                      timeout=8, verify=SSL)
        rows = _ecos_줄들(r, 원천)
        if not rows:
            return None
        받은이름 = str(rows[-1].get("ITEM_NAME1") or "")
        if 이름확인 and not all(k in 받은이름 for k in 이름확인):
            _응답_남기기(원천, f"항목 이름이 다름({받은이름 or '없음'})")
            return None
        값 = float(rows[-1].get("DATA_VALUE") or 0)
        전 = float(rows[-2].get("DATA_VALUE") or 값) if len(rows) >= 2 else 값
        if 값 <= 0:
            return None
        변동 = round(값 - 전, 3)
        return {"name": 이름, "value": round(값, 3), "change": 변동,
                "change_rate": 변동, "unit": "%", "is_rate": True}
    except Exception as e:
        _응답_남기기(원천, f"연결 실패({type(e).__name__})")
        return None


#: 시장금리표에서 찾아 쓸 것들. (화면 이름, 항목 이름에 들어 있어야 할 말들)
_ECOS_그밖 = [
    ("콜금리(1일)",     ("콜금리",), ("중개",)),
    ("CD금리(91일)",    ("CD",), ()),
    ("CP금리(91일)",    ("CP",), ()),
    ("회사채 AA- 3년",  ("회사채", "AA-"), ()),
    ("회사채 BBB- 3년", ("회사채", "BBB-"), ()),
]


def _fetch_bok_그밖_ecos() -> list:
    """콜금리·CP·회사채. 국고채와 같은 표에서 나온다.

    회사채는 KRX 쪽(_fetch_kr_bonds_pykrx)에서도 나오지만 콜금리는
    거기 없다. 그래서 이 경로가 따로 필요하다.
    """
    import datetime
    # 항목목록이 비면 아래 for 문이 후보를 하나도 못 찾아 그대로 지나간다.
    # 따로 막지 않는다 — 여기서 미리 돌려보내 봐야 같은 일이고, 대신
    # '없으면 코드를 외워 적어 두자' 는 유혹만 남는다. 그 코드가 틀리면
    # 오류가 아니라 빈 결과가 조용히 돌아온다.
    항목 = _ecos_항목목록()
    오늘 = datetime.date.today()
    끝 = 오늘.strftime("%Y%m%d")
    시작 = (오늘 - datetime.timedelta(days=14)).strftime("%Y%m%d")

    결과: list = []
    for 화면이름, 있어야할것, 없어야할것 in _ECOS_그밖:
        후보 = [(이름, 코드) for 이름, 코드 in 항목.items()
                if all(k in 이름 for k in 있어야할것)
                and not any(k in 이름 for k in 없어야할것)]
        if not 후보:
            continue
        # 이름이 짧은 쪽이 대표 항목이다 — '콜금리' 와 '콜금리(중개회사거래)'
        # 가 같이 있으면 앞의 것을 쓴다.
        후보.sort(key=lambda x: len(x[0]))
        열쇠 = f"ecos:{후보[0][1]}"
        if (한줄 := _ecos_한줄(후보[0][1], 화면이름, 시작, 끝, 이름확인=있어야할것)):
            금리쉼표.기록(열쇠, False)
            결과.append(한줄)
        else:
            금리쉼표.기록(열쇠, True)
    return 결과
