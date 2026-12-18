package cn.keji.app

import org.json.JSONObject

internal enum class ReviewAction {
    EDIT,
    SCOPE,
    REASON,
    ACCEPT_PARENT,
    KEEP_PARENT,
    SELECT,
    BACK,
}

internal data class ReviewBlock(
    val message: String,
    val action: ReviewAction,
    val parent: String = "",
)

/** Mirror the server's final snapshot after declined changes revert to their old values. */
internal fun JSONObject.reviewBlock(
    accepted: Set<String>,
    reason: String,
    restoring: Boolean,
): ReviewBlock? {
    val questions = getJSONArray("questions")
    if (questions.length() > 0) {
        val action =
            when {
                restoring -> ReviewAction.BACK
                str("scope_prompt").isNotBlank() -> ReviewAction.SCOPE
                else -> ReviewAction.EDIT
            }
        return ReviewBlock(questions.getString(0), action)
    }
    if (accepted.isEmpty()) return ReviewBlock("请至少接受一项变更", ReviewAction.SELECT)

    val diff = getJSONArray("diff").objects().associateBy { it.str("field") }
    val snapshot = getJSONObject("snapshot")
    fun effective(field: String): JSONObject? =
        if (field in diff && field !in accepted) diff.getValue(field).optJSONObject("old")
        else snapshot.optJSONObject(field)

    val dependencies = optJSONObject("dependencies") ?: JSONObject()
    for (child in dependencies.keys()) {
        val parent = dependencies.getString(child)
        if (effective(child) == null || effective(parent) != null) continue
        val change = diff[parent]
        return when {
            change == null -> ReviewBlock("请补充${parent}要求，或取消接受${child}", ReviewAction.EDIT)
            parent in accepted ->
                ReviewBlock(
                    "取消${parent}时也需取消${child}，或保留${parent}",
                    ReviewAction.KEEP_PARENT,
                    parent,
                )
            else -> {
                val hint =
                    if (change.optJSONObject("new")?.optJSONObject("proof")?.has("model") == true)
                        "（模型建议，请先核实）"
                    else ""
                ReviewBlock("接受${child}还需接受${parent}$hint", ReviewAction.ACCEPT_PARENT, parent)
            }
        }
    }
    val bounds = optJSONArray("bounds")
    fun amount(field: String) =
        effective(field)?.str("value")?.split(' ')?.getOrNull(1)?.toIntOrNull()
    repeat(bounds?.length() ?: 0) { i ->
        val name = bounds!!.getString(i)
        val low = amount(name + "下限")
        val high = amount(name + "上限")
        if (low != null && high != null && low > high)
            return ReviewBlock("${name}下限高于上限，请调整接受项或修正原文", ReviewAction.EDIT)
    }
    if (getJSONArray("warnings").length() > 0 && reason.isBlank())
        return ReviewBlock("请核对警告并填写裁定理由", ReviewAction.REASON)
    return null
}
