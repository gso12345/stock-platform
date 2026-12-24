package kr.stockplatform.app

import java.net.URI
import java.net.URISyntaxException

/** 주소 다루기 — 안드로이드 없이 시험할 수 있게 글로만 한다 */
internal object Links {

    /** 앱 안에서 열 주소인가 — 이 사이트의 것만. 비슷한 이름(example.com.evil.net)이나 다른 포트는 아니다 */
    fun 안인가(주소: String?, 사이트: String = BuildConfig.SITE): Boolean {
        val 것 = 풀기(주소) ?: return false
        val 집 = 풀기(사이트) ?: return false
        return 것.scheme.equals(집.scheme, ignoreCase = true) && 것.host.equals(집.host, ignoreCase = true) &&
            것.port == 집.port && 것.rawUserInfo == null
    }

    /** 사이트 안의 길 — '/stocks/KR/005930?tab=news'. 이 사이트 주소가 아니면 null */
    fun 길(주소: String?, 사이트: String = BuildConfig.SITE): String? {
        if (!안인가(주소, 사이트)) return null
        val 것 = 풀기(주소)!!
        return 것.rawPath.ifEmpty { "/" } + (것.rawQuery?.let { "?$it" } ?: "")
    }

    private fun 풀기(주소: String?): URI? = try {
        주소?.let(::URI)?.takeIf { it.scheme != null && it.host != null }
    } catch (_: URISyntaxException) {
        null
    }
}
