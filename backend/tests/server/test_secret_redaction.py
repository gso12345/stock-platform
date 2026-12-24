"""API 키가 로그·오류 목록·원천 상태에 남지 않는다 — 실패한 요청의 예외 글에는 키가 실린 주소가 통째로 담긴다."""
import io
import logging

import httpx
import pytest

from app.core import errors, health
from app.core import redact as 가림터
from app.core.config import settings
from app.core.redact import 가리기

열쇠 = "c9k2vuiad3i8qh7m4t60"


@pytest.fixture(autouse=True)
def _내열쇠(monkeypatch):
    monkeypatch.setattr(settings, "FINNHUB_API_KEY", 열쇠)
    monkeypatch.setattr(settings, "BOK_API_KEY", "AB/CD+12345=")
    가림터._열쇠무늬.cache_clear()
    yield
    가림터._열쇠무늬.cache_clear()


def _막힌요청() -> httpx.HTTPStatusError:
    요청 = httpx.Request("GET", f"https://finnhub.io/api/v1/quote?symbol=AAPL&token={열쇠}")
    try:
        httpx.Response(401, request=요청).raise_for_status()
    except httpx.HTTPStatusError as e:
        return e


@pytest.mark.parametrize("글, 남는것", [
    ("https://opendart.fss.or.kr/api/list.json?crtfc_key=0123456789abcdef&page=1", "crtfc_key=***&page=1"),
    ("https://x/stable/quote?symbol=A&apikey=zzzzzzzzzz", "symbol=A&apikey=***"),
    ("https://ecos.bok.or.kr/api/StatisticSearch/AB/CD+12345=/json/kr", "StatisticSearch/***/json/kr"),
    ("https://ecos.bok.or.kr/api/StatisticSearch/AB%2FCD%2B12345%3D/json/kr", "StatisticSearch/***/json/kr"),
    ("postgresql://postgres.abc:비밀번호1!@aws.pooler.supabase.com:5432/postgres", "postgresql://postgres.abc:***@aws"),
    ("종목 005930 를 못 받음 — HTTP 429 (retry after 3s)", "종목 005930 를 못 받음 — HTTP 429 (retry after 3s)"),
])
def test_글에서_열쇠만_지운다(글, 남는것):
    assert 남는것 in 가리기(글)


def test_짧은_기본값은_열쇠로_보지_않는다(monkeypatch):
    monkeypatch.setattr(settings, "BOK_API_KEY", "sample")
    가림터._열쇠무늬.cache_clear()
    assert 가리기("this is a sample message") == "this is a sample message"


def test_오류_목록과_원천_상태에_안_남는다():
    e = _막힌요청()
    assert 열쇠 in str(e)                      # 정말 실려 오는지부터
    errors.비우기()
    errors.남기기("GET /api/v1/stocks/US/AAPL/detail", e)
    health.record_fail("가림 시험", f"{type(e).__name__}: {e}")
    남은글 = str(errors.목록()) + str([x for x in health.snapshot() if x["name"] == "가림 시험"])
    assert "HTTPStatusError" in 남은글 and "symbol=AAPL" in 남은글
    assert 열쇠 not in 남은글
    errors.비우기()


def test_로그에_안_남는다_스택까지():
    글 = io.StringIO()
    출구 = logging.StreamHandler(글)
    뿌리 = logging.getLogger()
    뿌리.addHandler(출구)
    try:
        가림터.로그에_걸기()
        가림터.로그에_걸기()                    # 두 번 불러도 틀을 겹쳐 씌우지 않는다
        assert not isinstance(출구.formatter._안쪽, 가림터._가리는틀)
        try:
            raise _막힌요청()
        except httpx.HTTPStatusError as e:
            logging.getLogger("가림시험").exception("실패 %s", e)
    finally:
        뿌리.removeHandler(출구)
    assert "Traceback" in 글.getvalue() and "token=***" in 글.getvalue()
    assert 열쇠 not in 글.getvalue()


def test_앱이_뜰_때_걸어_둔다():
    import inspect

    import app.main as m
    assert "로그에_걸기()" in inspect.getsource(m)
