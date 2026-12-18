package cn.keji.app

import android.app.Application
import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import androidx.compose.runtime.*
import androidx.compose.ui.geometry.Rect
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeParseException
import java.util.UUID
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject

fun JSONArray.objects() = List(length()) { getJSONObject(it) }

fun JSONObject.str(key: String) = if (isNull(key)) "" else getString(key)

fun String.beijing() =
    LocalDateTime.parse(trim().replace(' ', 'T')).atOffset(ZoneOffset.ofHours(8)).toString()

fun String.displayTime() =
    if (matches(Regex("""\d{4}-\d\d-\d\dT\d\d:\d\d(?:\+08:00)?""")))
        replace('T', ' ').removeSuffix("+08:00")
    else this

fun JSONObject.initialSelection(recovery: Boolean) =
    getJSONArray("diff").objects()
        .filter { recovery || it.optJSONObject("new")?.optJSONObject("proof")?.has("model") != true }
        .map { it.str("field") }
        .toSet()

fun JSONObject.valueOf(field: String) = optJSONObject(field)?.str("value").orEmpty()

fun shareText(task: JSONObject) = buildString {
    val meta = task.getJSONObject("meta")
    appendLine("课迹 · ${meta.str("course")} / ${meta.str("title")}")
    appendLine("编号 ${task.str("id").take(8)}   V${task.getInt("version")} · 北京时间")
    val items = task.getJSONObject("snapshot")
    for (field in items.keys()) appendLine("□ $field   ${items.valueOf(field).displayTime()}")
}

data class Draft(
    val course: String = "",
    val term: String = "",
    val cohort: String = "",
    val title: String = "",
    val published: String = "",
    val text: String = "",
    val kind: String = "通知原文",
    val page: String = "",
    val target: String = "",
    val lab: String = "",
    val group: String = "",
) {
    fun save() =
        JSONObject()
            .put("course", course)
            .put("term", term)
            .put("cohort", cohort)
            .put("title", title)
            .put("published", published)
            .put("text", text)
            .put("kind", kind)
            .put("page", page)
            .put("task", target)
            .put("lab", lab)
            .put("group", group)

    fun payload(): JSONObject {
        require(listOf(course, term, cohort, title, text).none { it.isBlank() }) {
            "请补全课程、学期、班级、任务名和正文"
        }
        require(text.trim().length <= 8000) { "请选取 8000 字以内的通知片段" }
        return save().apply {
            if (published.isBlank()) remove("published") else put("published", published.beijing())
            if (kind == "PDF 文本") put("page", page.toInt()) else remove("page")
            for (k in listOf("task", "lab", "group")) if (str(k).isBlank()) remove(k)
        }
    }

    companion object {
        fun read(o: JSONObject) =
            Draft(
                o.str("course"),
                o.str("term"),
                o.str("cohort"),
                o.str("title"),
                o.str("published"),
                o.str("text"),
                o.optString("kind", "通知原文"),
                o.str("page"),
                o.str("task"),
                o.str("lab"),
                o.str("group"),
            )

        val sample =
            Draft(
                "软件工程",
                "2026 秋",
                "01",
                "课程设计",
                "2026-12-15 10:00",
                "提交两份报告和源代码。截止 2026-12-24 18:00。",
            )
        val update =
            sample.copy(
                published = "2026-12-16 10:00",
                text = "截止改为 2026-12-22 18:00。两份报告允许合并。另交一份视频，至少 5 分钟。",
            )
    }
}

private class Api(context: Context) {
    private val prefs = context.getSharedPreferences("device", Context.MODE_PRIVATE)
    private val identity =
        prefs.getString("id", null)
            ?: UUID.randomUUID().toString().also { prefs.edit().putString("id", it).apply() }

