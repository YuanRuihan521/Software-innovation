package cn.keji.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import org.json.JSONObject

fun inviteData(sheet: JSONObject) =
    JSONObject()
        .put("code", sheet.str("code"))
        .put("version", sheet.getInt("version"))
        .put("fingerprint", sheet.str("fingerprint"))

fun inviteLine(sheet: JSONObject) =
    "KJ2/${sheet.str("code")}/${sheet.getInt("version")}/${sheet.str("fingerprint")}"

fun parseInvite(text: String): JSONObject {
    val line = text.trim().lines().last()
    val parts = line.split("/")
    require(
        parts.size == 4 &&
            parts[0] == "KJ2" &&
            parts[1].matches(Regex("[a-f0-9]{32}")) &&
            (parts[2].toIntOrNull() ?: 0) > 0 &&
            parts[3].matches(Regex("[a-f0-9]{16}"))
    ) {
        "请粘贴完整核对单或最后一行 KJ2 邀请码"
    }
    return JSONObject()
        .put("code", parts[1])
        .put("version", parts[2].toInt())
        .put("fingerprint", parts[3])
}

internal fun sheetDeadline(sheet: JSONObject): String {
    val previous = sheet.str("last_confirmed_deadline")
    return if (sheet.str("deadline_warning").isNotBlank() && previous.isNotBlank())
        "上次确认值  ${previous.displayTime()}  北京时间"
    else "截止  ${sheet.str("deadline").displayTime()}  北京时间"
}

fun sheetText(sheet: JSONObject) = buildString {
    appendLine("课迹  ${sheet.str("number")}  V${sheet.getInt("version")}")
    sheet.str("deadline_warning").takeIf { it.isNotBlank() }?.let { appendLine("⚠ $it") }
    appendLine(sheetDeadline(sheet))
    val roles = sheet.getJSONObject("roles")
    for (role in roles.keys().asSequence().sorted()) appendLine("$role  ${roles.str(role)}")
    append(inviteLine(sheet))
}

@Composable
fun ImportTeam(d: Desk) {
    var visible by rememberSaveable { mutableStateOf(false) }
    var code by rememberSaveable { mutableStateOf("") }
    OutlinedButton({ visible = true }, Modifier.fillMaxWidth()) { Text("我是组员  ·  导入组内核对单") }
    if (visible)
        AlertDialog(
            onDismissRequest = { visible = false },
            title = { Heading("导入组内核对单") },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Note("请连接与负责人相同的服务。可粘贴整份核对单或最后一行邀请码。")
                    Field("核对单 / KJ2 邀请码", code, lines = 3) { code = it }
                    if (d.message.isNotBlank()) Note(d.message, amber)
                }
            },
            confirmButton = {
                Button({ d.join(code) }, enabled = !d.busy && code.isNotBlank()) { Text("核验并导入") }
            },
            dismissButton = { TextButton({ visible = false }) { Text("取消") } },
        )
}

@Composable
fun TeamScreen(d: Desk) {
    val s = d.sheet
    val roles = s.getJSONObject("roles")
    val receipts = s.getJSONObject("receipts")
    val context = LocalContext.current
    var currentRole by rememberSaveable { mutableStateOf("") }
    var feedback by rememberSaveable { mutableStateOf("") }
    Panel {
        Heading("${s.str("number")}   |   版本号 V${s.getInt("version")}")
        s.str("deadline_warning").takeIf { it.isNotBlank() }?.let { Banner(it, red) }
        Note(sheetDeadline(s))
        Note("核对单不含原图、个人姓名和私人日程")
    }
    for (role in roles.keys()) {
        val r = receipts.optJSONObject(role)
        val canEdit = r == null || r.optBoolean("mine")
        Surface(
            onClick = {
                currentRole = role
                feedback = r?.str("feedback").orEmpty()
            },
            enabled = canEdit && !d.busy,
            shape = rounded,
            shadowElevation = 2.dp,
            modifier = full,
        ) {
            Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(
                    Modifier.weight(1f).padding(end = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Heading(role)
                    Note(roles.str(role).displayTime())
                    r?.str("feedback")?.takeIf { it.isNotBlank() }?.let { Note("反馈  $it", amber) }
                }
                val state = r?.str("status") ?: "待确认"
                BadgeLabel(state, if (state == "已确认") teal else amber)
            }
        }
    }
    Note("点击自己的角色登记回执。负责人和填写人可以查看反馈详情。")
    TextButton(d::refreshTeam, enabled = !d.busy) {
        Text("刷新回执  ·  已登记 ${receipts.length()} / ${roles.length()}")
    }
    if (currentRole.isNotEmpty())
        AlertDialog(
            onDismissRequest = { currentRole = "" },
            title = { Heading("$currentRole  ·  V${s.getInt("version")}") },
            text = {
                Column {
                    Note(roles.str(currentRole))
                    Field("反馈（最多 120 字）", feedback, lines = 2) { feedback = it.take(120) }
                    Note("回执提交至本机服务。请勿填写个人信息。")
                }
            },
            confirmButton = {
                Button({
                    d.reply(currentRole, "已确认", feedback)
                    currentRole = ""
                }) {
                    Text("确认要求")
                }
            },
            dismissButton = {
                TextButton(
                    {
                        d.reply(currentRole, "有疑问", feedback)
                        currentRole = ""
                    },
                    enabled = feedback.isNotBlank(),
                ) {
                    Text("提交疑问")
                }
            },
        )
    if (d.sheetDialog) {
        val mine =
            receipts
                .keys()
                .asSequence()
                .filter { receipts.getJSONObject(it).optBoolean("mine") }
                .toList()
        val receiptText = buildString {
            appendLine("课迹回执  ${s.str("number")}  V${s.getInt("version")}")
            for (role in mine) appendLine("$role  ${receipts.getJSONObject(role).str("status")}")
        }
        val exported = sheetText(s)
        val isOwner = s.getBoolean("owner")
        var receipt by remember { mutableStateOf(!isOwner) }
        val text = if (receipt) receiptText else exported
        AlertDialog(
            onDismissRequest = { d.sheetDialog = false },
            title = { Heading("分享前核对") },
            text = {
                Column(
                    Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    if (isOwner && mine.isNotEmpty())
                        TextButton({ receipt = !receipt }) {
                            Text(if (receipt) "切换至核对单" else "切换至我的回执")
                        }
                    Text(text)
                    Note(
                        if (receipt) "仅复制已登记的角色及状态，不含反馈正文。"
                        else "持邀请码者可查看本版分工并登记回执。仅发送给组员，发出的副本无法撤回。",
                        amber,
                    )
                }
            },
            confirmButton = {
                Button(
                    {
                        context
                            .getSystemService(ClipboardManager::class.java)
                            .setPrimaryClip(ClipData.newPlainText("课迹", text))
                        d.message = "已复制到剪贴板"
                        d.sheetDialog = false
                    },
                    enabled = !receipt || mine.isNotEmpty(),
                ) {
                    Text(if (receipt) "复制回执" else "复制核对单")
                }
            },
            dismissButton = {
                TextButton(
                    {
                        d.sheetDialog = false
                        context.startActivity(
                            Intent.createChooser(
                                Intent(Intent.ACTION_SEND)
                                    .setType("text/plain")
                                    .putExtra(Intent.EXTRA_TEXT, text),
                                "分享",
                            )
                        )
                    },
                    enabled = !receipt || mine.isNotEmpty(),
                ) {
                    Text("系统分享")
                }
            },
        )
    }
}
