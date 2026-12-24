"""처음 쓰는 순간에 읽어 들이는 큰 라이브러리 — pandas·numpy·yfinance·feedparser.

서버는 이 넷(과 딸려 오는 것까지 모듈 700개)을 다 읽어야 포트를 열었다. 재 보니 뜰 때 쓰는 CPU 의 41%(1.85초 중
0.76초)였고, 0.15 CPU 에서는 그것만 5초다. 그런데 깨어난 서버에 처음 들어온 사람의 화면은 대개 DB 와 네이버 답으로
그려져 이 넷이 없어도 된다. 그래서 포트부터 열고, 처음 쓰는 곳에서 읽는다 — 뜬 뒤 몇 초 안에 시작 프리페치(야후 지수)가
뒤 스레드에서 읽으므로 대개는 사람이 기다릴 일이 없다.

쓰는 법은 전과 같다: `from app.core.lazy_modules import np, pd` 하고 `pd.DataFrame(...)`. 다만 모듈 바깥(함수 밖)에서
쓰면 그때 읽힌다 — 함수 머리의 타입 표시에 쓰려면 파일 맨 위에 `from __future__ import annotations` 를 둔다.

시험이 `monkeypatch.setattr(모듈.yf, "Ticker", 가짜)` 처럼 바꿔 끼우면 진짜 모듈에 끼운다(되돌리기도 그대로 된다).
importlib.util.LazyLoader 를 안 쓴 까닭: 운영 파이썬(3.11.0)의 것은 여러 스레드가 동시에 처음 쓰면 반쯤 읽은 모듈을
내준다(3.11.9 에서 고쳐졌다)."""
from __future__ import annotations

import sys
import threading


class 느린모듈:
    __slots__ = ("_이름", "_모듈", "_할일", "_자물쇠")

    def __init__(self, 이름: str):
        for 칸, 값 in (("_이름", 이름), ("_모듈", None), ("_할일", []), ("_자물쇠", threading.RLock())):
            object.__setattr__(self, 칸, 값)

    def _진짜(self):
        if self._모듈 is None:
            with self._자물쇠:
                if self._모듈 is None:
                    # importlib.import_module 이 아니라 __import__ — 라이브러리별 메모리(core/libmem)가 이 문을 지켜본다
                    __import__(self._이름)
                    할일 = list(self._할일)
                    self._할일.clear()               # 할 일이 이 모듈을 다시 불러도 두 번 하지 않게
                    for f in 할일:
                        f()
                    object.__setattr__(self, "_모듈", sys.modules[self._이름])
        return self._모듈

    def 읽은뒤(self, 할일) -> None:
        """읽어 들인 바로 뒤에 — 누가 그 라이브러리를 쓰기 전에 — 한 번 할 일. 이미 읽었으면 지금 한다."""
        with self._자물쇠:
            if self._모듈 is None:
                self._할일.append(할일)
                return
        할일()

    def __getattr__(self, 칸):
        return getattr(self._진짜(), 칸)

    def __setattr__(self, 칸, 값):
        setattr(self._진짜(), 칸, 값)

    def __delattr__(self, 칸):
        delattr(self._진짜(), 칸)

    def __dir__(self):
        return dir(self._진짜())

    def __repr__(self):
        return f"<느린모듈 {self._이름}{'' if self._모듈 is None else ' (읽음)'}>"


np = 느린모듈("numpy")
pd = 느린모듈("pandas")
yf = 느린모듈("yfinance")
feedparser = 느린모듈("feedparser")