    suspend fun call(
        path: String,
        data: JSONObject? = null,
        verb: String = if (data == null) "GET" else "POST",
    ): String =
        withContext(Dispatchers.IO) {
            val conn = URL("http://127.0.0.1:8000/$path").openConnection() as HttpURLConnection
            try {
                conn.connectTimeout = 4000
                conn.readTimeout = 12000
                conn.instanceFollowRedirects = false
                conn.requestMethod = verb
                conn.setRequestProperty("Authorization", "Bearer $identity")
                if (data != null) {
                    conn.doOutput = true
                    conn.setRequestProperty("Content-Type", "application/json")
                    conn.outputStream.use { it.write(data.toString().toByteArray()) }
                }
                if (conn.responseCode !in 200..299) {
                    val detail =
                        conn.errorStream
                            ?.bufferedReader()
                            ?.use { it.readText() }
                            ?.let {
                                runCatching { JSONObject(it).opt("detail") as? String }.getOrNull()
                            }
                    throw IllegalStateException(detail ?: "请求失败，请核对输入（${conn.responseCode}）")
                }
                conn.inputStream.bufferedReader().use { it.readText() }
            } finally {
                conn.disconnect()
            }
        }
}

enum class Screen {
    List,
    Import,
    Review,
    Detail,
    Plan,
    History,
    Evidence,
    Team,
}

class Desk(app: Application) : AndroidViewModel(app) {
    private val cache = app.getSharedPreferences("desk", Context.MODE_PRIVATE)
    private val api = Api(app)
    var draft by mutableStateOf(Draft.read(JSONObject(cache.getString("draft", "{}")!!)))
        private set

    var tasks by mutableStateOf(JSONArray(cache.getString("tasks", "[]")).objects())
    var screen by mutableStateOf(Screen.List)
    var message by mutableStateOf("")
    var busy by mutableStateOf(false)
    var online by mutableStateOf(false)
    var selected by mutableStateOf("")
    val current
        get() = tasks.find { it.str("id") == selected }

    var review by mutableStateOf(JSONObject())
    var restoring by mutableStateOf(false)
    var reason by mutableStateOf("")
    var history by mutableStateOf(listOf<JSONObject>())
    var plan by mutableStateOf<JSONObject?>(null)
    private var request = ""
    var accepted by mutableStateOf(setOf<String>())
    var metaOpen by mutableStateOf(false)
    var modelConsent by mutableStateOf(false)
    var cropBitmap by mutableStateOf<Bitmap?>(null)
    var crop by mutableStateOf(Rect(.06f, .1f, .94f, .9f))
    var localProof by mutableStateOf<LocalProof?>(null)
    var proof by mutableStateOf(JSONObject())
    var previousScreen = Screen.List
    var teamFrom = Screen.List
    var sheet by mutableStateOf(JSONObject())
    var sheetDialog by mutableStateOf(false)
    private val evidenceDir = File(app.filesDir, "evidence")
    private val draftDir = File(app.filesDir, "pending")
    private var draftProof: LocalProof? = null
    var free by mutableStateOf("")
    var locked by mutableStateOf("")
    var jobs by mutableStateOf("")
    var limit by mutableStateOf("")
    var editingPlan by mutableStateOf(true)

    init {
        refresh()
    }

    fun edit(value: Draft) {
        if (value.text != draft.text || value.kind != draft.kind || value == Draft()) {
            draftProof = null
            draftDir.deleteRecursively()
            modelConsent = false
        }
        draft = value
        cache.edit().putString("draft", value.save().toString()).apply()
    }

    fun go(next: Screen) {
        message = ""
        if (screen == Screen.Import && next != Screen.Import) {
            modelConsent = false
            metaOpen = false
            cropBitmap = null
        }
        screen = next
    }

    fun back() =
        go(
            when (screen) {
                Screen.Evidence -> previousScreen
                Screen.Team -> teamFrom
                Screen.History,
                Screen.Plan -> Screen.Detail
                Screen.Review -> if (restoring) Screen.History else Screen.Import
                else -> Screen.List
            }
        )

    private fun runWork(action: suspend () -> Unit) {
        if (busy) return
        busy = true
        message = ""
        viewModelScope.launch {
            try {
                action()
            } catch (e: CancellationException) {
                if (e is TimeoutCancellationException)
                    message = "PDF/OCR 处理超过 300 秒，草稿已保留。请缩小选区或手动粘贴"
                else throw e
            } catch (_: IOException) {
                online = false
                message = "连接中断，草稿已保留。请检查后端与 adb reverse，再刷新核对。"
            } catch (_: DateTimeParseException) {
                message = "请使用北京时间，如 2026-12-22 18:00"
            } catch (e: Exception) {
                message = e.message ?: "处理失败，请重试"
            } finally {
                busy = false
            }
        }
    }

