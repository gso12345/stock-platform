package kr.stockplatform.app.widget

import android.app.Activity
import android.app.AlertDialog
import android.appwidget.AppWidgetManager
import android.content.Intent
import android.os.Bundle
import kr.stockplatform.app.R

/** 관심종목 위젯에 보일 폴더 고르기 — 위젯을 길게 눌러 설정을 열면 나온다(안드로이드 11 까지는 놓을 때) */
class WidgetFolderActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
        if (id == AppWidgetManager.INVALID_APPWIDGET_ID) return finish()
        setResult(RESULT_OK, Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id))      // 고르지 않고 닫아도 위젯은 놓인다

        val 장부 = WidgetStore(this)
        val 폴더들 = listOf(0L to getString(R.string.widget_all)) + 장부.폴더들()
        if (폴더들.size == 1) return finish()
        val 지금 = 폴더들.indexOfFirst { it.first == (장부.고른폴더(id)?.first ?: 0L) }
        AlertDialog.Builder(this)
            .setTitle(R.string.widget_folder)
            .setSingleChoiceItems(폴더들.map { it.second }.toTypedArray(), 지금) { 창, 고른것 ->
                장부.폴더고르기(id, 폴더들[고른것].first)
                Draw.하나(this, Kind.관심, id)
                Schedule.지금받기(this)
                창.dismiss()
            }
            .setOnDismissListener { finish() }
            .show()
    }
}
