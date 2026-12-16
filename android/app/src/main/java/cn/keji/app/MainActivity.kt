package cn.keji.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.*
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import org.json.JSONObject

private val ink = Color(0xFF123249)
private val teal = Color(0xFF006E68)
private val pale = Color(0xFFDDF4EC)
private val muted = Color(0xFF506779)
private val paper = Color(0xFFF3F7F8)
private val amber = Color(0xFF904510)
private val rounded = RoundedCornerShape(18.dp)
private val full = Modifier.fillMaxWidth()

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = teal, onSurface = ink,
                background = paper, surface = Color.White, secondaryContainer = pale)) {
                Workspace()
            }
        }
    }
}

@Composable
private fun Workspace(d: Desk = viewModel()) {
    val home = d.screen == Screen.List
    BackHandler(!home) { if (!d.busy) d.back() }
    Scaffold(containerColor = paper) { padding ->
        Column(Modifier.padding(padding).imePadding().fillMaxSize()) {
            Row(full.padding(horizontal = 12.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                if (home) Icon(Icons.Default.CheckCircle, null, Modifier.padding(8.dp), tint = teal)
                else IconButton(onClick = d::back, enabled = !d.busy) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "返回") }
                Text(when(d.screen) {
                    Screen.List -> "课迹"
                    Screen.Import -> "导入通知"
                    Screen.Review -> "核对变更"
                    Screen.Detail -> "生效清单"
                    Screen.Plan -> "学习安排"
                    Screen.History -> "版本记录"
                }, color = ink, fontSize = 21.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.weight(1f))
                Note(if (d.online) "已连接" else "本机缓存")
                if (home) IconButton(onClick = d::refresh, enabled = !d.busy) { Icon(Icons.Default.Refresh, "刷新", tint = teal) }
                else Spacer(Modifier.width(12.dp))
            }
            if (d.busy) LinearProgressIndicator(full)
            if (d.message.isNotBlank()) Text(d.message, Modifier.padding(horizontal = 20.dp), color = amber)
            key(d.screen, d.review.optString("proposal")) {
                Column(full.verticalScroll(rememberScrollState()).padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    when (d.screen) {
                        Screen.List -> Home(d)
                        Screen.Import -> Input(d)
                        Screen.Review -> Review(d)
                        Screen.Detail -> d.current?.let { Detail(d,it) }
                        Screen.Plan -> d.current?.let { Planner(d,it) }
                        Screen.History -> History(d)
                    }
                    Spacer(Modifier.height(18.dp))
                }
            }
        }
    }
}

@Composable
fun Note(text: String, color: Color = muted) = Text(text, color = color, fontSize = 14.sp, lineHeight = 21.sp)

@Composable
fun Heading(text: String) = Text(text, color = ink, fontWeight = FontWeight.Bold, fontSize = 18.sp)

@Composable
fun Panel(color: Color = Color.White, content: @Composable ColumnScope.() -> Unit) {
    Surface(full, shape = rounded, color = color) {
        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(9.dp), content = content)
    }
}

