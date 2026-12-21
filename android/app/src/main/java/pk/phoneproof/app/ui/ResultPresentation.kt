package pk.phoneproof.app.ui

import pk.phoneproof.diagnostics.DiagnosticDefinition
import pk.phoneproof.diagnostics.DiagnosticResult
import pk.phoneproof.diagnostics.DiagnosticStatus
import java.util.Locale

internal fun matchesCheck(title: String, id: String, category: String, query: String): Boolean {
    val needle = query.trim()
    return title.contains(needle, true) || id.contains(needle, true) || category.contains(needle, true)
}

internal fun outcomeLabel(status: DiagnosticStatus?, scored: Boolean, confirmed: Boolean): String {
    val label = when (status) {
        DiagnosticStatus.PASS -> if (scored) "Passed" else "Recorded"
        DiagnosticStatus.FAIL -> "Problem found"
        DiagnosticStatus.NOT_SUPPORTED -> "Not supported"
        DiagnosticStatus.NOT_ACCESSIBLE -> "Access unavailable"
        DiagnosticStatus.SKIPPED_BY_USER -> "Skipped"
        DiagnosticStatus.INCONCLUSIVE -> "Needs another try"
        null -> "Not checked"
    }
    return if (confirmed && (status == DiagnosticStatus.PASS || status == DiagnosticStatus.FAIL))
        "$label · Inspector confirmed" else label
}

internal fun DiagnosticDefinition.resultLabel(result: DiagnosticResult?) = outcomeLabel(
    result?.status, weight > 0, result?.evidence?.get("confirmation_method") == "USER_CONFIRMED" ||
        result?.measuredValue?.get("confirmation_method") == "USER_CONFIRMED"
)

/** Presentation only. Preserve original units and precision in stored/signed evidence. */
internal fun reading(id: String, key: String, raw: String): String {
    fun format(value: Double, unit: String): String {
        val number = "%.3f".format(Locale.ROOT, value).trimEnd('0').trimEnd('.').replace('-', '−')
        return "$number $unit"
    }
    val n = raw.toDoubleOrNull()?.takeIf { it.isFinite() }
    if (key == "value" && id.startsWith("battery.") && id !in setOf("battery.present", "battery.low", "battery.technology")) {
        if (n == null || n == Int.MIN_VALUE.toDouble()) return "Unavailable"
        when (id) {
            "battery.voltage" -> return if (n > 0) format(n / 1000, "V") else "Unavailable"
            "battery.current_now", "battery.current_average" -> return format(n / 1000, "mA")
            "battery.charge_counter" -> return format(n / 1000, "mAh")
            "battery.plugged" -> return when (n) {
                0.0 -> "Unplugged"; 1.0 -> "AC"; 2.0 -> "USB"; 4.0 -> "Wireless"; 8.0 -> "Dock"
                else -> "Unknown source"
            }
            "battery.status" -> return when (n) {
                2.0 -> "Charging"; 3.0 -> "Discharging"; 4.0 -> "Not charging"; 5.0 -> "Full"
                else -> "Unknown"
            }
            "battery.health" -> return when (n) {
                2.0 -> "Android reports good"; 3.0 -> "Overheating"; 4.0 -> "Dead"
                5.0 -> "Overvoltage"; 6.0 -> "Unspecified failure"; 7.0 -> "Cold"
                else -> "Unknown"
            }
        }
    }
    val unit = when {
        key == "celsius" || key.endsWith("_c") -> "°C"
        key == "hz_reported" || key.endsWith("_hz") -> "Hz"
        key.endsWith("_ms") -> "ms"
        key.endsWith("_ma") -> "mA"
        key.endsWith("_mah") -> "mAh"
        key.endsWith("_v") -> "V"
        key == "accuracy_m" -> "m"
        key == "percent" || key.endsWith("_percent") -> "%"
        key in setOf("bytes", "bytes_verified") || key.endsWith("_bytes") -> "B"
        key == "nanowatt_hours" -> "nWh"
        key in setOf("pixels", "dpi", "days") -> key
        else -> return when (raw) { "true" -> "Yes"; "false" -> "No"; else -> raw.ifBlank { "Unavailable" } }
    }
    if (n == null) return "Unavailable"
    if (unit == "B" && n >= 1048576) return format(n / 1048576, "MiB")
    return format(n, unit)
}

private val highlights = listOf("value", "celsius", "percent", "hz_reported", "pixels", "dpi", "days",
    "nanowatt_hours", "coverage_percent", "observed_rate_hz", "samples", "accuracy_m", "bytes_verified",
    "bytes", "performance_snapshot_ms", "vibration_requested_ms", "transport", "file_bytes")

internal fun primaryReading(id: String, values: Map<String, String>): String? =
    highlights.firstNotNullOfOrNull { key ->
        values[key]?.takeIf { it.isNotBlank() && it.length <= 90 && !it.startsWith("{") }?.let {
            val label = when (key) {
                "coverage_percent" -> "Coverage · "
                "observed_rate_hz" -> "Observed rate · "
                "samples" -> "Samples · "
                "accuracy_m" -> "Reported accuracy · "
                "vibration_requested_ms" -> "Requested · "
                else -> ""
            }
            label + reading(id, key, it)
        }
    }
