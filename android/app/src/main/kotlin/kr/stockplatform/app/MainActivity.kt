package kr.stockplatform.app

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.ActivityInfo
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Message
import android.os.SystemClock
import android.view.View
import android.view.ViewTreeObserver
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout.LayoutParams
import android.widget.FrameLayout.LayoutParams.MATCH_PARENT
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia.ImageOnly
import androidx.core.graphics.ColorUtils
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsCompat.Type
import androidx.core.view.WindowInsetsControllerCompat
import kr.stockplatform.app.widget.Schedule
import org.json.JSONObject

/**
 * 웹 화면을 담는 창.
 *
 * 화면은 사이트가 그린다 — 사이트를 배포하면 앱도 따라 바뀌어, 앱을 새로 올리지 않아도 된다. 앱은 웹이 휴대폰에서 못
 * 하는 것만 한다(공유 창·파일 저장·화면 방향·홈 화면 위젯 — Bridge). 사이트 밖의 주소(기사·공시 원문)는 기기의
 * 브라우저로 연다.
 */
class MainActivity : ComponentActivity() {
    private lateinit var 틀: BarFrame
    private lateinit var 못염: View
    private var 웹: WebView? = null
    private val 다리 = Bridge(this)

    /** 사이트가 첫 화면을 그릴 준비가 됐나 — 그때까지 시작 그림(앱 아이콘)을 둔다 */
    private var 준비됨 = false

    /** 사이트의 '사진 고르기' 칸 — 고른 것을 여기로 돌려준다. 안 고르면 null 을 줘야 다시 누를 수 있다 */
    private var 사진칸: ValueCallback<Array<Uri>>? = null
    private val 사진창 = registerForActivityResult(ActivityResultContracts.PickVisualMedia(), ::고른것)
    private val 파일창 = registerForActivityResult(ActivityResultContracts.GetContent(), ::고른것)

    /** 웹 화면에 뒤로 갈 곳이 있을 때만 켠다 — 없으면 기기가 하던 대로 홈 화면으로 나간다 */
    private val 뒤로 = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() {
            웹?.goBack()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        window.isNavigationBarContrastEnforced = false      // 단추 세 개짜리 내비게이션 뒤에 깔리는 반투명 띠를 없앤다
        틀 = BarFrame(this)
        못염 = layoutInflater.inflate(R.layout.offline, 틀, false).apply {
            visibility = View.GONE
            findViewById<View>(R.id.retry).setOnClickListener { 다시열기() }
        }
        틀.addView(못염)
        setContentView(틀)
        가장자리()
        onBackPressedDispatcher.addCallback(this, 뒤로)
        시작그림_붙들기()
        웹붙이기(Links.길(intent.dataString)?.let { BuildConfig.SITE + it } ?: savedInstanceState?.getString("주소") ?: BuildConfig.SITE)
        Shortcuts.달기(this)
    }

