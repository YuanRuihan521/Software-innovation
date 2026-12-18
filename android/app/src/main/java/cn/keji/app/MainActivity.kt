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
import androidx.compose.material.icons.automirrored.filled.List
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

val ink = Color(0xFF19252D)
val teal = Color(0xFF107971)
val pale = Color(0xFFE2F4F0)
val muted = Color(0xFF55616B)
val paper = Color(0xFFF6F8FA)
val amber = Color(0xFF94520E)
val red = Color(0xFFB53336)
val rounded = RoundedCornerShape(10.dp)
val full = Modifier.fillMaxWidth()

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(
                colorScheme =
                    lightColorScheme(
                        primary = teal,
                        onSurface = ink,
                        background = paper,
                        surface = Color.White,
                        secondaryContainer = pale,
                    )
            ) {
                val settings = remember { getSharedPreferences("server", MODE_PRIVATE) }
                var server by remember {
                    mutableStateOf(ServerAddress.saved(settings.getString("address", null)))
                }
                key(server.url) {
                    val desk = viewModel<Desk>(key = server.url) { Desk(application, server) }
                    LaunchedEffect(desk) { desk.refresh() }
                    Workspace(desk) { next ->
                        settings.edit().putString("address", next.url).apply()
                        desk.online = false
                        desk.message = ""
                        if (next.url == server.url) desk.refresh() else server = next
                    }
                }
            }
        }
    }
}

@Composable
private fun Workspace(d: Desk, changeServer: (ServerAddress) -> Unit) {
    var showServer by rememberSaveable { mutableStateOf(false) }
    if (showServer) {
        ServerDialog(d.server, d.busy, { showServer = false }) {
            showServer = false
            changeServer(it)
        }
    }
    val home = d.screen == Screen.List
    BackHandler(!home) { if (!d.busy) d.back() }
    Scaffold(containerColor = paper) { padding ->
        Column(Modifier.padding(padding).imePadding().fillMaxSize()) {
            Row(
                full.background(Color.White).padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (home) Icon(Icons.Default.CheckCircle, null, Modifier.padding(8.dp), tint = teal)
                else
                    IconButton(onClick = d::back, enabled = !d.busy) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, "返回")
                    }
                Text(
                    when (d.screen) {
                        Screen.List -> "课迹"
                        Screen.Import -> "导入课程材料"
                        Screen.Review -> "变更核对"
                        Screen.Team -> "组内核对单"
                        Screen.Evidence -> "原文定位"
                        Screen.Detail -> "生效清单"
                        Screen.Plan -> "学习排期"
                        Screen.History -> "版本记录"
                    },
                    color = ink,
                    fontSize = 21.sp,
                    fontWeight = FontWeight.Bold,
                )
                Spacer(Modifier.weight(1f))
                when (d.screen) {
                    Screen.Review -> BadgeLabel("基准  V${d.review.getInt("base")}", muted)
                    Screen.Evidence ->
                        BadgeLabel(
                            d.proof.str("kind") +
                                if (d.proof.isNull("page")) "" else " 第 ${d.proof.str("page")} 页",
                            muted,
                        )
                    Screen.Import ->
                        TextButton({ d.metaOpen = !d.metaOpen }) {
                            Text(
                                (if (d.draft.course.isBlank()) "选择课程"
                                else d.draft.course.take(6) + " " + d.draft.cohort.take(3) + " 班") +
                                    " ▾"
                            )
                        }
                    else -> Note(if (d.online) "已连接" else "本机缓存")
                }
                if (home) {
                    TextButton({ showServer = true }) { Text("服务器地址") }
                    IconButton(onClick = d::refresh, enabled = !d.busy) {
                        Icon(Icons.Default.Refresh, "刷新", tint = teal)
                    }
                } else Spacer(Modifier.width(12.dp))
            }
            HorizontalDivider(color = Color(0xFFE2E8EB))
            if (d.busy) LinearProgressIndicator(full)
            if (d.message.isNotBlank())
                Text(d.message, Modifier.padding(horizontal = 20.dp), color = amber)
            key(d.screen, d.review.optString("proposal"), d.editingPlan) {
                Column(
                    full.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    when (d.screen) {
                        Screen.List -> Home(d)
                        Screen.Evidence -> Evidence(d)
                        Screen.Team -> TeamScreen(d)
                        Screen.Import -> Input(d)
                        Screen.Review -> Review(d)
                        Screen.Detail -> d.current?.let { Detail(d, it) }
                        Screen.Plan -> d.current?.let { Planner(d, it) }
                        Screen.History -> History(d)
                    }
                    Spacer(Modifier.height(18.dp))
                }
                Footer(d)
            }
        }
    }
}

@Composable
fun Note(text: String, color: Color = muted) =
    Text(text, color = color, fontSize = 14.sp, lineHeight = 21.sp)

