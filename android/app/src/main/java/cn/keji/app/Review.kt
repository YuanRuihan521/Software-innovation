package cn.keji.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

@Composable
fun Review(d: Desk) {
    val p = d.review
    val base = p.getInt("base")
    val diff = p.getJSONArray("diff").objects()
    val questions = p.getJSONArray("questions")
    val warnings = p.getJSONArray("warnings")
    val matches = p.getJSONArray("matches").objects()
    Banner("待核对（未生效）    |    " + (if (base == 0) "新建任务" else "当前基准  V$base"))
    if (p.str("model_status").isNotBlank()) Note(p.str("model_status"))
    if (base == 0 && matches.isNotEmpty()) {
        Heading("要更新已有任务吗？")
        matches.forEach { match ->
            val id = match.str("id")
            val hint = if (match.getBoolean("recommend")) "推荐" else "备选"
            OutlinedButton({ d.compare(d.draft.copy(target = id)) }, enabled = !d.busy) {
                Text(
                    "$hint   ${match.str("title")}  ·  ${id.take(6)}   ${(100*match.getDouble("score")).toInt()}%"
                )
            }
        }
    }
    if (p.str("outcome").isNotBlank()) Note("处理建议  " + p.str("outcome"))
    if (p.str("scope_prompt").isNotBlank()) {
        Note(p.str("scope_prompt"))
        Note("仅确认本条的适用范围。核对并接受变更后才更新清单。")
    }
    if (p.optBoolean("scope_confirmed")) Note("已确认本条适用于我，请核对变更")
    repeat(questions.length()) { Banner(questions.getString(it), red) }
    repeat(warnings.length()) { Note(warnings.getString(it), amber) }
    if (warnings.length() > 0 && questions.length() == 0)
        Field("裁定理由（最多 300 字）", d.reason, lines = 2) { if (it.length <= 300) d.reason = it }
    val retained = p.getJSONObject("snapshot")
    val changed = diff.map { it.str("field") }
    val rows =
        diff +
            retained
                .keys()
                .asSequence()
                .filter { it !in changed }
                .map {
                    JSONObject()
                        .put("field", it)
                        .put("action", "保留")
                        .put("new", retained.getJSONObject(it))
                }
                .toList()
    for (item in rows) {
        val field = item.str("field")
        val before = item.optJSONObject("old")
        val after = item.optJSONObject("new")
        val keep = item.str("action") == "保留"
        val label = if (field == "截止时间" && item.str("action") == "替换") "改期" else item.str("action")
        val tint =
            when (label) {
                "改期",
                "取消" -> red
                "新增" -> Color(0xFF275FAD)
                "保留" -> muted
                else -> teal
            }
        val selected = field in d.accepted
        Surface(full, shape = rounded, shadowElevation = 2.dp) {
            Row(
                Modifier.height(IntrinsicSize.Min),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(Modifier.width(5.dp).fillMaxHeight().background(tint))
                Column(Modifier.weight(1f).padding(start = 14.dp, top = 12.dp, bottom = 4.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        BadgeLabel(label, tint)
                        Text("   $field", fontWeight = FontWeight.Medium)
                    }
                    Spacer(Modifier.height(6.dp))
                    if (after?.optJSONObject("proof")?.has("model") == true) Note("模型建议，需核实", amber)
                    if (before != null) Note(before.str("value").displayTime() + "  →")
                    Text(
                        after?.str("value")?.displayTime()?.ifBlank { "移除此项" } ?: "移除此项",
                        fontSize = 17.sp,
                    )
                    Row {
                        if (after != null) TextButton({ d.evidence(after) }) { Text("查看原文") }
                        if (before != null) TextButton({ d.evidence(before) }) { Text("旧依据") }
                    }
                }
                Column(
                    Modifier.padding(horizontal = 12.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    if (!keep && !d.restoring) {
                        Switch(
                            selected,
                            { d.accepted = if (it) d.accepted + field else d.accepted - field },
                            enabled = !d.busy,
                        )
                        Note(if (selected) "接受" else "拒绝", if (selected) teal else muted)
                    } else Note(if (keep) "沿用" else "恢复")
                }
            }
        }
    }
    OutlinedButton({ d.decide(false) }, full, enabled = !d.busy) {
        Text(if (p.str("scope_prompt").isNotBlank()) "本条不适用于我，保留原版" else "拒绝本次变更")
    }
}

fun quoteRange(text: String, proof: JSONObject): IntRange? {
    val quote = proof.str("quote")
    if (quote.isEmpty()) return null
    val index = runCatching { text.offsetByCodePoints(0, proof.getInt("start")) }.getOrNull()
    if (index != null && text.startsWith(quote, index)) return index until index + quote.length
    val found = text.indexOf(quote)
    if (found < 0 || found != text.lastIndexOf(quote)) return null
    return found until found + quote.length
}

@Composable
fun Evidence(d: Desk) {
    val p = d.proof
    val local = d.localProof
    val context = local?.text ?: p.str("quote")
    val range = quoteRange(context, p)
    val prefix = p.str("source").take(6).uppercase()
    Note("来源 $prefix   ·   " + p.str("published").displayTime().ifBlank { "未提供发布时间" })
    if (p.has("model")) Banner("模型建议，请对照原文核实")
    local?.bitmap?.let { photo ->
        val hits = local.matches(p)
        PhotoFrame(photo, lines = hits)
        if (hits.length() == 0) Note("无法定位识别行，请人工复核", amber)
    }
    Panel {
        Text(
            buildAnnotatedString {
                append(context)
                if (range != null)
                    addStyle(
                        SpanStyle(
                            background = Color(0xFFFFE877),
                            color = Color(0xFF222019),
                            fontWeight = FontWeight.Bold,
                        ),
                        range.first,
                        range.last + 1,
                    )
            },
            fontSize = 19.sp,
            lineHeight = 31.sp,
        )
    }
    if (local == null) Note("本机未保存完整材料，当前显示已记录的证据原句。")
    if (range == null) Proof(JSONObject().put("proof", p), "定位待核实  ")
}

@Composable
private fun PairButtons(
    left: String,
    right: String,
    d: Desk,
    onLeft: () -> Unit,
    onRight: () -> Unit,
) {
    Row(full, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedButton(
            onLeft,
            Modifier.weight(1f).heightIn(min = 48.dp),
            shape = rounded,
            enabled = !d.busy,
        ) {
            Text(left)
        }
        Button(
            onRight,
            Modifier.weight(1.2f).heightIn(min = 48.dp),
            shape = rounded,
            enabled = !d.busy,
        ) {
            Text(right)
        }
    }
}

@Composable
fun Footer(d: Desk) {
    if (
        d.screen !in listOf(Screen.Import, Screen.Review, Screen.Evidence, Screen.Team, Screen.Plan)
    )
        return
    Surface(full, shadowElevation = 5.dp) {
        Column(
            Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            when (d.screen) {
                Screen.Import -> {
                    if (d.cropBitmap != null) Action("识别选中区域", !d.busy, d::recognizeCrop)
                    else {
                        Action("确认上传并解析（仅进候选区）", !d.busy && d.draft.text.isNotBlank()) {
                            d.compare()
                        }
                        Note("仅发送正文与课程信息。图片模糊或无文字层时可手动粘贴。")
                    }
                }
                Screen.Review -> ReviewFooter(d)
                Screen.Evidence -> {
                    if (
                        d.previousScreen == Screen.Review &&
                            !d.restoring &&
                            d.proof.str("source") == d.review.str("source")
                    )
                        PairButtons(
                            "人工修正",
                            "核对无误，返回",
                            d,
                            {
                                d.edit(d.draft.copy(kind = "手动补充", page = ""))
                                d.go(Screen.Import)
                            },
                            d::back,
                        )
                    else Action("核对无误，返回", click = d::back)
                }
                Screen.Team -> {
                    val version = d.sheet.getInt("version")
                    Note("仅登记 V$version 回执，旧版本确认不会沿用。", amber)
                    Action(if (d.sheet.getBoolean("owner")) "导出核对单 / 复制回执" else "复制我的回执", !d.busy) {
                        if (
                            !d.sheet.getBoolean("owner") &&
                                d.sheet.getJSONObject("receipts").keys().asSequence().none {
                                    d.sheet
                                        .getJSONObject("receipts")
                                        .getJSONObject(it)
                                        .optBoolean("mine")
                                }
                        )
                            d.message = "请先点击你的分工登记回执"
                        else d.prepareShare()
                    }
                }
                Screen.Plan ->
                    if (!d.editingPlan && d.plan != null)
                        PairButtons("调整可用时段", "生成组内核对单", d, { d.editingPlan = true }, d::openTeam)
                    else
                        Action("发送时段与工作，生成预览", !d.busy) {
                            val date = d.current!!.getJSONObject("snapshot").valueOf("截止时间")
                            if (date.length == 10 && d.limit.trim().take(10) > date)
                                d.message = "排期上限不可晚于截止日期"
                            else d.schedule(d.limit, d.free, d.locked, d.jobs)
                        }
                else -> Unit
            }
        }
    }
}

@Composable
private fun ReviewFooter(d: Desk) {
    val p = d.review
    val block = p.reviewBlock(d.accepted, d.reason, d.restoring)
    var editingReason by remember { mutableStateOf(false) }
    Note("已接受 ${d.accepted.size} / ${p.getJSONArray("diff").length()} 项变更，未选中项不生效")
    if (block != null) {
        Text(
            block.message,
            color = red,
            fontWeight = FontWeight.SemiBold,
            fontSize = 15.sp,
            lineHeight = 21.sp,
        )
        when (block.action) {
            ReviewAction.EDIT -> {
                val deadline =
                    "截止时间" in block.message ||
                        "日期、时间" in block.message ||
                        p.optJSONObject("pending_extension") != null
                TextButton(
                    {
                        d.back()
                        d.message =
                            if (p.optJSONObject("pending_extension") != null)
                                block.message + "。请替换待定表述后重新比对。"
                            else if (deadline) "请将原文中的截止时间改为唯一的北京时间，例如「截止 2026-12-25 18:00」，再重新比对。"
                            else block.message
                    },
                    enabled = !d.busy,
                ) {
                    Text(if (deadline) "补充截止时间" else "核对并补充材料")
                }
            }
            ReviewAction.SCOPE ->
                TextButton(d::confirmScope, enabled = !d.busy) { Text("确认本条适用于我，查看变更") }
            ReviewAction.REASON ->
                TextButton({ editingReason = true }, enabled = !d.busy) { Text("填写裁定理由") }
            ReviewAction.ACCEPT_PARENT ->
                TextButton({ d.accepted += block.parent }, enabled = !d.busy) {
                    Text("一并接受${block.parent}")
                }
            ReviewAction.KEEP_PARENT ->
                TextButton({ d.accepted -= block.parent }, enabled = !d.busy) {
                    Text("保留${block.parent}")
                }
            ReviewAction.BACK -> TextButton(d::back, enabled = !d.busy) { Text("返回版本记录") }
            ReviewAction.SELECT -> Unit
        }
    }
    Action("确认并生成 V${p.getInt("base") + 1}", block == null && !d.busy) { d.decide(true) }
    if (editingReason) {
        var value by remember { mutableStateOf(d.reason) }
        AlertDialog(
            onDismissRequest = { editingReason = false },
            title = { Heading("填写裁定理由") },
            text = {
                Field("裁定理由（最多 300 字）", value, lines = 2) { if (it.length <= 300) value = it }
            },
            confirmButton = {
                Button(
                    {
                        d.reason = value.trim()
                        editingReason = false
                    },
                    enabled = value.isNotBlank(),
                ) {
                    Text("保存理由")
                }
            },
            dismissButton = { TextButton({ editingReason = false }) { Text("取消") } },
        )
    }
}
