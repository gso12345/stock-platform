"""업종 보충 — 나스닥 목록이 업종을 비워 둔 종목(해외 회사·꼴이 다른 기호)을 채운다.
사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아"."""
from app.services.market import sector_fill as 보충


def test_기호의_여러_꼴():
    assert 보충.기호꼴들("brk-b") == ["BRK-B", "BRK.B", "BRK/B"]
    assert 보충.기호꼴들("NVDA.O")[-1] == "NVDA"
    assert 보충.기호꼴들("") == [] and 보충.기호꼴들(None) == []


def test_분류표가_먼저_비었거나_Miscellaneous_면_보충표():
    분류 = {"CNI": ("", "", "Canada"), "KSPI": ("Miscellaneous", "", "Kazakhstan"), "AAPL": ("Technology", "", ""),
            "BRK/B": ("Finance", "", "")}
    assert 보충.업종찾기("AAPL", 분류) == "Technology"
    assert 보충.업종찾기("BRK-B", 분류) == "Finance"
    assert 보충.업종찾기("CNI", 분류) == "Industrials"
    assert 보충.업종찾기("KSPI", 분류) == "Finance"
    assert 보충.업종찾기("ZZZZ", 분류) is None
    # 분류표가 업종을 알면 보충표보다 먼저다(보충표는 빈칸만 채운다)
    assert 보충.업종찾기("TSM", {"TSM": ("Industrials", "", "")}) == "Industrials"


def test_보충표의_업종은_다_나스닥_이름이라_한글로_바뀐다():
    from app.services.screening.table import 나스닥업종_한글
    assert set(보충.보충표.values()) <= set(나스닥업종_한글) - {"Miscellaneous"}
