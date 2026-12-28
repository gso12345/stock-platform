"""바깥에서 받은 파일(XML·압축)을 읽는 곳.

보내는 쪽이 공공기관이어도 받은 것을 그대로 믿지 않는다 — 문서형 선언(DTD)의 엔티티는 몇 백 바이트로 메모리를 다
쓰게 할 수 있고, 압축은 작게 와서 크게 풀릴 수 있다. 서버 메모리가 512MB 라 하나만 잘못 읽어도 서버가 내려간다.
"""
import io
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator


def _DTD_없나(본문: bytes) -> bytes:
    """DTD 가 든 것은 읽지 않는다(엔티티는 DTD 안에서만 선언된다. XML 의 DOCTYPE 은 대문자로만 쓴다)"""
    if b"<!DOCTYPE" in 본문:
        raise ValueError("DTD 가 든 XML")
    return 본문


def xml_읽기(본문: bytes) -> ET.Element:
    """통째로 읽는다 — 작은 것에. 같은 꼴이 수천 번 되풀이되는 큰 것은 xml_묶음들"""
    return ET.fromstring(_DTD_없나(본문))


def xml_꼬리(이름) -> str:
    """'{이름공간}value' · 'ns1:value' → 'value'"""
    return str(이름).rsplit("}", 1)[-1].split(":")[-1]


def xml_묶음들(본문: bytes, 이름: str) -> Iterator[dict[str, str]]:
    """같은 꼴이 되풀이되는 큰 XML — 그 이름의 요소마다 안에 든 {이름: 글}(빈 글은 빼고, 같은 이름이 여럿이면 처음 것).
    하나를 읽을 때마다 버린다 — 통째로 읽으면 6MB 짜리 하나에 메모리를 59MB 더 쓰던 것이 2MB 로 준다"""
    for _, 요소 in ET.iterparse(io.BytesIO(_DTD_없나(본문))):
        if xml_꼬리(요소.tag) != 이름:
            continue
        묶음: dict[str, str] = {}
        for x in 요소.iter():
            글 = (x.text or "").strip()
            if 글 and x is not 요소:
                묶음.setdefault(xml_꼬리(x.tag), 글)
        yield 묶음
        요소.clear()


def 압축에서(zip본문: bytes, 이름: str, 최대: int) -> bytes:
    """압축 안의 파일 하나를 풀어 읽는다. 풀린 크기는 압축이 적어 둔 값만 믿지 않고 읽은 만큼으로도 잰다"""
    with zipfile.ZipFile(io.BytesIO(zip본문)) as z:
        if z.getinfo(이름).file_size > 최대:
            raise ValueError(f"압축 안의 {이름} 이 너무 큼")
        with z.open(이름) as f:
            본문 = f.read(최대 + 1)
    if len(본문) > 최대:
        raise ValueError(f"압축 안의 {이름} 이 너무 큼")
    return 본문
