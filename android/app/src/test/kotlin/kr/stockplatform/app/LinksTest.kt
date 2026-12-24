package kr.stockplatform.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LinksTest {
    private val 집 = "https://stock.example.com"

    @Test
    fun `이 사이트의 주소만 앱 안에서 연다`() {
        for (주소 in listOf(집, "$집/", "$집/stocks/KR/005930?tab=news#top", "HTTPS://STOCK.EXAMPLE.COM/ipo"))
            assertTrue(주소, Links.안인가(주소, 집))
    }

    @Test
    fun `비슷하게 생긴 주소는 밖에서 연다`() {
        for (주소 in listOf(
            null, "", "about:blank", "javascript:alert(1)", "blob:$집/1", "intent://stock.example.com#Intent;end",
            "http://stock.example.com/", "https://stock.example.com.evil.net/", "https://evil.net/stock.example.com",
            "https://stock.example.com@evil.net/", "https://evil.net@stock.example.com/", "https://stock.example.com:8443/", "https://나쁜 주소/",
        )) assertFalse(주소, Links.안인가(주소, 집))
    }

    @Test
    fun `사이트 안의 길만 꺼낸다`() {
        assertEquals("/", Links.길(집, 집))
        assertEquals("/stocks/US/BRK.B?tab=news", Links.길("$집/stocks/US/BRK.B?tab=news", 집))
        assertEquals("/search?q=%EC%82%BC%EC%84%B1", Links.길("$집/search?q=%EC%82%BC%EC%84%B1", 집))
        assertNull(Links.길("https://evil.net/stocks/US/AAPL", 집))
    }

    @Test
    fun `시험할 때는 내 컴퓨터의 주소도`() {
        assertTrue(Links.안인가("http://localhost:4173/ipo", "http://localhost:4173"))
        assertFalse(Links.안인가("http://localhost:8000/", "http://localhost:4173"))
    }
}