@Composable
fun Action(text: String, enabled: Boolean = true, click: () -> Unit) {
    Button(onClick = click, modifier = full.heightIn(min = 50.dp), enabled = enabled, shape = RoundedCornerShape(14.dp)) {
        Text(text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
fun Field(label: String, value: String, modifier: Modifier = full, lines: Int = 1, edit: (String) -> Unit) {
    OutlinedTextField(value, edit, modifier, label = { Text(label) }, minLines = lines,
        singleLine = lines == 1, shape = RoundedCornerShape(12.dp), colors = OutlinedTextFieldDefaults.colors(
            unfocusedContainerColor = Color.White, focusedContainerColor = Color.White,
            unfocusedBorderColor = Color(0xFFB7C9CE)))
}

@Composable
private fun Home(d: Desk) {
    val hasDraft = d.draft != Draft()
    Panel(ink) {
        Text("我的课程任务", color = Color.White, fontSize = 25.sp, fontWeight = FontWeight.Bold)
        Note("共 ${d.tasks.size} 项已确认   ·   ${if (hasDraft) "1 份本机草稿" else "暂无草稿"}", Color(0xFFABE1D9))
        Spacer(Modifier.height(3.dp))
        Button(onClick = { d.go(Screen.Import) }, modifier = full.heightIn(min = 48.dp),
            shape = RoundedCornerShape(13.dp), colors = ButtonDefaults.buttonColors(containerColor = pale, contentColor = teal)) {
            Icon(Icons.Default.Add, null)
            Text(if (hasDraft) "  继续编辑草稿" else "  导入课程通知", fontWeight = FontWeight.Bold, fontSize = 16.sp)
        }
    }
    if (d.tasks.isEmpty()) {
        Panel {
            Note("快速体验   /   合成示例", teal)
            Heading("老师改了截止时间，哪些要求还有效？")
            Note("先导入课程设计通知，核对两份报告和源代码。确认后再试试改期通知，查看新旧要求。")
            if (!hasDraft) OutlinedButton(onClick = { d.edit(Draft.sample); d.go(Screen.Import) }) { Text("载入示例通知") }
        }
        Note("只有你确认过的要求会出现在清单中。原图和 PDF 留在本机。")
    } else {
        Heading("已确认的任务")
        d.tasks.forEach { t ->
            val m = t.getJSONObject("meta")
            val s = t.getJSONObject("snapshot")
            Surface(modifier = full, shape = rounded, onClick = { d.selected = t.str("id"); d.go(Screen.Detail) }) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Note("${m.str("course")}  ·  ${m.str("cohort")} 班   /   ${m.str("term")}", teal)
                    Heading("${m.str("title")}    V${t.getInt("version")}")
                    Note("截止   " + s.valueOf("截止时间").displayTime().ifBlank { "待补充" })
                }
            }
        }
    }
}

@Composable
private fun Input(d: Desk) {
    val a = d.draft
    var page by rememberSaveable { mutableStateOf(a.page.ifBlank { "1" }) }
    val photo = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri?.let { d.importFile(it, null) }
    }
    val pdf = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri?.let { d.importFile(it, page.toIntOrNull() ?: 1) }
    }
    Note("01    选取材料      /      02    核对原文      /      03    确认", teal)
    Field("课程", a.course) { d.edit(a.copy(course = it)) }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Field("学期", a.term, Modifier.weight(1f)) { d.edit(a.copy(term = it)) }
        Field("班级", a.cohort, Modifier.weight(1f)) { d.edit(a.copy(cohort = it)) }
    }
    Field("任务名称", a.title) { d.edit(a.copy(title = it)) }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Field("实验号（选填）", a.lab, Modifier.weight(1f)) { d.edit(a.copy(lab = it)) }
        Field("小组（选填）", a.group, Modifier.weight(1f)) { d.edit(a.copy(group = it)) }
    }
    Field("发布时间（选填）  2026-12-16 10:00", a.published) { d.edit(a.copy(published = it)) }
    Note("按北京时间填写。图片和 PDF 在本机取文，选择新材料将替换下方正文。")
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedButton({ photo.launch(arrayOf("image/*")) }, enabled = !d.busy) { Text("选截图") }
        Field("页码", page, Modifier.weight(1f)) { page = it }
        OutlinedButton({ pdf.launch(arrayOf("application/pdf")) }, enabled = !d.busy && (page.toIntOrNull() ?: 0) > 0) { Text("选 PDF") }
    }
    Field(a.kind + if (a.page.isBlank()) "" else " · 第 ${a.page} 页", a.text, lines = 4) {
        val manual = a.kind != "通知原文"
        d.edit(a.copy(text = it, kind = if (manual) "手动补充" else a.kind, page = ""))
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Checkbox(a.kind == "手动补充", { d.edit(a.copy(kind = if (it) "手动补充" else "通知原文", page = "")) })
        Note("标记为我的补充说明")
    }
    val target = d.tasks.find { it.str("id") == a.target }
    if (a.target.isNotBlank()) {
        Note("比对目标   " + (target?.getJSONObject("meta")?.str("title") ?: "任务已失效，请重新选择"), teal)
        TextButton({ d.edit(a.copy(target = "")) }) { Text("取消关联") }
    }
    Note("点击后将以上文字和课程信息发送至本机后端。请先移除姓名、学号等无关信息。")
    Action("发送文字并比对", !d.busy) { d.compare() }
    TextButton({ d.edit(Draft()); d.back() }, enabled = !d.busy) { Text("清空本机草稿", color = amber) }
}

@Composable
fun Proof(item: JSONObject?, label: String = "") {
    val p = item?.optJSONObject("proof") ?: return
    val page = if (p.isNull("page")) "" else " · 第 ${p.str("page")} 页"
    Note(label + p.str("kind") + page + "   " + p.str("published").displayTime(), teal)
    Note("“${p.str("quote")}”")
}

@Composable
private fun Review(d: Desk) {
    val p = d.review
    val base = p.getInt("base")
    val diff = p.getJSONArray("diff").objects()
    val warnings = p.getJSONArray("warnings")
    val questions = p.getJSONArray("questions")
    val matches = p.getJSONArray("matches").objects()
    Panel(pale) {
        Heading(p.getJSONObject("meta").str("title") + if (base == 0) "  ·  新建任务" else "  ·  V$base → V${base+1}")
        Note("共 ${diff.size} 项变化，尚未生效。请对照原句核实是否有遗漏。")
    }
    if (base == 0 && matches.isNotEmpty()) {
        Heading("要更新已有任务吗？")
        Note("仅按可用字段排序，未启用语义模型。点击任务可重新比对。")
        matches.forEach { match ->
            val id = match.str("id")
            val hint = if (match.getBoolean("recommend")) "推荐" else "备选"
            OutlinedButton({ d.compare(d.draft.copy(target = id)) }, enabled = !d.busy) {
                Text("$hint   ${match.str("title")}  ·  ${id.take(6)}  ·  ${(100*match.getDouble("score")).toInt()}%")
            }
        }
    }
    diff.forEach { item ->
        val before = item.optJSONObject("old")
        val after = item.optJSONObject("new")
        Panel {
            Note(item.str("action") + "    /    " + item.str("field"), teal)
            before?.let { Note("原值   " + it.str("value").displayTime()) }
            Heading(after?.str("value")?.displayTime()?.ifBlank { "移除此项" } ?: "移除此项")
            Proof(before, "原依据  ")
            Proof(after, "新依据  ")
        }
    }
    repeat(questions.length()) { Note(questions.getString(it), amber) }
    repeat(warnings.length()) { Note(warnings.getString(it), amber) }
    if (warnings.length() > 0) Field("裁定理由", d.reason, lines = 2) { d.reason = it }
    Action(if (base == 0) "确认新建任务" else "确认生成 V${base+1}",
        !d.busy && questions.length() == 0 && (warnings.length() == 0 || d.reason.isNotBlank())) { d.decide(true) }
    OutlinedButton({ d.decide(false) }, full, enabled = !d.busy) { Text("拒绝本次变更") }
}
