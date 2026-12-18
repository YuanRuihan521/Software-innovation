package cn.keji.app

import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import org.json.JSONArray
import org.json.JSONObject

data class DemoNotice(val label: String, val draft: Draft)

data class DemoSeries(val notices: List<DemoNotice>) {
    fun matches(meta: JSONObject): Boolean {
        val initial = notices.first().draft
        return initial.course == meta.str("course") &&
            initial.title == meta.str("title") &&
            initial.cohort == meta.str("cohort") &&
            initial.term == meta.str("term")
    }
}

fun readDemos(data: String) =
    JSONArray(data).objects().map { series ->
        val template = Draft.read(series)
        DemoSeries(
            series.getJSONArray("notices").objects().map { item ->
                DemoNotice(
                    item.getString("label"),
                    template.copy(
                        published = item.getString("published"),
                        text = item.getString("text"),
                    ),
                )
            }
        )
    }

@Composable
fun PublicDemos(d: Desk) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    TextButton({ expanded = !expanded }) { Text(if (expanded) "收起公开演示" else "公开演示样例") }
    if (expanded)
        Panel {
            Note("根据公开资料改编，发布时间按当日零点演示。确认后会生成演示任务，后续通知可在任务详情中载入。")
            d.demos.forEach { demo ->
                val first = demo.notices.first()
                val existing = d.tasks.firstOrNull { demo.matches(it.getJSONObject("meta")) }
                OutlinedButton(
                    {
                        if (existing == null) {
                            d.edit(first.draft)
                            d.go(Screen.Import)
                        } else {
                            d.selected = existing.str("id")
                            d.go(Screen.Detail)
                        }
                    },
                    enabled = !d.busy,
                ) {
                    Text(first.label + if (existing == null) "" else " · 查看任务")
                }
            }
        }
}
