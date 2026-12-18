package cn.keji.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import org.json.JSONObject

@Composable
fun Detail(d: Desk, task: JSONObject) {
    val m = task.getJSONObject("meta")
    val snapshot = task.getJSONObject("snapshot")
    val version = task.getInt("version")
    var deleting by remember { mutableStateOf(false) }
    val canEdit = d.draft == Draft()
    val sample =
        m.str("title") == Draft.sample.title &&
            m.str("course") == Draft.sample.course &&
            version == 1 &&
            snapshot.valueOf("截止时间") == "2026-12-24T18:00+08:00"
    Panel {
        Note("${m.str("course")}   /   ${m.str("cohort")} 班   /   ${m.str("term")}")
        Heading("${m.str("title")}    V$version")
        Note("截止时间   " + snapshot.valueOf("截止时间").displayTime().ifBlank { "待补充" } + "   北京时间")
        Action(if (canEdit) "比对补充通知" else "继续已有草稿", !d.busy) {
            if (canEdit) d.edit(Draft.read(m).copy(target = d.selected))
            d.go(Screen.Import)
        }
        if (canEdit) {
            d.demos.firstOrNull { it.matches(m) }?.notices?.getOrNull(version)?.let { step ->
                OutlinedButton({
                    d.edit(step.draft.copy(target = d.selected))
                    d.go(Screen.Import)
                }, enabled = !d.busy) { Text(step.label) }
            }
        }
        if (sample && canEdit) {
            OutlinedButton({
                d.edit(Draft.update.copy(target = d.selected))
                d.go(Screen.Import)
            }) {
                Text("载入改期示例")
            }
        }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        TextButton({ d.openPlan() }) { Text("预览排期") }
        TextButton(d::history, enabled = !d.busy) { Text("版本历史") }
        TextButton(d::openTeam, enabled = !d.busy) { Text("组内核对单") }
    }
    Heading("要求与依据")
    for (field in snapshot.keys()) {
        val value = snapshot.getJSONObject(field)
        Panel {
            Heading("$field   " + value.str("value").displayTime())
            Proof(value)
            TextButton({ d.evidence(value) }) { Text("查看原文") }
        }
    }
    TextButton({ deleting = true }, enabled = !d.busy) {
        Text("删除任务及历史", color = MaterialTheme.colorScheme.error)
    }
    if (deleting)
        AlertDialog(
            onDismissRequest = { deleting = false },
            title = { Text("永久删除这项任务？") },
            text = { Text("将清除服务器中的任务、关联候选与全部版本，以及本机对应缓存。操作无法撤销。") },
            dismissButton = { TextButton({ deleting = false }) { Text("取消") } },
            confirmButton = {
                TextButton({
                    deleting = false
                    d.delete()
                }) {
                    Text("确认删除")
                }
            },
        )
}

@Composable
fun History(d: Desk) {
    Note("恢复会添加一个新版本，保留中间的变更记录。")
    d.history.forEachIndexed { index, entry ->
        val v = entry.getInt("version")
        val snapshot = entry.getJSONObject("snapshot")
        Panel {
            Heading("V$v" + if (index == 0) "    当前生效" else "")
            for (k in snapshot.keys()) Note("$k    ${snapshot.valueOf(k).displayTime()}")
            if (entry.str("reason").isNotBlank()) Note("裁定理由    " + entry.str("reason"))
            if (index > 0) OutlinedButton({ d.restore(v) }, enabled = !d.busy) { Text("预览恢复 V$v") }
        }
    }
}

@Composable
fun Planner(d: Desk, task: JSONObject) {
    val limit = task.getJSONObject("snapshot").valueOf("截止时间").displayTime()
    val hasTime = limit.length > 10
    val plan = d.plan
    if (!d.editingPlan && plan != null) {
        val available = plan.getInt("available") / 60.0
        val required = plan.getInt("required") / 60.0
        val ok = plan.getBoolean("ok")
        Banner(
            "可用 $available 小时  /  需求与缓冲 $required 小时\n" +
                plan.str("message") +
                if (ok) "" else "。截止时间不变",
            if (ok) teal else red,
        )
        val blocks = plan.getJSONArray("blocks").objects() + plan.getJSONArray("locked").objects()
        for (block in blocks.sortedBy { it.str("start") }) {
            val lock = block.optBoolean("locked")
            val start = block.str("start").displayTime().take(16)
            val end = block.str("end").displayTime().take(16)
            val tint = if (lock) muted else teal
            Row(
                full.height(IntrinsicSize.Min),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Box(Modifier.width(16.dp).fillMaxHeight(), contentAlignment = Alignment.TopCenter) {
                    Box(Modifier.fillMaxHeight().width(2.dp).background(Color(0xFFCFDBDC)))
                    Box(Modifier.padding(top = 12.dp).size(14.dp).background(tint, CircleShape))
                }
                Surface(
                    Modifier.weight(1f),
                    shape = rounded,
                    color = if (lock) Color(0xFFE6EAEF) else Color.White,
                    shadowElevation = 2.dp,
                ) {
                    Row(Modifier.height(IntrinsicSize.Min)) {
                        Box(Modifier.fillMaxHeight().width(5.dp).background(tint))
                        Column(Modifier.padding(14.dp)) {
                            Heading(
                                start.drop(5).replace('-', '.') +
                                    " – " +
                                    (if (start.take(10) == end.take(10)) end.takeLast(5) else end)
                            )
                            Note(block.str("name") + if (lock) "  ·  不可移动" else "", tint)
                        }
                    }
                }
            }
        }
        Note("截止  ${d.limit}  ·  北京时间。预览不会修改截止时间或分享私人日程。")
        return
    }
    Heading("${task.getJSONObject("meta").str("title")}   /   V${task.getInt("version")}")
    if (hasTime) Note("截止   $limit  ·  北京时间")
    else Field("个人排期上限  年-月-日 时:分", d.limit) { d.limit = it }
    Note("每行填写日期、开始和结束时间。工作按 30 分钟取整，另留 30 分钟提交。")
    if (limit == "2026-12-22 18:00") {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            for (conflict in listOf(false, true)) OutlinedButton({
                d.free = "2026-12-20 19:00 22:00\n2026-12-21 19:00 21:00\n2026-12-22 16:00 18:00"
                d.jobs = "核对源码 60\n补齐两份报告 120\n录制视频 120 核对源码\n组内复核 60 核对源码 补齐两份报告 录制视频"
                d.locked = if (conflict) "2026-12-21 20:00 21:00" else ""
            }) {
                Text(if (conflict) "填入冲突示例" else "填入示例安排")
            }
        }
    }
    Field("空闲时段  2026-12-20 19:00 22:00", d.free, lines = 3) { d.free = it }
    Field("锁定时段（选填）", d.locked, lines = 2) { d.locked = it }
    Note("工作名、分钟数、前置工作之间用空格隔开。例如「录制视频 120 核对源码」。")
    Field("剩余工作", d.jobs, lines = 4) { d.jobs = it }
}
