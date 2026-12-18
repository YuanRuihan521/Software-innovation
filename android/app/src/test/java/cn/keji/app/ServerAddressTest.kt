package cn.keji.app

import org.junit.Assert.*
import org.junit.Test

class ServerAddressTest {
    @Test
    fun defaultKeepsOriginalWorkspace() {
        assertEquals("http://127.0.0.1:8000", ServerAddress.saved(null).url)
        assertEquals("", ServerAddress.saved("corrupted").namespace)
        assertEquals("", ServerAddress.parse(" HTTP://127.0.0.1:8000/ ").namespace)
    }

    @Test
    fun allowsAllPrivateRangesAndEmulatorBridge() {
        for (host in
            listOf(
                "10.0.2.2",
                "10.255.255.254",
                "172.16.0.1",
                "172.31.255.254",
                "192.168.31.179",
                "192.168.0.1",
            )) {
            val url = "http://$host:8000"
            assertEquals(url, ServerAddress.parse("$url/").url)
        }
    }

    @Test
    fun rejectsPublicCleartextAndAmbiguousAddresses() {
        for (host in
            listOf(
                "172.15.255.255",
                "172.32.0.1",
                "192.169.1.1",
                "192.167.255.255",
                "8.8.8.8",
                "0.0.0.0",
                "169.254.1.1",
                "192.168.0.256",
                "10.0.00.1",
                "010.0.0.1",
                "10.1",
                "192.168.1.1.example.org",
                "example.org",
                "[::1]",
                "127.0.0.1@evil.test",
            )) {
            assertThrows(host, Exception::class.java) { ServerAddress.parse("http://$host:8000") }
        }
    }

    @Test
    fun rejectsMalformedRootsAndSecrets() {
        for (url in
            listOf(
                "",
                "192.168.31.179:8000",
                "ftp://example.org",
                "https://",
                "http://10.0.0.1:",
                "http://10.0.0.1:0",
                "http://10.0.0.1:65536",
                "https://a:b@site.test",
                "https://site.test/api",
                "https://site.test?secret",
                "https://site.test#part",
            )) {
            assertThrows(url, Exception::class.java) { ServerAddress.parse(url) }
        }
    }

    @Test
    fun stableWorkspacePerOriginAndNoRedirects() {
        val https = ServerAddress.parse(" HTTPS://Demo.Example.org:443/ ")
        assertEquals("https://demo.example.org", https.url)
        assertEquals(https.namespace, ServerAddress.saved(https.url).namespace)
        assertNotEquals("", https.namespace)
        assertNotEquals(
            https.namespace,
            ServerAddress.parse("https://demo.example.org:8443").namespace,
        )
        val connection = https.open("compare?use_model=true")
        assertEquals("https://demo.example.org/compare?use_model=true", connection.url.toString())
        assertFalse(connection.instanceFollowRedirects)
        assertNull(connection.getRequestProperty("Authorization"))
        connection.disconnect()
    }
}
