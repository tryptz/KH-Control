package com.tryptz.khcontrol

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.util.concurrent.Executors

/** Shows the shared page. The Python server behind it runs inside this app and only answers this phone. */
class MainActivity : Activity() {
    private lateinit var root: FrameLayout
    private lateinit var web: WebView
    private lateinit var phone: Phone
    private var py: PyObject? = null
    private var picking: ValueCallback<Array<Uri>>? = null
    private var saving: String? = null
    private val prefs by lazy { getSharedPreferences("app", MODE_PRIVATE) }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        phone = Phone(this)
        root = FrameLayout(this).apply { setBackgroundColor(getColor(R.color.back)) }
        web = WebView(this).apply {
            setBackgroundColor(Color.TRANSPARENT)
            overScrollMode = View.OVER_SCROLL_NEVER
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.setSupportZoom(false)
            settings.textZoom = 100
            addJavascriptInterface(Bridge(), "KHApp")
            webChromeClient = object : WebChromeClient() {
                override fun onShowFileChooser(view: WebView, done: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                    picking?.onReceiveValue(null); picking = done
                    startActivityForResult(Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), PICK)
                    return true
                }
            }
            webViewClient = object : WebViewClient() {
                override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                    // Android stopped the page, for example to free memory. Start it again, but don't keep trying for ever.
                    if (++crashes <= 3) recreate() else Toast.makeText(this@MainActivity, "Android's WebView keeps stopping. Update \"Android System WebView\" in the Play Store.", Toast.LENGTH_LONG).show()
                    return true
                }
            }
        }
        root.addView(web); setContentView(root); if (Build.VERSION.SDK_INT >= 30) window.setDecorFitsSystemWindows(false)
        root.setOnApplyWindowInsetsListener { v, i ->
            if (Build.VERSION.SDK_INT >= 30) {
                val b = i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                v.setPadding(b.left, b.top, b.right, b.bottom)
            } else @Suppress("DEPRECATION") v.setPadding(i.systemWindowInsetLeft, i.systemWindowInsetTop, i.systemWindowInsetRight, i.systemWindowInsetBottom)
            i
        }
        launch(prefs.getBoolean("practice", false))
    }

    private fun launch(practice: Boolean) = work.execute {
        try {
            if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
            val dir = unpack(); val m = Python.getInstance().getModule("phone"); py = m
            val port = m.callAttr("start", File(filesDir, "data").path, dir.path, practice, phone).toInt()
            runOnUiThread { web.loadUrl("http://127.0.0.1:$port/") }
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, "KH Control couldn't start: ${e.message}", Toast.LENGTH_LONG).show() }
        }
    }

    /** Copies the page and its fonts out of the app, where the server can read them. */
    private fun unpack(): File {
        val to = File(filesDir, "web"); File(to, "fonts").mkdirs()
        for (n in listOf("index.html") + assets.list("web/fonts")!!.map { "fonts/$it" })
            assets.open("web/$n").use { i -> File(to, n).outputStream().use { i.copyTo(it) } }
        return to
    }

    /** Called when the page's colour theme changes. */
    fun theme(colour: String, light: Boolean) = runOnUiThread {
        root.setBackgroundColor(Color.parseColor(colour))
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = if (light) View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR else 0
    }

    fun keepOn(on: Boolean) = runOnUiThread { root.keepScreenOn = on }

    fun micAllowed(): Boolean {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) return true
        runOnUiThread { requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), MIC) }
        return false
    }

    override fun onRequestPermissionsResult(code: Int, names: Array<String>, results: IntArray) {
        if (code == MIC && results.firstOrNull() == PackageManager.PERMISSION_GRANTED) web.evaluateJavascript("mLoad(true)", null)
    }

    override fun onStart() { super.onStart(); phone.connect(); web.onResume(); web.resumeTimers() }

    override fun onStop() {
        web.onPause(); web.pauseTimers()
        work.execute { try { py?.callAttr("rest") } catch (_: Exception) {} }
        phone.disconnect(); super.onStop()
    }

    override fun onDestroy() {
        work.execute { try { py?.callAttr("stop") } catch (_: Exception) {} }
        root.removeView(web); web.destroy(); super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() = web.evaluateJavascript("page!=='home'&&(go('home'),true)") { if (it != "true") moveTaskToBack(true) }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        val uri = data?.data?.takeIf { result == RESULT_OK }
        if (code == PICK) { picking?.onReceiveValue(uri?.let { arrayOf(it) }); picking = null }
        if (code == SAVE) {
            val text = saving; saving = null
            if (uri != null && text != null) try { contentResolver.openOutputStream(uri, "wt")!!.use { it.write(text.toByteArray()) } }
            catch (e: Exception) { Toast.makeText(this, "Couldn't save: ${e.message}", Toast.LENGTH_LONG).show() }
        }
    }

    /** What the page can ask of the app, as window.KHApp. */
    inner class Bridge {
        @JavascriptInterface fun name(): String = Build.MODEL
        @JavascriptInterface fun practice(on: Boolean) { prefs.edit().putBoolean("practice", on).apply(); launch(on) }
        @JavascriptInterface fun save(name: String, text: String) = runOnUiThread {
            saving = text
            startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain").putExtra(Intent.EXTRA_TITLE, name), SAVE)
        }
    }

    private companion object {
        const val PICK = 1; const val SAVE = 2; const val MIC = 3
        /** One queue for the whole app, so that when Android rebuilds the window the old server stops before the new one starts. */
        var crashes = 0
        val work = Executors.newSingleThreadExecutor()
    }
}
