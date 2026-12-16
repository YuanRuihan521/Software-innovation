package cn.keji.app

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class ContractTest {
    @Test fun draftRoundTrip() {
        val input = Draft.sample.copy(kind = "PDF 文本", page = "2")
        assertEquals(input, Draft.read(input.save()))
        assertEquals(2, input.payload().getInt("page"))
        assertEquals("2026-12-15T10:00+08:00", input.payload().getString("published"))
        assertFalse(Draft.sample.payload().has("page"))
    }

    @Test fun previewUsesLocalTimeAndDependencies() {
        val body = planInput("2026-12-22 18:00", "2026-12-20 19:00 22:00", "", "报告 60\n复核 30 报告")
        assertEquals("2026-12-22T18:00+08:00", body.getString("deadline"))
        assertEquals("报告", body.getJSONArray("jobs").getJSONObject(1).getJSONArray("after").getString(0))
    }

    @Test fun sanitizedExport() {
        val data = JSONObject("""{"meta":{"course":"软件工程","title":"课程设计","group":"私密小组"},
            "id":"abcd1234abcdef","version":2,"snapshot":{"报告":{"value":"必交","proof":{"quote":"私密原文"}}},"plan":"私密安排"}""")
        val text = shareText(data)
        assertTrue("V2" in text && "必交" in text)
        assertFalse("私密" in text)
    }
}
