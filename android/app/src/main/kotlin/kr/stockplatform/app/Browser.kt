package kr.stockplatform.app

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle

/** 사이트 밖의 주소 열기 */
internal object Browser {
    /**
     * 기본 브라우저의 '앱 안 창'(Custom Tab)으로 — 닫으면 보던 화면으로 바로 돌아온다. 못 하는 브라우저면 그냥 열린다.
     * androidx.browser 를 더하지 않고 그 약속(인텐트에 담는 이름들)만 쓴다.
     */
    fun 창(c: Context, 주소: Uri): Intent = Intent(Intent.ACTION_VIEW, 주소).apply {
        putExtras(Bundle().apply { putBinder("android.support.customtabs.extra.SESSION", null) })
        putExtra("android.support.customtabs.extra.TITLE_VISIBILITY", 1)
        putExtra("androidx.browser.customtabs.extra.COLOR_SCHEME", 0)          // 휴대폰의 밝은·어두운 화면을 따른다
        // 이 사이트의 주소(약관 등)를 새 창으로 열 때 이 앱이 다시 받지 않게 브라우저를 콕 집는다
        setPackage(기본브라우저(c))
    }

    /** 고른 기본 브라우저. 고르지 않았으면 null — 기기가 묻는다 */
    private fun 기본브라우저(c: Context): String? = c.packageManager
        .resolveActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://")).addCategory(Intent.CATEGORY_BROWSABLE), 0)
        ?.activityInfo?.packageName?.takeIf { it != "android" && it != c.packageName }
}
