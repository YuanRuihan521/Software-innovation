package cn.keji.app

import java.io.File
import org.junit.Assert.*
import org.junit.Test

class PublicDemosTest {
    @Test
    fun bundledNoticesUseOrdinaryDraftsAndStayInTheirSeries() {
        val demos = readDemos(File("src/main/assets/demos.json").readText())
        assertEquals(listOf(2, 3), demos.map { it.notices.size })
        for (demo in demos) {
            val initial = demo.notices.first().draft.payload()
            assertTrue(demo.matches(initial))
            assertEquals(1, demos.count { it.matches(initial) })
            for (notice in demo.notices) {
                val body = notice.draft.payload()
                assertTrue(demo.matches(body))
                assertFalse(body.has("task"))
                assertTrue(body.getString("published").endsWith("+08:00"))
                assertEquals(notice.draft, Draft.read(notice.draft.save()))
            }
            assertFalse(demo.matches(initial.put("cohort", "其他班")))
        }
    }
}
