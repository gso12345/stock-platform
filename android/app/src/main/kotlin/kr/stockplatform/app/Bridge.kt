package kr.stockplatform.app

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Intent
import android.net.Uri
import android.provider.MediaStore
import android.util.Base64
import android.webkit.WebView
import android.widget.Toast
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import kr.stockplatform.app.widget.PinWidgetActivity
import kr.stockplatform.app.widget.Schedule
import kr.stockplatform.app.widget.WidgetStore
import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import kotlin.concurrent.thread

/**
 * 사이트와 앱을 잇는 다리 — 화면 쪽은 assets/bridge.js.
 *
 * 이 사이트의 맨 위 문서만 말을 걸 수 있다. 사이트에 끼어든 다른 곳의 글이나 틀 안의 문서는 못 건다.
 */
internal class Bridge(private val 화면: MainActivity) {

    fun 붙이기(웹: WebView) {
        val 이사이트 = setOf(BuildConfig.SITE)
        // 둘 다 WebView 85(2020년) 부터 있다. 그보다 옛 것이면 다리 없이 사이트만 보인다
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(웹, "StockApp", 이사이트) { _, 글, _, 맨위인가, _ ->
                if (맨위인가) 글.data?.let(::받기)
            }
        }
        if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            val 화면쪽 = 화면.assets.open("bridge.js").bufferedReader().use { it.readText() }
            WebViewCompat.addDocumentStartJavaScript(웹, 화면쪽.replace("__SERVER__", BuildConfig.SERVER), 이사이트)
        }
    }

    private fun 받기(글: String) {
        val 말 = try {
            JSONObject(글)
        } catch (_: JSONException) {
            return
        }
        when (말.optString("type")) {
            "ready" -> 화면.준비()
            "bars" -> 화면.막대색(말.optString("top"), 말.optString("bottom"), 말.optBoolean("dark"))
            "orientation" -> 화면.방향(말.optString("value"))
            "share" -> 공유(말.optString("title"), listOf(말.optString("text"), 말.optString("url")).filter { it.isNotEmpty() }.joinToString("\n"))
            "copy" -> 화면.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(null, 말.optString("text")))
            "save" -> 저장(말.optString("name"), 말.optString("mime"), 말.optString("data"))
            "watchlist" -> if (WidgetStore(화면).관심받기(말)) Schedule.지금받기(화면)
            "pin" -> 화면.startActivity(Intent(화면, PinWidgetActivity::class.java))
        }
    }

    private fun 공유(제목: String, 글: String) {
        if (글.isEmpty()) return
        val 보내기 = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, 글)
        if (제목.isNotEmpty()) 보내기.putExtra(Intent.EXTRA_SUBJECT, 제목).putExtra(Intent.EXTRA_TITLE, 제목)
        화면.startActivity(Intent.createChooser(보내기, null))
    }

    /** 표(CSV)·일정(ICS) — 내 파일의 다운로드에. 일정은 곧바로 캘린더 앱으로도 연다 */
    private fun 저장(이름: String, 종류글: String, base64: String) {
        val 종류 = 종류글.substringBefore(';').trim().ifEmpty { "application/octet-stream" }
        val 상자 = 화면.applicationContext.contentResolver
        thread {
            var 자리: Uri? = null
            val 됐다 = try {
                val 내용 = Base64.decode(base64, Base64.DEFAULT)
                자리 = 상자.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, ContentValues().apply {
                    put(MediaStore.MediaColumns.DISPLAY_NAME, 이름.substringAfterLast('/').ifEmpty { "file" })
                    put(MediaStore.MediaColumns.MIME_TYPE, 종류)
                })
                상자.openOutputStream(자리!!)!!.use { it.write(내용) }
                true
            } catch (_: IOException) {
                false
            } catch (_: RuntimeException) {          // 깨진 자료, 저장 공간 없음, 기기의 거절
                false
            }
            if (!됐다) 자리?.let { 상자.delete(it, null, null) }
            화면.runOnUiThread { 저장알림(됐다, 자리, 종류) }
        }
    }

    private fun 저장알림(됐다: Boolean, 자리: Uri?, 종류: String) {
        if (됐다 && 종류 == "text/calendar") {
            try {
                화면.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(자리, 종류).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                return
            } catch (_: ActivityNotFoundException) {
                // 캘린더 앱이 없다 — 저장했다고만 알린다
            }
        }
        Toast.makeText(화면, if (됐다) R.string.saved else R.string.save_failed, Toast.LENGTH_SHORT).show()
    }
}
