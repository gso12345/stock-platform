package kr.stockplatform.app.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import androidx.core.widget.RemoteViewsCompat
import kr.stockplatform.app.BuildConfig
import kr.stockplatform.app.MainActivity
import kr.stockplatform.app.R

/** 관심종목 위젯 */
class WatchlistWidget : QuoteWidget(Kind.관심)

/** 지수 위젯 */
class IndexWidget : QuoteWidget(Kind.지수)

internal enum class Kind(val 받는이: Class<out QuoteWidget>) {
    관심(WatchlistWidget::class.java),
    지수(IndexWidget::class.java);

    /** 홈 화면에 놓인 것들의 번호 */
    fun 놓인것(c: Context): IntArray = AppWidgetManager.getInstance(c)?.getAppWidgetIds(ComponentName(c, 받는이)) ?: IntArray(0)
}

/** 두 위젯이 똑같이 하는 일 — 기기가 부르면 다시 그리고, 시세를 받으라고 시킨다 */
abstract class QuoteWidget internal constructor(private val 종류: Kind) : AppWidgetProvider() {

    /** 위젯을 놓았을 때와 휴대폰을 켰을 때 */
    override fun onUpdate(c: Context, manager: AppWidgetManager, ids: IntArray) {
        ids.forEach { Draw.하나(c, 종류, it) }
        Schedule.맞추기(c)
        Schedule.지금받기(c)
    }

    /** 크기를 바꿨을 때 — 좁으면 줄 모양이 달라진다 */
    override fun onAppWidgetOptionsChanged(c: Context, manager: AppWidgetManager, id: Int, options: Bundle) = Draw.하나(c, 종류, id)

    override fun onDeleted(c: Context, ids: IntArray) {
        WidgetStore(c).위젯지우기(ids)
        Schedule.맞추기(c)
    }

    override fun onReceive(c: Context, intent: Intent) {
        if (intent.action == 새로받기) Schedule.지금받기(c) else super.onReceive(c, intent)
    }

    internal companion object {
        const val 새로받기 = "kr.stockplatform.app.REFRESH"
    }
}

/** 위젯 그리기 */
internal object Draw {
    /** 이보다 좁으면(dp) 이름 밑에 가격을 둔다 */
    private const val 좁은폭 = 210

    fun 모두(c: Context) = Kind.entries.forEach { 종류 -> 종류.놓인것(c).forEach { 하나(c, 종류, it) } }

    fun 하나(c: Context, 종류: Kind, id: Int) {
        val 장부 = WidgetStore(c)
        val 줄들: List<Line>
        val 제목: String
        val 때: Long
        val 길: String
        var 빈말 = if (장부.못받음) R.string.widget_failed else R.string.widget_loading
        when (종류) {
            Kind.관심 -> {
                val 종목들 = 장부.종목들(id)
                val 시세 = 장부.시세()
                줄들 = 종목들.orEmpty().map { Quotes.관심줄(it, 시세[it.열쇠]) }
                제목 = 장부.고른폴더(id)?.second ?: c.getString(R.string.widget_watchlist)
                때 = 장부.시세때
                길 = "/watchlist"
                빈말 = if (종목들 == null) R.string.widget_login else R.string.widget_empty
            }
            Kind.지수 -> {
                줄들 = 장부.지수줄들()
                제목 = c.getString(R.string.widget_index)
                때 = 장부.지수때
                길 = "/"
            }
        }

        val 관리자 = AppWidgetManager.getInstance(c)
        val 앱열기 = 앱열기(c, 길)
        val 다시 = PendingIntent.getBroadcast(c, 0, Intent(c, 종류.받는이).setAction(QuoteWidget.새로받기), PendingIntent.FLAG_IMMUTABLE)
        val 판 = RemoteViews(c.packageName, R.layout.widget).apply {
            setTextViewText(R.id.title, 제목)
            setTextViewText(R.id.time, if (줄들.isEmpty()) "" else Quotes.때글(때, System.currentTimeMillis()))
            setOnClickPendingIntent(R.id.head, 앱열기)
            setOnClickPendingIntent(R.id.refresh, 다시)
            setTextViewText(R.id.message, c.getString(빈말))
            setOnClickPendingIntent(R.id.message, if (빈말 == R.string.widget_failed) 다시 else 앱열기)
            setViewVisibility(R.id.message, if (줄들.isEmpty()) View.VISIBLE else View.GONE)
            setViewVisibility(R.id.list, if (줄들.isEmpty()) View.GONE else View.VISIBLE)
            setPendingIntentTemplate(R.id.list, 줄열기(c))
        }
        val 좁다 = 관리자.getAppWidgetOptions(id).getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, 250) < 좁은폭
        val 묶음 = RemoteViewsCompat.RemoteCollectionItems.Builder().setHasStableIds(false).setViewTypeCount(1)
        줄들.forEachIndexed { i, 줄 -> 묶음.addItem(i.toLong(), 줄그림(c, 줄, 좁다, 장부.미국색)) }
        RemoteViewsCompat.setRemoteAdapter(c, 판, id, R.id.list, 묶음.build())
        관리자.updateAppWidget(id, 판)
    }

    private fun 줄그림(c: Context, 줄: Line, 좁다: Boolean, 미국색: Boolean) =
        RemoteViews(c.packageName, if (좁다) R.layout.widget_row_narrow else R.layout.widget_row).apply {
            setTextViewText(R.id.name, 줄.이름)
            setTextViewText(R.id.price, 줄.값)
            val 칸 = when (줄.방향) {
                1 -> if (미국색) R.id.rate_green else R.id.rate_red
                -1 -> if (미국색) R.id.rate_red else R.id.rate_blue
                else -> R.id.rate_dim
            }
            // 색을 여기서 칠하면 안드로이드 11 까지는 밝은·어두운 화면이 바뀌어도 그 색이 남는다. 칸마다 색을 정해 두면 홈 화면이 바꾼다
            for (하나 in intArrayOf(R.id.rate_red, R.id.rate_green, R.id.rate_blue, R.id.rate_dim)) setViewVisibility(하나, if (하나 == 칸) View.VISIBLE else View.GONE)
            setTextViewText(칸, 줄.등락)
            setOnClickFillInIntent(R.id.row, Intent().setData(Uri.parse(BuildConfig.SITE + 줄.길)))
        }

    private fun 앱열기(c: Context, 길: String): PendingIntent = PendingIntent.getActivity(
        c, 0, Intent(Intent.ACTION_VIEW, Uri.parse(BuildConfig.SITE + 길), c, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)

    /** 줄마다 다른 주소는 홈 화면이 채워 넣는다(setOnClickFillInIntent) — 그래서 고칠 수 있는 것이어야 한다. 여는 앱은 못 바꾼다 */
    private fun 줄열기(c: Context): PendingIntent = PendingIntent.getActivity(
        c, 1, Intent(c, MainActivity::class.java).setAction(Intent.ACTION_VIEW), if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
}
