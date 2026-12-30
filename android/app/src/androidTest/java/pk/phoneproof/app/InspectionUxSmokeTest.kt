package pk.phoneproof.app

import android.graphics.Bitmap
import android.view.KeyEvent
import android.view.InputDevice
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.view.inspector.WindowInspector
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.text.AnnotatedString
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.ViewModelProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.encodeToString
import org.junit.After
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import pk.phoneproof.app.data.LocalInspection
import pk.phoneproof.app.ui.TouchInspectionView
import pk.phoneproof.diagnostics.*
import java.io.File
import java.time.Instant
import java.util.UUID

/**
 * Real Activity/navigation/Room/component tests in the isolated verification package.
 * Input automation checks software behavior, never physical panel quality. No account
 * is created and no pre-existing data, endpoint or credentials are changed.
 */
@RunWith(AndroidJUnit4::class)
class InspectionUxSmokeTest {
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()
    private lateinit var vm: InspectionViewModel
    private var baselineIds: Set<String> = emptySet()
    private val createdIds = mutableSetOf<String>()

    @Before fun requireIsolatedSignedOutSession() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        assumeTrue("UI tests require an isolated QA package",
            context.packageName.endsWith(".verification") || context.packageName.endsWith(".platformqa"))
        check(!context.getSystemService(android.app.KeyguardManager::class.java).isKeyguardLocked) { "Unlock the physical phone before running UI acceptance." }
        compose.activityRule.scenario.onActivity { it.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
        compose.runOnIdle { vm = ViewModelProvider(compose.activity)[InspectionViewModel::class.java] }
        assumeTrue("Existing signed-in sessions are preserved; run UI tests signed out", vm.api.vault.snapshot().tokens == null)
        baselineIds = runBlocking(Dispatchers.IO) { vm.db.dao().inspections().map { it.id }.toSet() }
    }

    @After fun removeOnlyExactTestOwnedInspections() {
        if(!::vm.isInitialized)return
        if(createdIds.isEmpty())return
        check(createdIds.none { it in baselineIds }) { "Refusing to delete a pre-existing inspection" }
        compose.runOnIdle { vm.stop(); vm.selected.value = null }
        compose.waitUntil(10_000) { vm.busy.value == null }
        runBlocking(Dispatchers.IO) {
            for(id in createdIds) {
                // Exact parameterized keys only; foreign keys remove this fixture's results/report.
                vm.db.openHelper.writableDatabase.delete("inspections", "id = ?", arrayOf(id))
            }
            assertEquals(baselineIds, vm.db.dao().inspections().map { it.id }.toSet())
        }
    }

    @Test fun googleSignInVisibleWithoutCapabilitiesOnLoginAndRegistration() {
        // Isolated QA build with no server listening on the approved loopback endpoint.
        assumeTrue(vm.api.baseUrl=="http://127.0.0.1:18768/api/v1/")
        tab("Account").performClick()
        val google=compose.onNodeWithText("Continue with Google")
        google.assertIsDisplayed().assertIsEnabled().performClick()
        compose.waitUntil(25000) {
            compose.onAllNodesWithText("Check your connection, then tap Continue with Google again.").fetchSemanticsNodes().isNotEmpty()
        }
        google.assertIsEnabled()
        compose.onNodeWithText("Create an account").performScrollTo().performClick()
        google.performScrollTo().assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithText("Already have an account? Sign in").performScrollTo().performClick()
        google.performScrollTo().assertIsDisplayed().assertIsEnabled()
    }

