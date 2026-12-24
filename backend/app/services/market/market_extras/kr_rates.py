"""국내 금리 목록 — 여러 원천을 차례로 두드려 빠진 줄을 채운다."""
import logging
import os
from concurrent.futures import ThreadPoolExecutor as _ThreadPool

from app.core.cache import cache

from .diagnosis import _남기기
from .rates_ecos import _fetch_bok_rates_ecos, _fetch_bok_그밖_ecos
from .rates_krx import _fetch_kr_bonds_pykrx
from .rates_naver import _fetch_kr_rates_naver, _fetch_kr_rates_네이버지표, _fetch_kr_rates_시장지표
from .us_rates import _캐시_우선, _환율_채워두기, get_eurkrw, get_jpykrw_100
from .vkospi import get_vkospi

log = logging.getLogger(__name__)


#: 화면에 늘 함께 놓는 국고채 세 줄. 하나만 있으면 나머지를 더 찾아야 한다.
_국고채_세줄 = ("국고채 3년", "국고채 5년", "국고채 10년")


def _빠진_국고채(bonds: list) -> list:
    """세 줄 중 아직 없는 것.

    `if not bonds` 로 판단하던 자리를 대신한다. 그 조건은 국고채 3년
    하나만 받아도 "있음" 으로 봐서, 5년·10년을 받을 기회를 없앴다.
    실제로 그랬다 — 네이버 시장지표가 3년만 주는데 그걸로 bonds 가
    채워져서 yfinance 도 pykrx 도 안 돌았다.

    '몇 개 있느냐' 가 아니라 '무엇이 빠졌느냐' 를 물어야 한다."""
    있는것 = {x.get("name") for x in bonds}
    return [n for n in _국고채_세줄 if n not in 있는것]


def _국고채_채우기(bonds: list, 새것: list) -> list:
    """빠진 것만 채운다. 이미 있는 것은 먼저 온 원천을 그대로 둔다.

    앞 원천이 더 믿을 만해서다(네이버 시장지표 > yfinance). 그리고
    같은 이름이 두 줄 뜨는 것을 막는다.

    화면에서 3·5·10년이 순서대로 붙어 보이도록 정렬해서 돌려준다 —
    한 묶음으로 읽는 값이라 사이가 뒤바뀌면 눈이 걸린다."""
    있는것 = {x.get("name") for x in bonds}
    합친것 = bonds + [x for x in (새것 or []) if x.get("name") not in 있는것]
    차례 = {n: i for i, n in enumerate(_국고채_세줄)}
    return sorted(합친것, key=lambda x: 차례.get(x.get("name"), 99))


#: 늦을 수 있는 원천을 기다리는 상한(초). 넘기면 그 원천만 빼고 목록을 만든다
#: — KRX(pykrx) 가 답을 안 주면 목록 전체가 영영 안 채워져 대시보드 국내 탭에
#: 원/달러만 남았다
느린원천_상한 = float(os.getenv("KR_RATES_SLOW_SOURCE_SEC", 30))


def _상한안에(부르기, 초: float):
    """부르기() 를 따로 돌려 초 안에 끝난 것만 쓴다. 넘기면 TimeoutError — 그 일은
    뒤에서 마저 돌다 버려진다(늦은 원천 하나가 금리 목록 전체를 붙잡지 않게)."""
    풀 = _ThreadPool(max_workers=1)
    try:
        return 풀.submit(부르기).result(timeout=초)
    finally:
        풀.shutdown(wait=False)