@Composable
fun Heading(text: String) = Text(text, color = ink, fontWeight = FontWeight.Bold, fontSize = 18.sp)

@Composable
fun Panel(color: Color = Color.White, content: @Composable ColumnScope.() -> Unit) {
    Surface(full, shape = rounded, color = color, shadowElevation = 1.dp) {
        Column(
            Modifier.padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(9.dp),
            content = content,
        )
    }
}

@Composable
fun Action(text: String, enabled: Boolean = true, click: () -> Unit) {
    Button(
        onClick = click,
        modifier = full.heightIn(min = 50.dp),
        enabled = enabled,
        shape = RoundedCornerShape(14.dp),
    ) {
        Text(text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
fun Field(
    label: String,
    value: String,
    modifier: Modifier = full,
    lines: Int = 1,
    edit: (String) -> Unit,
) {
    OutlinedTextField(
        value,
        edit,
        modifier,
        label = { Text(label) },
        minLines = lines,
        singleLine = lines == 1,
        shape = RoundedCornerShape(12.dp),
        colors =
            OutlinedTextFieldDefaults.colors(
                unfocusedContainerColor = Color.White,
                focusedContainerColor = Color.White,
                unfocusedBorderColor = Color(0xFFB7C9CE),
            ),
    )
}

@Composable
private fun Home(d: Desk) {
    val hasDraft = d.draft != Draft()
    Panel(ink) {
        Text("我的课程任务", color = Color.White, fontSize = 25.sp, fontWeight = FontWeight.Bold)
        Note(
            "共 ${d.tasks.size} 项已确认   ·   ${if (hasDraft) "1 份本机草稿" else "暂无草稿"}",
            Color(0xFFABE1D9),
        )
        Spacer(Modifier.height(3.dp))
        Button(
            onClick = { d.go(Screen.Import) },
            modifier = full.heightIn(min = 48.dp),
            shape = RoundedCornerShape(13.dp),
            colors = ButtonDefaults.buttonColors(containerColor = pale, contentColor = teal),
        ) {
            Icon(Icons.Default.Add, null)
            Text(
                if (hasDraft) "  继续编辑草稿" else "  导入课程通知",
                fontWeight = FontWeight.Bold,
                fontSize = 16.sp,
            )
        }
    }
    ImportTeam(d)
    if (!hasDraft) PublicDemos(d)
    if (d.tasks.isEmpty()) {
        Panel {
            Note("快速体验   /   合成示例", teal)
            Heading("老师改了截止时间，哪些要求还有效？")
            Note("先导入课程设计通知，核对两份报告和源代码。确认后再试试改期通知，查看新旧要求。")
            if (!hasDraft)
                OutlinedButton(
                    onClick = {
                        d.edit(Draft.sample)
                        d.go(Screen.Import)
                    }
                ) {
                    Text("载入示例通知")
                }
        }
        Note("只有你确认过的要求会出现在清单中。原图和 PDF 留在本机。")
    } else {
        Heading("已确认的任务")
        d.tasks.forEach { t ->
            val m = t.getJSONObject("meta")
            val s = t.getJSONObject("snapshot")
            Surface(
                modifier = full,
                shape = rounded,
                onClick = {
                    d.selected = t.str("id")
                    d.go(Screen.Detail)
                },
            ) {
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
fun BadgeLabel(label: String, color: Color) {
    Text(
        label,
        Modifier.background(color.copy(alpha = .11f), RoundedCornerShape(5.dp))
            .padding(horizontal = 8.dp, vertical = 4.dp),
        color = color,
        fontSize = 13.sp,
        fontWeight = FontWeight.Medium,
    )
}

@Composable
fun Banner(text: String, color: Color = amber) {
    Text(
        text,
        full
            .background(color.copy(alpha = .09f), rounded)
            .border(1.dp, color.copy(alpha = .24f), rounded)
            .padding(12.dp),
        color = color,
        fontSize = 14.sp,
        lineHeight = 21.sp,
    )
}

@Composable
fun Input(d: Desk) {
    val a = d.draft
    val context = androidx.compose.ui.platform.LocalContext.current
    var page by rememberSaveable { mutableStateOf(a.page.ifBlank { "1" }) }
    var choosePage by rememberSaveable { mutableStateOf(false) }
    val photo =
        rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) {
            it?.let { uri -> d.importFile(uri, null) }
        }
    val pdf =
        rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) {
            it?.let { uri -> d.importFile(uri, page.toInt()) }
        }
    val bitmap = d.cropBitmap
    if (bitmap != null) {
        PhotoFrame(bitmap, d.crop) { d.crop = it }
        Note("拖动四角调整范围，拖动框内移动选区。请避开头像、姓名和群聊。")
        Row(full, horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton({ d.crop = androidx.compose.ui.geometry.Rect(0f, 0f, 1f, 1f) }) {
                Text("选择整图")
            }
            TextButton({ d.cropBitmap = null }, enabled = !d.busy) { Text("取消选择") }
        }
    } else {
        if (a.text.isBlank()) {
            Surface(full.height(215.dp), shape = rounded, color = Color(0xFFE8EEF1)) {
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    Icon(Icons.Default.AddCircle, "", Modifier.size(44.dp), tint = teal)
                    Spacer(Modifier.height(14.dp))
                    Heading("选择课程通知")
                    Note("截图可框选正文，PDF 可指定页码")
                }
            }
        } else {
            Field(a.kind + if (a.page.isBlank()) "" else " · 第 ${a.page} 页", a.text, lines = 7) {
                d.edit(
                    a.copy(text = it, kind = if (a.kind == "通知原文") a.kind else "手动补充", page = "")
                )
            }
        }
    }
    Row(full, horizontalArrangement = Arrangement.spacedBy(9.dp)) {
        listOf("导入截图", "导入 PDF", "粘贴文本").forEachIndexed { i, title ->
            Surface(
                modifier = Modifier.weight(1f),
                shape = rounded,
                color = Color.White,
                enabled = !d.busy,
                border = BorderStroke(1.dp, Color(0xFFD3DCE1)),
                onClick = {
                    when (i) {
                        0 -> photo.launch(arrayOf("image/*"))
                        1 -> choosePage = true
                        else -> {
                            val clip =
                                context
                                    .getSystemService(android.content.ClipboardManager::class.java)
                                    .primaryClip
                            val pasted = clip?.getItemAt(0)?.text?.toString()
                            if (pasted.isNullOrBlank()) d.message = "剪贴板中没有文字，请在下方输入"
                            else {
                                d.cropBitmap = null
                                d.edit(a.copy(text = pasted, kind = "通知原文", page = ""))
                            }
                        }
                    }
                },
            ) {
                Column(
                    Modifier.padding(vertical = 14.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Icon(
                        listOf(
                            Icons.Default.AccountBox,
                            Icons.AutoMirrored.Filled.List,
                            Icons.Default.Edit,
                        )[i],
                        null,
                        tint = ink,
                    )
                    Spacer(Modifier.height(6.dp))
                    Text(title, fontSize = 14.sp)
                }
            }
        }
    }
    if (choosePage)
        AlertDialog(
            onDismissRequest = { choosePage = false },
            title = { Heading("选择 PDF 页码") },
            text = { Field("从第 1 页开始", page) { page = it.filter(Char::isDigit).take(5) } },
            confirmButton = {
                Button(
                    {
                        choosePage = false
                        pdf.launch(arrayOf("application/pdf"))
                    },
                    enabled = (page.toIntOrNull() ?: 0) > 0,
                ) {
                    Text("打开文件")
                }
            },
        )
    if (bitmap == null) {
        if (a.text.isBlank()) Field("也可在这里输入通知", a.text, lines = 2) { d.edit(a.copy(text = it)) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(
                a.kind == "手动补充",
                { d.edit(a.copy(kind = if (it) "手动补充" else "通知原文", page = "")) },
            )
            Note("标记为我的补充说明")
        }
        Field("发布时间（选填）  2026-12-16 10:00", a.published) { d.edit(a.copy(published = it)) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(d.modelConsent, { d.modelConsent = it })
            Note("仅本次允许后端将正文发送给已配置的外部模型")
        }
    }
    if (
        d.metaOpen ||
            a.course.isBlank() ||
            a.title.isBlank() ||
            a.term.isBlank() ||
            a.cohort.isBlank()
    ) {
        Panel {
            Heading("课程与任务")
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
            TextButton(
                { d.metaOpen = false },
                enabled = listOf(a.course, a.cohort, a.term, a.title).all { it.isNotBlank() },
            ) {
                Text("收起课程信息")
            }
        }
    } else TextButton({ d.metaOpen = true }) { Text("编辑课程信息  ·  " + a.title) }
    if (a.target.isNotBlank()) TextButton({ d.edit(a.copy(target = "")) }) { Text("取消当前任务关联") }
    TextButton(
        {
            d.cropBitmap = null
            d.edit(Draft())
            d.back()
        },
        enabled = !d.busy,
    ) {
        Text("清空本机草稿", color = amber)
    }
}

@Composable
fun Proof(item: JSONObject?, label: String = "") {
    val p = item?.optJSONObject("proof") ?: return
    val page = if (p.isNull("page")) "" else " · 第 ${p.str("page")} 页"
    Note(label + p.str("kind") + page + "   " + p.str("published").displayTime(), teal)
    Note("“${p.str("quote")}”")
}