    @Test fun guestEntryRejectsOtherCodesWithoutAccountOrCamera() {
        assumeTrue(vm.api.vault.guestDraft()==null)
        compose.onNodeWithText("Join shop inspection").performScrollTo().performClick()
        compose.waitUntil(10000) { compose.onAllNodesWithText("Scan shop QR").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("Scan shop QR").assertIsDisplayed()
        compose.onNode(hasSetTextAction()).performTextInput("A".repeat(20))
        compose.onNodeWithText("Review invitation").assertIsNotEnabled()
        compose.onNode(hasSetTextAction()).performTextReplacement("g1-"+"aaaa ".repeat(5))
        compose.onNodeWithText("Review invitation").assertIsEnabled()
        compose.onNodeWithText("Close").performScrollTo().performClick()
        tab("Inspect").assertIsSelected()
        assertNull(vm.api.vault.snapshot().tokens)
        assertEquals(baselineIds,runBlocking(Dispatchers.IO){ vm.db.dao().inspections().map { it.id }.toSet() })
    }

    @Test fun homeShowsThreeDestinationsAndClearActions() {
        tab("Inspect").assertIsSelected()
        tab("Reports").assertExists()
        tab("Account").assertExists()
        compose.onAllNodes(tabRole()).assertCountEquals(3)
        compose.onNodeWithText("Start inspection").assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithText("Scan another phone").assertIsDisplayed()
        compose.onNodeWithText("Device info").assertDoesNotExist()
        assertConcisePrimaryCopy()
        saveScreenshot("home")
    }

    @Test fun firstInspectionGuideAndPrivacyWorkWhileSignedOut() {
        assumeTrue("The first inspection guide requires an empty home",
            runBlocking(Dispatchers.IO) { vm.db.dao().inspections().none(vm::canView) })
        compose.onNodeWithText("How inspection works").performClick()
        compose.onNodeWithText("Your first inspection").assertIsDisplayed()
        compose.onNodeWithText("Device self-checks run first.").assertIsDisplayed()
        compose.onNodeWithText("Close").performClick()
        tab("Account").performClick()
        compose.onNodeWithText("Privacy & permissions").performScrollTo().performClick()
        compose.onNodeWithText("Shop sharing").assertIsDisplayed()
        compose.onNodeWithText("Anyone with the report link can see its public summary.").assertExists()
        compose.onNodeWithText("Close").performClick()
        compose.onNodeWithText("Privacy & permissions").assertExists()
    }

    @Test fun localAndCloudViewsRespectOwnershipAndDiscardAccountFormDrafts() {
        val privateModel = "OTHER_ACCOUNT_PRIVATE_UI_FIXTURE"
        val fixtureId = UUID.randomUUID().toString()
        val profile = CapabilityProfile(36, emptyMap(), emptyList(), emptyMap(), mapOf("model" to privateModel))
        runBlocking(Dispatchers.IO) {
            vm.db.dao().create(LocalInspection(fixtureId, Instant.now().toString(), DiagnosticRegistry.json.encodeToString(profile),
                ownerId = UUID.randomUUID().toString(), serverUrl = "https://private-ui-fixture.example.invalid/api/v1/"))
        }
        createdIds.add(fixtureId)
        compose.waitUntil(5_000) { vm.inspections.value.any { it.id == fixtureId } }
        assertFalse(vm.canView(runBlocking(Dispatchers.IO) { requireNotNull(vm.db.dao().inspection(fixtureId)) }))
        tab("Reports").performClick()
        tab("On phone").assertIsSelected()
        compose.onNodeWithText("On this phone").assertIsDisplayed()
        compose.onNodeWithText(privateModel).assertDoesNotExist()
        tab("Cloud").performClick()
        compose.onNodeWithText("Sign in to view your reports.").assertIsDisplayed()
        assertConcisePrimaryCopy()

        tab("Account").performClick()
        compose.onNode(hasSetTextAction() and hasText("Email")).performTextInput("ux-smoke@example.invalid")
        compose.onNode(hasText("Sign in") and hasClickAction()).assertIsNotEnabled()
        compose.onNode(hasSetTextAction() and hasText("Password")).performTextInput("smoke-only-password")
        compose.onNode(hasText("Sign in") and hasClickAction()).assertIsEnabled()
        compose.runOnIdle {
            val activity = compose.activity
            activity.getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(activity.window.decorView.windowToken, 0)
        }
        tab("Inspect").performClick()
        compose.onNodeWithText("Start inspection").assertIsDisplayed()
        compose.onNodeWithText(privateModel).assertDoesNotExist()
        tab("Account").performClick()
        compose.onNodeWithText("ux-smoke@example.invalid").assertDoesNotExist()
        for(label in listOf("Email", "Password"))compose.onNode(hasSetTextAction() and hasText(label))
            .assert(SemanticsMatcher.expectValue(SemanticsProperties.EditableText, AnnotatedString("")))
        assertNull(vm.api.vault.snapshot().tokens)
    }

    @Test fun stagesKeepGuidedChecksUnverifiedAndPartialReportSurvivesRecreation() {
        val id = startInspection()
        compose.onNodeWithText("Check this phone").assertIsDisplayed()
        compose.onNodeWithText("stages reviewed", substring = true).assertExists()
        compose.onNodeWithText("Continue · Display").assertIsDisplayed()
        compose.onNodeWithText("Checks").assertDoesNotExist()
        compose.onNodeWithText("Device info").assertDoesNotExist()
        compose.onNodeWithText("Build fingerprint").assertDoesNotExist()
        assertConcisePrimaryCopy()
        saveScreenshot("inspection-stages")

        val rows = results(id)
        val guided = vm.definitions().filter { it.weight > 0 && it.mode != "AUTOMATIC" }.map { it.id }.toSet()
        assertTrue(guided.contains("display.white"))
        assertFalse("Unviewed display inspection must remain unrecorded", rows.any { it.checkId == "display.white" })
        assertTrue("Device self-checks must not invent measured manual outcomes", rows.filter { it.checkId in guided }
            .all { it.status in setOf(DiagnosticStatus.NOT_SUPPORTED, DiagnosticStatus.NOT_ACCESSIBLE) })

        compose.onNodeWithText("Save partial report").performClick()
        compose.waitUntil(10_000) { runBlocking(Dispatchers.IO) { vm.db.dao().report(id) != null } && vm.busy.value == null }
        tab("Reports").performClick()
        tab("On phone").assertIsSelected()
        compose.onAllNodesWithText("View summary").onFirst().performClick()
        val localLabel = compose.onNodeWithText("Saved on this phone · Not server verified")
        compose.waitUntil(10_000) { localLabel.isDisplayed() }
        localLabel.assertIsDisplayed()
        compose.onNodeWithText("Share local PDF").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Close").performScrollTo().performClick()
        val savedHash = runBlocking(Dispatchers.IO) { requireNotNull(vm.db.dao().report(id)).payloadHash }
        compose.runOnIdle { vm.selected.value = null }
        compose.onAllNodesWithText("Resume").onFirst().performClick()
        compose.waitUntil(5_000) { vm.selected.value?.id == id }
        compose.activityRule.scenario.recreate()
        compose.waitUntil(15_000) { compose.onAllNodesWithText("Continue · Display").fetchSemanticsNodes().isNotEmpty() }
        compose.runOnIdle {
            vm = ViewModelProvider(compose.activity)[InspectionViewModel::class.java]
            assertEquals(id, vm.selected.value?.id)
        }
        assertEquals(savedHash, runBlocking(Dispatchers.IO) { requireNotNull(vm.db.dao().report(id)).payloadHash })
        assertEquals(baselineIds.size + 1, runBlocking(Dispatchers.IO) { vm.db.dao().inspections().size })
        assertNull(vm.api.vault.snapshot().tokens)
    }

    @Test fun fullscreenPatternsAndTouchRestoreWindowAndNeverPassUnconfirmedObservations() {
        val id = startInspection()
        val normalWindow = windowState()
        compose.onNodeWithText("Continue · Display").performClick()
        compose.onNodeWithText("Start display inspection").performClick()
        repeat(10) { patternIndex ->
            compose.onNodeWithTag("display-pattern").assertIsDisplayed()
            assertFullscreen("display-pattern")
            compose.onAllNodes(hasText("Next pattern") and hasAnyAncestor(hasTestTag("display-inspection"))).assertCountEquals(0)
            compose.mainClock.advanceTimeBy(850)
            compose.waitForIdle()
            if(patternIndex == 8)assertEquals("Minimum pattern must request actual window dimming", 0.01f, dialogBrightness(), 0.001f)
            if(patternIndex == 9)assertEquals("Maximum pattern must request actual window brightness", 1f, dialogBrightness(), 0.001f)
            compose.onNodeWithTag("display-pattern").performClick()
        }
        compose.onNodeWithText("Display observations").assertIsDisplayed()
        assertEquals(WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE, dialogBrightness(), 0.001f)
        // Rendering all patterns alone is insufficient. Both inspector confirmations stay unchecked.
        compose.onNodeWithText("Save observations").performScrollTo().performClick()
        compose.waitUntil(10_000) { results(id).count { it.checkId.startsWith("display.") && it.evidence["workflow"] == "fullscreen_display_v1" } == 17 && vm.busy.value == null }
        assertTrue(results(id).filter { it.checkId.startsWith("display.") && it.evidence["workflow"] == "fullscreen_display_v1" }
            .all { it.status == DiagnosticStatus.INCONCLUSIVE })
        compose.onNodeWithTag("display-inspection").assertDoesNotExist()
        assertEquals(normalWindow, windowState())

        compose.onNodeWithTag("inspection-list").performScrollToNode(hasText("Touchscreen"))
        compose.onNodeWithText("Touchscreen").performClick()
        compose.onNodeWithText("Start touch examination").performClick()
        compose.onNodeWithTag("touch-surface").assertIsDisplayed()
        assertFullscreen("touch-surface")
        InstrumentationRegistry.getInstrumentation().sendKeyDownUpSync(KeyEvent.KEYCODE_BACK)
        compose.waitUntil(10_000) { results(id).count { it.checkId.startsWith("touch.") && it.evidence["workflow"] == "fullscreen_touch_v1" } == 14 && vm.busy.value == null }
        assertTrue("Unperformed touch gestures and untouched tiles must remain unverified", results(id)
            .filter { it.checkId.startsWith("touch.") && it.evidence["workflow"] == "fullscreen_touch_v1" }
            .all { it.status == DiagnosticStatus.INCONCLUSIVE })
        compose.onNodeWithTag("touch-inspection").assertDoesNotExist()
        assertEquals(normalWindow, windowState())
    }

    @Test fun touchBackSavesAndResumesAndCompletedGridEntersReview() {
        val id = startInspection()
        fun openTouch(label: String) {
            compose.onNodeWithTag("inspection-list").performScrollToNode(hasText("Touchscreen"))
            compose.onNodeWithText("Touchscreen").performClick()
            compose.onNodeWithText(label).performClick()
        }
        openTouch("Start touch examination")
        compose.runOnIdle {
            val view = touchView()
            val model = requireNotNull(view.observation)
            val middle = model.geometry.bounds(model.geometry.accessibleCells.elementAt(model.geometry.accessibleCells.size / 2))
            val point = (middle.left + middle.right) / 2 to (middle.top + middle.bottom) / 2
            view.touchEvent(100, MotionEvent.ACTION_DOWN, point)
            view.touchEvent(110, MotionEvent.ACTION_UP, point)
            assertEquals(1, model.cells.size)
        }
        InstrumentationRegistry.getInstrumentation().sendKeyDownUpSync(KeyEvent.KEYCODE_BACK)
        compose.waitUntil(10_000) { vm.selected.value?.touchCheckpoint != null && vm.busy.value == null }
        compose.onNodeWithTag("touch-inspection").assertDoesNotExist()
        assertEquals(DiagnosticStatus.INCONCLUSIVE, results(id).single { it.checkId == "touch.grid" }.status)
        compose.activityRule.scenario.recreate()
        openTouch("Resume touch examination")
        var points = emptyList<Pair<Float, Float>>()
        compose.runOnIdle {
            val view = touchView()
            val model = requireNotNull(view.observation)
            assertEquals(1, model.cells.size)
            points = model.geometry.accessibleCells.map { cell ->
                val bounds = model.geometry.bounds(cell)
                (1..19).asSequence().flatMap { row -> (1..19).asSequence().map { col ->
                    bounds.left + (bounds.right - bounds.left) * col / 20 to bounds.top + (bounds.bottom - bounds.top) * row / 20
                } }.first { (x,y) -> model.geometry.cell(x,y) == cell }
            }
            points.forEachIndexed { index, point ->
                val time = 1_000L + index * 20
                view.touchEvent(time, MotionEvent.ACTION_DOWN, point)
                view.touchEvent(time + 10, MotionEvent.ACTION_UP, point)
            }
            assertTrue(model.coverageComplete)
        }
        compose.onNodeWithText("Grid complete · hold two fingers").assertIsDisplayed()
        compose.runOnIdle {
            val view = touchView()
            val a = points[points.size / 4]; val b = points[points.size * 3 / 4]
            view.touchEvent(100_000, MotionEvent.ACTION_DOWN, a)
            view.touchEvent(100_010, MotionEvent.ACTION_POINTER_DOWN or (1 shl MotionEvent.ACTION_POINTER_INDEX_SHIFT), a, b)
            view.touchEvent(100_210, MotionEvent.ACTION_POINTER_UP or (1 shl MotionEvent.ACTION_POINTER_INDEX_SHIFT), a, b)
            view.touchEvent(100_220, MotionEvent.ACTION_UP, a)
        }
        compose.onNodeWithText("Touch observations").assertIsDisplayed()
        compose.onNodeWithText("Save observations").performScrollTo().performClick()
        compose.waitUntil(10_000) { vm.selected.value?.touchCheckpoint == null && vm.busy.value == null }
        compose.onNodeWithTag("touch-inspection").assertDoesNotExist()
        val latest = DiagnosticAttempts.latest(results(id))
        assertEquals(DiagnosticStatus.PASS, latest["touch.grid"]?.status)
        assertEquals(DiagnosticStatus.INCONCLUSIVE, latest["touch.three_finger"]?.status)
    }

    private fun touchView(): TouchInspectionView {
        fun find(view: View): TouchInspectionView? = when(view) {
            is TouchInspectionView -> view
            is ViewGroup -> (0 until view.childCount).firstNotNullOfOrNull { find(view.getChildAt(it)) }
            else -> null
        }
        return requireNotNull(WindowInspector.getGlobalWindowViews().firstNotNullOfOrNull(::find))
    }

    private fun TouchInspectionView.touchEvent(time: Long, action: Int, vararg points: Pair<Float, Float>) {
        val properties = Array(points.size) { index -> MotionEvent.PointerProperties().apply { id = index; toolType = MotionEvent.TOOL_TYPE_FINGER } }
        val coordinates = Array(points.size) { index -> MotionEvent.PointerCoords().apply { x = points[index].first; y = points[index].second; pressure = 1f } }
        val event = MotionEvent.obtain(time, time, action, points.size, properties, coordinates, 0, 0, 1f, 1f, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, 0)
        try { assertTrue(onTouchEvent(event)) } finally { event.recycle() }
    }

    private fun startInspection(): String {
        compose.onNodeWithText("Start inspection").performClick()
        compose.waitUntil(20_000) { vm.selected.value?.id?.let { it !in baselineIds } == true }
        val id = requireNotNull(vm.selected.value).id
        createdIds.add(id)
        compose.waitUntil(90_000) { vm.busy.value == null }
        compose.waitUntil(15_000) { compose.onAllNodesWithText("Continue · Display").fetchSemanticsNodes().isNotEmpty() }
        return id
    }

    private fun results(id: String) = runBlocking(Dispatchers.IO) { vm.db.dao().results(id) }
        .map { DiagnosticRegistry.json.decodeFromString<DiagnosticResult>(it.payload) }

    private data class WindowState(val brightness: Float, val flags: Int, val cutoutMode: Int, val barsVisible: Boolean?)
    private fun windowState(): WindowState {
        var state: WindowState? = null
        compose.runOnIdle {
            val window = compose.activity.window
            state = WindowState(window.attributes.screenBrightness, window.attributes.flags, window.attributes.layoutInDisplayCutoutMode,
                ViewCompat.getRootWindowInsets(window.decorView)?.isVisible(WindowInsetsCompat.Type.systemBars()))
        }
        return requireNotNull(state)
    }

    private fun dialogBrightness(): Float {
        var brightness: Float? = null
        compose.runOnIdle {
            val decor = compose.activity.window.decorView
            brightness = WindowInspector.getGlobalWindowViews().lastOrNull { it !== decor && it.isAttachedToWindow && it.isShown }
                ?.let { (it.layoutParams as? WindowManager.LayoutParams)?.screenBrightness }
        }
        return requireNotNull(brightness) { "Expected an actual fullscreen inspection dialog window" }
    }

    private fun assertFullscreen(tag: String) {
        val bounds = compose.onNodeWithTag(tag).fetchSemanticsNode().boundsInRoot
        val screen = compose.activity.windowManager.currentWindowMetrics.bounds
        assertEquals("Fullscreen surface must begin at the window's left edge", 0f, bounds.left, 1f)
        assertEquals("Fullscreen surface must begin at the window's top edge", 0f, bounds.top, 1f)
        assertEquals("Fullscreen surface must include the window width", screen.width().toFloat(), bounds.width, 1f)
        assertEquals("Fullscreen surface must include the window height", screen.height().toFloat(), bounds.height, 1f)
    }

    private fun tabRole() = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)
    private fun tab(label: String) = compose.onNode(tabRole() and hasText(label))

    private fun assertConcisePrimaryCopy() {
        fun texts(node: SemanticsNode): List<String> = node.config.getOrNull(SemanticsProperties.Text).orEmpty().map { it.text } + node.children.flatMap { texts(it) }
        val text = texts(compose.onRoot(useUnmergedTree = true).fetchSemanticsNode())
        assertTrue("Primary screens should not contain paragraph-length text blocks", text.none { it.length > 180 || "\n\n" in it })
        val technical = setOf("USER_CONFIRMED", "GUIDED_AUTOMATIC", "NOT_ACCESSIBLE", "PLATFORM_MEASUREMENT")
        assertTrue("Implementation statuses belong in optional details", text.none { value -> technical.any { it in value } })
    }

    private fun saveScreenshot(name: String) {
        val directory = File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir, "ux-smoke").apply { mkdirs() }
        File(directory, "$name.png").outputStream().use { stream ->
            check(compose.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, stream))
        }
    }
}
