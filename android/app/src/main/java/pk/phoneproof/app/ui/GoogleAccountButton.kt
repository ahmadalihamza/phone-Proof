package pk.phoneproof.app.ui

import android.content.Context
import androidx.compose.foundation.BorderStroke
import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.credentials.*
import androidx.credentials.exceptions.*
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import pk.phoneproof.app.BuildConfig
import pk.phoneproof.app.InspectionViewModel
import pk.phoneproof.app.R
import pk.phoneproof.app.data.*
import java.net.URI

internal fun trustedGoogleEndpoint(origin:String, builtIn:String, debug:Boolean):Boolean {
    val uri=runCatching { URI(origin) }.getOrNull() ?: return false
    return (uri.scheme=="https" && origin==builtIn) ||
        (debug && uri.scheme=="http" && uri.host=="127.0.0.1" && uri.port in 1..65535 &&
            uri.path=="/api/v1/" && uri.userInfo==null && uri.query==null && uri.fragment==null)
}

internal suspend fun clearGoogleSelection(context:Context) {
    try { CredentialManager.create(context).clearCredentialState(ClearCredentialStateRequest()) }
    catch (_:ClearCredentialException) { /* Local sign-out has already completed. */ }
}

@Composable
internal fun GoogleAccountButton(vm:InspectionViewModel, session:ScreenSession) {
    val activity=LocalActivity.current ?: return
    if(!trustedGoogleEndpoint(session.origin,BuildConfig.API_BASE_URL,BuildConfig.DEBUG))return
    val api=remember(session) { session.api(activity) }
    var available by remember { mutableStateOf(false) }
    LaunchedEffect(session) {
        available=try { withContext(Dispatchers.IO) {
            JSONObject(api.call("auth/capabilities",authenticated=false)).optBoolean("google_sign_in_available")
        } } catch(e:CancellationException) { throw e } catch(_:Exception) { false }
    }
    if(!available)return
    val busy by vm.busy.collectAsState()
    var error by remember { mutableStateOf<String?>(null) }
    var pendingToken by remember { mutableStateOf<String?>(null) }
    var password by remember { mutableStateOf("") }
    fun dismissLink() { pendingToken=null; password="" }
    fun signIn(linkToken:String?=null) {
        error=null
        vm.action("Signing in with Google") {
            var token=linkToken
            try {
                session.requireCurrent(vm)
                if(token==null) {
                    val challenge=withContext(Dispatchers.IO) {
                        api.publicJsonAt(session.origin,"auth/google/challenge",JSONObject())
                    }
                    val option=GetSignInWithGoogleOption.Builder(challenge.getString("client_id"))
                        .setNonce(challenge.getString("nonce")).build()
                    val request=GetCredentialRequest.Builder().addCredentialOption(option).build()
                    val credential=CredentialManager.create(activity).getCredential(activity,request).credential
                    check(credential is CustomCredential && credential.type==GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL)
                    token=GoogleIdTokenCredential.createFrom(credential.data).idToken
                }
                session.requireCurrent(vm)
                val idToken=requireNotNull(token)
                val linkPassword=password.takeIf { linkToken!=null }
                withContext(Dispatchers.IO) {
                    AuthClient(activity).google(session.origin,session.generation,idToken,linkPassword)
                }
                dismissLink()
            } catch (e:CancellationException) { throw e }
            catch (_:GetCredentialCancellationException) { /* The account chooser was dismissed. */ }
            catch (_:NoCredentialException) { error="Add a Google account to this phone and try again." }
            catch (_:GetCredentialException) { error="Couldn't open Google sign-in. Check Google Play services and try again." }
            catch (e:ApiException) {
                val detail=runCatching { JSONObject(e.detail).opt("detail") }.getOrNull()
                if(e.status==409 && detail is JSONObject && detail.optString("reason")=="google_link_password_required") {
                    pendingToken=token
                } else {
                    if(detail!="Invalid email or password")dismissLink()
                    error=when {
                        detail=="Use your existing sign-in method for this account" -> "Use your existing sign-in method for this account."
                        e.status==401 && linkToken==null -> "Google sign-in expired or couldn't be verified. Try again."
                        else -> e.message
                    }
                }
            } catch(e:Exception) { error=if(e is java.io.IOException)e.message else "Couldn't complete Google sign-in. Try again." }
        }
    }
    OutlinedButton(onClick={signIn()},enabled=busy==null,modifier=Modifier.fillMaxWidth(),
        border=BorderStroke(1.dp,Color(0xFF747775)),
        colors=ButtonDefaults.outlinedButtonColors(containerColor=Color.White,contentColor=Color(0xFF1F1F1F))) {
        Image(painterResource(R.drawable.google_g),contentDescription=null,modifier=Modifier.size(18.dp))
        Spacer(Modifier.width(10.dp))
        Text("Continue with Google")
    }
    if(pendingToken==null)error?.let { Text(it,color=MaterialTheme.colorScheme.error) }
    pendingToken?.let { token ->
        AlertDialog(onDismissRequest={if(busy==null)dismissLink()},title={Text("Link your Google account?")},
            text={Column {
                Text("Enter your PhoneProof password to keep using the same account and reports.")
                OutlinedTextField(password,{password=it},enabled=busy==null,label={Text("PhoneProof password")},
                    singleLine=true,visualTransformation=PasswordVisualTransformation(),
                    keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password))
                error?.let { Text(it,color=MaterialTheme.colorScheme.error) }
            }},confirmButton={TextButton(enabled=busy==null && password.length in 12..128,
                onClick={signIn(token)}) { Text("Link and sign in") }},
            dismissButton={TextButton(enabled=busy==null,onClick={dismissLink();error=null}) { Text("Cancel") }})
    }
}
