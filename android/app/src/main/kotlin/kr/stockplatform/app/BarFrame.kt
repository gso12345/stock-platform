package kr.stockplatform.app

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.widget.FrameLayout

/** 웹 화면을 담는 틀 — 웹 화면이 막대(상태 표시줄·내비게이션)와 카메라 구멍 밑까지 못 그리는 옛 WebView 에서 그 자리를 같은 색으로 칠한다 */
internal class BarFrame(context: Context) : FrameLayout(context) {
    private val 붓 = Paint()
    private var 위색 = context.getColor(R.color.page)
    private var 아래색 = 위색

    fun 색(위: Int, 아래: Int) {
        위색 = 위
        아래색 = 아래
        invalidate()
    }

    override fun dispatchDraw(canvas: Canvas) {
        val 아래막대 = (height - paddingBottom).toFloat()
        붓.color = 위색                                              // 위와 양옆(눕혔을 때 카메라 구멍 자리) — 가운데는 웹 화면이 덮는다
        canvas.drawRect(0f, 0f, width.toFloat(), 아래막대, 붓)
        붓.color = 아래색
        canvas.drawRect(0f, 아래막대, width.toFloat(), height.toFloat(), 붓)
        super.dispatchDraw(canvas)
    }
}
