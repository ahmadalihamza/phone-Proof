package pk.phoneproof.app.ui

import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import pk.phoneproof.app.InspectionViewModel
import java.io.ByteArrayOutputStream

@Composable
internal fun TransferPanel(vm:InspectionViewModel, session:ScreenSession, changed:()->Unit) {
    val context=LocalContext.current
    val api=remember(session) { session.api(context) }
    var retry by remember { mutableIntStateOf(0) }
    var state by remember { mutableStateOf<JSONObject?>(null) }
    var selected by remember { mutableStateOf<JSONObject?>(null) }
    var reference by remember { mutableStateOf("") }
    var uri by remember { mutableStateOf<Uri?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var sending by remember { mutableStateOf(false) }
    val scope=rememberCoroutineScope()
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { if(it!=null) uri=it }
    LaunchedEffect(retry) {
        error=null
        try {
            val latest=withContext(Dispatchers.IO) { JSONObject(api.call("transfers")) }
            session.requireCurrent(vm)
            state=latest
            changed()
        } catch(e:CancellationException) { throw e }
        catch(e:Exception) { error=e.message ?: "Could not check payments." }
    }
    Text("Easypaisa",style=MaterialTheme.typography.titleLarge)
    error?.let { Text(it,color=MaterialTheme.colorScheme.error) }
    TextButton(enabled=!sending,onClick={retry++;selected=null}) { Text("Refresh status") }
    val data=state ?: return
    val last=data.optJSONObject("latest")
    val pending=last?.optString("status")=="PENDING"
    if(last!=null) QuietCard {
        Text(last.getString("name")+" · "+last.getString("status"),style=MaterialTheme.typography.titleMedium)
        Text("PKR "+last.getString("price")+" · "+last.getString("reference"))
        if(pending) Text("Awaiting deposit review. Don’t pay again.")
        if(last.optString("reason").isNotBlank()) Text(last.optString("reason"))
    }
    if(pending) return
    if(data.optBoolean("active")) {
        Text("Subscription active until "+data.getString("expires").take(10))
        return
    }
    val plans=data.getJSONArray("plans")
    if(plans.length()==0) { Text("Transfers are currently unavailable.");return }
    val plan=selected
    if(plan==null) {
        for(i in 0 until plans.length()) {
            val p=plans.getJSONObject(i)
            QuietCard {
                Text(p.getString("name"),style=MaterialTheme.typography.titleLarge)
                Text("${p.getInt("report_limit")} reports · ${p.getInt("period_days")} days · No auto-renewal")
                Button(onClick={selected=p},modifier=Modifier.fillMaxWidth()) { Text("Pay PKR "+p.getString("price")) }
            }
        }
        return
    }
    QuietCard {
        Text(plan.getString("name")+" · PKR "+plan.getString("price"),style=MaterialTheme.typography.titleLarge)
        Text("Send the exact amount to this Easypaisa number")
        SelectionContainer { Text(data.getString("recipient"),style=MaterialTheme.typography.headlineMedium) }
        Text("Check the recipient before sending. Access starts after manual review.")
        OutlinedTextField(reference,{reference=it.filter { c->c in '0'..'9' }.take(30)},enabled=!sending,
            label={Text("Transaction ID")},singleLine=true,modifier=Modifier.fillMaxWidth())
        Text("Show the ID, recipient and amount. Hide your balance and other private details.")
        OutlinedButton(enabled=!sending,onClick={picker.launch("image/*")}) {
            Text(if(uri==null) "Choose receipt screenshot" else "Screenshot selected · Change")
        }
        Button(enabled=!sending && uri!=null && reference.length>=6,modifier=Modifier.fillMaxWidth(),onClick={
            val image=uri ?: return@Button
            sending=true;error=null
            scope.launch {
                try {
                    val result=withContext(Dispatchers.IO) {
                        val bitmap=ImageDecoder.decodeBitmap(ImageDecoder.createSource(context.contentResolver,image)) { decoder,info,_ ->
                            val side=maxOf(info.size.width,info.size.height)
                            require(side in 1..16000) { "Choose a smaller screenshot." }
                            decoder.allocator=ImageDecoder.ALLOCATOR_SOFTWARE
                            decoder.setTargetSampleSize((side+1599)/1600)
                        }
                        val bytes=ByteArrayOutputStream()
                        try { check(bitmap.compress(Bitmap.CompressFormat.JPEG,90,bytes)) } finally { bitmap.recycle() }
                        val body=MultipartBody.Builder().setType(MultipartBody.FORM)
                            .addFormDataPart("plan_id",plan.getString("id"))
                            .addFormDataPart("terms",plan.getString("terms"))
                            .addFormDataPart("reference",reference)
                            .addFormDataPart("proof","receipt.jpg",bytes.toByteArray().toRequestBody("image/jpeg".toMediaType())).build()
                        session.requireCurrent(vm)
                        JSONObject(api.bytes("transfers","POST",body).toString(Charsets.UTF_8))
                    }
                    session.requireCurrent(vm)
                    state=result;selected=null;uri=null;reference="";changed()
                } catch(e:CancellationException) { throw e }
                catch(e:Exception) { error=e.message ?: "Check status before retrying." }
                finally { sending=false }
            }
        }) { Text(if(sending) "Submitting…" else "Submit for review") }
        TextButton(enabled=!sending,onClick={selected=null;uri=null;reference=""}) { Text("Change plan") }
    }
}
