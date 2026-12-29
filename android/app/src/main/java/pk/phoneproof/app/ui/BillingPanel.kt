package pk.phoneproof.app.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import pk.phoneproof.app.BuildConfig
import pk.phoneproof.app.InspectionViewModel
import pk.phoneproof.app.SelectionText
import java.io.File
import java.util.UUID

private data class BillingData(val entitlements:JSONObject,val plans:JSONObject,val transactions:JSONArray,
    val subscription:JSONObject?,val history:JSONArray)

@Composable
fun BillingPanel(vm:InspectionViewModel) {
    val session=rememberScreenSession(vm)
    key(session) {
        if(BuildConfig.PLAY_DISTRIBUTION || (BuildConfig.DIRECT_CREEM_CHECKOUT && session.origin!=BuildConfig.API_BASE_URL)) {
            ReportAccess(vm,session)
        } else if(BuildConfig.DIRECT_CREEM_CHECKOUT) {
            var revision by remember { mutableIntStateOf(0) }
            var card by rememberSaveable(session.generation,session.origin) { mutableStateOf(false) }
            Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                FilterChip(selected=!card,onClick={card=false},label={Text("Easypaisa")})
                FilterChip(selected=card,onClick={card=true},label={Text("Card & history")})
            }
            if(card) key(revision) { BillingContent(vm,session) }
            else TransferPanel(vm,session) { revision++ }
        }
        else BillingContent(vm,session)
    }
}

@Composable
private fun ReportAccess(vm:InspectionViewModel, session:ScreenSession) {
    val context=LocalContext.current
    var attempt by remember { mutableIntStateOf(0) }
    var access by remember { mutableStateOf<JSONObject?>(null) }
    var failed by remember { mutableStateOf(false) }
    LaunchedEffect(attempt) {
        failed=false
        try {
            val result=withContext(Dispatchers.IO) { JSONObject(session.api(context).call("billing/entitlements")) }
            session.requireCurrent(vm)
            access=result
        } catch(e:CancellationException) { throw e }
        catch(_:Exception) { failed=true }
    }
    if(failed) {
        Text("Couldn’t load report access.")
        TextButton(onClick={attempt++}) { Text("Retry") }
    } else if(access==null) LinearProgressIndicator(Modifier.fillMaxWidth())
    access?.let { e ->
        Text("Cloud reports remaining",style=MaterialTheme.typography.titleMedium)
        Text(e.getInt("remaining").toString(),style=MaterialTheme.typography.displaySmall)
        when(e.optString("source")) {
            "monthly_free" -> Text("${e.getInt("monthly_limit")} free each month · Resets ${e.getString("resets_at").take(10)} UTC")
            "trial" -> Text("Trial ends ${e.getString("trial_expires_at").take(10)}")
            "payment_required" -> if(e.optBoolean("verification_required")) Text("Verify your email for free monthly reports.")
            else -> Text(readableLabel(e.optString("source")))
        }
        Text("You can keep inspecting and saving results offline.")
    }
}

