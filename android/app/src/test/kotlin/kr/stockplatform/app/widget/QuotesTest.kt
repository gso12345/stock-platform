package kr.stockplatform.app.widget

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDateTime
import java.time.ZoneId

class QuotesTest {
    private val 서울 = ZoneId.of("Asia/Seoul")
    private fun 때(글: String) = LocalDateTime.parse(글).atZone(서울).toInstant().toEpochMilli()

    // ── 글로 ──

    @Test
    fun `가격은 사이트와 같게 적는다`() {
        assertEquals("₩81,200", Quotes.가격글(81200.0, true))
        assertEquals("₩1,235", Quotes.가격글(1234.5, true))
        assertEquals("$213.25", Quotes.가격글(213.25, false))
        assertEquals("$1,234.50", Quotes.가격글(1234.5, false))
        for (없음 in listOf(null, 0.0, -1.0, Double.NaN)) assertEquals("—", Quotes.가격글(없음, true))
    }

    @Test
    fun `등락에는 부호를 붙이고 0으로 보이면 보합이다`() {
        assertEquals("+1.25%" to 1, Quotes.등락글(1.25) to Quotes.방향(1.25))
        assertEquals("-0.42%" to -1, Quotes.등락글(-0.42) to Quotes.방향(-0.42))
        for (보합 in listOf(0.0, 0.004, -0.004)) assertEquals("0.00%" to 0, Quotes.등락글(보합) to Quotes.방향(보합))
        assertEquals("" to 0, Quotes.등락글(null) to Quotes.방향(null))
        assertEquals("", Quotes.등락글(Double.NaN))
    }

    @Test
    fun `받은 때는 오늘이면 시각, 아니면 날짜`() {
        val 지금 = 때("2026-12-25T09:05:00")
        assertEquals("08:03", Quotes.때글(때("2026-12-25T08:03:59"), 지금, 서울))
        assertEquals("12.24", Quotes.때글(때("2026-12-24T23:59:00"), 지금, 서울))
        assertEquals("", Quotes.때글(0, 지금, 서울))
    }

    // ── 주말 ──

    @Test
    fun `주말에는 한 번만 받는다`() {
        // 2026-12-26 은 토요일
        val 금밤 = 때("2026-12-25T23:30:00")
        val 토아침 = 때("2026-12-26T07:10:00")
        assertFalse("금요일 밤은 미국 장이 열려 있다", Quotes.쉬어도되나(금밤, 금밤 - 1))
        assertFalse("토요일 새벽도 그렇다", Quotes.쉬어도되나(때("2026-12-26T05:00:00"), 금밤))
        assertFalse("장이 끝난 뒤 아직 안 받았으면 받는다", Quotes.쉬어도되나(토아침, 금밤))
        for (글 in listOf("2026-12-26T07:40:00", "2026-12-27T15:00:00", "2026-12-28T07:59:00"))
            assertTrue(글, Quotes.쉬어도되나(때(글), 토아침))
        assertFalse("월요일 아침부터 다시 받는다", Quotes.쉬어도되나(때("2026-12-28T08:00:00"), 토아침))
        assertFalse("평일", Quotes.쉬어도되나(때("2026-12-30T12:00:00"), 때("2026-12-30T11:30:00")))
    }

    // ── 관심종목 ──

    private val 목록 = """[
        {"symbol":"005930","market":"KR","name":"삼성전자","folder":1},
        {"symbol":"AAPL","market":"US","name":"애플","folder":2},
        {"symbol":"BRK.B","market":"US","name":"","folder":2},
        {"symbol":"005930","market":"KR","name":"삼성전자","folder":2},
        {"symbol":"현금","market":"KR","name":"현금","folder":1},
        {"symbol":"../x","market":"US","name":"이상한 것","folder":1},
        {"symbol":"AAPL","market":"JP","name":"없는 시장","folder":1}]"""

