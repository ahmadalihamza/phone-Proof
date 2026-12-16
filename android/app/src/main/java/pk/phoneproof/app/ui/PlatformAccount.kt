package pk.phoneproof.app.ui

import pk.phoneproof.app.BuildConfig

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import pk.phoneproof.app.InspectionViewModel
import pk.phoneproof.app.data.Api
import java.math.BigDecimal
import java.util.UUID

@Composable
internal fun PlatformAccount(vm: InspectionViewModel, session: ScreenSession, section: String) {
    if (BuildConfig.PLAY_DISTRIBUTION && section == "credits") return
    val context = LocalContext.current
    val api = remember(session) { session.api(context) }
    val scope = rememberCoroutineScope()
    var loading by remember { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var message by remember { mutableStateOf<String?>(null) }
    var data by remember { mutableStateOf<JSONObject?>(null) }
    var refresh by remember { mutableIntStateOf(0) }

    suspend fun load(): JSONObject = withContext(Dispatchers.IO) {
        when (section) {
            "credits" -> {
                val offers = JSONObject(api.call("credits/offers"))
                offers.put("wallet", JSONObject(api.call("credits/wallet")))
            }
            "notifications" -> JSONObject().put("rows", JSONArray(api.call("account/notices")))
            "support" -> JSONObject().put("rows", JSONArray(api.call("account/tickets")))
            else -> JSONObject(api.call("auth/me"))
        }
    }

    LaunchedEffect(session, refresh) {
        loading = true
        error = null
        try {
            val result = load()
            session.requireCurrent(vm)
            data = result
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            error = e.message ?: "Couldn't load this page."
        } finally {
            loading = false
        }
    }

    fun action(success: String, block: suspend Api.() -> Unit) {
        if (busy || loading) return
        busy = true
        error = null
        message = null
        scope.launch {
            try {
                session.requireCurrent(vm)
                withContext(Dispatchers.IO) { api.block() }
                session.requireCurrent(vm)
                message = success
                refresh++
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                error = e.message ?: "Couldn't complete the request."
            } finally {
                busy = false
            }
        }
    }

    if (loading || busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    message?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
    if (error != null && !busy && !loading) TextButton(onClick = { refresh++ }) { Text("Refresh") }
    val value = data ?: return
    val enabled = !busy && !loading
    when (section) {
        "credits" -> PersonalCredits(value, enabled, session, onHostedCheckout = { plan, key, provider, onCreated ->
            action("Opening checkout") {
                val tx = JSONObject(call("payments/create", "POST", JSONObject()
                    .put("plan_id", plan).put("provider", provider).put("idempotency_key", key)))
                val txId = tx.getString("id")
                val url = tx.optString("checkout_url")
                withContext(Dispatchers.Main) {
                    onCreated(txId)
                    if (url.isNotBlank()) context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                }
            }
        }, onVerifySafepay = { txId, onDone ->
            action("Checking payment") {
                val res = JSONObject(call("payments/$txId/reconcile", "POST"))
                val settled = res.optString("status") != "PENDING"
                withContext(Dispatchers.Main) {
                    if (settled) onDone()
                    vm.notice.value = if (res.optString("status") == "PAID") "Report credit added." else "Payment status: ${res.optString("status")}"
                }
            }
        }, onOpenSafepayAgain = { txId ->
            action("Reopening checkout") {
                val res = JSONObject(call("payments/$txId/checkout-url", "POST"))
                val url = res.optString("checkout_url")
                withContext(Dispatchers.Main) {
                    if (url.isNotBlank()) context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                }
            }
        }) { plan, key, complete ->
            action("Sandbox order settled.") {
                val tx = JSONObject(call("payments/create", "POST", JSONObject()
                    .put("plan_id", plan).put("provider", "development").put("idempotency_key", key)))
                call("payments/"+tx.getString("id")+"/development-settle","POST",JSONObject().put("outcome","PAID"))
                withContext(Dispatchers.Main) { complete() }
            }
        }
        "profile" -> {
            var name by rememberSaveable(session.generation, session.origin) {
                mutableStateOf(value.optString("display_name").takeUnless { it == "null" }.orEmpty())
            }
            Text(value.getString("email"))
            OutlinedTextField(name,{ name = it.take(80) },Modifier.fillMaxWidth(),enabled=enabled,
                label={ Text("Display name") },singleLine=true)
            Button(enabled=enabled,onClick={
                val submitted = name.trim()
                action("Profile saved.") { call("account/profile","POST",JSONObject().put("display_name",submitted)) }
            }) { Text("Save name") }
        }
        "notifications" -> {
            val rows = value.getJSONArray("rows")
            if(rows.length()==0) Text("No notifications.")
            for(i in 0 until rows.length()) {
                val row = rows.getJSONObject(i)
                QuietCard {
                    Text(row.getString("message"))
                    if(!row.getBoolean("seen")) TextButton(enabled=enabled,onClick={
                        action("Notification marked read.") { call("account/notices/"+row.getString("id")+"/read","POST",JSONObject()) }
                    }) { Text("Mark read") }
                }
            }
        }
        "support" -> {
            var text by rememberSaveable { mutableStateOf("") }
            var removal by rememberSaveable { mutableStateOf(false) }
            OutlinedTextField(text,{ text = it.take(500) },Modifier.fillMaxWidth(),enabled=enabled,
                label={ Text(if(removal) "Account removal request" else "How can we help?") })
            TextButton(enabled=enabled,onClick={ removal = !removal }) {
                Text(if(removal) "Contact support instead" else "Request account removal")
            }
            Button(enabled=enabled && text.trim().length >= 2,onClick={
                val body = JSONObject().put("kind",if(removal) "ACCOUNT_REMOVAL" else "SUPPORT").put("message",text.trim())
                action("Request sent.") {
                    call("account/tickets","POST",body)
                    withContext(Dispatchers.Main) { text = "" }
                }
            }) { Text("Send request") }
            val rows = value.getJSONArray("rows")
            for(i in 0 until rows.length()) {
                val row = rows.getJSONObject(i)
                QuietCard {
                    Text(row.getString("message"))
                    Text(if(row.isNull("resolution")) "Awaiting reply" else row.getString("resolution"),
                        style=MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun PersonalCredits(value: JSONObject, enabled: Boolean, session: ScreenSession,
                            onHostedCheckout: (String, String, String, (String) -> Unit) -> Unit,
                            onVerifySafepay: (String, () -> Unit) -> Unit,
                            onOpenSafepayAgain: (String) -> Unit,
                            checkout: (String,String,()->Unit)->Unit) {
    val wallet = value.getJSONObject("wallet")
    val offers = value.getJSONArray("offers")
    val sandbox = value.getBoolean("sandbox")
    val providers = value.optJSONArray("providers") ?: JSONArray()
    val safepayEnv = value.optString("safepay_environment", "")
    val safepay = pk.phoneproof.app.BuildConfig.DEBUG && safepayEnv=="sandbox" &&
        (0 until providers.length()).any { providers.getString(it) == "safepay" }
    val creem = pk.phoneproof.app.BuildConfig.DEBUG &&
        (0 until providers.length()).any { providers.getString(it) == "creem" }
    val creemLive = pk.phoneproof.app.BuildConfig.DIRECT_CREEM_CHECKOUT &&
        (0 until providers.length()).any { providers.getString(it) == "creem_live" }
    var pending by rememberSaveable(session.generation, session.origin) { mutableStateOf<String?>(null) }
    var key by rememberSaveable(session.generation, session.origin) { mutableStateOf<String?>(null) }
    var pendingSafepayTx by rememberSaveable(session.generation, session.origin) { mutableStateOf<String?>(null) }
    val lifecycle = LocalLifecycleOwner.current.lifecycle

    DisposableEffect(lifecycle, session) {
        val observer = LifecycleEventObserver { _, event ->
            val txId = pendingSafepayTx
            if (event == Lifecycle.Event.ON_RESUME && txId != null && enabled) {
                onVerifySafepay(txId) { pendingSafepayTx = null }
            }
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }

    Text(wallet.getInt("balance").toString()+" report credits",style=MaterialTheme.typography.titleLarge)
    if (pendingSafepayTx != null) {
        QuietCard {
            Text("Payment pending", style = MaterialTheme.typography.titleMedium)
            Text("Complete checkout in your browser, then tap Check payment.", style = MaterialTheme.typography.bodySmall)
            Button(enabled = enabled, onClick = {
                pendingSafepayTx?.let { txId -> onVerifySafepay(txId) { pendingSafepayTx = null } }
            }, modifier = Modifier.fillMaxWidth()) { Text("Check payment") }
            TextButton(enabled = enabled, onClick = {
                pendingSafepayTx?.let { onOpenSafepayAgain(it) }
            }) { Text("Reopen checkout") }
        }
    }
    if (!sandbox && !safepay && !creem && !creemLive) Text("Purchases are unavailable on this server.")
    for (idx in 0 until offers.length()) {
        val offer = offers.getJSONObject(idx)
        val plan = offer.getString("id")
        val provider = offer.optString("provider")
        val isCreem = provider == "creem" || provider == "creem_live"
        if ((provider == "creem" && !creem) || (provider == "creem_live" && !creemLive)) continue
        val price = BigDecimal.valueOf(offer.getLong("amount_minor"),2).stripTrailingZeros().toPlainString()
        QuietCard {
            Text(offer.getString("name"),style=MaterialTheme.typography.titleMedium)
            Text(offer.getString("currency")+" "+price+" · "+offer.getInt("quantity")+" report credit(s)")
            if ((safepay || isCreem) && pendingSafepayTx==null) {
                Button(enabled=enabled,onClick={
                    val idempotency=UUID.randomUUID().toString()
                    onHostedCheckout(plan,idempotency,if(isCreem) provider else "safepay") { txId -> pendingSafepayTx=txId }
                },modifier=Modifier.fillMaxWidth()) {
                    Text(when (provider) {
                        "creem" -> "Pay with Creem in test mode"
                        "creem_live" -> "Pay with Creem"
                        else -> "Buy with Safepay (Sandbox)"
                    })
                }
            }
            if (sandbox && !isCreem && pending==null) OutlinedButton(enabled=enabled,onClick={
                key=UUID.randomUUID().toString()
                pending=plan
            }) { Text("Order in sandbox") }
            if (sandbox && pending==plan) {
                Text("Test payment · no real charge",style=MaterialTheme.typography.bodySmall)
                Button(enabled=enabled,onClick={
                    checkout(plan,requireNotNull(key)) { pending=null;key=null }
                }) { Text("Confirm sandbox order") }
            }
        }
    }
    val entries = wallet.getJSONArray("entries")
    if (entries.length()>0) Text("Recent activity",style=MaterialTheme.typography.titleMedium)
    for (idx in 0 until minOf(entries.length(),10)) {
        val item=entries.getJSONObject(idx)
        Text(item.getString("kind").lowercase().replaceFirstChar(Char::uppercaseChar)+" · "+item.getInt("quantity"))
    }
}