    private fun cacheTasks(items: List<JSONObject>) {
        tasks = items
        cache.edit().putString("tasks", JSONArray(items).toString()).apply()
        online = true
    }

    fun refresh() = runWork { cacheTasks(JSONArray(api.call("tasks")).objects()) }

    fun importFile(uri: Uri, page: Int?) = runWork {
        try {
            if (page == null) {
                cropBitmap = decodePhoto(getApplication(), uri)
                crop = Rect(.06f, .1f, .94f, .9f)
            } else {
                val result = withTimeout(300_000) { readPage(getApplication(), uri, page) }
                require(result.text.isNotBlank())
                cropBitmap = null
                edit(draft.copy(text = result.text, kind = "PDF 文本", page = page.toString()))
                draftProof = result
                withContext(Dispatchers.IO) { result.save(draftDir) }
            }
        } catch (e: CancellationException) {
            throw e
            } catch (e: Exception) {
            message = e.message ?: "无法取文，请检查页码、文件加密或图片清晰度，也可手动粘贴"
        }
    }

    fun recognizeCrop() = runWork {
        val result = withTimeout(300_000) { readCrop(cropBitmap!!, crop) }
        require(result.text.isNotBlank()) { "选区没有识别到文字，请重新框选或粘贴" }
        edit(draft.copy(text = result.text, kind = "截图识别", page = ""))
        modelConsent = false
        draftProof = result
        cropBitmap = null
        withContext(Dispatchers.IO) { result.save(draftDir) }
    }

    private fun proofDir(task: String, source: String) = File(File(evidenceDir, task), source)

    fun evidence(item: JSONObject) = runWork {
        previousScreen = screen
        proof = item.getJSONObject("proof")
        val source = proof.str("source")
        val pending = screen == Screen.Review && !restoring && review.str("source") == source
        val key = if (screen == Screen.Review) review.str("task") else selected
        localProof =
            withContext(Dispatchers.IO) {
                val localDraft = draft
                if (pending)
                    draftProof
                        ?: LocalProof.load(draftDir)?.takeIf { it.text == localDraft.text }
                        ?: LocalProof(localDraft.text.trim())
                else LocalProof.load(proofDir(key, source))
            }
        go(Screen.Evidence)
    }

    fun openPlan() {
        free = ""
        locked = ""
        jobs = ""
        plan = null
        editingPlan = true
        limit = current!!.getJSONObject("snapshot").valueOf("截止时间").displayTime()
        go(Screen.Plan)
    }

    fun openTeam() = runWork {
        val version = current!!.getInt("version")
        val data = api.call("tasks/$selected/sheet/$version", JSONObject())
        teamFrom = screen
        sheet = JSONObject(data)
        go(Screen.Team)
    }

    fun join(text: String) = runWork {
        val invite = parseInvite(text)
        val result = JSONObject(api.call("team/import", invite))
        require(
            text.trim().replace("\r\n", "\n") == sheetText(result).trim() ||
                text.trim() == inviteLine(result)
        ) {
            "同版核对单内容不符，请获取原始核对单"
        }
        teamFrom = Screen.List
        sheet = result
        go(Screen.Team)
    }

    fun refreshTeam() = runWork { reloadSheet() }

    fun prepareShare() = runWork {
        reloadSheet()
        sheetDialog = true
    }

    private suspend fun reloadSheet() {
        val path = "tasks/$selected/sheet/${sheet.getInt("version")}"
        val owner = sheet.getBoolean("owner") && teamFrom != Screen.List
        sheet = JSONObject(if (owner) api.call(path, JSONObject()) else api.call("team/import", inviteData(sheet)))
    }

    fun reply(role: String, status: String, feedback: String) = runWork {
        val data =
            inviteData(sheet).put("role", role).put("status", status).put("feedback", feedback)
        sheet = JSONObject(api.call("team/receipt", data))
        message = "V${sheet.getInt("version")} 回执登记成功"
    }

