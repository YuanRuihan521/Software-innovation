"""Normalize only supported, unambiguous Beijing deadlines from the source."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

CN = ZoneInfo("Asia/Shanghai")
DATE = re.compile(
    r"(?:(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})日?|下周([一二三四五六日天]))"
    r"(?:\s*(中午|上午|下午|晚上|凌晨)?\s*(\d{1,2})(?:[:：](\d{2})|[时点](?:(\d{1,2})分?|半)?))?"
)
DEADLINE = re.compile(
    r"截止|截稿|提交时间|交付时间|收件时间|最终收件|延期|顺延到|改到|改为|改成|调整到|延至|补交到|"
    r"交卷时间|交稿时间|收作业|提交入口关闭|交至|交到|顺延至|推迟至|系统关闭|关闭入口|系统于.+关闭|下周[一二三四五六日天].{0,6}交|前(?:每人|各组|全部|打包)?(?:提?交|递交|上传|传|完成)|"
    r"(?:时|点|半|分|\d|日)\s*(?:收齐|收[。；！]?$|打包交|提交|交稿|交卷|交[。；！]?$|前上交)"
)
# Additional cues require an independently suggested date from the model.
MODEL_CUE = re.compile(r"最迟|最晚|收取|收稿|停止接收|封箱|关停|锁定提交入口")


def deadline(match, published):
    year, month, day, weekday, period, hour, minute, extra = match.groups()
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
    h, m = int(hour), int(minute or extra or 0)
    if match[0].endswith("半"):
        m = 30
    if period in ("下午", "晚上") and 1 <= h <= 11:
        h += 12
    elif period and not (
        (period == "中午" and h == 12)
        or (period == "上午" and 1 <= h <= 11)
        or (period == "凌晨" and 0 <= h <= 5)
    ):
        raise ValueError("时段与时刻不一致")
    if h == 24 and m == 0:
        date += timedelta(days=1)
        h = 0
    return datetime(date.year, date.month, date.day, h, m, tzinfo=CN).isoformat(
        timespec="minutes"
    )


def pending_extension(text):
    """Return only an explicit date. Never inherit or manufacture a clock."""
    matches = list(DATE.finditer(text))
    if len(matches) != 1 or re.search(
        r"取消|作废|是否|建议|不延|[？?]|UTC|GMT|美东|转发|转来|听说",
        text,
        re.IGNORECASE,
    ):
        return None
    match = matches[0]
    if (
        not match[1]
        or match[6]
        or not re.search(
            r"(?:延至|延期到|延期至|顺延到|顺延至|推迟至)\s*$", text[: match.start()]
        )
        or not re.match(
            r"\s*[，,。；\n]?\s*(?:具体)?(?:收件|截止|提交)?(?:时刻|时间|几点)\s*(?:另定|待定|未定|另行通知)",
            text[match.end() :],
        )
    ):
        return None
    try:
        return deadline(match, None)
    except ValueError:
        return None


def extension_question(day):
    return f"通知称延期至 {day}，请核实当天具体几点截止（北京时间）"


def read_deadline(quote, published, *, model=False):
    if not DEADLINE.search(quote) and not (model and MODEL_CUE.search(quote)):
        return None
    if re.search("开会|会议|答辩|上课|讲座", quote) and not re.search(
        "截止|收件|收齐|提交|截稿|前交", quote
    ):
        return None
    if "工作日" in quote and "考试结束" in quote:
        raise ValueError("请补充本批次考试结束日、工作日历和具体关闭时刻")
    if day := pending_extension(quote):
        raise ValueError(extension_question(day))
    dates = list(DATE.finditer(quote))
    if not dates and not re.search(
        r"截止|延期|提交时间|收件时间|截稿|工作日|下周|\d+月\d+日", quote
    ):
        return None
    if len(dates) != 1 or re.search(
        r"美东|UTC|GMT|待定|另定|暂缓|上课时|工作日|取消截止|截止.{0,6}取消|不再截止|作废|不再收取|尚未确定|[？?]",
        quote,
        re.IGNORECASE,
    ):
        raise ValueError("请补充唯一的完整截止时间，时间请用北京时间 24 小时制")
    match = dates[0]
    rest = quote[match.end() :]
    # Never silently discard a second clock, a malformed suffix or an unknown zone.
    if re.match(r"\s*(?:[\d:：+\-]|中午|T\d|Z\b)", rest) or re.search(
        r"下午|晚上|中午|上午|凌晨|半|(?:\d{1,2})(?:[:：]\d|[点时]|月\d+日)",
        quote[: match.start()] + rest,
    ):
        raise ValueError("请核对截止时间，存在多种说法或不完整的时刻")
    try:
        return deadline(match, published)
    except (ValueError, OverflowError) as exc:
        raise ValueError("请核对日期、时间和通知发布时间") from exc
