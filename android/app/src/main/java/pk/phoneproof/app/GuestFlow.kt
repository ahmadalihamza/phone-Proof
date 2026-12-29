package pk.phoneproof.app

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewModelScope
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.common.InputImage
import java.security.SecureRandom
import java.time.Instant
import java.util.UUID
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject
import pk.phoneproof.app.data.Api
import pk.phoneproof.app.data.ApiException
import pk.phoneproof.app.ui.CameraPanel

internal fun guestCode(raw:String):String? = raw.takeIf { it.length<=50 && it.all { c->c.code<128 } }
    ?.replace(" ","")?.replace("-","")?.uppercase()?.takeIf { it.matches(Regex("G1[A-Z2-7]{20}")) }

private fun JSONObject.device()=JSONObject().put("session",getString("session")).put("client",getString("client"))
private fun JSONObject.access()=device().put("token",getString("token"))

private suspend fun submission(vm:InspectionViewModel,draft:JSONObject):JSONObject {
    val item=checkNotNull(vm.selected.value)
    val profile=JSONObject(item.profile)
    profile.remove("sensors")
    profile.remove("limitations")
    val device=profile.getJSONObject("device")
    val limited=JSONObject()
    for(key in listOf("model","manufacturer","api","release")) limited.put(key,device.optString(key))
    profile.put("device",limited)
    val results=JSONArray()
    vm.db.dao().results(item.id).associateBy { it.checkId }.values.forEach {
        results.put(JSONObject(it.payload).put("id",it.id))
    }
    return draft.access().put("inspection_id",draft.getString("inspection_id"))
        .put("profile",profile).put("results",results)
}