    private fun showPreview(result: String, recovery: Boolean) {
        review = JSONObject(result)
        accepted = review.initialSelection(recovery)
        restoring = recovery
        reason = ""
        request = UUID.randomUUID().toString()
        online = true
        go(Screen.Review)
    }

    fun compare(value: Draft = draft) = runWork {
        edit(value)
        val path = if (modelConsent) "compare?use_model=true" else "compare"
        modelConsent = false
        showPreview(api.call(path, value.payload()), false)
    }

    fun confirmScope() = runWork {
        require(review.str("scope_prompt").isNotBlank())
        val ref = review.str("proposal")
        showPreview(api.call("compare?scope_proposal=$ref", draft.payload()), false)
    }

    fun decide(accept: Boolean) = runWork {
        val path = "proposals/${review.str("proposal")}"
        if (accept) {
            val data =
                JSONObject()
                    .put("request", request)
                    .put("base", review.getInt("base"))
                    .put("reason", reason)
            data.put("accepted", JSONArray(accepted.toList()))
            val task = JSONObject(api.call("$path/confirm", data))
            selected = task.str("id")
            val previous = current
            if (previous == null || previous.getInt("version") <= task.getInt("version")) {
                cacheTasks(listOf(task) + tasks.filterNot { it.str("id") == selected })
            }
            var proofSaved = true
            if (!restoring) {
                val dir = proofDir(selected, review.str("source"))
                val saved =
                    withContext(Dispatchers.IO) {
                        runCatching {
                                val local =
                                    draftProof
                                        ?: LocalProof.load(draftDir)?.takeIf {
                                            it.text == draft.text
                                        }
                                        ?: LocalProof(draft.text.trim())
                                local.save(dir)
                            }
                            .isSuccess
                    }
                if (saved) edit(Draft()) else proofSaved = false
            }
            plan = null
            go(Screen.Detail)
            if (!proofSaved) message = "清单已生效，原文缓存失败，草稿已保留"
        } else {
            api.call("$path/reject", JSONObject())
            back()
        }
    }

    fun history() = runWork {
        history = JSONArray(api.call("tasks/$selected/history")).objects()
        go(Screen.History)
    }

    fun restore(version: Int) = runWork {
        showPreview(api.call("tasks/$selected/restore/$version", JSONObject()), true)
    }

    fun delete() = runWork {
        api.call("tasks/$selected", verb = "DELETE")
        cacheTasks(tasks.filterNot { it.str("id") == selected })
        if (draft.target == selected) edit(Draft())
        File(evidenceDir, selected).deleteRecursively()
        sheet = JSONObject()
        localProof = null
        history = emptyList()
        review = JSONObject()
        plan = null
        go(Screen.List)
    }

    fun schedule(deadline: String, free: String, locked: String, work: String) = runWork {
        val input = planInput(deadline, free, locked, work)
        plan = JSONObject(api.call("plan", input))
        api.call(
            "tasks/$selected/plans",
            JSONObject().put("version", current!!.getInt("version")).put("plan", input),
        )
        editingPlan = false
    }
}

fun planInput(deadline: String, free: String, locked: String, work: String): JSONObject {
    fun windows(text: String) =
        JSONArray(
            text.lines().filter(String::isNotBlank).map { line ->
                val parts = line.trim().split(Regex("\\s+"))
                require(parts.size == 3) { "时段格式为 年-月-日 开始时间 结束时间" }
                JSONObject()
                    .put("start", "${parts[0]} ${parts[1]}".beijing())
                    .put("end", "${parts[0]} ${parts[2]}".beijing())
            }
        )
    val jobs =
        work.lines().filter(String::isNotBlank).map { line ->
            val parts = line.trim().split(Regex("\\s+"))
            require(parts.size >= 2 && parts[1].toIntOrNull() != null) {
                "每行填写工作名、分钟数和可选的前置工作，以空格分隔"
            }
            JSONObject()
                .put("name", parts[0])
                .put("minutes", parts[1].toInt())
                .put("after", JSONArray(parts.drop(2)))
        }
    return JSONObject()
        .put("deadline", deadline.beijing())
        .put("free", windows(free))
        .put("locked", windows(locked))
        .put("jobs", JSONArray(jobs))
}
