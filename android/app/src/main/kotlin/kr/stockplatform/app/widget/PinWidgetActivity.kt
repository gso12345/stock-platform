package kr.stockplatform.app.widget

import android.app.Activity
import android.app.AlertDialog
import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.os.Bundle
import android.widget.Toast
import kr.stockplatform.app.R

/** 위젯을 홈 화면에 — 앱 아이콘을 길게 눌러 '위젯 추가'. 어떤 것인지 고르면 기기가 놓을지 한 번 더 묻는다 */
class PinWidgetActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val 관리자 = AppWidgetManager.getInstance(this)
        if (관리자?.isRequestPinAppWidgetSupported != true) {
            Toast.makeText(this, R.string.widget_cannot_pin, Toast.LENGTH_LONG).show()
            return finish()
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.widget_pick)
            .setItems(arrayOf(getString(R.string.widget_watchlist), getString(R.string.widget_index))) { _, 고른것 ->
                관리자.requestPinAppWidget(ComponentName(this, Kind.entries[고른것].받는이), null, null)
            }
            .setOnDismissListener { finish() }
            .show()
    }
}
