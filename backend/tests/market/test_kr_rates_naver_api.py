"""국내 금리 — 네이버 시장지표의 새 API(2026-12-23).

대시보드의 기준금리·CD금리가 2.75%·3.62%('기본값')에 멈춰 있고 국고채·콜금리·회사채가 아예 안 떴다. 쓰던 네이버 주소
(모바일 /api/rate/…, PC interestDailyQuote)가 모두 없어졌고(404·410) KRX 는 로그인을 요구해, 코드에 적어 둔 값만 남았다.
진짜는 기준금리 3.25%·CD금리 3.42% 였다. 새 주소는 세 번 물으면 다 온다.
"""
import datetime

import pytest
from helpers import 한몸

from app.core.cache import cache

M = 한몸("app.services.market.market_extras")

#: 준비물(conftest)이 바꿔 끼우기 전의 진짜
_진짜 = M._fetch_kr_rates_네이버지표


def _며칠전(n: int) -> str:
    한국 = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    return (한국 - datetime.timedelta(days=n)).strftime("%Y-%m-%dT16:30:00+09:00")


def _줄(코드, 값, 변동="0.000", 날=0, 이름="", **더):
    return {"reutersCode": 코드, "name": 이름 or 코드, "closePrice": 값, "fluctuations": 변동, "localTradedAt": _며칠전(날), **더}


def _답() -> dict:
    """실측(12/23)의 모양과 값"""
    return {
        "standardInterest": [_줄("USFOMC=ECI", "3.75"), _줄("KROCRT=ECIX", "3.25", "0.25", 날=27), _줄("JPINTR=ECI", "0.75")],
        "domesticInterest": [_줄("KRCALLBOKK", "3.266", "0.004"), _줄("KFIA114000", "3.420", "-0.010"),
                             _줄("KFIA103009", "4.212", "0.021"), _줄("KFIA103010", "10.031", "0.020"),
                             _줄("KRCOFIXMANF", "3.740", "0.120", 날=8), _줄("KROFRB=KFTC", "3.292")],
        "bond/nation/KOR": [_줄("KR1YT=RR", "3.301"), _줄("KR10YT=RR", "3.651", "0.031"), _줄("KR3YT=RR", "3.475", "0.018"),
                            _줄("KR5YT=RR", "3.560", "-0.004"), _줄("KR30YT=RR", "3.402")],
    }


class _R:
    def __init__(self, 답, 상태=200):
        self._답, self.status_code = 답, 상태

    def json(self):
        return self._답


@pytest.fixture(autouse=True)
def _비우기():
    def 비움():
        M.금리쉼표.잊기()
        M.지표쉼표.잊기()
        M._응답기록.clear()
        M._금리진단.clear()
        for k in ("extra:kr_rates", "extra:kr_base_rate", "extra:cd_rate"):
            cache.delete(k)
    비움()
    yield
    비움()


def _네이버(monkeypatch, 답들: dict):
    """새 API 만 답한다. 값이 예외면 던지고, 숫자면 그 상태 코드로 답한다. 물은 길을 적는다"""
    물음 = []

    def 가짜(주소, **k):
        assert 주소.startswith(M._네이버지표_주소), f"없어진 옛 주소에 물었다: {주소}"
        길 = 주소[len(M._네이버지표_주소):]
        물음.append(길)
        답 = 답들.get(길, 404)
        if isinstance(답, Exception):
            raise 답
        return _R(None, 답) if isinstance(답, int) else _R(답)
    monkeypatch.setattr(M.httpx, "get", 가짜)
    return 물음


class Test새_API:
    def test_세_번_물어_다_받는다(self, monkeypatch):
        물음 = _네이버(monkeypatch, _답())
        금리들, cd = _진짜()
        assert sorted(물음) == ["bond/nation/KOR", "domesticInterest", "standardInterest"]
        assert [(x["name"], x["value"]) for x in 금리들] == [
            ("한국 기준금리", 3.25), ("국고채 3년", 3.475), ("국고채 5년", 3.56), ("국고채 10년", 3.651),
            ("콜금리(1일)", 3.266), ("회사채 AA- 3년", 4.212), ("회사채 BBB- 3년", 10.031), ("코픽스", 3.74)]
        assert (cd["name"], cd["value"], cd["change"]) == ("CD금리(91일)", 3.42, -0.01)
        assert all(x["unit"] == "%" and x["is_rate"] and "_static" not in x for x in [*금리들, cd])

    def test_몇_주_전_결정을_오늘_오른_것처럼_적지_않는다(self, monkeypatch):
        """기준금리는 27일 전에 0.25%p 올랐고 코픽스는 8일 전에 바뀌었다 — 매일 바뀌는 것의 변동만 적는다"""
        _네이버(monkeypatch, _답())
        변동 = {x["name"]: x["change"] for x in _진짜()[0]}
        assert 변동["한국 기준금리"] == 0 and 변동["코픽스"] == 0
        assert 변동["국고채 3년"] == 0.018 and 변동["국고채 5년"] == -0.004 and 변동["콜금리(1일)"] == 0.004
        답 = _답()
        답["standardInterest"] = [_줄("KROCRT=ECIX", "3.50", "0.25", 날=1)]
        _네이버(monkeypatch, 답)
        assert _진짜()[0][0]["change"] == 0.25, "방금 바뀐 기준금리의 변동은 적는다"

    @pytest.mark.parametrize("이상한것", [
        [_줄("KR3YT=RR", "-")], [_줄("KR3YT=RR", None)], [_줄("KR3YT=RR", "345.0")], [_줄("KR3YT=RR", "0")],
        ["글자"], [{"closePrice": "3.4"}], {"code": "NotFound"}, None])
    def test_이상한_값은_버린다(self, monkeypatch, 이상한것):
        답 = _답()
        답["bond/nation/KOR"] = 이상한것
        _네이버(monkeypatch, 답)
        금리들, cd = _진짜()
        assert not [x for x in 금리들 if "국고채" in x["name"]]
        assert cd and any(x["name"] == "콜금리(1일)" for x in 금리들), "다른 묶음까지 버렸다"

    def test_날짜를_못_읽으면_변동만_0(self, monkeypatch):
        답 = _답()
        답["bond/nation/KOR"] = [{**_줄("KR3YT=RR", "3.475", "0.018"), "localTradedAt": None}]
        _네이버(monkeypatch, 답)
        assert next(x for x in _진짜()[0] if x["name"] == "국고채 3년")["change"] == 0

    def test_못_받은_까닭을_적는다(self, monkeypatch):
        답 = _답()
        답["domesticInterest"], 답["bond/nation/KOR"] = 503, OSError("끊김")
        _네이버(monkeypatch, 답)
        금리들, cd = _진짜()
        assert [x["name"] for x in 금리들] == ["한국 기준금리"] and cd is None
        적힌것 = str(M._응답기록)
        assert "domesticInterest HTTP 503" in 적힌것 and "연결 실패(OSError)" in 적힌것


