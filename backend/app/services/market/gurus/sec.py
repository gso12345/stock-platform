"""SEC 에서 받기 — 주소, 요청 사이 쉬기, 크기 상한."""
from __future__ import annotations

import json
import threading
import time

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBMISSIONS_MORE_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
FTD_URL = "https://www.sec.gov/files/data/fails-deliver-data/cnsfails{ym}.zip"

#: 요청 사이 쉬는 시간(초) — SEC 는 초당 열 번까지
_간격 = 0.15
#: 한 파일이 이보다 크면 받지 않는다(가장 큰 정보표도 수 MB)
_최대크기 = 40 * 1024 * 1024
SHARES_URL = "https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/{기간}.json"


# ── 받기 ──────────────────────────────────────────────────
_요청자물쇠 = threading.Lock()
_마지막요청 = [0.0]


def _받기(url: str, json으로: bool = False):
    """SEC 에서 받는다. 요청 사이를 _간격 만큼 띄운다. 실패는 그대로 올린다(httpx 예외).

    크기는 받으면서 잰다 — 예전엔 끝까지 다 받은 뒤에 재서, 엄청 큰 응답이면 메모리에 다 올린 뒤에야 버렸다.
    iter_bytes 는 압축을 푼 바이트라, 작게 와서 크게 풀리는 응답(압축 폭탄)도 여기서 걸린다."""
    from app.core.http import 공용_동기
    from app.services.fundamentals.sec_frames import SEC로만, _머리
    with _요청자물쇠:
        쉼 = _간격 - (time.monotonic() - _마지막요청[0])
        if 쉼 > 0:
            time.sleep(쉼)
        _마지막요청[0] = time.monotonic()
    머리 = _머리()
    if not json으로:
        머리 = {"User-Agent": 머리["User-Agent"]}
    길 = 공용_동기("sec13f", timeout=30.0, follow_redirects=True, event_hooks={"request": [SEC로만]})
    with 길.stream("GET", url, headers=머리) as r:
        if r.status_code >= 400:
            r.read()        # 까닭(SEC 의 '신고 안 된 자동화 도구')을 읽을 수 있게 — 오류 본문은 작다
            r.raise_for_status()
        if int(r.headers.get("content-length") or 0) > _최대크기:
            raise ValueError("파일이 너무 큼")
        조각들: list[bytes] = []
        합 = 0
        for 조각 in r.iter_bytes():
            합 += len(조각)
            if 합 > _최대크기:
                raise ValueError("파일이 너무 큼")
            조각들.append(조각)
    본문 = b"".join(조각들)
    return json.loads(본문) if json으로 else 본문
