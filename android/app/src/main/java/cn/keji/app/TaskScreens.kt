package cn.keji.app

import android.content.Intent
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import org.json.JSONObject

@Composable
fun Detail(d: Desk, task: JSONObject) {
    val m = task.getJSONObject("meta")
    val snapshot = task.getJSONObject("snapshot")
    val version = task.getInt("version")
    val context = LocalContext.current
    var deleting by remember { mutableStateOf(false) }
    var exporting by remember { mutableStateOf(false) }
    val canEdit = d.draft == Draft()
    val sample = m.str("title") == Draft.sample.title && m.str("course") == Draft.sample.course &&
        version == 1 && snapshot.valueOf("截止时间") == "2026-12-24T18:00+08:00"
    Panel {
        Note("${m.str("course")}   /   ${m.str("cohort")} 班   /   ${m.str("term")}")
        Heading("${m.str("title")}    V$version")
        Note("截止时间   " + snapshot.valueOf("截止时间").displayTime().ifBlank { "待补充" } + "   北京时间")
        Action(if (canEdit) "比对补充通知" else "继续已有草稿", !d.busy) {
            if (canEdit) d.edit(Draft.read(m).copy(target = d.selected))
            d.go(Screen.Import)
        }
        if (sample && canEdit) {
            OutlinedButton({ d.edit(Draft.update.copy(target = d.selected)); d.go(Screen.Import) }) { Text("载入改期示例") }
        }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        TextButton({ d.plan = null; d.go(Screen.Plan) }) { Text("预览排期") }
        TextButton(d::history, enabled = !d.busy) { Text("版本历史") }
        TextButton({ exporting = true }) { Text("导出核对单") }
    }
    Heading("要求与依据")
    for (field in snapshot.keys()) {
        val value = snapshot.getJSONObject(field)
        Panel {
            Heading("$field   " + value.str("value").displayTime())
            Proof(value)
        }
    }
    TextButton({ deleting = true }, enabled = !d.busy) { Text("删除任务及历史", color = MaterialTheme.colorScheme.error) }
    if (deleting) AlertDialog(onDismissRequest = { deleting = false },
        title = { Text("永久删除这项任务？") },
        text = { Text("将清除服务器中的任务、关联候选与全部版本，以及本机对应缓存。操作无法撤销。") },
        dismissButton = { TextButton({ deleting = false }) { Text("取消") } },
        confirmButton = { TextButton({ deleting = false; d.delete() }) { Text("确认删除") } })
    if (exporting) AlertDialog(onDismissRequest = { exporting = false },
        title = { Text("核对分享内容") },
        text = { Text(shareText(task) + "\n分享后，已发出的副本无法撤回。") },
        dismissButton = { TextButton({ exporting = false }) { Text("取消") } },
        confirmButton = { TextButton({
            exporting = false
            val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, shareText(task))
            context.startActivity(Intent.createChooser(send, "分享核对单"))
        }) { Text("选择分享方式") } })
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
    var time by rememberSaveable { mutableStateOf(limit) }
    var free by rememberSaveable { mutableStateOf("") }
    var locked by rememberSaveable { mutableStateOf("") }
    var jobs by rememberSaveable { mutableStateOf("") }
    Heading("${task.getJSONObject("meta").str("title")}   /   V${task.getInt("version")}")
    if (hasTime) Note("截止   $limit  ·  北京时间")
    else {
        Note("通知没有具体时刻，请填写个人计划上限。此选择不会修改通知。")
        Field("计划上限  年-月-日 时:分", time) { time = it; d.plan = null }
    }
    Note("每行一个时段，例如 2026-12-20 19:00 22:00。按半小时排期，另留 30 分钟提交。")
    if (limit == "2026-12-22 18:00") {
        OutlinedButton({
            free = "2026-12-20 19:00 22:00\n2026-12-21 19:00 21:00\n2026-12-22 16:00 18:00"
            jobs = "核对代码 60\n补齐报告 120\n录制视频 120 核对代码\n组内复核 60 核对代码 补齐报告 录制视频"
            locked = ""
            d.plan = null
        }) { Text("填入示例安排") }
    }
    Field("空闲时间", free, lines = 3) { free = it; d.plan = null }
    Field("锁定时段（选填）", locked, lines = 2) { locked = it; d.plan = null }
    Note("每行填写工作名、分钟数和前置工作，以空格分隔。例如「录制视频 120 核对代码」。")
    Field("剩余工作", jobs, lines = 3) { jobs = it; d.plan = null }
    Action("发送时段与工作，生成预览", !d.busy) {
        val target = time.trim()
        if (!hasTime && limit.isNotBlank() && target.substringBefore(" ") > limit) {
            d.message = "个人计划上限不可晚于截止日期"
        } else d.schedule(target, free, locked, jobs)
    }
    d.plan?.let { plan ->
        Panel {
            Heading(plan.str("message"))
            plan.getJSONArray("blocks").objects().forEach {
                val start = it.str("start").displayTime().take(16)
                val end = it.str("end").displayTime().take(16)
                Note("${it.str("name")}    $start – ${if (start.take(10) == end.take(10)) end.takeLast(5) else end}")
            }
        }
    }
}
