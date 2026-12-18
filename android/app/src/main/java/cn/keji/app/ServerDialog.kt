package cn.keji.app

import android.security.NetworkSecurityPolicy
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import javax.net.ssl.SSLException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONException

@Composable
internal fun ServerDialog(
    current: ServerAddress,
    busy: Boolean,
    dismiss: () -> Unit,
    save: (ServerAddress) -> Unit,
) {
    var input by rememberSaveable { mutableStateOf(current.url) }
    val parsed =
        remember(input) {
            runCatching {
                val candidate = ServerAddress.parse(input)
                require(
                    candidate.url.startsWith("https://") ||
                        NetworkSecurityPolicy.getInstance().isCleartextTrafficPermitted
                ) {
                    "当前安装包要求使用 HTTPS 地址"
                }
                candidate
            }
        }
    val address = parsed.getOrNull()
    var testing by remember { mutableStateOf(false) }
    var result by remember(input) { mutableStateOf("") }
    var connected by remember(input) { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Heading("服务器地址") },
        text = {
            Column(
                Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedTextField(
                    input,
                    { input = it },
                    full,
                    enabled = !testing,
                    singleLine = true,
                    label = { Text("后端地址") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                    isError = address == null,
                )
                if (address == null) Note(parsed.exceptionOrNull()?.message.orEmpty(), red)
                Row(full, horizontalArrangement = Arrangement.SpaceBetween) {
                    TextButton({ input = ServerAddress.DEFAULT }, enabled = !testing) {
                        Text("恢复默认")
                    }
                    OutlinedButton(
                        onClick = {
                            if (address != null)
                                scope.launch {
                                    testing = true
                                    connected = false
                                    result = ""
                                    try {
                                        val version = address.testConnection()
                                        connected = true
                                        result = "连接成功 · 课迹 $version"
                                    } catch (e: CancellationException) {
                                        throw e
                                    } catch (_: SSLException) {
                                        result = "HTTPS 验证失败，请检查域名和证书"
                                    } catch (_: JSONException) {
                                        result = "未检测到课迹服务，请核对地址"
                                    } catch (e: IllegalArgumentException) {
                                        result = e.message.orEmpty()
                                    } catch (_: Exception) {
                                        result = "连接失败，请检查地址、网络和后端监听端口"
                                    } finally {
                                        testing = false
                                    }
                                }
                        },
                        enabled = address != null && !testing,
                    ) {
                        Text(if (testing) "正在连接…" else "测试连接")
                    }
                }
                if (result.isNotEmpty()) Banner(result, if (connected) teal else red)
                Note("同一局域网内请填写电脑的 IPv4 地址和端口。HTTP 未加密，仅限可信网络。公网请用 HTTPS。")
                Note("不同地址的任务和草稿分开保存，切回原地址即可查看。")
            }
        },
        dismissButton = { TextButton(dismiss) { Text("取消") } },
        confirmButton = {
            Button({ address?.let(save) }, enabled = address != null && !testing && !busy) {
                Text("保存并连接")
            }
        },
    )
}
