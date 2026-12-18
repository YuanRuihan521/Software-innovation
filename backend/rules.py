"""Deterministic candidates. No database writes and no implicit confirmation."""

import re
from datetime import datetime

from .clauses import (
    BOUND_FIELDS,
    ITEMS,
    NUMBER,
    PARENTS,
    clauses,
    constraints,
    details,
    drawing_versions,
    number,
    requirement,
)
from .deadlines import extension_question, pending_extension, read_deadline

SCORE_WEIGHTS = {"名称": 0.40, "交付物": 0.25, "明确引用": 0.10}
RECOMMEND_THRESHOLD = 0.80
RECOMMEND_MARGIN = 0.15


CONDITIONAL = re.compile(
    r"(?:仅|只)(?:适用于|针对|面向|开放给|对|供)|"
    r"(?:仅限|只限|仅允许|只允许)(?!\s*(?:格式|文件|类型|大小|附件|字数|时长|提交格式|PDF|JPG|JPEG|PNG|DOCX))|"
    r"(?:尚未通过|未参加一辩|未通过审核|审核未通过)|"
    r"(?:尚未|还未|未|没有|已)(?:通过|完成|提交|交齐|交|上交|参加|获批|获准|报名|达标|及格|过审)"
    r"[^，。！？；\n]{0,14}?(?:同学|学生|学员|人员|小组|者)|"
    r"(?:若|如果|如你|如有|凡是|凡)[^，。！？；\n]{0,16}(?:未|已|没有|符合|满足)|"
    r"(?:限于|适用对象[：:]|适用范围[：:]|面向)(?:未|已|补考|重修|延期)|"
    r"(?:补考|重修)(?:生|同学|学生|学员)",
    re.IGNORECASE,
)
SCOPE_QUESTION = "通知包含条件性适用范围，请确认该条件是否适用于你"


def scope_questions(source):
    questions = []
    cohorts = re.findall(r"(?<!\d)(\d{1,3})\s*班", source.text)
    selected = re.fullmatch(r"(\d{1,3})\s*班?", source.cohort)
    if cohorts and (not selected or any(int(n) != int(selected[1]) for n in cohorts)):
        questions.append("原文班级与所选班级不一致，请核对适用范围")
    header = re.fullmatch(
        r"([^\n·]{1,80}?)\s+\d{1,3}\s*班\s+·?\s*[^\n]+", source.text.splitlines()[0]
    )
    if header and header[1].strip() != source.course:
        questions.append("原文课程与所选课程不一致，请核对适用范围")
    experiment = r"实验\s*([一二三四五六七八九十\d]+)(?![\d一二三四五六七八九十]|\s*班)"
    selected_lab = re.search(experiment, source.lab or source.title)
    if selected_lab and any(
        n != selected_lab[1] for n in re.findall(experiment, source.text)
    ):
        questions.append("原文实验编号与所选任务不一致，请核对适用范围")
    if CONDITIONAL.search(source.text):
        questions.append(SCOPE_QUESTION)
    if (
        not source.published
        and "下周" in source.text
        and not cohorts
        and source.course not in source.text
    ):
        questions.append(
            "请核实这份通知所属的课程、班级和任务，补充原发布时间及准确截止时间"
        )
    if not source.published and re.search("转来|转发|听说", source.text):
        questions.append(
            "请核实原消息发布者、原发布时间与适用范围，并确认是否为更新后的正式要求"
        )
    return questions


def is_heading(quote):
    return (
        re.fullmatch(r"[^\n·]{1,80}?\s+\d{1,3}\s*班\s*·\s*[^。！？；\n]+", quote)
        is not None
    )


def proofs(source, source_id):
    for line in re.finditer(r"[^。！？；\n]+[。！？；]?", source.text):
        quote = line.group().strip()
        if not quote:
            continue
        start = line.start() + line.group().index(quote)
        yield {
            "source": source_id,
            "kind": source.kind,
            "page": source.page,
            "quote": quote,
            "start": start,
            "end": start + len(quote),
            "published": source.published.isoformat() if source.published else None,
        }


