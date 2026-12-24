"""메모리에 한없이 쌓이지 않는 사전 — 넘치면 가장 오래전에 쓴 것부터 버린다.

종목·주소처럼 **바깥에서 들어오는 값을 열쇠로 쓰는 칸** 이 이 저장소 여러 곳에 있다. 실패 기록(backoff 의
쉼표 — 배당이 없는 종목마다 한 칸), 국내 분기 재무를 못 쓴 까닭(kr_quarterly — 묻는 종목마다 한 칸) 같은 것이다.
보통 dict 로 두면 형식만 맞는 가짜 종목을 줄줄이 물을 때마다 한 칸씩 늘어, 서버가 다시 뜰 때까지 줄지 않는다
(점검: 512MB 서버에서 끝이 없는 칸).

규칙은 하나다 — **새로 쓴 것을 맨 뒤로, 상한을 넘으면 맨 앞(가장 오래전에 쓴 것)을 버린다.** 버려진 칸은 처음
보는 것처럼 다시 센다. 실패 기록이면 '다시 한 번 물어본다' 가 되는데, 상한이 실제로 쓰는 수보다 넉넉하면 그럴
일이 드물다.

읽을 때는 차례를 안 바꾼다(쓸 때만). 읽을 때마다 차례를 옮기면 여러 스레드가 훑는 동안 '돌다가 바뀜' 오류가 난다.
"""
from __future__ import annotations

import threading
from collections import OrderedDict


class 상한사전(OrderedDict):
    """상한이 있는 dict. `최대` 를 넘으면 가장 오래전에 쓴 칸부터 버린다."""

    def __init__(self, 최대: int = 1000, *a, **kw):
        self.최대 = max(1, int(최대))
        self._자물쇠 = threading.RLock()
        super().__init__(*a, **kw)
        self._넘친것_버리기()

    def __setitem__(self, 열쇠, 값) -> None:
        with self._자물쇠:
            super().__setitem__(열쇠, 값)
            self.move_to_end(열쇠)
            self._넘친것_버리기()

    def _넘친것_버리기(self) -> None:
        while len(self) > self.최대:
            self.popitem(last=False)

    def __reduce__(self):
        # 자물쇠는 복사·저장하지 않는다 — 값만 옮기고 새 자물쇠를 짓는다
        return (self.__class__, (self.최대, list(self.items())))

    def copy(self):
        return self.__class__(self.최대, list(self.items()))
