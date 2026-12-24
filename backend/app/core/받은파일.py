"""바깥에서 받은 파일(XML·압축)을 읽는 곳.

보내는 쪽이 공공기관이어도 받은 것을 그대로 믿지 않는다 — 문서형 선언(DTD)의 엔티티는 몇 백 바이트로 메모리를 다
쓰게 할 수 있고, 압축은 작게 와서 크게 풀릴 수 있다. 서버 메모리가 512MB 라 하나만 잘못 읽어도 서버가 내려간다.
"""
import io
import xml.etree.ElementTree as ET
import zipfile


def xml_읽기(본문: bytes) -> ET.Element:
    """DTD 가 든 것은 읽지 않는다(엔티티는 DTD 안에서만 선언된다. XML 의 DOCTYPE 은 대문자로만 쓴다)"""
    if b"<!DOCTYPE" in 본문:
        raise ValueError("DTD 가 든 XML")
    return ET.fromstring(본문)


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