def extract(source, source_id):
    changes = {}
    questions = scope_questions(source)
    ambiguous_fields = set()
    possible_dates = set()
    previous_proof = None
    for proof in proofs(source, source_id):
        quote = proof["quote"]
        previous_quote = previous_proof["quote"] if previous_proof else ""
        # A course heading can qualify the body, but cannot itself require submission.
        if is_heading(quote):
            previous_proof = proof
            continue

        def add(field, value, action="设置", proof=proof):
            candidate = {
                "field": field,
                "value": value,
                "action": action,
                "proof": proof,
            }
            if field in ambiguous_fields:
                return
            previous = changes.get(field)
            if previous and previous["value"] != value:
                # Do not let whichever clause happens to appear last become the
                # candidate. Keep the field unchanged until the user clarifies.
                changes.pop(field, None)
                ambiguous_fields.add(field)
                questions.append(f"{field} 有多个不同说法，请确认后再更新")
                return
            # Preserve the first supporting sentence on a repeated obligation.
            if not previous:
                changes[field] = candidate

        try:
            due = read_deadline(quote, source.published)
            date_hint = due or read_deadline(quote, source.published, model=True)
            if date_hint:
                possible_dates.add(date_hint)
            if due:
                add("截止时间", due)
        except ValueError as exc:
            changes.pop("截止时间", None)
            ambiguous_fields.add("截止时间")
            questions.append(str(exc))
        drawings = drawing_versions(quote)
        for clause in clauses(quote):
            for key, token in ITEMS.items():
                if (
                    drawings
                    and key == "图纸"
                    and re.search(r"交\s*(?:两|2)种版本", clause)
                ):
                    continue
                evidence = requirement(clause, token)
                if evidence:
                    add(key, *evidence)
                    if evidence[0] is not None:
                        details(clause, key, add)
            if re.match(r"配图至少", clause):
                add("配图", "必交")
            count = re.search(rf"({NUMBER})份报告", clause)
            if count and requirement(clause, ITEMS["报告"]) == ("必交", "设置"):
                try:
                    n = number(count[1])
                    if n > 999:
                        raise ValueError
                    add("报告份数", n)
                except ValueError:
                    questions.append("请核对报告份数")
        for field in drawings:
            add(field, "必交")
        try:
            constraints(quote, add, previous_quote)
        except ValueError as exc:
            questions.append(str(exc))
        if (
            previous_proof
            and "调研" in source.title
            and source.title in previous_quote
            and "报告类型" not in changes
            and changes.get("报告字数下限", {}).get("proof") == proof
            and changes.get("问卷", {}).get("value") == "必交"
        ):
            # The assignment heading supplies the subject. Include it in the
            # evidence for the report type, not in the evidence for the limit.
            start = previous_proof["start"]
            add(
                "报告类型",
                "调研报告",
                proof=proof
                | {"start": start, "quote": source.text[start : proof["end"]]},
            )
        previous_proof = proof
    if len(possible_dates) > 1:
        changes.pop("截止时间", None)
        questions = [
            q for q in questions if not q.startswith("截止时间 有多个不同说法")
        ]
        options = " 还是 ".join(
            x.replace("T", " ").removesuffix("+08:00") for x in sorted(possible_dates)
        )
        questions.append(f"截止时间有多个说法，请确认是 {options}（北京时间）")
    if day := pending_extension(source.text):
        changes.pop("截止时间", None)
        questions.append(extension_question(day))
    return changes, list(dict.fromkeys(questions))


def validate_bounds(snapshot):
    for name in BOUND_FIELDS:
        low, high = snapshot.get(name + "下限"), snapshot.get(name + "上限")
        if (
            low
            and high
            and int(low["value"].split()[1]) > int(high["value"].split()[1])
        ):
            yield f"{name}下限高于上限，请核实"


def validate_snapshot(snapshot):
    for child, parent in PARENTS.items():
        if child in snapshot and parent not in snapshot:
            yield f"{child} 需要与{parent}一同核对"
    yield from validate_bounds(snapshot)


def review_checks(old, snapshot):
    # A rejected change restores the old value, including a cancelled child.
    fields = old.keys() | snapshot.keys()
    return {
        "dependencies": {k: v for k, v in PARENTS.items() if k in fields},
        "bounds": [
            name for name in BOUND_FIELDS if {name + "下限", name + "上限"} <= fields
        ],
    }


