package pk.phoneproof.app.ui

import org.junit.Assert.*
import org.junit.Test

class GoogleSignInScopeTest {
    private val origin="https://phoneproof.example/api/v1/"

    @Test fun accountFormAcceptsTheCurrentSignedOutSession() {
        val form=ScreenSession(7,origin,false)
        assertTrue(form.matches(7,origin,false))
        assertFalse(form.matches(8,origin,false))
        assertFalse(form.matches(7,origin,true))
        assertFalse(form.matches(7,"https://other.example/api/v1/",false))
        assertFalse(form.copy(signedIn=true).matches(7,origin,false))
    }

    @Test fun googleCredentialsOnlyGoToTheBuiltInServerOrTheUsbDemo() {
        assertTrue(trustedGoogleEndpoint(origin,origin,false))
        assertFalse(trustedGoogleEndpoint("https://other.example/api/v1/",origin,true))
        val demo="http://127.0.0.1:8765/api/v1/"
        assertTrue(trustedGoogleEndpoint(demo,"",true))
        assertFalse(trustedGoogleEndpoint(demo,demo,false))
        assertFalse(trustedGoogleEndpoint("http://192.168.1.4:8765/api/v1/","",true))
        assertFalse(trustedGoogleEndpoint(demo+"?redirect=test","",true))
    }
}
