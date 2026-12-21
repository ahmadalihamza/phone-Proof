package pk.phoneproof.app.ui

import org.junit.Assert.*
import org.junit.Test
import pk.phoneproof.diagnostics.DiagnosticStatus

class ResultPresentationTest {
    @Test fun observationsAndHumanAssessmentsRemainDistinct() {
        assertEquals("Recorded", outcomeLabel(DiagnosticStatus.PASS, scored = false, confirmed = false))
        assertEquals("Passed · Inspector confirmed", outcomeLabel(DiagnosticStatus.PASS, scored = true, confirmed = true))
        assertEquals("Not checked", outcomeLabel(null, false, true))
        assertEquals("Skipped", outcomeLabel(DiagnosticStatus.SKIPPED_BY_USER, true, true))
        assertEquals("Access unavailable", outcomeLabel(DiagnosticStatus.NOT_ACCESSIBLE, false, false))
    }

    @Test fun unitsAreSpecificToTheProbeAndMissingDataIsNotZero() {
        assertEquals("−355 mA", reading("battery.current_now", "value", "-355000"))
        assertEquals("4.12 V", reading("battery.voltage", "value", "4120.0"))
        assertEquals("29.6 °C", reading("battery.temperature", "celsius", "29.6"))
        assertEquals("USB", reading("battery.plugged", "value", "2.0"))
        assertEquals("2.0", reading("system.model", "value", "2.0"))
        assertEquals("Unavailable", reading("battery.voltage", "value", "NaN"))
        assertEquals("Unavailable", reading("battery.current_now", "value", "-2147483648"))
        assertEquals("Unavailable", reading("sensor.x", "observed_rate_hz", "unavailable"))
    }

    @Test fun resultSearchSupportsTitleCategoryAndStableId() {
        assertTrue(matchesCheck("Battery level", "battery.level", "battery", " LEVEL "))
        assertTrue(matchesCheck("Grid", "touch.grid", "touch", "touch.g"))
        assertTrue(matchesCheck("Focus", "lens.0", "camera", "Camera"))
        assertFalse(matchesCheck("Grid", "touch.grid", "touch", "microphone"))
    }
}
