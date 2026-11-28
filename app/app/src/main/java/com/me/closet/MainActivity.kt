package com.me.closet

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.webkit.WebViewAssetLoader
import java.io.ByteArrayInputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

class MainActivity : Activity() {
    private lateinit var web: WebView

    // 화면(index.html)은 GitHub 에서 받아온다. 화면을 고쳐도 앱을 다시 설치할 필요가 없다.
    // 인터넷이 안 되면 마지막으로 받은 화면, 그것도 없으면 앱에 들어 있는 화면을 쓴다.
    private val remoteUi =
        "https://raw.githubusercontent.com/eiai33367-png/my-closet/main/app/app/src/main/assets/index.html"
    private val home = "https://appassets.androidplatform.net/assets/index.html"

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val dark = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) ==
            Configuration.UI_MODE_NIGHT_YES
        val bg = if (dark) Color.parseColor("#141414") else Color.parseColor("#F6F5F2")

        val loader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()

        web = WebView(this)
        web.setBackgroundColor(bg)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                if (request.url.toString().startsWith(home)) {
                    loadUi()?.let {
                        return WebResourceResponse("text/html", "utf-8", ByteArrayInputStream(it))
                    }
                }
                return loader.shouldInterceptRequest(request.url)
            }

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url
                if (url.host == "appassets.androidplatform.net") return false
                // 상품을 누르면 쇼핑몰 앱/브라우저로 연다.
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, url))
                } catch (_: Exception) {
                }
                return true
            }
        }

        // 상단 상태바, 하단 내비게이션바와 겹치지 않게 그만큼 안쪽으로 띄운다.
        val root = FrameLayout(this)
        root.setBackgroundColor(bg)
        root.addView(web, FrameLayout.LayoutParams(-1, -1))
        root.setOnApplyWindowInsetsListener { v, insets ->
            val b = if (Build.VERSION.SDK_INT >= 30) {
                val i = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                intArrayOf(i.left, i.top, i.right, i.bottom)
            } else {
                @Suppress("DEPRECATION")
                intArrayOf(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
            }
            v.setPadding(b[0], b[1], b[2], b[3])
            insets
        }
        setContentView(root)

        window.statusBarColor = bg
        window.navigationBarColor = bg
        if (Build.VERSION.SDK_INT >= 30) {
            val light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or
                WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
            window.insetsController?.setSystemBarsAppearance(if (dark) 0 else light, light)
        } else if (!dark) {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility =
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        }

        if (savedInstanceState != null) web.restoreState(savedInstanceState)
        else web.loadUrl(home)
    }

    /** GitHub 에서 최신 화면을 받아 캐시에 저장. 실패하면 캐시, 그것도 없으면 null(앱 내장 화면). */
    private fun loadUi(): ByteArray? {
        val cache = File(filesDir, "index.html")
        try {
            val c = URL("$remoteUi?t=${System.currentTimeMillis() / 600000}").openConnection() as HttpURLConnection
            c.connectTimeout = 4000
            c.readTimeout = 6000
            if (c.responseCode == 200) {
                val bytes = c.inputStream.use { it.readBytes() }
                if (bytes.size > 1000 && String(bytes, 0, 200).contains("<!DOCTYPE html", true)) {
                    cache.writeBytes(bytes)
                    return bytes
                }
            }
        } catch (_: Exception) {
        }
        return if (cache.exists()) cache.readBytes() else null
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else super.onBackPressed()
    }
}
