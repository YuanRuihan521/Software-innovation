package cn.keji.app

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class ContractTest {
    @Test
    fun initialSelectionRequiresOptInForModelFields() {
        val p = JSONObject("""{"diff":[{"field":"视频","new":{"proof":{}}},
            {"field":"交付物·调研手册","new":{"proof":{"model":"test"}}}]}""")
        assertEquals(setOf("视频"), p.initialSelection(false))
        assertEquals(setOf("视频", "交付物·调研手册"), p.initialSelection(true))
    }

    @Test
    fun keepLiteralTextAndDisplayNormalizedMidnight() {
        assertEquals("TXT", "TXT".displayTime())
        assertEquals("2027-01-01 00:00", "2027-01-01T00:00+08:00".displayTime())
    }

    @Test
    fun draftRoundTrip() {
        val input = Draft.sample.copy(kind = "PDF 文本", page = "2")
        assertEquals(input, Draft.read(input.save()))
        assertEquals(2, input.payload().getInt("page"))
        assertEquals("2026-12-15T10:00+08:00", input.payload().getString("published"))
        assertFalse(Draft.sample.payload().has("page"))
    }

    @Test
    fun previewUsesLocalTimeAndDependencies() {
        val body = planInput("2026-12-22 18:00", "2026-12-20 19:00 22:00", "", "报告 60\n复核 30 报告")
        assertEquals("2026-12-22T18:00+08:00", body.getString("deadline"))
        assertEquals(
            "报告",
            body.getJSONArray("jobs").getJSONObject(1).getJSONArray("after").getString(0),
        )
    }

    @Test
    fun cropStaysInsideImage() {
        val start = androidx.compose.ui.geometry.Rect(.1f, .1f, .9f, .9f)
        val moved = dragCrop(start, -1, 2f, -2f)
        assertEquals(1f, moved.right, .001f)
        assertEquals(0f, moved.top, .001f)
        val resized = dragCrop(start, 0, 1f, 1f)
        assertTrue(resized.width > .069f && resized.height > .069f)
    }

    @Test
    fun repeatedEvidenceUsesUnicodeOffsets() {
        val p = JSONObject().put("quote", "提交报告。").put("start", 7)
        val text = "📌提交报告。\n提交报告。"
        val range = quoteRange(text, p)!!
        assertEquals(8, range.first)
        assertEquals("提交报告。", text.substring(range))
        assertNull(quoteRange(text, p.put("start", 99)))
    }

    @Test
    fun screenshotRowsUseUnicodeCodePointOffsets() {
        val rows =
            org.json.JSONArray()
                .put(JSONObject().put("start", 0).put("text", "📌通知").put("box", org.json.JSONArray(listOf(0, 0, 1, 1))))
                .put(JSONObject().put("start", 4).put("text", "截止2026-12-24").put("box", org.json.JSONArray(listOf(0, 1, 1, 1))))
        val proof = JSONObject().put("quote", "截止2026-12-24").put("start", 4)
        assertEquals(1, LocalProof("📌通知\n截止2026-12-24", rows = rows).matches(proof).length())
    }

    @Test
    fun versionedInviteExcludesPrivateData() {
        val data =
            JSONObject(
                """{"version":2,"number":"SE01","deadline":"待补充",
        "roles":{"报告整理人":"报告必交"},"code":"0123456789abcdef0123456789abcdef",
        "fingerprint":"1122334455667788","receipts":{"反馈":"私密"},"proof":"私密"}"""
            )
        val content = sheetText(data)
        assertFalse("私密" in content)
        assertEquals(2, parseInvite(content).getInt("version"))
        assertEquals(data.getString("code"), parseInvite(inviteLine(data)).getString("code"))
        assertThrows(IllegalArgumentException::class.java) { parseInvite("KJ2/bad/1/xxxx") }
    }

    @Test
    fun delayedSheetLabelsThePreviousClockWithoutInventingANewOne() {
        val sheet = JSONObject(
            """{"number":"DEMO","version":1,"roles":{"报告整理人":"图例"},
               "deadline_warning":"延期至 2026-12-24，具体截止时刻待核实",
               "last_confirmed_deadline":"2026-12-21T09:00+08:00",
               "deadline":"旧值","code":"0123456789abcdef0123456789abcdef",
               "fingerprint":"1122334455667788"}"""
        )
        val text = sheetText(sheet)
        assertTrue(text.lines()[1].contains("延期至 2026-12-24，具体截止时刻待核实"))
        assertTrue(text.lines()[2].contains("上次确认值  2026-12-21 09:00"))
        assertFalse("2026-12-24 09:00" in text || "23:59" in text)
        assertEquals(1, parseInvite(text).getInt("version"))
    }

    @Test
    fun sanitizedExport() {
        val data =
            JSONObject(
                """{"meta":{"course":"软件工程","title":"课程设计","group":"私密小组"},
            "id":"abcd1234abcdef","version":2,"snapshot":{"报告":{"value":"必交","proof":{"quote":"私密原文"}}},"plan":"私密安排"}"""
            )
        val text = shareText(data)
        assertTrue("V2" in text && "必交" in text)
        assertFalse("私密" in text)
    }
}
