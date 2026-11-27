package io.github.realink

import org.junit.Assert.assertThrows
import org.junit.Test
import java.security.cert.CertificateException
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate

class PinningTest {
    private val cert = CertificateFactory.getInstance("X.509")
        .generateCertificate(javaClass.getResourceAsStream("/test-cert.pem")) as X509Certificate

    @Test fun acceptsOnlyThePinnedCertificate() {
        PinnedTrust("dbd8d1b2a9a80f00cc6bc8726a8ecc1e2516ed502a78799e87eb144d5fb8b4a7").checkServerTrusted(arrayOf(cert), "ECDHE_ECDSA")
        assertThrows(CertificateException::class.java) {
            PinnedTrust("0".repeat(64)).checkServerTrusted(arrayOf(cert), "ECDHE_ECDSA")
        }
        assertThrows(CertificateException::class.java) {
            PinnedTrust("dbd8d1b2a9a80f00cc6bc8726a8ecc1e2516ed502a78799e87eb144d5fb8b4a7").checkServerTrusted(arrayOf(), "ECDHE_ECDSA")
        }
    }
}
