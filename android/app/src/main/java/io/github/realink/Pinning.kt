package io.github.realink

import java.net.Socket
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.X509TrustManager

/** Trusts exactly one certificate: the PC's, whose SHA-256 came from the pairing QR code. */
class PinnedTrust(private val fingerprint: String) : X509TrustManager {
    override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String) {
        val leaf = chain.firstOrNull() ?: throw CertificateException("no certificate")
        val digest = MessageDigest.getInstance("SHA-256").digest(leaf.encoded)
        val seen = digest.joinToString("") { "%02x".format(it) }
        if (!MessageDigest.isEqual(seen.toByteArray(), fingerprint.toByteArray())) {
            throw NotThePairedPc()
        }
    }

    override fun checkClientTrusted(chain: Array<out X509Certificate>, authType: String) =
        throw CertificateException("this side never accepts clients")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

class NotThePairedPc : CertificateException("This is not the PC you paired with")

/** sendBuffer: for live video, a small buffer (bytes) so a slow Wi-Fi pushes back on us, where old frames
 *  are dropped, instead of Android queueing seconds of video in the socket. 0 keeps the system default. */
fun openPinned(host: String, port: Int, fingerprint: String, timeoutMs: Int = 8000, sendBuffer: Int = 0): SSLSocket {
    val context = SSLContext.getInstance("TLS")
    context.init(null, arrayOf(PinnedTrust(fingerprint)), null)
    val plain = Socket()
    plain.tcpNoDelay = true  // small messages (taps, keys, status) go at once
    if (sendBuffer > 0) plain.sendBufferSize = sendBuffer
    plain.connect(java.net.InetSocketAddress(host, port), timeoutMs)
    val socket = context.socketFactory.createSocket(plain, host, port, true) as SSLSocket
    socket.soTimeout = 90_000
    socket.startHandshake()
    return socket
}