def _do_fetch_kr_rates() -> list:
    ck = "extra:kr_rates"

    base: "dict | None" = None
    bonds: list = []
    그밖: list = []                  # 콜금리·회사채·CP·코픽스 등
    cd_override: "dict | None" = None

    def _갈라담기(받은: list, cd: "dict | None") -> None:
        """국고채와 '그 밖의 금리' 를 갈라, 아직 없는 것만 담는다.

        예전에는 국고채만 골라 담고 나머지(콜금리·회사채·CP·코픽스)는 버렸다."""
        nonlocal base, bonds, 그밖, cd_override
        if not base and (새기준 := next((r for r in 받은 if "기준금리" in r["name"]), None)):
            base = 새기준
            cache.set("extra:kr_base_rate", base, 86400)
        bonds = _국고채_채우기(bonds, [r for r in 받은 if "국고채" in r["name"]])
        있는것 = {x["name"] for x in 그밖}
        그밖 = 그밖 + [r for r in 받은 if "국고채" not in r["name"] and "기준금리" not in r["name"] and r["name"] not in 있는것]
        cd_override = cd_override or cd

    # 1순위: 네이버 시장지표의 새 API — 세 번 물으면 아래 원천들이 나눠 맡던 것이 다 온다
    try:
        새금리, 새cd = _fetch_kr_rates_네이버지표()
        _갈라담기(새금리, 새cd)
        받은것 = 새금리 + ([새cd] if 새cd else [])
        _남기기("네이버 시장지표(API)", "받음" if 받은것 else "빈손", len(받은것), 받은것)
    except Exception as e:
        _남기기("네이버 시장지표(API)", f"실패({type(e).__name__})")

    있는이름 = {x["name"] for x in 그밖}
    다있나 = bool(base and cd_override and not _빠진_국고채(bonds)
                  and {"콜금리(1일)", "회사채 AA- 3년", "회사채 BBB- 3년"} <= 있는이름)

    # 2순위: 네이버 모바일 API 의 옛 주소. 12/23 현재 다 없어진 주소지만(404·410) 위가 모자랄 때를 위해 남겨 둔다 —
    # 안 되는 후보는 스스로 쉰다(금리쉼표)
    if 다있나:
        _남기기("네이버 모바일 API", "건너뜀(이미 있음)")
    else:
        try:
            naver_rates, naver_cd = _fetch_kr_rates_naver()
            _갈라담기(naver_rates, naver_cd)
            _남기기("네이버 모바일 API", "받음" if naver_rates else "빈손",
                    len(naver_rates), naver_rates)
        except Exception as e:
            _남기기("네이버 모바일 API", f"실패({type(e).__name__})")

    def _채우기(원천: str, 부르기, 조건: bool = True):
        """원천 하나를 시도하고, 없던 것만 채우고, 결과를 남긴다.

        예전에는 원천마다 try/except 를 따로 썼고 실패는 pass 로 삼켰다.
        그래서 '콜금리가 왜 안 오는지' 를 볼 방법이 아무 데도 없었다."""
        nonlocal 그밖
        if not 조건:
            _남기기(원천, "건너뜀(이미 있음)")
            return
        try:
            받은것 = 부르기() or []
            있는것 = {x["name"] for x in 그밖} | {x["name"] for x in bonds}
            새것 = [x for x in 받은것 if x["name"] not in 있는것]
            그밖 = 그밖 + 새것
            _남기기(원천, "받음" if 받은것 else "빈손", len(받은것), 받은것)
        except Exception as e:
            _남기기(원천, f"실패({type(e).__name__}: {str(e)[:60]})")

    # 3순위: 네이버 시장지표 페이지 (키가 필요 없고, 코드가 주소에 드러나 있다)
    #
    # 콜금리·회사채·CP 가 여기 다 있었다. 이 주소도 이제 없다(12/23 실측 404) — 위가 모자랄 때만 묻는다.
    부족한것 = {"콜금리", "회사채", "CP"}
    있는이름 = " ".join(x["name"] for x in 그밖)
    if not 다있나 and any(k not in 있는이름 for k in 부족한것):
        _채우기("네이버 시장지표(HTML)", _fetch_kr_rates_시장지표)
        # 여기서 국고채도 같이 오면 그쪽으로도 채운다
        국고채들 = [x for x in 그밖 if "국고채" in x["name"]]
        if 국고채들 and not bonds:
            bonds = 국고채들
            그밖 = [x for x in 그밖 if "국고채" not in x["name"]]
        if not cd_override:
            cd_override = next((x for x in 그밖 if "CD금리" in x["name"]), None)
            if cd_override:
                그밖 = [x for x in 그밖 if "CD금리" not in x["name"]]

    # 4순위: 한국은행 ECOS API — 기준금리·국고채
    if not base or _빠진_국고채(bonds):
        try:
            bok_base, bok_bonds = _fetch_bok_rates_ecos()
            if not base and bok_base:
                base = bok_base
            bonds = _국고채_채우기(bonds, bok_bonds)
            _남기기("ECOS 기준금리·국고채",
                    "받음" if (bok_base or bok_bonds) else "빈손(API 키 확인)",
                    len(bok_bonds) + (1 if bok_base else 0), bok_bonds)
        except Exception as e:
            _남기기("ECOS 기준금리·국고채", f"실패({type(e).__name__})")
    else:
        _남기기("ECOS 기준금리·국고채", "건너뜀(이미 있음)")

    # (yfinance 국고채 경로는 없앴다. KR3YT=RR 같은 로이터 코드로 야후에
    #  묻고 있었는데, 야후에는 그런 종목이 없어 늘 '빈손' 이었다 — 3분마다
    #  헛요청 세 개를 보내고 관리자 화면에 실패 한 줄을 늘 남겼다.)

    # 5순위: pykrx (KRX 장외채권수익률)
    #
    # 이 표 하나에 국고채 1~30년과 회사채 AA-/BBB- 가 다 들어 있다.
    # 위 원천들이 국고채 3년·회사채 AA- 만 주는 일이 잦아서, 여기가
    # 나머지를 메우는 자리가 된다.
    #
    # 조건을 두 번 고쳤다. 처음엔 `if not bonds` 라 국고채가 하나만
    # 있어도 건너뛰었고, 다음엔 회사채만 봤다. 지금은 국고채 3·5·10년과
    # 회사채 AA-·BBB- 중 하나라도 빠졌으면 부른다 — 어차피 요청 한 번에
    # 표 전체가 온다.
    빠진회사채 = [n for n in ("회사채 AA- 3년", "회사채 BBB- 3년")
                  if not any(x["name"] == n for x in 그밖)]
    if _빠진_국고채(bonds) or 빠진회사채:
        try:
            pkrx_bonds, pkrx_cd, pkrx_그밖 = _상한안에(_fetch_kr_bonds_pykrx, 느린원천_상한)
            bonds = _국고채_채우기(bonds, pkrx_bonds)
            if pkrx_cd and not cd_override:
                cd_override = pkrx_cd
            있는것 = {x["name"] for x in 그밖}
            그밖 = 그밖 + [x for x in pkrx_그밖 if x["name"] not in 있는것]
            _남기기("KRX 장외채권(pykrx)",
                    "받음" if (pkrx_bonds or pkrx_그밖) else "빈손",
                    len(pkrx_bonds) + len(pkrx_그밖), pkrx_bonds + pkrx_그밖)
        except Exception as e:
            _남기기("KRX 장외채권(pykrx)", f"실패({type(e).__name__}: {str(e)[:60]})")
    else:
        _남기기("KRX 장외채권(pykrx)", "건너뜀(국고채·회사채 다 있음)")

    # 6순위: ECOS 시장금리표 — 콜금리가 여기에도 있다
    _채우기("ECOS 시장금리표", _fetch_bok_그밖_ecos,
            조건=not any("콜금리" in x["name"] for x in 그밖))
    if not cd_override:
        cd_override = next((x for x in 그밖 if "CD금리" in x["name"]), None)
    그밖 = [x for x in 그밖 if "CD금리" not in x["name"]]

    # CD금리: 위 소스 중 하나에서 얻었거나, 캐시·정적 값
    cd_rate = cd_override or cache.get_stale("extra:cd_rate") or \
        {"name": "CD금리(91일)", "value": 3.42, "change": 0.0, "change_rate": 0.0, "unit": "%", "is_rate": True, "_static": True}
    cache.set("extra:cd_rate", cd_rate, 86400)

    # 기준금리: 위 소스 없으면 캐시 or 정적 값 (BOK 변경 빈도 낮음)
    if not base:
        base = cache.get_stale("extra:kr_base_rate") or \
            {"name": "한국 기준금리", "value": 3.25, "change": 0.0, "change_rate": 0.0, "unit": "%", "is_rate": True, "_static": True}

    # 순서: 원/유로 → 원/100엔 → 기준금리 → CD금리 → 국고채 3/5/10년 → VKOSPI
    #
    # 환율을 맨 앞에 두는 이유 — 화면은 원/달러를 이 목록보다 먼저 그린다.
    # 그래야 환율 셋이 붙어 있고 금리가 그 뒤로 이어진다.
    # 달러·유로·엔 순서는 해외 탭이 쓰는 차례와 맞췄다.
    # VKOSPI 는 성격이 달라서(변동성) 맨 뒤에 둔다.
    #
    # 하나가 실패해도 금리 목록은 그대로 나와야 한다. 곁들이 때문에
    # 있던 것까지 사라지면 고친 게 아니라 망가뜨린 것이다.
    #
    # 셋을 **동시에** 부른다. 차례로 부르면 셋이 다 캐시에 없을 때
    # 왕복이 셋으로 줄줄이 이어진다 — 위 금리 원천들이 이미 몇 초를
    # 쓰고 난 뒤라, 그 뒤에 붙는 시간이 그대로 화면 대기가 된다.
    # (셋 다 캐시에 있으면 어차피 즉시라, 손해 볼 것이 없다)
    #
    # 환율 묶음과 VKOSPI 를 **동시에** 받는다. 서로 상관없는 원천이라
    # 차례로 부르면 왕복이 줄줄이 이어진다 — 위 금리 원천들이 이미 몇
    # 초를 쓰고 난 뒤라, 뒤에 붙는 시간이 그대로 화면 대기가 된다.
    # (둘 다 캐시에 있으면 어차피 즉시라 손해 볼 것이 없다)
    #
    # 유로·엔은 여기 안 넣는다. 그 둘은 환율 묶음이 채워 둔 캐시를
    # **읽기만** 하므로, 같이 돌리면 아직 안 채워진 캐시를 읽는다.
    #
    # 끝나기를 무작정 기다리지 않는다(풀을 닫을 때도) — VKOSPI 는 KRX 까지 가는 원천이라
    # 답이 없으면 여기서 목록 전체가 멈췄다. 상한을 넘기면 그것만 빼고 간다
    곁들이: dict[str, "dict | None"] = {}
    풀 = _ThreadPool(max_workers=2)
    맡김 = {"환율묶음": 풀.submit(_환율_채워두기),
            "vkospi": 풀.submit(get_vkospi)}
    풀.shutdown(wait=False)
    for 키, 일 in 맡김.items():
        try:
            곁들이[키] = 일.result(timeout=느린원천_상한)
        except Exception as e:          # 상한을 넘긴 것(TimeoutError)도 여기로
            log.debug("%s 실패: %s", 키, type(e).__name__)
            곁들이[키] = None
    # 묶음이 끝난 뒤에 읽는다 — 둘 다 캐시만 보므로 즉시다
    for 키, 부르기 in (("유로", get_eurkrw), ("엔화", get_jpykrw_100)):
        try:
            곁들이[키] = 부르기()
        except Exception as e:
            log.debug("%s 실패: %s", 키, type(e).__name__)
            곁들이[키] = None

    # 순서: 환율 → 정책·단기금리 → 국고채 → 그 밖의 금리 → VKOSPI
    #
    # '그 밖' 을 국고채 뒤에 두는 이유 — 국고채 3/5/10년은 한 묶음으로
    # 읽는 값이라 사이에 다른 것이 끼면 눈이 걸린다.
    rates = [x for x in ([곁들이["유로"], 곁들이["엔화"]]
                         + [base, cd_rate] + bonds + 그밖
                         + [곁들이["vkospi"]]) if x]

    # 값이 상식 범위를 벗어나면 기록해 둔다.
    #
    # 원/100엔이 1엔당 값으로 몇 달 떠 있었는데 아무 오류도 안 났다.
    # 조회가 성공하면 그걸로 끝이었기 때문이다. 금융 화면에서 틀린 숫자는
    # 없는 것보다 나쁘다 — 없으면 다른 데서 찾아보지만 틀린 값은 믿는다.
    # 값을 고치지는 않는다(고칠 수 있으면 이상한 게 아니다). 관리자 화면에
    # 뜨게만 한다.
    try:
        from app.core import sanity
        sanity.환율금리_확인(rates)
        for it in rates:
            sanity.움직이는지_확인(f"환율금리:{it.get('name')}", it.get("value"))
    except Exception as e:
        log.debug("이상값 확인 건너뜀: %s", type(e).__name__)

    """반쪽짜리 목록은 **짧게만** 담는다.

    덜 채워진 값을 완성품처럼 얼려 두면, 그 사이 원천이 살아나도 5분
    내내 옛 목록을 준다. 자산 스냅샷에서 고친 것과 같은 결함이다.

    무엇을 '반쪽' 으로 볼지는 이 목록이 **책임지는 것**으로 정한다.
    한때 여기서 환율(원/유로·원/100엔)이 있나를 봤는데, 그건 이제 이
    목록의 몫이 아니다 — 라우트가 캐시에서 따로 붙인다(kr_extras).
    금리 원천이 32초씩 걸려 목록이 통째로 비어도 환율은 뜨게 하려고
    그렇게 갈랐다.

    그래서 여기서는 **원천에서 실제로 받은 것이 있나**만 본다.

    '금리가 하나라도 있나' 로는 안 된다 — 아무 데서도 못 받으면 위에서
    정적 기본값(기준금리)을 하나 세우기 때문에 그 조건이 늘 참이
    된다. 검사로 잡았다. 정적 표시(_static)가 붙은 것을 빼고 센다."""
    받아온것 = [x for x in rates if x.get("is_rate") and not x.get("_static")]
    온전한가 = bool(받아온것)
    cache.set(ck, rates, 300 if 온전한가 else 30)
    return rates


def get_kr_rates() -> list:
    return _캐시_우선("extra:kr_rates", _do_fetch_kr_rates, [])
