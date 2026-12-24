"""업종 보충 — 나스닥 목록이 업종을 비워 둔 종목(해외 회사·꼴이 다른 기호)을 채운다.
사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아"."""
from app.services.market import sector_fill as 보충


def test_기호의_여러_꼴():
    assert 보충.기호꼴들("brk-b") == ["BRK-B", "BRK.B", "BRK/B", "BRK"]
    assert 보충.기호꼴들("NVDA.O")[-1] == "NVDA"
    assert 보충.기호꼴들("") == [] and 보충.기호꼴들(None) == [] and "" not in 보충.기호꼴들("-")


def test_나스닥이_비워_둔_종류주는_같은_회사의_보통주_업종으로():
    """나스닥은 종류주(HEI/A · BF/B)의 업종을 자주 비워 둔다 — 꼬리를 뗀 보통주(HEI)가 알면 그것으로. 정확한 기호가 먼저"""
    분류 = {"HEI": ("Industrials", "Aerospace", "United States"), "HEI-A": ("", "", "United States"),
            "BAC": ("Finance", "Major Banks", "United States"), "BAC-L": ("Finance", "Preferred", "United States")}
    assert 보충.업종찾기("HEI-A", 분류) == "Industrials"
    assert 보충.업종찾기("BAC-L", 분류) == "Finance"
    # 두 종류가 다 비었고 보통주도 없으면 보충표(브라운포맨 A·B)
    assert 보충.업종찾기("BF-B", {"BF-A": ("", "", ""), "BF-B": ("", "", "")}) == "Consumer Staples"


def test_분기_말_뒤에_상장_폐지된_회사도_업종으로():
    """13F 는 분기 말 보유라 그 뒤 인수돼 나스닥 목록에서 빠진 회사가 담겨 있다(운영: 소로스의 9% 가 '기타' 였다)"""
    for sym, 업종 in (("KVUE", "Consumer Staples"), ("WBD", "Telecommunications"), ("AES", "Utilities"),
                     ("ROKU", "Technology"), ("ACA", "Industrials"), ("QRVO", "Technology")):
        assert 보충.업종찾기(sym, {}) == 업종


def test_분류표가_먼저_비었거나_Miscellaneous_면_보충표():
    분류 = {"CNI": ("", "", "Canada"), "KSPI": ("Miscellaneous", "", "Kazakhstan"), "AAPL": ("Technology", "", ""),
            "BRK/B": ("Finance", "", "")}
    assert 보충.업종찾기("AAPL", 분류) == "Technology"
    assert 보충.업종찾기("BRK-B", 분류) == "Finance"
    assert 보충.업종찾기("CNI", 분류) == "Industrials"
    assert 보충.업종찾기("KSPI", 분류) == "Finance"
    assert 보충.업종찾기("ZZZZ", 분류) is None
    # 나스닥 목록에 아예 없는 것 — 버크셔 A·B(꼴만 다른 BRK.A 까지), 에너지 트랜스퍼(같은 꼴의 EPD 처럼 유틸리티)
    assert 보충.업종찾기("BRK-A", {}) == 보충.업종찾기("BRK.B", {}) == "Finance"
    assert 보충.업종찾기("ET", {}) == "Utilities"
    # 분류표가 업종을 알면 보충표보다 먼저다(보충표는 빈칸만 채운다)
    assert 보충.업종찾기("TSM", {"TSM": ("Industrials", "", "")}) == "Industrials"


def test_보충표의_업종은_다_나스닥_이름이라_한글로_바뀐다():
    from app.services.screening.table.columns import 나스닥업종_한글
    assert set(보충.보충표.values()) <= set(나스닥업종_한글) - {"Miscellaneous"}
