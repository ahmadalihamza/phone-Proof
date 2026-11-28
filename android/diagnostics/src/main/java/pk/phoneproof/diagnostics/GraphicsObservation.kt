package pk.phoneproof.diagnostics

import android.content.Context
import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.GLES20
import android.os.BatteryManager
import android.os.PowerManager
import android.os.SystemClock
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import java.nio.ByteBuffer

/** Small offscreen rendering and readback observation, independent of display inspection. */
internal object GraphicsObservation {
    suspend fun collect(context: Context): Map<String, String> {
        val power = context.getSystemService(PowerManager::class.java)
        val battery = context.getSystemService(BatteryManager::class.java)
        fun unsafe(): Boolean = power.currentThermalStatus >= PowerManager.THERMAL_STATUS_SEVERE ||
            battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY) in 0..9

        if (unsafe()) return unavailable("DEFERRED_DEVICE_CONDITION")
        val display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY)
        if (display == EGL14.EGL_NO_DISPLAY || !EGL14.eglInitialize(display, null, 0, null, 0))
            return unavailable("EGL_DISPLAY_UNAVAILABLE")

        var surface = EGL14.EGL_NO_SURFACE
        var rendererContext = EGL14.EGL_NO_CONTEXT
        try {
            val configs = arrayOfNulls<EGLConfig>(1)
            val count = IntArray(1)
            val attributes = intArrayOf(
                EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT,
                EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT,
                EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8,
                EGL14.EGL_ALPHA_SIZE, 8, EGL14.EGL_NONE
            )
            if (!EGL14.eglChooseConfig(display, attributes, 0, configs, 0, configs.size, count, 0) || count[0] == 0)
                return unavailable("RGBA_PBUFFER_CONFIG_UNAVAILABLE")
            val config = configs[0] ?: return unavailable("CONFIG_UNAVAILABLE")
            rendererContext = EGL14.eglCreateContext(display, config, EGL14.EGL_NO_CONTEXT,
                intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE), 0)
            surface = EGL14.eglCreatePbufferSurface(display, config,
                intArrayOf(EGL14.EGL_WIDTH, 16, EGL14.EGL_HEIGHT, 16, EGL14.EGL_NONE), 0)
            if (rendererContext == EGL14.EGL_NO_CONTEXT || surface == EGL14.EGL_NO_SURFACE ||
                !EGL14.eglMakeCurrent(display, surface, surface, rendererContext))
                return unavailable("PBUFFER_CONTEXT_UNAVAILABLE")

            val evidence = mutableMapOf(
                "gpu_renderer" to GLES20.glGetString(GLES20.GL_RENDERER).orEmpty().take(128),
                "gpu_vendor" to GLES20.glGetString(GLES20.GL_VENDOR).orEmpty().take(128),
                "gpu_render_api" to GLES20.glGetString(GLES20.GL_VERSION).orEmpty().take(128),
                "gpu_probe_method" to "RGBA clear and one-pixel readback on a 16x16 OpenGL ES pbuffer"
            )
            val rgba = ByteBuffer.allocateDirect(4)
            val durationsMs = mutableListOf<Double>()
            repeat(5) { frame ->
                currentCoroutineContext().ensureActive()
                if (unsafe()) return evidence + unavailable("DEFERRED_DEVICE_CONDITION")
                val red = frame % 2
                rgba.clear()
                val start = SystemClock.elapsedRealtimeNanos()
                GLES20.glClearColor(red.toFloat(), (1 - red).toFloat(), 0f, 1f)
                GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT)
                GLES20.glReadPixels(8, 8, 1, 1, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, rgba)
                val end = SystemClock.elapsedRealtimeNanos()
                if (GLES20.glGetError() != GLES20.GL_NO_ERROR) return evidence + unavailable("READBACK_UNAVAILABLE")
                val expected = listOf(255 * red, 255 * (1 - red), 0, 255)
                if (expected.indices.any { (rgba.get(it).toInt() and 255) != expected[it] })
                    return evidence + unavailable("UNEXPECTED_PIXEL")
                if (frame > 0) durationsMs += (end - start) / 1_000_000.0
            }
            evidence["gpu_probe_status"] = "READBACK_MATCHED"
            evidence["gpu_timed_frames"] = durationsMs.size.toString()
            evidence["gpu_mean_clear_readback_ms"] = durationsMs.average().toString()
            return evidence
        } finally {
            EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
            if (surface != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(display, surface)
            if (rendererContext != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(display, rendererContext)
            EGL14.eglTerminate(display)
            EGL14.eglReleaseThread()
        }
    }

    private fun unavailable(reason: String) = mapOf("gpu_probe_status" to reason)
}
