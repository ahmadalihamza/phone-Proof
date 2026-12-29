package pk.phoneproof.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class GuestCodeTest {
    @Test fun groupedInvitation() {
        assertEquals("G1"+"A".repeat(20),guestCode("g1-aaaa aaaa aaaa aaaa aaaa"))
    }
    @Test fun otherPurposesAndMalformedInputs() {
        for(value in listOf("A".repeat(20),"G1"+"1".repeat(20),"https://phoneoof.site","G1"+"a".repeat(21),"G1"+"a".repeat(19)+"\n"))
            assertNull(guestCode(value))
    }
}
