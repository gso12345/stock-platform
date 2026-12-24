"""해외 종목의 목표주가 — 네이버(열쇠가 필요 없다).

야후의 목표주가는 열쇠가 있어야 답하는 길에만 있어, 야후가 서버를 막으면 아직 아무도 안 연 종목의 목표주가가 통째로 빈다(운영
확인 2026-12-24: 페이팔·GM·캐터필러·TSMC — 핀허브의 목표주가는 유료다). 그때만 네이버 것으로 메운다(routes/stocks/analyst).
한 주쯤 묵은 값이지만 거의 같다 — 애플 347.4달러(야후 350.3), 카바 73.8달러(75.5), 듀오링고 156.9달러(158.1).

응답 모양(확인한 것): {"reutersCode": "PYPL.O", "createDate": "2026-12-17", "recommMean": "3.06", "priceTargetMean": "57.79",
"priceTargetHigh": "81.72", "priceTargetLow": "36.00", "currencyType": {"code": "USD", ...}}. 의견이 없는 종목은 본문이 비어 온다.
"""
from __future__ import annotations

import logging

import httpx

from app.core.utils import safe_float
from app.services.market.etf_holdings import _거래소, _클라이언트, _해외머리, 자동완성코드, 해외코드후보

log = logging.getLogger(__name__)

주소 = "https://api.stock.naver.com/stock/{코드}/consensus"
시한 = 4


def 목표주가(symbol: str, client: httpx.Client | None = None) -> dict:
    """{"mean", "high", "low"} — 1주의 달러 값. 없거나 못 받으면 {}"""
    try:
        with _클라이언트(client) as c:
            코드 = 자동완성코드(symbol, c)
            for 후보 in [코드] if 코드 else 해외코드후보(symbol, _거래소(symbol)):
                r = c.get(주소.format(코드=후보), headers=_해외머리, timeout=시한)
                if r.status_code != 200 or not r.content:
                    continue
                d = r.json()
                돈 = d.get("currencyType")
                평균 = safe_float(d.get("priceTargetMean"))
                if not 평균 or 평균 <= 0 or (돈.get("code") if isinstance(돈, dict) else None) != "USD":
                    return {}
                return {"mean": 평균, "high": safe_float(d.get("priceTargetHigh")), "low": safe_float(d.get("priceTargetLow"))}
    except Exception as e:
        log.info("네이버 목표주가 실패 %s: %s", symbol, type(e).__name__)
    return {}