class Test목록:
    """_do_fetch_kr_rates — 화면이 받는 목록"""

    @pytest.fixture(autouse=True)
    def _곁들이_끄기(self, monkeypatch):
        monkeypatch.setattr(M, "_환율_채워두기", lambda: None)
        monkeypatch.setattr(M, "get_vkospi", lambda: None)
        monkeypatch.setattr(M, "get_eurkrw", lambda: None)
        monkeypatch.setattr(M, "get_jpykrw_100", lambda: None)

    def _옛원천(self, monkeypatch, 불리면=None, **답):
        """옛 원천들의 대역 — 부른 이름을 적는다"""
        불림 = []
        for 이름, 빈답 in (("_fetch_kr_rates_naver", ([], None)), ("_fetch_kr_rates_시장지표", []),
                         ("_fetch_bok_rates_ecos", (None, [])), ("_fetch_kr_bonds_pykrx", ([], None, [])),
                         ("_fetch_bok_그밖_ecos", [])):
            monkeypatch.setattr(M, 이름, lambda *a, 이름=이름, 빈답=빈답, **k: 불림.append(이름) or 답.get(이름, 빈답))
        return 불림

    def test_다_왔으면_없어진_옛_주소에_안_묻는다(self, monkeypatch):
        monkeypatch.setattr(M, "_fetch_kr_rates_네이버지표", _진짜)
        _네이버(monkeypatch, _답())
        불림 = self._옛원천(monkeypatch)
        목록 = M._do_fetch_kr_rates()
        assert [x["name"] for x in 목록] == [
            "한국 기준금리", "CD금리(91일)", "국고채 3년", "국고채 5년", "국고채 10년",
            "콜금리(1일)", "회사채 AA- 3년", "회사채 BBB- 3년", "코픽스"]
        assert (목록[0]["value"], 목록[1]["value"]) == (3.25, 3.42)
        assert not any(x.get("_static") for x in 목록), "진짜를 받았는데 '기본값' 이 남았다"
        assert not {"_fetch_kr_rates_naver", "_fetch_kr_rates_시장지표", "_fetch_bok_rates_ecos",
                    "_fetch_kr_bonds_pykrx"} & set(불림), 불림
        assert M.금리진단()["네이버 시장지표(API)"]["결과"] == "받음"
        assert cache.get("extra:kr_rates") == 목록

    def test_모자라면_옛_원천으로_메운다(self, monkeypatch):
        monkeypatch.setattr(M, "_fetch_kr_rates_네이버지표", _진짜)
        _네이버(monkeypatch, {"standardInterest": _답()["standardInterest"]})
        옛국고채 = [{"name": f"국고채 {n}년", "value": 3.0, "change": 0, "change_rate": 0, "unit": "%", "is_rate": True}
                 for n in (3, 5, 10)]
        불림 = self._옛원천(monkeypatch, _fetch_kr_rates_naver=(옛국고채, None))
        목록 = {x["name"]: x for x in M._do_fetch_kr_rates()}
        assert "_fetch_kr_rates_naver" in 불림
        assert 목록["한국 기준금리"]["value"] == 3.25 and 목록["국고채 5년"]["value"] == 3.0
        assert 목록["CD금리(91일)"]["_static"], "못 받은 CD금리는 '기본값' 표시를 단다"

    def test_아무_데서도_못_받으면_기본값(self, monkeypatch):
        self._옛원천(monkeypatch)
        목록 = {x["name"]: x for x in M._do_fetch_kr_rates()}
        assert 목록["한국 기준금리"]["_static"] and 목록["한국 기준금리"]["value"] == 3.25
        assert 목록["CD금리(91일)"]["_static"] and 목록["CD금리(91일)"]["value"] == 3.42
