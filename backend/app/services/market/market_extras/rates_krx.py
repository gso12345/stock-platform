"""KRX(pykrx)에서 받는 국고채·회사채."""
from .diagnosis import _응답_남기기


def _fetch_kr_bonds_pykrx() -> "tuple[list, dict | None, list]":
    """pykrx로 KRX 장외 채권수익률 조회.

    KRX 가 이 한 번의 요청에 돌려주는 표는 이렇다:

        국고채 1/2/3/5/10/20/30년, 국민주택 1종 5년,
        회사채 AA-(무보증 3년), 회사채 BBB- (무보증 3년), CD(91일)

    회사채 두 줄이 여기 이미 들어 있었다. 그런데 아래 for 문이 국고채
    3·5·10년과 CD 만 집어 가고 나머지는 버렸다 — 받아 놓고 안 쓰는
    자리가 또 하나 있었던 것이다. '콜금리·회사채가 안 뜬다' 의 절반은
    새 원천이 없어서가 아니라 오던 것을 버리고 있어서였다.

    돌려주는 것: (국고채, CD, 그 밖의 금리)
    """
    try:
        import datetime

        from app.core import pykrx_light
        krx_bond = pykrx_light.bond()

        today = datetime.date.today()
        df = None
        for days_back in range(0, 7):
            d = today - datetime.timedelta(days=days_back)
            try:
                tmp = krx_bond.get_otc_treasury_yields(d.strftime("%Y%m%d"))
                if tmp is not None and not tmp.empty:
                    df = tmp
                    break
                _응답_남기기("KRX 장외채권(pykrx)", "표가 비어 있음")
            except Exception as e:
                _응답_남기기("KRX 장외채권(pykrx)", f"{type(e).__name__}")
                continue

        if df is None or df.empty:
            return [], None, []

        def _줄(krx_name: str, display_name: str) -> "dict | None":
            if krx_name not in df.index:
                return None
            row = df.loc[krx_name]
            val = float(row["수익률"])
            chg = float(row["대비"]) if "대비" in row.index else 0.0
            return {"name": display_name, "value": round(val, 3),
                    "change": round(chg, 3), "change_rate": round(chg, 3),
                    "unit": "%", "is_rate": True}

        def _찾기(후보: list, display_name: str) -> "dict | None":
            """KRX 가 이름에 공백을 어떻게 넣는지가 표마다 조금씩 다르다
            ('회사채 BBB- (무보증 3년)' 처럼 괄호 앞에 공백이 있는 줄이 있다).
            정확히 일치하는 것을 먼저 보고, 없으면 공백을 지우고 견준다."""
            for 이름 in 후보:
                if (r := _줄(이름, display_name)):
                    return r
            납작 = {str(i).replace(" ", ""): i for i in df.index}
            for 이름 in 후보:
                키 = 이름.replace(" ", "")
                if 키 in 납작:
                    return _줄(납작[키], display_name)
            return None

        bonds = [b for b in (_줄(n, n) for n in
                             ("국고채 3년", "국고채 5년", "국고채 10년")) if b]

        cd = _찾기(["CD(91일)", "CD91일", "CD"], "CD금리(91일)")

        # 표에 이미 들어 있던 회사채 두 줄. 예전에는 여기서 버려졌다.
        그밖 = [x for x in (
            _찾기(["회사채 AA-(무보증 3년)", "회사채 AA- (무보증 3년)",
                   "회사채AA-(무보증3년)"], "회사채 AA- 3년"),
            _찾기(["회사채 BBB- (무보증 3년)", "회사채 BBB-(무보증 3년)",
                   "회사채BBB-(무보증3년)"], "회사채 BBB- 3년"),
        ) if x]

        return bonds, cd, 그밖
    except Exception:
        return [], None, []
