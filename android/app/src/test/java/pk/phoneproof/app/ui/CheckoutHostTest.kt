package pk.phoneproof.app.ui

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CheckoutHostTest {
    @Test fun liveOnly() {
        assertTrue(trustedCreemCheckout("https://www.creem.io/checkout/product/session"))
        assertTrue(trustedCreemCheckout("https://checkout.creem.io/session"))
        listOf("http://creem.io/checkout/x","https://creem.io@test.invalid/checkout/x",
            "https://creem.io/test/checkout/x","https://checkout.creem.io/test/x",
            "https://www.creem.io/checkout/../test/x","https://creem.io.evil.example/checkout/x"
        ).forEach { assertFalse(trustedCreemCheckout(it)) }
    }
}
