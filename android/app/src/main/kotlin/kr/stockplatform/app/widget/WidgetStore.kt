package kr.stockplatform.app.widget

import android.content.Context
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

/**
 * 위젯이 보일 것 — 이 휴대폰에만 둔다. 로그인 토큰은 담지 않는다(종목 이름과 시세뿐).
 *
 * 받아 둔 글이 깨졌으면 없는 것으로 친다. 다음에 받을 때 새로 채워진다.
 */
internal class WidgetStore(c: Context) {
    private val 상자 = c.applicationContext.getSharedPreferences("widget", Context.MODE_PRIVATE)

    // ── 관심종목 ──────────────────────────────────────────────

    /** 사이트가 넘긴 관심종목을 담는다. 로그아웃했으면(items 가 null) 모두 지운다. 달라졌으면 true */
    fun 관심받기(말: JSONObject): Boolean {
        val 색 = 말.optString("colors")
        val 종목 = 말.optJSONArray("items")?.toString()
        val 폴더 = 말.optJSONArray("folders")?.toString()
        if (색 == 상자.getString("colors", null) && 종목 == 상자.getString("items", null) && 폴더 == 상자.getString("folders", null)) return false
        상자.edit().apply {
            putString("colors", 색).putString("items", 종목).putString("folders", 폴더)      // null 을 넣으면 지워진다
            if (종목 == null) remove("prices").remove("pricesAt")
        }.apply()
        return true
    }

    /** 위젯 [id] 에 보일 종목. 로그인하지 않았으면 null */
    fun 종목들(id: Int): List<Stock>? = 읽기("items") { Quotes.종목들(it, 고른폴더(id)?.first ?: 0) }

    /** 관심 위젯들이 보이는 종목 모두 — 시세를 물을 것 */
    fun 물을종목(위젯들: IntArray): List<Stock> = 위젯들.flatMap { 종목들(it).orEmpty() }.distinctBy { it.열쇠 }

    fun 폴더들(): List<Pair<Long, String>> =
        읽기("folders") { 글 -> Quotes.목록(JSONArray(글)) { it.optLong("id") to it.optString("name") } }.orEmpty()

    /** 위젯 [id] 에 고른 폴더. 고르지 않았거나 지워진 폴더면 null(전체) */
    fun 고른폴더(id: Int): Pair<Long, String>? = 상자.getLong("folder_$id", 0).let { 고른것 -> 폴더들().find { it.first == 고른것 } }

    fun 폴더고르기(id: Int, 폴더: Long) = 상자.edit().putLong("folder_$id", 폴더).apply()

    fun 위젯지우기(ids: IntArray) = 상자.edit().apply { ids.forEach { remove("folder_$it") } }.apply()

    fun 시세(): Map<String, JSONObject> =
        읽기("prices") { 글 -> JSONObject(글).let { 것 -> 것.keys().asSequence().associateWith(것::getJSONObject) } }.orEmpty()

    fun 시세담기(시세: Map<String, JSONObject>, 때: Long) =
        상자.edit().putString("prices", JSONObject(시세).toString()).putLong("pricesAt", 때).apply()

    val 시세때 get() = 상자.getLong("pricesAt", 0)

    /** 오르면 초록·내리면 빨강(미국식)으로 보는가 — 사이트 설정을 따른다 */
    val 미국색 get() = 상자.getString("colors", null) == "green-red"

    // ── 지수 ─────────────────────────────────────────────────

    fun 지수줄들(): List<Line> = 읽기("indices", Quotes::지수줄들).orEmpty()

    fun 지수담기(줄들: JSONArray, 때: Long) = 상자.edit().putString("indices", 줄들.toString()).putLong("indicesAt", 때).apply()

    val 지수때 get() = 상자.getLong("indicesAt", 0)

    /** 마지막으로 받으려다 못 받았나 */
    var 못받음: Boolean
        get() = 상자.getBoolean("failed", false)
        set(값) = 상자.edit().putBoolean("failed", 값).apply()

    private fun <T> 읽기(이름: String, 바꾸기: (String) -> T): T? = try {
        상자.getString(이름, null)?.let(바꾸기)
    } catch (_: JSONException) {
        null
    }
}
