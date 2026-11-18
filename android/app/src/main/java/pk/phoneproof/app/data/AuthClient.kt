package pk.phoneproof.app.data

import android.content.Context
import org.json.JSONObject

/** Real HTTP credentials are committed only after the candidate token passes /auth/me. */
class AuthClient(context:Context) {
    private val api=Api(context)
    fun register(email:String,password:String) = authenticate("register",credentials(email,password,null))
    fun login(email:String,password:String,otp:String?=null) = authenticate("login",credentials(email,password,otp))
    private fun credentials(email:String,password:String,otp:String?):JSONObject {
        val body=JSONObject().put("email",email.trim()).put("password",password)
        if(!otp.isNullOrBlank())body.put("otp",otp)
        return body
    }
    fun google(origin:String,generation:Long,idToken:String,password:String?):AccountIdentity {
        val body=JSONObject().put("id_token",idToken)
        if(password!=null)body.put("password",password)
        return authenticate("google",body,origin,generation)
    }
    private fun authenticate(action:String,body:JSONObject,origin:String=api.requireConfiguredOrigin(),
                             generation:Long?=null):AccountIdentity {
        val initial=api.vault.snapshot()
        check(initial.tokens==null) { "Sign out before signing in to another account." }
        if(generation!=null && initial.generation!=generation)throw SessionScopeChangedException()
        val value=api.publicJsonAt(origin,"auth/$action",body)
        val access=value.optString("access_token");val refresh=value.optString("refresh_token")
        if(access.isBlank()||refresh.length !in 32..200||!value.optString("token_type").equals("bearer",true)||value.optInt("expires_in",0)<=0)
            throw ApiConnectionException(ConnectionFailure.INCOMPATIBLE,"The server returned an invalid sign-in response. Check Connection settings.")
        val identity=api.identityWithToken(origin,access)
        val created=action=="register" || (action=="google" && value.optBoolean("account_created"))
        if(api.baseUrl!=origin||!api.vault.saveVerified(initial,SessionTokens(access,refresh,value.toString()),identity,if(created)"created" else "signed_in"))
            throw SessionScopeChangedException()
        SyncWorker.enqueue(api.context)
        return identity
    }
}