def compare(old, changes):
    result = old.copy()
    diff = []
    warnings = []
    timing = None
    expanded = changes.copy()
    # A named document can have a constraint without an explicit submission
    # obligation. Keep the quote and never promote an existing optional item.
    for child in ("报告字数下限", "报告字数上限", "说明文件位置", "运行说明"):
        parent = PARENTS[child]
        item = changes.get(child)
        if (
            item
            and item["value"] is not None
            and parent not in old
            and parent not in expanded
            and "model" not in item["proof"]
            and re.search(ITEMS[parent], item["proof"]["quote"], re.IGNORECASE)
        ):
            # Preserve the existing initial-report rule without overriding
            # a confirmed optional report when only the limit changes.
            required = parent == "报告" and any(
                re.match(r"报告(?:正文)?(?:至少|不少于|不低于)", part)
                for part in clauses(item["proof"]["quote"])
            )
            expanded[parent] = item | {
                "field": parent,
                "value": "必交" if required else "未注明是否必交",
                "action": "设置",
            }
    for child, parent in PARENTS.items():
        if parent in changes and changes[parent]["value"] is None and child in old:
            expanded[child] = changes[parent] | {"field": child}
    for field, item in expanded.items():
        prior = old.get(field)
        value = item["value"]
        if (prior or {}).get("value") == value:
            if prior is None and not (
                field in PARENTS and field.endswith(("下限", "上限"))
            ):
                warnings.append(f"{field} 没有可取消的旧条款")
            continue
        action = item["action"]
        if action == "设置":
            action = "替换" if prior else "新增"
        if prior:
            before = prior["proof"]["published"]
            now = item["proof"]["published"]
            if not before or not now:
                warnings.append(f"{field} 缺少发布时间，请核实先后顺序")
            elif datetime.fromisoformat(now) < datetime.fromisoformat(before):
                warnings.append(f"{field} 来自更早的通知，保留现行版")
                timing = "旧通知不覆盖"
            elif datetime.fromisoformat(now) == datetime.fromisoformat(before):
                warnings.append(
                    f"{field} 同时发布，原值为 {prior['value']}，新说法为 {value}。应以哪条为准？请提供裁定依据"
                )
                timing = timing or "待澄清"
        diff.append({"field": field, "action": action, "old": prior, "new": item})
        if value is None:
            result.pop(field, None)
        else:
            result[field] = item
    return result, diff, warnings, timing


def rank(source, changes, tasks):
    """Use only observed features. Missing semantic model is never scored as agreement."""

    def grams(name):
        s = re.sub(r"\W", "", name.lower())
        return {s[i : i + 2] for i in range(len(s) - 1)} or {s}

    ranked = []
    for task in tasks:
        meta = task.meta
        if any(
            meta.get(k) and getattr(source, k) and meta[k] != getattr(source, k)
            for k in ("course", "term", "cohort", "lab", "group")
        ):
            continue
        features = {}
        a, b = grams(source.title), grams(meta["title"])
        features["名称"] = (SCORE_WEIGHTS["名称"], len(a & b) / len(a | b))
        a, b = set(ITEMS) & changes.keys(), set(ITEMS) & task.snapshot.keys()
        if a and b:
            features["交付物"] = (
                SCORE_WEIGHTS["交付物"],
                len(a & b) / min(len(a), len(b)),
            )
        if "上次" + meta["title"] in source.text:
            features["明确引用"] = (SCORE_WEIGHTS["明确引用"], 1.0)
        score = sum(w * s for w, s in features.values()) / sum(
            w for w, s in features.values()
        )
        ranked.append(
            {
                "id": task.id,
                "title": meta["title"],
                "score": score,
                "features": list(features),
                "recommend": False,
            }
        )
    ranked.sort(key=lambda r: -r["score"])
    if ranked:
        best = ranked[0]
        best["recommend"] = (
            len(best["features"]) >= 2
            and best["score"] >= RECOMMEND_THRESHOLD
            and (
                len(ranked) == 1
                or best["score"] - ranked[1]["score"] >= RECOMMEND_MARGIN
            )
        )
    return ranked