    /** 위젯·바로가기·사이트 주소로 다시 들어왔다 — 떠 있는 화면에서 그 자리로 옮긴다 */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val 길 = Links.길(intent.dataString) ?: return
        val 창 = 웹 ?: return
        if (못염.visibility == View.VISIBLE || !Links.안인가(창.url)) 창.loadUrl(BuildConfig.SITE + 길)
        else 창.evaluateJavascript("window.__stockApp ? (__stockApp.go(${JSONObject.quote(길)}), 1) : 0") {
            if (it != "1") 창.loadUrl(BuildConfig.SITE + 길)
        }
    }

    override fun onResume() {
        super.onResume()
        웹?.onResume()
    }

    override fun onPause() {
        웹?.onPause()
        CookieManager.getInstance().flush()
        super.onPause()
    }

    /** 앱을 나가면 홈 화면이 보인다 — 위젯도 방금 본 값으로 */
    override fun onStop() {
        super.onStop()
        Schedule.지금받기(this)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString("주소", 웹?.url?.takeIf { Links.안인가(it) })
    }

    override fun onDestroy() {
        웹?.let { 틀.removeView(it); it.destroy() }
        웹 = null
        super.onDestroy()
    }

    // ── 사이트가 다리(Bridge)로 부르는 것 ─────────────────────────

    fun 준비() {
        준비됨 = true
        틀.invalidate()
    }

    /** 막대와 맞닿은 화면의 색 — 막대의 글씨(시각·배터리)를 읽히는 쪽으로, 옛 WebView 에서는 막대 자리도 그 색으로 */
    fun 막대색(위: String, 아래: String, 어두운화면: Boolean) {
        val (위색, 아래색) = try {
            Color.parseColor(위) to Color.parseColor(아래)
        } catch (_: IllegalArgumentException) {
            return
        }
        틀.색(위색, 아래색)
        WindowInsetsControllerCompat(window, 틀).apply {
            isAppearanceLightStatusBars = ColorUtils.calculateLuminance(위색) > 0.4
            isAppearanceLightNavigationBars = ColorUtils.calculateLuminance(아래색) > 0.4
        }
        if (Build.VERSION.SDK_INT >= 31) splashScreen.setSplashScreenTheme(if (어두운화면) R.style.Start_Dark else R.style.Start_Light)
    }

    fun 방향(값: String) {
        requestedOrientation = when {
            값.startsWith("portrait") -> ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT
            값.startsWith("landscape") -> ActivityInfo.SCREEN_ORIENTATION_USER_LANDSCAPE
            else -> ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        }
    }

    // ── 웹 화면 ────────────────────────────────────────────────

    @SuppressLint("SetJavaScriptEnabled")
    private fun 웹붙이기(주소: String) {
        val 창 = WebView(this)
        창.setBackgroundColor(getColor(R.color.page))
        창.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            setSupportMultipleWindows(true)      // 새 창으로 여는 주소를 onCreateWindow 가 받는다
            textZoom = 100                       // 글씨 크기는 사이트의 설정에서 고른다 — 휴대폰 글씨 크기까지 곱해지면 표가 깨진다
            userAgentString += " StockPlatformApp/${BuildConfig.VERSION_NAME}${BuildConfig.UA_SUFFIX}"
        }
        창.webViewClient = 길잡이()
        창.webChromeClient = 창지기()
        다리.붙이기(창)
        틀.addView(창, 0, LayoutParams(MATCH_PARENT, MATCH_PARENT))
        웹 = 창
        창.loadUrl(주소)
    }

    private fun 다시열기() {
        못염.visibility = View.GONE
        웹?.reload()
    }

    private fun 못열었다() {
        못염.visibility = View.VISIBLE
        준비()
    }

    private inner class 길잡이 : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (!request.isForMainFrame || Links.안인가(request.url.toString())) return false
            밖에서열기(request.url)
            return true
        }

        override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) {
            뒤로.isEnabled = view.canGoBack()
        }

        override fun onPageFinished(view: WebView, url: String) = 준비()

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (request.isForMainFrame) 못열었다()
        }

        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, errorResponse: WebResourceResponse) {
            if (request.isForMainFrame && errorResponse.statusCode >= 500) 못열었다()
        }

        /** 기억 공간이 모자라 웹 화면만 꺼졌다 — 받지 않으면 앱까지 꺼진다. 보던 자리에서 새로 연다 */
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            val 보던곳 = view.url?.takeIf { Links.안인가(it) } ?: BuildConfig.SITE
            틀.removeView(view)
            view.destroy()
            웹붙이기(보던곳)
            return true
        }
    }

    private inner class 창지기 : WebChromeClient() {
        /** 새 창(target="_blank")의 주소는 임시 창이 받아 봐야 안다 — 받아서 브라우저로 넘기고 버린다 */
        override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message): Boolean {
            val 잠깐 = WebView(view.context)
            잠깐.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    밖에서열기(request.url)
                    view.post { view.destroy() }
                    return true
                }

                override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail) = true.also { view.destroy() }
            }
            (resultMsg.obj as WebView.WebViewTransport).webView = 잠깐
            resultMsg.sendToTarget()
            return true
        }

        override fun onShowFileChooser(webView: WebView, filePathCallback: ValueCallback<Array<Uri>>, fileChooserParams: FileChooserParams): Boolean {
            사진칸?.onReceiveValue(null)
            사진칸 = filePathCallback
            val 종류 = fileChooserParams.acceptTypes.filter { '/' in it }
            try {
                if (종류.isNotEmpty() && 종류.all { it.startsWith("image/") }) 사진창.launch(PickVisualMediaRequest(ImageOnly))
                else 파일창.launch(종류.singleOrNull() ?: "*/*")
            } catch (_: ActivityNotFoundException) {
                고른것(null)
            }
            return true
        }
    }

    private fun 고른것(것: Uri?) {
        사진칸?.onReceiveValue(것?.let { arrayOf(it) })
        사진칸 = null
    }

    private fun 밖에서열기(주소: Uri) {
        val 열기 = when (주소.scheme?.lowercase()) {
            "http", "https" -> Browser.창(this, 주소)
            "mailto", "tel", "webcal" -> Intent(Intent.ACTION_VIEW, 주소)
            else -> return                          // intent: 처럼 아무 앱이나 부를 수 있는 것은 열지 않는다
        }
        try {
            startActivity(열기)
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, R.string.no_app, Toast.LENGTH_SHORT).show()
        }
    }

    // ── 화면 가장자리·시작 그림 ────────────────────────────────────

    /**
     * 웹 화면을 막대(상태 표시줄·내비게이션) 밑까지 깐다. 사이트는 이미 아이폰에 맞춰 그 자리를 비워 둔다(safe-area).
     *
     * WebView 는 139 부터 막대와 자판의 크기를 사이트에 알려 준다(developer.android.com 의 'Understand window insets in
     * WebView'). 그보다 옛 것이면 앱이 그만큼 안으로 들여 놓고, 사이트에는 '비울 것 없음' 으로 알린다.
     */
    private fun 가장자리() {
        val 판 = WebView.getCurrentWebViewPackage()?.versionName?.substringBefore('.')?.toIntOrNull() ?: 0
        if (판 >= 139) return
        ViewCompat.setOnApplyWindowInsetsListener(틀) { v, 온것 ->
            val 막대 = 온것.getInsets(Type.systemBars() or Type.displayCutout())
            val 자판 = 온것.getInsets(Type.ime())
            v.setPadding(막대.left, 막대.top, 막대.right, maxOf(막대.bottom, 자판.bottom))
            WindowInsetsCompat.Builder(온것)
                .setInsets(Type.systemBars(), Insets.NONE)
                .setInsets(Type.displayCutout(), Insets.NONE)
                .setInsets(Type.ime(), Insets.NONE)
                .build()
        }
    }

    /** 사이트가 준비될 때까지 첫 그리기를 미룬다 — 그동안 기기가 띄운 시작 그림이 남아, 빈 화면이 번쩍이지 않는다 */
    private fun 시작그림_붙들기() {
        val 늦어도 = SystemClock.uptimeMillis() + 5_000
        틀.viewTreeObserver.addOnPreDrawListener(object : ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                if (!준비됨 && SystemClock.uptimeMillis() < 늦어도) return false
                틀.viewTreeObserver.removeOnPreDrawListener(this)
                return true
            }
        })
    }
}