@Composable
internal fun GuestFlow(activity:MainActivity,close:()->Unit,
                       inspect:@Composable (InspectionViewModel,()->Unit,()->Unit)->Unit) {
    val api=remember { Api(activity.application) }
    val scope=rememberCoroutineScope()
    var draft by remember { mutableStateOf<JSONObject?>(null) }
    var preview by remember { mutableStateOf<JSONObject?>(null) }
    var code by remember { mutableStateOf("") }
    var camera by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    var receipt by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(true) }
    var dialog by remember { mutableStateOf("") }
    var running by remember { mutableStateOf(false) }
    var opened by remember { mutableStateOf(false) }
    var guestModel by remember { mutableStateOf<InspectionViewModel?>(null) }
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){
        camera=it
        if(!it) message="Camera permission denied. Paste the code instead."
    }
    fun persist(value:JSONObject?) {
        api.vault.saveGuest(value)
        draft=value
    }
    fun clear(text:String) {
        val id=draft?.getString("session")?.let(UUID::fromString)
        guestModel?.let { it.viewModelScope.cancel();it.db.close() }
        running=false
        dialog=""
        preview=null
        code=""
        persist(null)
        if(id!=null) activity.deleteDatabase("guest-$id.db")
        message=text
    }
    suspend fun send(path:String,body:JSONObject):JSONObject=withContext(Dispatchers.IO) {
        val origin=api.requireConfiguredOrigin()
        check(BuildConfig.DEBUG || origin.trimEnd('/')==BuildConfig.API_BASE_URL.trimEnd('/'))
        check(draft==null || origin==draft?.getString("origin"))
        api.publicJsonAt(origin,"guest/$path",body)
    }
    fun action(block:suspend ()->Unit) {
        if(busy)return
        busy=true
        message=""
        scope.launch {
            try { block() }
            catch(e:CancellationException){ throw e }
            catch(e:ApiException){
                if(e.status in listOf(403,410)) clear("Session closed. Check with the shop before starting again.")
                else {
                    if(e.status in listOf(404,409,422)) {
                        preview=null
                        if(draft?.has("token")==false) persist(null)
                        if(draft?.optBoolean("sending")==true) {
                            persist(JSONObject(draft.toString()).put("sending",false))
                            running=true
                        }
                    }
                    message=when(e.status){
                        404 -> "Invitation expired or unavailable."
                        409,422 -> "Check your invitation or complete missing checks and retry."
                        else -> "Request not confirmed. Please retry."
                    }
                }
            } catch(_:Exception){ message="Could not confirm with the shop. Check your connection and retry." }
            finally { busy=false }
        }
    }
    fun connected(value:JSONObject) {
        val active=JSONObject(draft.toString())
        for(key in listOf("inspection_id","expires_at","token"))active.put(key,value.getString(key))
        persist(active)
        preview=null
        code=""
        running=true
    }
    LaunchedEffect(Unit){
        try {
            draft=api.vault.guestDraft()
            if(draft!=null && draft?.optString("origin")!=api.baseUrl) {
                message="Return to the original connection to resume."
                return@LaunchedEffect
            }
        }
        catch(_:Exception){ message="Guest storage unavailable. Try reopening PhoneProof.";return@LaunchedEffect }
        opened=true
        busy=false
    }
    BackHandler { if(!busy || !opened) { if(camera)camera=false else close() } }
    val current=if(opened) draft else null
    val vm=if(current?.has("token")==true) remember(current.getString("session")){
        InspectionViewModel(activity.application,current.getString("session"))
    } else null
    if(vm!=null && current!=null) {
        DisposableEffect(vm){
            guestModel=vm
            onDispose { guestModel=null;vm.viewModelScope.cancel();vm.db.close() }
        }
        LaunchedEffect(vm) {
            val end=java.time.OffsetDateTime.parse(current.getString("expires_at")).toInstant()
            if(end.isAfter(Instant.now())) {
                val item=vm.db.dao().inspections().firstOrNull()
                if(item!=null) vm.select(item) else if(!current.optBoolean("sending")) vm.startInspection()
            }
            while(isActive) {
                if(!busy && Instant.now()>=end) {
                    vm.stop()
                    clear("Session expired. Check report status with the shop.")
                    break
                }
                if(!busy && draft?.optBoolean("sending")==false && vm.selected.value!=null) {
                    try {
                        val total=vm.definitions().size
                        val done=vm.db.dao().results(vm.selected.value!!.id).distinctBy { it.checkId }.size
                        send("progress",current.access().put("total",total).put("progress",done))
                    } catch(e:CancellationException){ throw e }
                    catch(e:Exception) {
                        if(!busy && draft?.optBoolean("sending")==false && e is ApiException && e.status in listOf(403,410)){
                            vm.stop()
                            clear("Shop session closed.")
                            break
                        }
                    }
                }
                delay(12000)
            }
        }
        fun finish()=action {
            dialog=""
            if(vm.busy.value!=null){message="Wait for the checks to finish.";return@action}
            val payload=withContext(Dispatchers.IO){ submission(vm,current) }
            persist(JSONObject(current.toString()).put("sending",true))
            val result=send("finish",payload)
            check(result.getString("state")=="FINALIZED")
            receipt=result.getString("report_id")
            clear("")
        }
        if(running && !current.optBoolean("sending")) {
            inspect(vm,{dialog="Leave inspection?"},{dialog="Finish and share?"})
            if(message.isNotBlank()) LaunchedEffect(message){ vm.notice.value=message;message="" }
            if(dialog.isNotEmpty()) AlertDialog(onDismissRequest={if(!busy)dialog=""},title={Text(dialog)},
                text={Text(if(dialog.startsWith("Finish")) "Share these results with "+current.getString("shop")+" permanently. The shop uses one inspection."
                    else "Pause on this phone or withdraw consent and release the shop reservation.")},
                confirmButton={Button(enabled=!busy,onClick={
                    if(dialog.startsWith("Finish"))finish() else action {
                        send("withdraw",current.access())
                        vm.stop()
                        clear("Consent withdrawn.")
                    }
                }){Text(if(dialog.startsWith("Finish"))"Finish and share" else "Withdraw")}},
                dismissButton={TextButton(enabled=!busy,onClick={if(dialog.startsWith("Finish"))dialog="" else close()}) {
                    Text(if(dialog.startsWith("Finish"))"Review" else "Pause")
                }})
            return
        }
        if(current.optBoolean("sending")) {
            val item by vm.selected.collectAsState()
            Surface(Modifier.fillMaxSize()) { Column(Modifier.safeDrawingPadding().padding(24.dp)) {
                Text("Waiting for report confirmation")
                Text(message)
                Button(enabled=!busy && item!=null,onClick={finish()}){ Text("Check report") }
                TextButton(enabled=!busy || !opened,onClick=close){ Text("Close") }
            } }
            return
        }
    }
    Surface(Modifier.fillMaxSize()) {
        Column(Modifier.safeDrawingPadding().verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement=Arrangement.spacedBy(16.dp)) {
            Text("Shop inspection",style=MaterialTheme.typography.headlineMedium)
            if(message.isNotEmpty()) Text(message)
            val shop=preview
            when {
                busy -> LinearProgressIndicator()
                receipt.isNotEmpty() -> { Text("Report shared with the shop");Text(receipt) }
                current!=null -> {
                    Text(current.getString("shop"))
                    if(current.has("expires_at")) Text("Expires "+java.time.OffsetDateTime.parse(current.getString("expires_at")).atZoneSameInstant(java.time.ZoneId.systemDefault()).toLocalTime().withNano(0))
                    Button(onClick={if(vm==null)action { connected(send("resume",current.device())) } else running=true}){
                        Text("Resume inspection")
                    }
                }
                camera -> CameraPanel(onError={camera=false;message="Enter the code instead."},onCapture={file ->
                    camera=false
                    val reader=BarcodeScanning.getClient()
                    try {
                        reader.process(InputImage.fromFilePath(activity,Uri.fromFile(file))).addOnSuccessListener { codes ->
                            code=codes.firstNotNullOfOrNull { it.rawValue?.let(::guestCode) }.orEmpty()
                            message=if(code.isEmpty())"Scan a guest invitation QR." else ""
                        }.addOnFailureListener { message="Could not read QR." }.addOnCompleteListener { reader.close();file.delete() }
                    }catch(_:Exception){reader.close();file.delete();message="Enter the code instead."}
                })
                shop!=null -> {
                    Text(shop.getString("shop")+" / "+shop.getString("city"),style=MaterialTheme.typography.titleLarge)
                    Text("The shop reserves one inspection and sees your phone model and progress for up to two hours.")
                    Text("Finish shares device capabilities, diagnostic evidence and results. The shop keeps the signed report. Withdraw before finishing.")
                    Button(onClick={ action {
                        val client=ByteArray(32).also { SecureRandom().nextBytes(it) }.joinToString(""){"%02x".format(it)}
                        val pending=JSONObject().put("session",shop.getString("id")).put("shop",shop.getString("shop"))
                            .put("client",client).put("origin",api.requireConfiguredOrigin())
                        persist(pending)
                        connected(send("invite/claim",pending.device().put("model",Build.MODEL)
                            .put("code",guestCode(code)).put("version","guest-v1").put("consent",true)))
                    } }){ Text("Accept and start") }
                    TextButton(onClick={action { send("invite/decline",JSONObject().put("code",guestCode(code)));clear("Invitation declined.") }}){
                        Text("Decline")
                    }
                }
                else -> {
                    Button(onClick={
                        if(activity.checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED)camera=true
                        else permission.launch(Manifest.permission.CAMERA)
                    }){ Text("Scan shop QR") }
                    OutlinedTextField(code,{code=it.take(50)},singleLine=true,label={ Text("Enter or paste code") })
                    OutlinedButton(enabled=guestCode(code)!=null,onClick={action {
                        val response=send("invite/preview",JSONObject().put("code",guestCode(code)))
                        check(response.getString("version")=="guest-v1")
                        preview=response
                    }}){ Text("Review invitation") }
                }
            }
            TextButton(enabled=!busy || !opened,onClick=close){ Text("Close") }
        }
    }
}
