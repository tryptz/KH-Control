package com.tryptz.khcontrol

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiManager
import org.json.JSONArray
import java.net.Inet6Address
import java.net.NetworkInterface

/** What Python (phone.py) asks of Android: the network the speakers are on, and sound in and out. */
class Phone(private val app: MainActivity) {
    private val cm = app.getSystemService(ConnectivityManager::class.java)
    private val lock = (app.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager).createMulticastLock("find-speakers").apply { setReferenceCounted(false) }
    private val nets = LinkedHashSet<Network>()
    private val sound = Sound(app)
    private var watching = false

    // Speakers are often on a network without internet, where Android would rather use mobile data. This keeps the app on Wi-Fi or Ethernet.
    private val watch = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(n: Network) = change { nets.add(n) }
        override fun onLost(n: Network) = change { nets.remove(n) }
        private fun change(what: () -> Unit) = synchronized(nets) { what(); cm.bindProcessToNetwork(nets.lastOrNull()); (nets as Object).notifyAll() }
    }

    fun connect() {
        if (watching) return
        watching = true; lock.acquire()
        cm.registerNetworkCallback(NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).addTransportType(NetworkCapabilities.TRANSPORT_ETHERNET).build(), watch)
    }

    fun disconnect() {
        if (!watching) return
        watching = false; cm.unregisterNetworkCallback(watch); lock.release(); synchronized(nets) { nets.clear() }
    }

    /** The number of the network interface the app is on, as JSON: [] without Wi-Fi or Ethernet. */
    fun networks(): String {
        val n = synchronized(nets) { if (nets.isEmpty()) (nets as Object).wait(1500); nets.lastOrNull() } ?: return "[]"
        val p = cm.getLinkProperties(n) ?: return "[]"
        val id = p.interfaceName?.let { NetworkInterface.getByName(it)?.index }?.takeIf { it > 0 }
            ?: p.linkAddresses.firstNotNullOfOrNull { (it.address as? Inet6Address)?.scopeId?.takeIf { s -> s > 0 } }
        return JSONArray(listOfNotNull(id)).toString()
    }

    fun theme(colour: String, light: Boolean) = app.theme(colour, light)

    fun devices(): String {
        if (!app.micAllowed()) throw IllegalStateException("Allow the microphone to measure, then press Refresh.")
        return sound.devices()
    }
    fun run(id: String, rate: Int, play: ByteArray, ch: Int): ByteArray { app.keepOn(true); try { return sound.run(id, rate, play, ch) } finally { app.keepOn(false) } }
    fun played() = sound.played
    fun stop() = sound.stop()
    fun liveStart(id: String, rate: Int, play: ByteArray, ch: Int) = sound.liveStart(id, rate, play, ch)
    fun liveStop() = sound.liveStop()
    fun liveCount() = sound.liveCount()
    fun liveData() = sound.liveData()
}
