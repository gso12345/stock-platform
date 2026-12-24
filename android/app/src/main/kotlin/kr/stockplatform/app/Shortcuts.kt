package kr.stockplatform.app

import android.content.Context
import android.content.Intent
import android.content.pm.ShortcutInfo
import android.content.pm.ShortcutManager
import android.graphics.drawable.Icon
import android.net.Uri
import kr.stockplatform.app.widget.PinWidgetActivity

/** 앱 아이콘을 길게 누르면 나오는 메뉴 */
internal object Shortcuts {
    fun 달기(c: Context) {
        val 길 = { 어디: String -> Intent(Intent.ACTION_VIEW, Uri.parse(BuildConfig.SITE + 어디), c, MainActivity::class.java) }
        c.getSystemService(ShortcutManager::class.java)?.dynamicShortcuts = listOf(
            하나(c, "watchlist", R.string.shortcut_watchlist, R.drawable.shortcut_star, 길("/watchlist")),
            하나(c, "portfolio", R.string.shortcut_portfolio, R.drawable.shortcut_wallet, 길("/portfolio")),
            하나(c, "ipo", R.string.shortcut_ipo, R.drawable.shortcut_calendar, 길("/ipo")),
            하나(c, "widget", R.string.shortcut_widget, R.drawable.shortcut_widget,
                Intent(Intent.ACTION_VIEW, null, c, PinWidgetActivity::class.java)),
        )
    }

    private fun 하나(c: Context, 이름: String, 글: Int, 그림: Int, 열기: Intent): ShortcutInfo =
        ShortcutInfo.Builder(c, 이름).setShortLabel(c.getString(글)).setIcon(Icon.createWithResource(c, 그림)).setIntent(열기).build()
}
