"""Deterministic candidates. No database writes and no implicit confirmation."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

CN = ZoneInfo("Asia/Shanghai")
SCORE_WEIGHTS = {"名称": 0.40, "交付物": 0.25, "明确引用": 0.10}
RECOMMEND_THRESHOLD = 0.80
RECOMMEND_MARGIN = 0.15
DATE = re.compile(
    r"(?:(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})日?|下周([一二三四五六日天]))(?:\s*(\d{1,2})(?:[:：](\d{2})|[时点](?:(\d{1,2})分?)?))?"
)
ITEMS = {
    "报告": "报告",
    "源代码": "(?:源)?代码|源码",
    "视频": "视频|录像",
    "演示文稿": "PPT|幻灯片|演示文稿",
    "数据集": "数据集",
}


def deadline(match, published):
    year, month, day, weekday, hour, minute, extra = match.groups()
    if weekday:
        if published is None:
            raise ValueError("相对日期缺少发布时间")
        anchor = published.astimezone(CN).date()
        date = anchor + timedelta(
            days=7 - anchor.weekday() + min("一二三四五六日天".index(weekday), 6)
        )
    else:
        date = datetime(int(year), int(month), int(day)).date()
    if hour is None:
        return date.isoformat()
    return datetime(
        date.year, date.month, date.day, int(hour), int(minute or extra or 0), tzinfo=CN
    ).isoformat(timespec="minutes")


def extract(source, source_id):
    changes = {}
    questions = []
    ambiguous_fields = set()
    # Explicit class numbers in the notice must agree with the selected class.
    cohorts = re.findall(r"(?<!\d)(\d{1,3})\s*班", source.text)
    selected = re.fullmatch(r"(\d{1,3})\s*班?", source.cohort)
    if cohorts and (not selected or any(int(n) != int(selected[1]) for n in cohorts)):
        questions.append("原文班级与所选班级不一致，请核对适用范围")
    if re.search(r"仅限|仅对|尚未通过|未通过的同学|未完成的同学|未提交的同学", source.text):
        questions.append("通知包含条件性适用范围，请确认该条件是否适用于你")
    for line in re.finditer(r"[^。！？；\n]+[。！？；]?", source.text):
        quote = line.group().strip()
        if not quote:
            continue
        start = line.start() + line.group().index(quote)
        proof = {
            "source": source_id,
            "kind": source.kind,
            "page": source.page,
            "quote": quote,
            "start": start,
            "end": start + len(quote),
            "published": source.published.isoformat() if source.published else None,
        }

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
            changes[field] = candidate

        if re.search("截止|提交时间|交付时间|收件时间|最终收件|延期|改到|改为|前提交|前交", quote):
            dates = list(DATE.finditer(quote))
            if len(dates) == 1 and not re.search(
                "下午|晚上|中午|凌晨|半|美东|UTC|待定|暂缓", quote
            ):
                try:
                    add("截止时间", deadline(dates[0], source.published))
                except ValueError:
                    questions.append("请核对日期、时间和通知发布时间")
            elif dates or re.search("截止|延期|提交时间|提前", quote):
                questions.append("请补充唯一的完整日期，时间请用北京时间 24 小时制")
        for clause in re.split("[，,]", quote):
            for key, token in ITEMS.items():
                if not re.search(token, clause, re.IGNORECASE):
                    continue
                if re.search(
                    r"(?:无需|不用|不再|取消|不必|免交).*(?:"
                    + token
                    + r")|(?:"
                    + token
                    + r").*(?:不用交|无需提交|取消提交)",
                    clause,
                    re.IGNORECASE,
                ):
                    add(key, None, "取消")
                elif re.search("可选|选交|自愿", clause):
                    add(key, "可选")
                elif re.search(
                    "提交|需交|补交|上交|另交|上传|必交|录制|交一份", clause
                ) and not re.search(
                    "无需|不必|取消|不用|不再|可合并|可以|可提交|任选|或", clause
                ):
                    add(key, "必交")
            if re.search("报告.*(?:可|允许).*合并", clause) and not re.search(
                "不可|不得|不允许", clause
            ):
                add("报告打包", "可合并文件，保留各份内容", "放宽")
            count = re.search(r"([一两二三四五]|\d+)份报告", clause)
            if (
                count
                and changes.get("报告", {}).get("value") == "必交"
                and "合并" not in clause
            ):
                n = count[1]
                if n.isdigit() and (len(n) > 3 or int(n) == 0):
                    questions.append("请核对报告份数")
                    continue
                add(
                    "报告份数",
                    int(n)
                    if n.isdigit()
                    else {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5}[n],
                )
        minimum = re.search(r"(?:至少|不少于|不低于|≥)\s*(\d+)\s*(分钟|秒)", quote)
        if minimum and "视频" in quote:
            if len(minimum[1]) > 6:
                questions.append("请核对视频时长")
                continue
            add(
                "视频时长下限",
                f"≥ {int(minimum[1]) * (60 if minimum[2] == '分钟' else 1)} 秒",
            )
    return changes, list(dict.fromkeys(questions))


def compare(old, changes):
    result = old.copy()
    diff = []
    warnings = []
    for field, item in changes.items():
        prior = old.get(field)
        value = item["value"]
        if (prior or {}).get("value") == value:
            if prior is None:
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
            elif datetime.fromisoformat(now) <= datetime.fromisoformat(before):
                warnings.append(f"{field} 来自更早或同时发布的通知")
        diff.append({"field": field, "action": action, "old": prior, "new": item})
        if value is None:
            result.pop(field, None)
            for child in {
                "报告": ["报告打包", "报告份数"],
                "视频": ["视频时长下限"],
            }.get(field, []):
                if child in result:
                    diff.append(
                        {
                            "field": child,
                            "action": "取消",
                            "old": result.pop(child),
                            "new": item,
                        }
                    )
        else:
            result[field] = item
    return result, diff, warnings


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
