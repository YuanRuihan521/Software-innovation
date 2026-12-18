package cn.keji.app

import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

class ServerAddress private constructor(val url: String) {
    // Keep the existing device identity, draft and evidence for the original backend.
    val namespace = if (url == DEFAULT) "" else "-" + UUID.nameUUIDFromBytes(url.toByteArray())

    internal fun open(path: String): HttpURLConnection {
        return (URL("$url/$path").openConnection() as HttpURLConnection).apply {
            connectTimeout = 4000
            readTimeout = 12000
            instanceFollowRedirects = false
            useCaches = false
        }
    }

    // The address being tested has not been trusted or saved. Send no identity or task data.
    suspend fun testConnection() =
        withContext(Dispatchers.IO) {
            val conn = open("health")
            try {
                conn.readTimeout = 4000
                require(conn.responseCode == 200) { "健康检查返回 ${conn.responseCode}，请核对地址" }
                val body =
                    conn.inputStream.use { input ->
                        val bytes = ByteArray(4096)
                        var size = 0
                        while (size < bytes.size) {
                            val read = input.read(bytes, size, bytes.size - size)
                            if (read < 0) break
                            size += read
                        }
                        JSONObject(String(bytes, 0, size, Charsets.UTF_8))
                    }
                require(body.str("status") == "ok" && body.str("service") == "keji") {
                    "未检测到课迹服务，请核对地址"
                }
                body.str("version").take(24)
            } finally {
                conn.disconnect()
            }
        }

    companion object {
        const val DEFAULT = "http://127.0.0.1:8000"

        fun saved(value: String?) =
            runCatching { parse(value.orEmpty()) }.getOrElse { ServerAddress(DEFAULT) }

        fun parse(value: String): ServerAddress {
            val raw = value.trim().trimEnd('/')
            val invalid = "请填写完整地址，例如 http://192.168.1.10:8000"
            val uri = runCatching { URI(raw) }.getOrNull() ?: error(invalid)
            val scheme = uri.scheme?.lowercase()
            require(scheme == "http" || scheme == "https") { "地址需以 http:// 或 https:// 开头" }
            val host = uri.host?.lowercase() ?: error(invalid)
            require(
                uri.rawUserInfo == null &&
                    uri.rawQuery == null &&
                    uri.rawFragment == null &&
                    uri.rawPath.isNullOrEmpty()
            ) {
                "仅填写协议、主机和端口，请去掉账号、路径和参数"
            }
            val port = uri.port
            require(!raw.endsWith(':') && (port == -1 || port in 1..65535)) { "端口范围为 1 至 65535" }
            if (scheme == "http") {
                require(host == "127.0.0.1" || privateIPv4(host)) {
                    "HTTP 仅支持 127.0.0.1 和局域网私有 IPv4 地址，其他地址请用 HTTPS"
                }
            }
            val defaultPort = if (scheme == "http") 80 else 443
            val suffix = if (port == -1 || port == defaultPort) "" else ":$port"
            return ServerAddress("$scheme://$host$suffix")
        }

        private fun privateIPv4(host: String): Boolean {
            val parts = host.split('.')
            if (parts.size != 4) return false
            val bytes =
                parts.map { part ->
                    val number = part.toIntOrNull() ?: return false
                    // Reject octal, abbreviated and out-of-range addresses before URL parsing.
                    if (number !in 0..255 || number.toString() != part) return false
                    number
                }
            return bytes[0] == 10 ||
                (bytes[0] == 172 && bytes[1] in 16..31) ||
                (bytes[0] == 192 && bytes[1] == 168)
        }
    }
}
