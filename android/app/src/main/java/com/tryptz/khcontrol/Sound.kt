package com.tryptz.khcontrol

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTimestamp
import android.media.AudioTrack
import android.media.MediaRecorder
import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.min

/** Plays a test signal in stereo while recording one mic channel. Samples cross to Python as little-endian floats. */
class Sound(context: Context) {
    private val am = context.getSystemService(AudioManager::class.java)
    private val usb = setOf(AudioDeviceInfo.TYPE_USB_DEVICE, AudioDeviceInfo.TYPE_USB_HEADSET)
    // The phone's own speaker is left out on purpose: the test has to come from the KH 80s.
    private val outs = usb + setOf(AudioDeviceInfo.TYPE_WIRED_HEADPHONES, AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_LINE_ANALOG, AudioDeviceInfo.TYPE_LINE_DIGITAL)
    private val ins = usb + setOf(AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_BUILTIN_MIC)
    @Volatile var played = 0; private set
    @Volatile private var halt = false

    private fun list(kind: Int, types: Set<Int>) = am.getDevices(kind).filter { it.type in types }
    private fun name(d: AudioDeviceInfo) = if (d.type == AudioDeviceInfo.TYPE_BUILTIN_MIC) "phone mic" else d.productName.toString().removePrefix("USB-Audio - ")
    private fun channels(d: AudioDeviceInfo) = if (d.type in usb && (d.channelCounts.isEmpty() || d.channelCounts.max() >= 2)) 2 else 1

    /** Every output with every mic, best match first. */
    fun devices(): String {
        val mics = list(AudioManager.GET_DEVICES_INPUTS, ins).distinctBy { it.type to it.productName.toString() }
        val all = list(AudioManager.GET_DEVICES_OUTPUTS, outs).flatMap { o -> mics.map { i -> o to i } }
            .sortedBy { (o, i) -> if (i.type in usb && i.productName == o.productName) 0 else if (i.type in usb) 1 else 2 }
        return JSONArray(all.map { (o, i) ->
            JSONObject().put("id", "${i.id},${o.id}").put("key", "Android: ${name(o)}" + if (name(i) == name(o)) "" else ", ${name(i)}")
                .put("api", "Android").put("in", channels(i)).put("out", 2).put("rate", 48000)
        }).toString()
    }

    private class Pair(val rec: AudioRecord, val track: AudioTrack?, val inCh: Int) {
        fun close() { runCatching { rec.stop() }; rec.release(); track?.let { runCatching { it.pause(); it.flush(); it.stop() }; it.release() } }
    }

