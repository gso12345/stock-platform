package kr.stockplatform.app.widget

import org.json.JSONArray
import org.json.JSONObject
import java.time.DayOfWeek
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.time.temporal.TemporalAdjusters
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToLong

/** 위젯의 한 줄. 누르면 앱에서 [길]을 연다 */
internal data class Line(val 이름: String, val 값: String, val 등락: String, val 방향: Int, val 길: String)

/** 관심종목 하나 */
internal data class Stock(val 시장: String, val 기호: String, val 이름: String, val 폴더: Long) {
    val 열쇠 get() = "$시장:$기호"
}

/** 받은 값을 위젯에 보일 글로 — 안드로이드 없이 시험할 수 있게 여기만 떼어 두었다 */
internal object Quotes {
    /** 서버 /watchlist/prices 가 한 번에 받아 주는 수 */
    const val 한번에 = 50

    /** 위젯에 올리는 가장 많은 줄 — 더 많으면 홈 화면으로 넘기는 짐이 너무 커진다 */
    const val 최대줄 = 100

    /** 지수 위젯에 보일 차례(서버 /dashboard/indices 의 이름) */
    private val 지수차례 = listOf("KOSPI", "KOSDAQ", "SP500", "NASDAQ", "DOW", "SOX")

    private val 서울 = ZoneId.of("Asia/Seoul")

    // ── 관심종목 ──────────────────────────────────────────────

    /** 사이트가 넘긴 목록. 종목 상세를 열 수 없는 것(기호가 이상한 것)은 뺀다 */
    fun 종목들(글: String, 폴더: Long = 0): List<Stock> = 목록(JSONArray(글)) {
        Stock(it.optString("market"), it.optString("symbol"), it.optString("name").ifEmpty { it.optString("symbol") }, it.optLong("folder"))
    }.filter { (폴더 == 0L || it.폴더 == 폴더) && 종목꼴.matches(it.기호) && it.시장 in 시장들 }.distinctBy { it.열쇠 }.take(최대줄)

    private val 종목꼴 = Regex("[A-Z0-9][A-Z0-9.\\-]{0,19}")
    private val 시장들 = setOf("KR", "US", "ETF")

    /** 서버의 답(물은 차례대로) → {"KR:005930": {"price": …, "rate": …, "krw": …}}. 값이 없는 종목은 뺀다 */
    fun 시세(물은것: List<Stock>, 답: String): Map<String, JSONObject> {
        val 줄들 = JSONArray(답)
        return 물은것.withIndex().mapNotNull { (i, 종목) ->
            val 줄 = 줄들.optJSONObject(i) ?: return@mapNotNull null
            val 값 = 줄.optDouble("price").takeIf { it > 0 } ?: return@mapNotNull null
            종목.열쇠 to JSONObject().put("price", 값).put("rate", 줄.optDouble("change_rate", 0.0))
                .put("krw", 종목.시장 == "KR" || 줄.optString("currency") == "KRW")
        }.toMap()
    }

    fun 관심줄(종목: Stock, 시세: JSONObject?): Line {
        val 값 = 시세?.optDouble("price")
        val 등락 = 시세?.optDouble("rate")
        return Line(종목.이름, 가격글(값, 시세?.optBoolean("krw") ?: true), 등락글(등락), 방향(등락), "/stocks/${종목.시장}/${종목.기호}")
    }

    // ── 지수 ─────────────────────────────────────────────────

    /** /dashboard/indices 와 /dashboard/exchange 의 답 → 저장할 줄들. 값이 0 이면(서버가 아직 못 받음) 뺀다 */
    fun 지수(지수답: String, 환율답: String?): JSONArray {
        val 온것 = JSONObject(지수답)
        val 모두 = 목록(온것.optJSONArray("kr")) { it } + 목록(온것.optJSONArray("us")) { it }
        val 고른것 = 지수차례.mapNotNull { 이름 -> 모두.find { it.optString("index") == 이름 }?.let { it to "/index/$이름" } } +
            listOfNotNull(환율답?.let { JSONObject(it) to "/" })
        return JSONArray(고른것.filter { (줄, _) -> 줄.optDouble("value") > 0 }.map { (줄, 길) ->
            JSONObject().put("name", 줄.optString("name")).put("value", 줄.optDouble("value"))
                .put("rate", 줄.optDouble("change_rate", 0.0)).put("path", 길)
        })
    }

    fun 지수줄들(글: String): List<Line> = 목록(JSONArray(글)) {
        val 등락 = it.optDouble("rate")
        Line(it.optString("name"), 소수글(it.optDouble("value")), 등락글(등락), 방향(등락), it.optString("path"))
    }

    // ── 글로 ─────────────────────────────────────────────────

    /** 사이트와 같게 — 원은 일의 자리까지, 달러는 센트까지(frontend/src/utils/formatters.ts) */
    fun 가격글(값: Double?, 원화: Boolean): String = when {
        값 == null || !(값 > 0) -> "—"
        원화 -> "₩" + String.format(Locale.US, "%,d", 값.roundToLong())
        else -> "$" + 소수글(값)
    }

    private fun 소수글(값: Double): String = String.format(Locale.US, "%,.2f", 값)

    fun 등락글(퍼센트: Double?): String {
        if (퍼센트 == null || 퍼센트.isNaN()) return ""
        return listOf("-", "", "+")[방향(퍼센트) + 1] + String.format(Locale.US, "%.2f%%", abs(퍼센트))
    }

    /** 오름 1 · 내림 -1. 0.00% 로 보이는 것은 보합(0) */
    fun 방향(퍼센트: Double?): Int = when {
        퍼센트 == null || 퍼센트.isNaN() || abs(퍼센트) < 0.005 -> 0
        else -> if (퍼센트 > 0) 1 else -1
    }

    /** 받은 때 — 오늘이면 시각, 아니면 날짜 */
    fun 때글(때: Long, 지금: Long, 시간대: ZoneId = ZoneId.systemDefault()): String {
        if (때 <= 0) return ""
        val 받은때 = Instant.ofEpochMilli(때).atZone(시간대)
        val 오늘인가 = 받은때.toLocalDate() == Instant.ofEpochMilli(지금).atZone(시간대).toLocalDate()
        return 받은때.format(DateTimeFormatter.ofPattern(if (오늘인가) "HH:mm" else "M.d"))
    }

    /** 주말 — 토요일 아침(미국 장이 끝난 뒤)부터 월요일 아침까지는 값이 안 바뀐다. 그 사이에 한 번 받았으면 더 받지 않는다 */
    fun 쉬어도되나(지금: Long, 받은때: Long): Boolean {
        val 때 = Instant.ofEpochMilli(지금).atZone(서울)
        val 끝난때 = 때.with(TemporalAdjusters.previousOrSame(DayOfWeek.SATURDAY)).truncatedTo(ChronoUnit.DAYS).withHour(7)
        val 여는때 = 끝난때.plusDays(2).withHour(8)
        return !때.isBefore(끝난때) && 때.isBefore(여는때) && 받은때 >= 끝난때.toInstant().toEpochMilli()
    }

    fun <T> 목록(줄들: JSONArray?, 바꾸기: (JSONObject) -> T): List<T> =
        (0 until (줄들?.length() ?: 0)).mapNotNull { 줄들!!.optJSONObject(it)?.let(바꾸기) }
}