    @Test
    fun `종목 상세를 열 수 있는 것만, 두 폴더에 있어도 한 번만`() {
        assertEquals(listOf("삼성전자", "애플", "BRK.B"), Quotes.종목들(목록).map { it.이름 })
        assertEquals(listOf("애플", "BRK.B", "삼성전자"), Quotes.종목들(목록, 2).map { it.이름 })
        assertEquals(listOf("삼성전자"), Quotes.종목들(목록, 1).map { it.이름 })
    }

    @Test
    fun `종목이 많으면 앞의 백 개만`() {
        val 많이 = JSONArray((1..300).map { JSONObject().put("symbol", "%06d".format(it)).put("market", "KR").put("name", "$it").put("folder", 1) })
        assertEquals(Quotes.최대줄, Quotes.종목들(많이.toString()).size)
    }

    @Test
    fun `서버의 답은 물은 차례대로 짝짓는다`() {
        val 물은것 = Quotes.종목들(목록)
        val 온것 = Quotes.시세(물은것, """[
            {"symbol":"005930.KS","market":"KR","price":81200.0,"change_rate":1.25,"currency":"KRW"},
            {"symbol":"AAPL","market":"US","price":251.3,"change_rate":-0.42},
            {"symbol":"BRK.B","market":"US","price":null,"change_rate":0}]""")
        assertEquals(setOf("KR:005930", "US:AAPL"), 온것.keys)
        assertEquals(Line("삼성전자", "₩81,200", "+1.25%", 1, "/stocks/KR/005930"), Quotes.관심줄(물은것[0], 온것["KR:005930"]))
        assertEquals(Line("애플", "$251.30", "-0.42%", -1, "/stocks/US/AAPL"), Quotes.관심줄(물은것[1], 온것["US:AAPL"]))
        assertEquals("값이 없으면 줄표", Line("BRK.B", "—", "", 0, "/stocks/US/BRK.B"), Quotes.관심줄(물은것[2], null))
    }

    @Test
    fun `서버가 덜 주거나 빈 답을 줘도 멈추지 않는다`() {
        val 물은것 = Quotes.종목들(목록)
        assertEquals(1, Quotes.시세(물은것, """[{"price":1}]""").size)
        assertEquals(0, Quotes.시세(물은것, "[]").size)
        assertEquals(0, Quotes.시세(emptyList(), """[{"price":1}]""").size)
    }

    // ── 지수 ──

    @Test
    fun `지수는 정해진 차례로, 못 받은 것(0)은 빼고`() {
        val 줄들 = Quotes.지수("""{
            "kr":[{"index":"KOSDAQ","name":"코스닥","value":1012.48,"change":-3.1,"change_rate":-0.31},
                  {"index":"KOSPI","name":"코스피","value":4128.36,"change":25.4,"change_rate":0.62},
                  {"index":"KOSPI200","name":"코스피 200","value":560.1,"change_rate":0.5}],
            "us":[{"index":"SP500","name":"S&P 500","value":0,"change":0,"change_rate":0},
                  {"index":"NASDAQ","name":"나스닥 종합","value":23456.7,"change_rate":0.0}]}""",
            """{"symbol":"USDKRW","name":"원/달러 환율","value":1342.5,"change":-3.4,"change_rate":-0.25}""")
        assertEquals(listOf(
            Line("코스피", "4,128.36", "+0.62%", 1, "/index/KOSPI"),
            Line("코스닥", "1,012.48", "-0.31%", -1, "/index/KOSDAQ"),
            Line("나스닥 종합", "23,456.70", "0.00%", 0, "/index/NASDAQ"),
            Line("원/달러 환율", "1,342.50", "-0.25%", -1, "/"),
        ), Quotes.지수줄들(줄들.toString()))
    }

    @Test
    fun `지수도 환율도 못 받았으면 빈 목록이다`() {
        assertEquals(0, Quotes.지수("""{"kr":[],"us":[]}""", """{"symbol":"USDKRW","value":0}""").length())
        assertEquals(0, Quotes.지수("{}", null).length())
    }
}