    @SuppressLint("MissingPermission")      // Phone.devices() asks for it before anything can be recorded
    private fun open(id: String, rate: Int, withOut: Boolean): Pair {
        val (i, o) = id.split(",").map { it.toInt() }
        val mic = am.getDevices(AudioManager.GET_DEVICES_INPUTS).find { it.id == i }; val out = am.getDevices(AudioManager.GET_DEVICES_OUTPUTS).find { it.id == o }
        check(mic != null && out != null) { "That audio interface isn't connected any more. Press Refresh." }
        val n = channels(mic); val raw = am.getProperty(AudioManager.PROPERTY_SUPPORT_AUDIO_SOURCE_UNPROCESSED) == "true"
        val rec = AudioRecord.Builder().setAudioSource(if (raw) MediaRecorder.AudioSource.UNPROCESSED else MediaRecorder.AudioSource.VOICE_RECOGNITION)
            .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_FLOAT).setSampleRate(rate).setChannelMask(if (n == 2) AudioFormat.CHANNEL_IN_STEREO else AudioFormat.CHANNEL_IN_MONO).build())
            .setBufferSizeInBytes(rate * 4 * n).build()
        try {
            check(rec.setPreferredDevice(mic)) { "Android refused that microphone" }
            if (!withOut) return Pair(rec, null, n)
            val track = AudioTrack.Builder().setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_FLOAT).setSampleRate(rate).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
                .setBufferSizeInBytes(rate * 8 / 4).setTransferMode(AudioTrack.MODE_STREAM).build()
            if (!track.setPreferredDevice(out)) { track.release(); error("Android refused that audio output") }
            return Pair(rec, track, n)
        } catch (e: Exception) { rec.release(); throw e }
    }

    private fun floats(b: ByteArray) = FloatArray(b.size / 4).also { ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer().get(it) }
    private fun bytes(f: FloatArray) = ByteBuffer.allocate(f.size * 4).order(ByteOrder.LITTLE_ENDIAN).also { it.asFloatBuffer().put(f) }.array()

    fun stop() { halt = true }

    /** Returns what the mic heard, starting from the moment the first sample was played. */
    fun run(id: String, rate: Int, play: ByteArray, ch: Int): ByteArray {
        halt = false; played = 0
        val x = floats(play); val frames = x.size / 2; val spare = rate; val y = FloatArray(frames + spare); val wanted = id.substringAfter(',').toInt()
        val p = open(id, rate, true); val track = p.track!!; var bad = false; var writer: Thread? = null
        try {
            p.rec.startRecording(); check(p.rec.recordingState == AudioRecord.RECORDSTATE_RECORDING) { "Another app is using the microphone" }
            track.play()
            writer = thread {
                var i = 0
                while (i < x.size && !halt) { val k = track.write(x, i, min(4096, x.size - i), AudioTrack.WRITE_BLOCKING); if (k < 0) { bad = true; halt = true } else i += k }
            }
            val buf = FloatArray(2048 * p.inCh); var n = 0; var clips = 0; var checked = false; val heard = AudioTimestamp(); val sent = AudioTimestamp(); var shift = 0L
            while (n < y.size && !halt) {
                val k = p.rec.read(buf, 0, buf.size, AudioRecord.READ_BLOCKING)
                if (k <= 0) { bad = true; break }
                for (j in 0 until k / p.inCh) if (n < y.size) { val v = buf[j * p.inCh + ch]; if (abs(v) > .995f) clips++; y[n++] = v }
                played = min(frames, track.playbackHeadPosition)
                if (clips >= 20) error("The mic input overloaded, so the sweep was stopped. Turn the mic gain down and try again.")
                // The first second is silent, so there is time to stop before a sweep comes out of the wrong place.
                if (!checked && n > rate / 2) {
                    checked = true
                    track.routedDevice?.let { check(it.id == wanted) { "Android sent the sound to ${it.productName} instead. Unplug and reconnect the interface, then press Refresh." } }
                }
                if (n > rate / 2 && track.getTimestamp(sent) && p.rec.getTimestamp(heard, AudioTimestamp.TIMEBASE_MONOTONIC) == AudioRecord.SUCCESS)
                    shift = heard.framePosition - sent.framePosition + (sent.nanoTime - heard.nanoTime) * rate / 1_000_000_000L
            }
            if (halt && !bad) error("Measurement stopped")
            if (bad || track.underrunCount > 0) error("Audio dropped out during the sweep. Close other audio apps and try again.")
            val from = (shift - rate / 50).coerceIn(0, spare.toLong()).toInt()      // 20 ms early, so nothing at the start is lost
            return bytes(y.copyOfRange(from, from + frames))
        } finally { halt = true; p.close(); writer?.join(1000) }
    }

    // ---- live level and spectrum
    private class Live(val pair: Pair) { val ring = FloatArray(1 shl 16); var count = 0L; @Volatile var on = true; val threads = ArrayList<Thread>() }
    private var live: Live? = null

    @Synchronized fun liveStart(id: String, rate: Int, play: ByteArray, ch: Int) {
        liveStop(); val x = floats(play); val l = Live(open(id, rate, x.isNotEmpty())); val wanted = id.substringAfter(',').toInt()
        try { l.pair.rec.startRecording(); check(l.pair.rec.recordingState == AudioRecord.RECORDSTATE_RECORDING) { "Another app is using the microphone" }; l.pair.track?.play() } catch (e: Exception) { l.pair.close(); throw e }
        l.threads += thread {
            val buf = FloatArray(1024 * l.pair.inCh)
            while (l.on) { val k = l.pair.rec.read(buf, 0, buf.size, AudioRecord.READ_BLOCKING); if (k <= 0) break; synchronized(l.ring) { for (j in 0 until k / l.pair.inCh) l.ring[(l.count++ and 0xFFFF).toInt()] = buf[j * l.pair.inCh + ch] } }
        }
        l.pair.track?.let { t -> l.threads += thread {
            val quiet = FloatArray(rate); t.write(quiet, 0, quiet.size, AudioTrack.WRITE_BLOCKING)      // half a second of silence, to see where Android sends it
            if (t.routedDevice?.id.let { it == null || it == wanted }) { var i = 0; while (l.on) { val k = t.write(x, i, min(4096, x.size - i), AudioTrack.WRITE_BLOCKING); if (k < 0) break; i = (i + k) % x.size } }
        } }
        live = l
    }
    @Synchronized fun liveStop() { val l = live ?: return; live = null; l.on = false; runCatching { l.pair.track?.pause(); l.pair.track?.flush() }; runCatching { l.pair.rec.stop() }; l.threads.forEach { it.join(1000) }; l.pair.close() }
    @Synchronized fun liveCount() = live?.let { synchronized(it.ring) { it.count } } ?: 0L
    /** The last 65536 samples, oldest first. */
    @Synchronized fun liveData(): ByteArray { val l = live ?: return ByteArray(4 shl 16); return synchronized(l.ring) { val at = (l.count and 0xFFFF).toInt(); bytes(l.ring.copyOfRange(at, l.ring.size) + l.ring.copyOfRange(0, at)) } }
}
