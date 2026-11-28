package pk.phoneproof.app.ui

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.common.InputImage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import pk.phoneproof.app.InspectionViewModel
import pk.phoneproof.app.data.SyncWorker

@Composable
internal fun ShopSharing(vm:InspectionViewModel, inspectionId:String, session:ScreenSession, close:()->Unit) {
    val context=LocalContext.current
    val api=remember(session) { session.api(context) }
    val scope=rememberCoroutineScope()
    var code by remember { mutableStateOf("") }
    var shop by remember { mutableStateOf<JSONObject?>(null) }
    var shared by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var camera by remember { mutableStateOf(false) }
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        camera=granted
        if(!granted)error="Enter the invitation code instead."
    }
    fun action(block:suspend ()->Unit) {
        if(busy)return
        busy=true;error=null
        scope.launch {
            try {session.requireCurrent(vm);block()}
            catch(e:CancellationException){throw e}
            catch(e:Exception){error=e.message?:"Couldn't update sharing."}
            finally {busy=false}
        }
    }
    LaunchedEffect(session,inspectionId) {
        if(session.signedIn && vm.db.dao().inspection(inspectionId)?.serverCreated==true) {
            try {
                val status=withContext(Dispatchers.IO){JSONObject(api.call("inspections/$inspectionId/shop"))}
                if(!status.isNull("shop") && status.optString("state")!="WITHDRAWN")shared=status.getString("shop")
            } catch(e:CancellationException){throw e} catch(e:Exception){error=e.message}
        }
    }
    DetailSheet("Shop inspection",close) {
        when {
            !session.signedIn -> Text("Sign in under Account to share this inspection.")
            shared!=null -> {
                Text("Shared with $shared")
                OutlinedButton(enabled=!busy,onClick={action {
                    withContext(Dispatchers.IO){api.call("inspections/$inspectionId/shop/withdraw","POST",JSONObject())}
                    vm.notice.value="Sharing stopped.";close()
                }}) { Text("Stop sharing") }
            }
            camera -> CameraPanel(onCapture={file ->
                camera=false
                val reader=BarcodeScanning.getClient()
                try {
                    reader.process(InputImage.fromFilePath(context,Uri.fromFile(file))).addOnSuccessListener { codes ->
                        val found=codes.firstNotNullOfOrNull { it.rawValue?.takeIf { value -> value.matches(Regex("[A-Z2-7]{20}")) } }
                        if(found!=null)code=found else error="No PhoneProof shop invitation found."
                    }.addOnFailureListener { error="Couldn't read the code." }.addOnCompleteListener { reader.close();file.delete() }
                } catch(e:Exception){reader.close();file.delete();error="Couldn't open the scan."}
            })
            shop==null -> {
                OutlinedTextField(code,{code=it.uppercase().filter { ch->ch.isLetterOrDigit() }.take(20)},
                    label={Text("Shop invitation code")},singleLine=true,modifier=Modifier.fillMaxWidth())
                TextButton(onClick={if(context.checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED) camera=true else permission.launch(Manifest.permission.CAMERA)}) { Text("Scan QR code") }
                Button(enabled=!busy && code.length==20,onClick={action {
                    shop=withContext(Dispatchers.IO){JSONObject(api.call("shop-pairing/preview","POST",JSONObject().put("code",code)))}
                }}) { Text("Review invitation") }
            }
            else -> {
                Text(shop!!.getString("shop"),style=MaterialTheme.typography.titleLarge)
                Text(shop!!.getString("city"))
                Text("Share this inspection’s device details, check results and final report with this shop?")
                Button(enabled=!busy,onClick={action {
                    withContext(Dispatchers.IO){
                        SyncWorker.synchronize(context).requireInspectionReady(inspectionId)
                        api.call("shop-pairing/consent","POST",JSONObject().put("code",code).put("inspection_id",inspectionId).put("consent",true))
                    }
                    vm.notice.value="Inspection shared with "+shop!!.getString("shop");close()
                }}) { Text("Share inspection") }
                TextButton(enabled=!busy,onClick={action {
                    withContext(Dispatchers.IO){api.call("shop-pairing/decline","POST",JSONObject().put("code",code))}
                    close()
                }}) { Text("Decline invitation") }
            }
        }
        if(busy)LinearProgressIndicator(Modifier.fillMaxWidth())
        error?.let { Text(it,color=MaterialTheme.colorScheme.error) }
    }
}
