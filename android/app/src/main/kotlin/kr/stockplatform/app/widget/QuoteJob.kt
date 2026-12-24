package kr.stockplatform.app.widget

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.os.Build
import kr.stockplatform.app.BuildConfig
import org.json.JSONException
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** 언제 받을지 — 위젯이 있을 때만 30분마다(기기가 다른 일과 묶어 깨운다), 그리고 새로 받기를 누르거나 앱을 나갈 때 */
internal object Schedule {
    private const val 때마다 = 1
    const val 지금 = 2

    fun 맞추기(c: Context) {
        val 일꾼 = c.getSystemService(JobScheduler::class.java) ?: return
        if (!위젯있나(c)) return 일꾼.cancelAll()
        if (일꾼.getPendingJob(때마다) == null) 일꾼.schedule(일(c, 때마다).setPeriodic(TimeUnit.MINUTES.toMillis(30)).build())
    }

    fun 지금받기(c: Context) {
        if (!위젯있나(c)) return
        val 일 = 일(c, 지금)
        if (Build.VERSION.SDK_INT >= 31) 일.setExpedited(true) else @Suppress("DEPRECATION") 일.setImportantWhileForeground(true)
        c.getSystemService(JobScheduler::class.java)?.schedule(일.build())
    }

    private fun 위젯있나(c: Context) = Kind.entries.any { it.놓인것(c).isNotEmpty() }

    private fun 일(c: Context, 번호: Int) =
        JobInfo.Builder(번호, ComponentName(c, QuoteJob::class.java)).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
}

/** 시세를 받아 위젯을 다시 그린다 */
class QuoteJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        thread(name = "quotes") {
            val 급함 = params.jobId == Schedule.지금
            val 됐다 = 받아그리기(급함)
            jobFinished(params, 급함 && !됐다)      // 못 받았으면 기기가 사이를 벌려 가며 다시 시킨다
        }
        return true
    }

    override fun onStopJob(params: JobParameters) = params.jobId == Schedule.지금

    private fun 받아그리기(급함: Boolean): Boolean {
        val 장부 = WidgetStore(this)
        val 지금 = System.currentTimeMillis()
        val 받을까 = { 받은때: Long -> 급함 || !Quotes.쉬어도되나(지금, 받은때) }
        var 됐다 = true
        try {
            if (Kind.지수.놓인것(this).isNotEmpty() && 받을까(장부.지수때)) {
                val 줄들 = Quotes.지수(묻기("/dashboard/indices"), 묻기("/dashboard/exchange"))
                if (줄들.length() > 0) 장부.지수담기(줄들, 지금) else 됐다 = false
            }
            val 종목들 = 장부.물을종목(Kind.관심.놓인것(this))
            if (종목들.isNotEmpty() && 받을까(장부.시세때)) {
                val 못온것 = 시세받기(종목들, 종목들, 지금)
                // 서버는 오래 안 본 종목을 받는 동안 있는 것부터 준다 — 빠진 것만 조금 뒤에 한 번 더 묻는다
                if (못온것.isNotEmpty()) {
                    if (못온것.size < 종목들.size) Draw.모두(this)
                    Thread.sleep(6_000)
                    됐다 = 시세받기(못온것, 종목들, 지금).size < 종목들.size && 됐다
                }
            }
        } catch (_: IOException) {
            됐다 = false
        } catch (_: JSONException) {
            됐다 = false
        }
        장부.못받음 = !됐다
        Draw.모두(this)
        return 됐다
    }

    /** [물을것]의 시세를 받아 담고, 못 받은 것을 돌려준다. 그것들은 지난 값을 둔다 */
    private fun 시세받기(물을것: List<Stock>, 모두: List<Stock>, 때: Long): List<Stock> {
        val 온것 = 물을것.chunked(Quotes.한번에).map { Quotes.시세(it, 묻기(시세길(it))) }.reduce { 앞, 뒤 -> 앞 + 뒤 }
        val 장부 = WidgetStore(this)
        val 있어야할것 = 모두.map { it.열쇠 }.toSet()
        if (온것.isNotEmpty()) 장부.시세담기(장부.시세().filterKeys { it in 있어야할것 } + 온것, 때)
        return 물을것.filter { it.열쇠 !in 온것 }
    }

    private fun 시세길(종목들: List<Stock>): String {
        val 이어 = { 것: List<String> -> URLEncoder.encode(것.joinToString(","), "UTF-8") }
        return "/watchlist/prices?symbols=${이어(종목들.map { it.기호 })}&markets=${이어(종목들.map { it.시장 })}"
    }

    /** 누구인지 알리는 것 없이 묻는다(로그인이 필요 없는 주소만) */
    private fun 묻기(길: String): String {
        val 줄 = URI("${BuildConfig.SERVER}/api/v1$길").toURL().openConnection() as HttpURLConnection
        try {
            줄.connectTimeout = 15_000
            줄.readTimeout = 30_000
            줄.setRequestProperty("User-Agent", "StockPlatform-Widget/${BuildConfig.VERSION_NAME} (Android)${BuildConfig.UA_SUFFIX}")
            if (줄.responseCode != HttpURLConnection.HTTP_OK) throw IOException("${줄.responseCode}")
            return 줄.inputStream.bufferedReader().use { it.readText() }
        } finally {
            줄.disconnect()
        }
    }
}
