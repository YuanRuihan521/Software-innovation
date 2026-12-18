package cn.keji.app

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class ReviewChecksTest {
    private val p =
        JSONObject(
            """{
      "diff":[{"field":"报告"},{"field":"报告字数下限"},{"field":"README"},{"field":"说明文件位置"}],
      "snapshot":{"报告":{},"报告字数下限":{"value":"≥ 1500 字"},"README":{},"说明文件位置":{}},
      "dependencies":{"报告字数下限":"报告","说明文件位置":"README"},"questions":[],"warnings":[]
    }"""
        )
    private val all = p.initialSelection(false)

    @Test
    fun acceptsCompleteSelectionAndRechecksEveryToggle() {
        assertNull(p.reviewBlock(all, "", false))
        val block = p.reviewBlock(all - "README", "", false)!!
        assertEquals(ReviewAction.ACCEPT_PARENT, block.action)
        assertEquals("README", block.parent)
        assertNull(p.reviewBlock(all - "README" - "说明文件位置", "", false))
        assertEquals(ReviewAction.SELECT, p.reviewBlock(emptySet(), "", false)?.action)
    }

    @Test
    fun deadlineStillBlocksWithReasonAndAllAccepted() {
        p.put("questions", JSONArray().put("请补充唯一的完整截止时间"))
        val block = p.reviewBlock(all, "已核实", false)!!
        assertTrue(block.message.contains("截止时间"))
        assertEquals(ReviewAction.EDIT, block.action)
    }

    @Test
    fun scopeTakesPriorityOverEmptySelection() {
        p.put("questions", JSONArray().put("请确认适用条件")).put("scope_prompt", "仅限未提交的同学")
        assertEquals(ReviewAction.SCOPE, p.reviewBlock(emptySet(), "", false)?.action)
    }

    @Test
    fun warningsRequireNonBlankReasonIncludingRestores() {
        p.put("warnings", JSONArray().put("请核实先后顺序"))
        for (restore in listOf(false, true)) {
            assertEquals(ReviewAction.REASON, p.reviewBlock(all, "  ", restore)?.action)
            assertNull(p.reviewBlock(all, "已向老师确认", restore))
        }
    }

    @Test
    fun rejectedCancellationRestoresOldChild() {
        p.getJSONObject("snapshot").apply {
            remove("报告")
            remove("报告字数下限")
        }
        for (i in 0..1) p.getJSONArray("diff").getJSONObject(i).put("old", JSONObject())
        assertNull(p.reviewBlock(all, "", false))
        assertEquals(ReviewAction.KEEP_PARENT, p.reviewBlock(all - "报告字数下限", "", false)?.action)
        assertNull(p.reviewBlock(all - "报告字数下限" - "报告", "", false))
    }

    @Test
    fun orphanCanBeDeclinedWithoutBlockingOtherChanges() {
        p.getJSONObject("snapshot").remove("README")
        p.getJSONArray("diff").remove(2)
        val selected = p.initialSelection(false)
        assertEquals(ReviewAction.EDIT, p.reviewBlock(selected, "", false)?.action)
        assertNull(p.reviewBlock(selected - "说明文件位置", "", false))
    }

    @Test
    fun rejectedUpperBoundCanConflictWithNewMinimum() {
        p.put("bounds", JSONArray().put("报告字数"))
        p.getJSONObject("snapshot").put("报告字数上限", JSONObject().put("value", "≤ 2000 字"))
        p.getJSONArray("diff").put(JSONObject("""{"field":"报告字数上限","old":{"value":"≤ 1000 字"}}"""))
        assertTrue(p.reviewBlock(all, "", false)!!.message.contains("下限高于上限"))
        assertNull(p.reviewBlock(all + "报告字数上限", "", false))
    }
}