@Composable
private fun BillingContent(vm:InspectionViewModel,session:ScreenSession) {
    val context=LocalContext.current
    val api=remember(session) { session.api(context) }
    val busy by vm.busy.collectAsState()
    val selected by vm.selected.collectAsState()
    var data by remember { mutableStateOf<BillingData?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(false) }
    var refresh by remember { mutableIntStateOf(0) }
    var section by rememberSaveable(session.generation,session.origin) { mutableIntStateOf(if(BuildConfig.DIRECT_CREEM_CHECKOUT) 1 else 0) }
    var detailId by remember { mutableStateOf<String?>(null) }
    var promo by remember { mutableStateOf("") }
    var promoOpen by remember { mutableStateOf(false) }
    var cancelOpen by remember { mutableStateOf(false) }
    var renewalKey by rememberSaveable(session.generation,session.origin) { mutableStateOf(UUID.randomUUID().toString()) }
    var pendingSafepayId by rememberSaveable(session.generation,session.origin) { mutableStateOf<String?>(null) }
    val currentBusy by rememberUpdatedState(busy)
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle,session) {
        val observer=LifecycleEventObserver { _,event ->
            val pendingId=pendingSafepayId
            if(event==Lifecycle.Event.ON_RESUME&&pendingId!=null&&currentBusy==null) {
                vm.action("Checking payment") {
                    val result=withContext(Dispatchers.IO) { JSONObject(api.call("payments/$pendingId/reconcile","POST")) }
                    session.requireCurrent(vm)
                    val status=result.optString("status")
                    if(status!="PENDING")pendingSafepayId=null
                    refresh++
                    vm.notice.value=when(status) {
                        "PAID" -> if(result.optString("fulfillment_status")=="FULFILLED") "Payment confirmed." else "Payment received. Access needs review."
                        "PENDING" -> "Payment still pending. Tap Check payment after completing checkout."
                        else -> "Payment status: $status"
                    }
                }
            }
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }
    fun launchSafepayBrowser(txId:String,url:String) {
        session.requireCurrent(vm)
        if(BuildConfig.DIRECT_CREEM_CHECKOUT && !trustedCreemCheckout(url)) {
            vm.notice.value="Checkout link unavailable. Check Payments."
            return
        }
        pendingSafepayId=txId
        context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(url)))
    }
    LaunchedEffect(session,refresh) {
        loading=true;error=null
        try {
            val result=withContext(Dispatchers.IO) {
                val entitlement=JSONObject(api.call("billing/entitlements"))
                val plans=JSONObject(api.call("plans"))
                val transactions=JSONArray(api.call("transactions"))
                val subscription=api.call("subscriptions/current")
                val history=JSONArray(api.call("subscriptions/history"))
                BillingData(entitlement,plans,transactions,if(subscription=="null")null else JSONObject(subscription),history)
            }
            session.requireCurrent(vm);data=result
        } catch(e:CancellationException) { throw e }
        catch(_:Exception) { error="Billing could not be loaded. Check your connection and retry." }
        finally { loading=false }
    }
    TabRow(selectedTabIndex=section,containerColor=MaterialTheme.colorScheme.background) {
        listOf("Access","Plans","Payments").forEachIndexed { index,label -> Tab(selected=section==index,onClick={section=index},text={Text(label)}) }
    }
    if(loading)LinearProgressIndicator(Modifier.fillMaxWidth())
    error?.let {
        Text(it,color=MaterialTheme.colorScheme.error)
        TextButton(onClick={refresh++}) { Text("Retry") }
    }
    data?.let { billing ->
        val e=billing.entitlements
        val providers=billing.plans.optJSONArray("providers")?:JSONArray()
        val safepayEnv=billing.plans.optString("safepay_environment","")
        val safepay=BuildConfig.DEBUG && safepayEnv=="sandbox" && (0 until providers.length()).any { providers.getString(it)=="safepay" }
        val development=BuildConfig.DEBUG&&(0 until providers.length()).any { providers.getString(it)=="development" }
        val current=billing.subscription
        val pendingCard=(0 until billing.transactions.length()).map { billing.transactions.getJSONObject(it) }
            .firstOrNull { it.optString("provider")=="creem_live" && it.optString("status")=="PENDING" }
        LaunchedEffect(pendingCard?.optString("id")) {
            if(BuildConfig.DIRECT_CREEM_CHECKOUT && pendingCard!=null && pendingSafepayId==null) {
                pendingSafepayId=pendingCard.getString("id")
                section=2
            }
        }
        when(section) {
            0 -> {
                QuietCard {
                    Text("Reports remaining",style=MaterialTheme.typography.titleSmall)
                    Text(e.optInt("remaining").toString(),style=MaterialTheme.typography.displaySmall,color=MaterialTheme.colorScheme.primary)
                    Text(readableLabel(e.optString("source")),style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                    if(e.has("trial_expires_at")&&!e.isNull("trial_expires_at"))Text("Trial ends ${e.getString("trial_expires_at").take(10)}",style=MaterialTheme.typography.bodySmall)
                    Button(enabled=busy==null,onClick={section=1},modifier=Modifier.fillMaxWidth()) { Text("View plans") }
                }
                current?.let { subscription ->
                    QuietCard {
                        Text(readableLabel(subscription.getString("plan_id")),style=MaterialTheme.typography.titleMedium)
                        Text(readableLabel(subscription.getString("status")),style=MaterialTheme.typography.labelLarge,color=MaterialTheme.colorScheme.primary)
                        Text("${subscription.getString("current_period_start").take(10)} – ${subscription.getString("current_period_end").take(10)}",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                        if(!subscription.isNull("next_plan_id"))Text("Next cycle: ${readableLabel(subscription.getString("next_plan_id"))}. Payment required.",style=MaterialTheme.typography.bodySmall)
                        if(subscription.getString("plan_id").startsWith("creem-")) Text("One-time payment. No automatic renewal.")
                        else if(subscription.optBoolean("cancel_at_period_end"))Text("Ends after this period. Existing reports remain available.",style=MaterialTheme.typography.bodySmall)
                        else TextButton(enabled=busy==null,onClick={cancelOpen=true}) { Text("Cancel subscription") }
                    }
                }
                if(current==null&&billing.history.length()>0) {
                    val previous=billing.history.getJSONObject(0)
                    QuietCard {
                        Text("Previous subscription",style=MaterialTheme.typography.titleSmall)
                        Text(readableLabel(previous.getString("status")))
                        if(safepay&&previous.getString("status") in listOf("EXPIRED","CANCELLED"))Button(enabled=busy==null,onClick={vm.action("Opening Safepay renewal") {
                            val tx=withContext(Dispatchers.IO) { JSONObject(api.call("subscriptions/${previous.getString("id")}/renew","POST",JSONObject().put("idempotency_key",renewalKey).put("provider","safepay"))) }
                            session.requireCurrent(vm);renewalKey=UUID.randomUUID().toString();refresh++;section=2
                            val url=tx.optString("checkout_url")
                            if(url.isNotBlank()) { launchSafepayBrowser(tx.getString("id"),url) }
                            vm.notice.value="Complete Safepay checkout, then return here to verify."
                        }}) { Text(if(safepayEnv=="production")"Renew with Safepay" else "Renew with Safepay (Sandbox)") }
                        if(development&&previous.getString("status") in listOf("EXPIRED","CANCELLED"))OutlinedButton(enabled=busy==null,onClick={vm.action("Creating test renewal") {
                            withContext(Dispatchers.IO) { api.call("subscriptions/${previous.getString("id")}/renew","POST",JSONObject().put("idempotency_key",renewalKey).put("provider","development")) }
                            session.requireCurrent(vm);renewalKey=UUID.randomUUID().toString();refresh++;section=2
                            vm.notice.value="Test renewal created. Open the payment to simulate its outcome."
                        }}) { Text("Test renewal") }
                    }
                }
                TextButton(enabled=busy==null,onClick={promoOpen=!promoOpen}) { Text(if(promoOpen)"Hide promotion code" else "Have a promotion code?") }
                if(promoOpen)QuietCard {
                    OutlinedTextField(promo,{promo=it.uppercase().filter { c -> c.isLetterOrDigit()||c=='_'||c=='-' }.take(40)},enabled=busy==null,label={Text("Promotion code")},singleLine=true,modifier=Modifier.fillMaxWidth())
                    OutlinedButton(enabled=busy==null&&promo.length>=3,onClick={vm.action("Redeeming promotion") {
                        withContext(Dispatchers.IO) { api.call("promo/redeem","POST",JSONObject().put("code",promo.trim())) }
                        session.requireCurrent(vm);promo="";refresh++;vm.notice.value="Promotion redeemed. One report added."
                    }},modifier=Modifier.fillMaxWidth()) { Text("Redeem code") }
                }
            }
            1 -> {
                if(!BuildConfig.DIRECT_CREEM_CHECKOUT) billing.plans.optString("payment_notice").takeIf { it.isNotBlank() }?.let { Text(it,style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant) }
                val plans=billing.plans.getJSONArray("plans")
                if(BuildConfig.DIRECT_CREEM_CHECKOUT) {
                    if(pendingCard!=null) TextButton(onClick={section=2}) { Text("Payment pending · View payments") }
                    else if(current!=null) TextButton(onClick={section=0}) { Text("View active plan") }
                    else if((0 until plans.length()).none { plans.getJSONObject(it).optString("provider")=="creem_live" && plans.getJSONObject(it).optBoolean("checkout_available") })
                        Text("Card payments are unavailable. Check Easypaisa for other options.")
                }
                for(index in 0 until plans.length()) {
                    val plan=plans.getJSONObject(index)
                    if(BuildConfig.DIRECT_CREEM_CHECKOUT && plan.optString("provider")!="creem_live") continue
                    key(session,plan.getString("id")) { PlanCard(vm,plan,selected?.id,current,safepay,safepayEnv,development,busy==null && pendingCard==null,onLaunchSafepay=::launchSafepayBrowser) { refresh++;section=2 } }
                }
            }
            2 -> {
                if(billing.transactions.length()==0)QuietCard { Text("No payments yet",style=MaterialTheme.typography.titleMedium) }
                for(index in 0 until billing.transactions.length()) {
                    val transaction=billing.transactions.getJSONObject(index)
                    QuietCard {
                        Text(transaction.optJSONObject("plan_snapshot")?.optString("name")?:readableLabel(transaction.getString("kind")),style=MaterialTheme.typography.titleMedium)
                        Text("${transaction.getString("currency")} ${transaction.getString("amount")}",style=MaterialTheme.typography.headlineSmall)
                        Text("${readableLabel(transaction.getString("status"))} · ${transaction.getString("created_at").take(10)}",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                        if(transaction.optString("fulfillment_status")=="REVIEW_REQUIRED")Text("Payment needs review. Contact support with the transaction ID.",color=MaterialTheme.colorScheme.error,style=MaterialTheme.typography.bodySmall)
                        TextButton(enabled=busy==null,onClick={detailId=transaction.getString("id")}) { Text("Payment details") }
                    }
                }
            }
        }
        if(cancelOpen&&current!=null)AlertDialog(onDismissRequest={cancelOpen=false},title={Text("Cancel subscription?")},text={Text("Access continues until the end of this period. Existing reports remain available.")},confirmButton={TextButton(enabled=busy==null,onClick={vm.action("Scheduling cancellation") {
            withContext(Dispatchers.IO) { api.call("subscriptions/${current.getString("id")}/cancel","POST") }
            session.requireCurrent(vm);cancelOpen=false;refresh++;vm.notice.value="Cancellation scheduled for the end of this period."
        }}) { Text("Cancel subscription") }},dismissButton={TextButton(onClick={cancelOpen=false}) { Text("Keep subscription") }})
    }
    TextButton(enabled=busy==null&&!loading,onClick={refresh++}) { Text("Refresh billing") }
    detailId?.let { id -> TransactionDialog(vm,id,onDismiss={detailId=null},onChanged={refresh++},onLaunchSafepay=::launchSafepayBrowser) }
}

@Composable
private fun PlanCard(vm:InspectionViewModel,plan:JSONObject,inspectionId:String?,subscription:JSONObject?,safepay:Boolean,safepayEnv:String,development:Boolean,enabled:Boolean,onLaunchSafepay:(String,String)->Unit,onChanged:()->Unit) {
    val context=LocalContext.current
    val session=rememberScreenSession(vm)
    val api=remember(session) { session.api(context) }
    var checkoutOpen by remember { mutableStateOf(false) }
    var safepayConfirmOpen by remember { mutableStateOf(false) }
    var checkoutKey by rememberSaveable(session.generation,session.origin,plan.getString("id"),inspectionId) { mutableStateOf(UUID.randomUUID().toString()) }
    val reports=plan.getInt("report_limit")
    val days=plan.getInt("period_days")
    val planProvider=plan.optString("provider")
    val creemPlan=planProvider in setOf("creem","creem_live")
    val creemAvailable=plan.optBoolean("checkout_available") &&
        ((planProvider=="creem" && BuildConfig.DEBUG) ||
            (planProvider=="creem_live" && BuildConfig.DIRECT_CREEM_CHECKOUT))
    val provider=if(creemPlan)planProvider else "safepay"
    val providerLabel=when(provider) {
        "creem" -> "Creem Test Mode"
        "creem_live" -> "Creem"
        else -> "Safepay"
    }
    QuietCard { Column(verticalArrangement=Arrangement.spacedBy(10.dp)) {
        Text(plan.getString("name"),style=MaterialTheme.typography.titleMedium);Text("${plan.getString("currency")} ${plan.getString("price")} · $reports reports${if(days>0)" / $days days" else ""}")
        if(creemPlan && days>0) Text("One-time payment. No automatic renewal.")
        if(!creemPlan&&subscription!=null&&days>0&&subscription.getString("plan_id")!=plan.getString("id")&&!subscription.optBoolean("cancel_at_period_end"))TextButton(enabled=enabled,onClick={vm.action("Scheduling plan change") {
            withContext(Dispatchers.IO) { api.call("subscriptions/${subscription.getString("id")}/change-plan","POST",JSONObject().put("plan_id",plan.getString("id"))) }
            session.requireCurrent(vm)
            onChanged();vm.notice.value="Plan change scheduled. Current access is retained; payment is required for the next cycle."
        }}) { Text("Choose for next cycle") }
        if((creemAvailable||(!creemPlan&&safepay))&&(days==0||subscription==null))Button(enabled=enabled&&(days>0||inspectionId!=null),onClick={safepayConfirmOpen=true},modifier=Modifier.fillMaxWidth()) {
            Text(when(provider) {
                "creem" -> "Pay with Creem in test mode"
                "creem_live" -> "Pay with Creem"
                else -> if(safepayEnv=="production")"Pay with Safepay" else "Pay with Safepay (Sandbox)"
            })
        }
        if(!creemPlan&&development&&(days==0||subscription==null))OutlinedButton(enabled=enabled&&(days>0||inspectionId!=null),onClick={checkoutOpen=true}) { Text("Test checkout") }
        if(days==0&&inspectionId==null)Text("Select an inspection to purchase its report.",style=MaterialTheme.typography.bodySmall)
    } }
    if(safepayConfirmOpen)AlertDialog(onDismissRequest={safepayConfirmOpen=false},title={Text("$providerLabel checkout")},text={ Column {
        if(creemPlan) Text("One-time payment. No automatic renewal.")
        Text("${plan.getString("name")}\n${plan.getString("currency")} ${plan.getString("price")}\n$reports reports${if(days>0)" for $days days" else "\nInspection: $inspectionId"}")
    } },confirmButton={TextButton(enabled=enabled,onClick={vm.action("Opening checkout") {
        val body=JSONObject().put("idempotency_key",checkoutKey).put("plan_id",plan.getString("id")).put("provider",provider)
        if(days==0)body.put("inspection_id",inspectionId)
        val tx=withContext(Dispatchers.IO) { JSONObject(api.call("payments/create","POST",body)) }
        session.requireCurrent(vm)
        checkoutKey=UUID.randomUUID().toString();safepayConfirmOpen=false;onChanged()
        val url=tx.optString("checkout_url")
        if(url.isNotBlank()) onLaunchSafepay(tx.getString("id"),url)
        else vm.notice.value="Order created. Open it in Payments to continue."
    }}) { Text("Continue") }},dismissButton={TextButton(onClick={safepayConfirmOpen=false}) { Text("Cancel") }})
    if(checkoutOpen)AlertDialog(onDismissRequest={checkoutOpen=false},title={Text("Review test checkout")},text={
        Text("${plan.getString("name")}\n${plan.getString("currency")} ${plan.getString("price")}\n$reports reports${if(days>0)" for $days days" else "\nInspection: $inspectionId"}\n\nDEVELOPMENT PAYMENT — NOT REAL MONEY. Terms and amount are confirmed by the server.")
    },confirmButton={TextButton(enabled=enabled,onClick={vm.action("Creating development checkout") {
        val body=JSONObject().put("idempotency_key",checkoutKey).put("plan_id",plan.getString("id")).put("provider","development")
        if(days==0)body.put("inspection_id",inspectionId)
        withContext(Dispatchers.IO) { api.call("payments/create","POST",body) }
        session.requireCurrent(vm)
        checkoutKey=UUID.randomUUID().toString();checkoutOpen=false;onChanged()
        vm.notice.value="Development transaction created. Open its details to simulate settlement."
    }}) { Text("Create test payment") }},dismissButton={TextButton(onClick={checkoutOpen=false}) { Text("Close") }})
}

@Composable
private fun TransactionDialog(vm:InspectionViewModel,id:String,onDismiss:()->Unit,onChanged:()->Unit,onLaunchSafepay:(String,String)->Unit) {
    val context=LocalContext.current
    val session=rememberScreenSession(vm)
    val api=remember(session) { session.api(context) }
    val busy by vm.busy.collectAsState()
    var detail by remember(id) { mutableStateOf<JSONObject?>(null) }
    var error by remember(id) { mutableStateOf<String?>(null) }
    var refresh by remember(id) { mutableIntStateOf(0) }
    var reason by remember(id) { mutableStateOf("") }
    LaunchedEffect(id,refresh) {
        try {
            val response=withContext(Dispatchers.IO) { JSONObject(api.call("transactions/$id")) }
            session.requireCurrent(vm);detail=response;error=null
        }
        catch(e:CancellationException) { throw e }
        catch(e:Exception) { error="Transaction details unavailable. Close and retry." }
    }
    AlertDialog(onDismissRequest=onDismiss,title={Text("Transaction")},text={
        Column(Modifier.heightIn(max=500.dp).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(10.dp)) {
            error?.let {
        Text(it,color=MaterialTheme.colorScheme.error)
        TextButton(onClick={refresh++}) { Text("Retry") }
    }
            if(detail==null&&error==null)Text("Loading…")
            detail?.let { t ->
                SelectionText(id)
                Text("${t.getString("currency")} ${t.getString("amount")} · ${t.getString("status")}")
                Text("Method: ${t.getString("provider")}\nCreated: ${t.getString("created_at")}")
                if(!t.isNull("provider_reference"))SelectionText("Provider reference: ${t.getString("provider_reference")}")
                if(!t.isNull("inspection_id"))SelectionText("Inspection: ${t.getString("inspection_id")}")
                t.optJSONObject("refund")?.let { refund -> Text("Refund: ${refund.getString("status")}\n${refund.getString("reason")}") }
                if(t.optBoolean("receipt_available"))OutlinedButton(enabled=busy==null,onClick={vm.action("Downloading receipt") {
                    val bytes=withContext(Dispatchers.IO) { api.bytes("transactions/$id/receipt/pdf") }
                    session.requireCurrent(vm)
                    val file=withContext(Dispatchers.IO) {
                        File(File(context.cacheDir,"reports").apply { mkdirs() },"PhoneProof-receipt-$id.pdf").apply { writeBytes(bytes) }
                    }
                    session.requireCurrent(vm)
                    val uri=FileProvider.getUriForFile(context,context.packageName+".files",file)
                    context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("application/pdf")
                        .putExtra(Intent.EXTRA_STREAM,uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION),"Share receipt PDF"))
                }}) { Text("Download receipt") }
                if(t.getString("status")=="PAID"&&t.isNull("refund")) {
                    OutlinedTextField(reason,{reason=it.take(500)},enabled=busy==null,label={Text("Refund reason (5–500 characters)")})
                    TextButton(enabled=busy==null&&reason.trim().length>=5,onClick={vm.action("Requesting refund") {
                        withContext(Dispatchers.IO) { api.call("transactions/$id/refund","POST",JSONObject().put("reason",reason.trim())) }
                        session.requireCurrent(vm)
                        reason="";refresh++;onChanged();vm.notice.value="Refund requested for review. Money has not been refunded yet."
                    }}) { Text("Request refund review") }
                }
                if(t.getString("status")=="PENDING") {
                    val provider = t.getString("provider")
                    if ((BuildConfig.DEBUG && provider in setOf("safepay", "creem")) ||
                        (BuildConfig.DIRECT_CREEM_CHECKOUT && provider == "creem_live" && t.optBoolean("checkout_available",true))) {
                        Button(enabled=busy==null,onClick={vm.action("Opening checkout") {
                            val response=withContext(Dispatchers.IO) { JSONObject(api.call("payments/$id/checkout-url","POST")) }
                            session.requireCurrent(vm)
                            val url=response.optString("checkout_url")
                            if(url.isNotBlank()) onLaunchSafepay(id,url)
                        }},modifier=Modifier.fillMaxWidth()) { Text("Open checkout") }
                    }
                    TextButton(enabled=busy==null,onClick={vm.action("Checking payment status") {
                        withContext(Dispatchers.IO) { api.call("payments/$id/reconcile","POST") };session.requireCurrent(vm);refresh++;onChanged()
                    }}) { Text("Check payment") }
                    if(BuildConfig.DEBUG&&t.getString("provider")=="development") {
                        Text("DEVELOPMENT PAYMENT — NOT REAL MONEY",color=MaterialTheme.colorScheme.error)
                        listOf("PAID" to "Simulate paid","FAILED" to "Simulate failed").forEach { (outcome,label) ->
                            TextButton(enabled=busy==null,onClick={vm.action(label) {
                                withContext(Dispatchers.IO) { api.call("payments/$id/development-settle","POST",JSONObject().put("outcome",outcome)) }
                                session.requireCurrent(vm)
                                refresh++;onChanged();vm.notice.value="Development outcome saved. No real money moved."
                            }}) { Text(label) }
                        }
                    }
                }
            }
        }
    },confirmButton={TextButton(onClick=onDismiss) { Text("Close") }})
}


internal fun trustedCreemCheckout(value:String):Boolean = runCatching {
    val uri=java.net.URI(value)
    uri.scheme=="https" && uri.normalize()==uri && !uri.rawPath.contains('%') &&
        when(uri.rawAuthority) {
            "www.creem.io","creem.io" -> uri.path.startsWith("/checkout/")
            "checkout.creem.io" -> uri.path.length>1 && !uri.path.startsWith("/test")
            else -> false
        }
}.getOrDefault(false)
