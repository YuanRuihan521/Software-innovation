"""Normalize only supported, unambiguous Beijing deadlines from the source."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

CN = ZoneInfo("Asia/Shanghai")
WEEK = "一二三四五六日天"
CLOCK_NUMBER = (
    r"(?:\d{1,2}|[一二三四五]?十[一二三四五六七八九]?|[零一二两三四五六七八九])"
)
DATE = re.compile(
    r"(?<!\d)(?:(?P<year>\d{4})\s*[-年/.]\s*(?P<month>\d{1,2})\s*[-月/.]\s*(?P<day>\d{1,2})(?:\s*[日号])?"
    r"|(?P<short_month>\d{1,2})\s*月\s*(?P<short_day>\d{1,2})\s*[日号]"
    r"|(?P<week>下|本|这)(?:周|星期)(?P<weekday>[一二三四五六日天])|(?P<relative>今天|明天|后天|今日|明日|后日|明晚|今晚))"
    r"(?:\s*[（(]\s*(?:周|星期)(?P<label>[一二三四五六日天])\s*[）)])?"
    rf"(?:\s*(?P<period>中午|上午|下午|晚上|凌晨|晚)?\s*(?P<hour>{CLOCK_NUMBER})"
    rf"(?:\s*[:：]\s*(?P<minute>\d{{2}})|\s*[时点](?:(?P<extra>{CLOCK_NUMBER})分?|(?P<half>半))?))?"
)
DEADLINE = re.compile(
    r"截止|截稿|提交时间|交付时间|收件时间|最终收件|延期|顺延到|改到|改为|改成|调整到|调整至|改至|延至|补交到|补交至|原关闭点|原限|"
    r"交卷时间|交稿时间|收作业|提交入口关闭|交至|交到|顺延至|推迟至|系统关闭|关闭入口|系统于.+关闭|(?:[本这下]周[一二三四五六日天]|今天|明天|后天|明晚|今晚).{0,8}交|前(?:每人|各组|全部|打包)?(?:提?交|补交|补齐|递交|上传|传|完成)|"
    r"(?:时|点|半|分|\d|日)\s*(?:收齐|收[。；！]?$|打包交|提交|交稿|交卷|交[。；！]?$|前上交)"
)
# Additional cues require an independently suggested date from the model.
MODEL_CUE = re.compile(r"最迟|最晚|收取|收稿|停止接收|封箱|关停|锁定提交入口")


def clock_number(value):
    if not value:
        return 0
    if value.isdecimal():
        return int(value)
    digits = "零一二三四五六七八九"
    if "十" in value:
        left, right = value.split("十")
        return digits.index(left or "一") * 10 + digits.index(right or "零")
    return digits.index(value.replace("两", "二"))


def deadline(match, published):
    if match["year"]:
        date = datetime(
            int(match["year"]), int(match["month"]), int(match["day"])
        ).date()
    else:
        if published is None:
            raise ValueError("缺少原发布时间")
        anchor = published.astimezone(CN).date()
        if match["short_month"]:
            date = anchor.replace(
                month=int(match["short_month"]), day=int(match["short_day"])
            )
            if date < anchor:
                raise ValueError("缺少年份，不能推定跨年日期")
        elif match["week"]:
            offset = 7 if match["week"] == "下" else 0
            date = anchor + timedelta(
                days=offset - anchor.weekday() + min(WEEK.index(match["weekday"]), 6)
            )
        else:
            days = {"今": 0, "明": 1, "后": 2}[match["relative"][0]]
            date = anchor + timedelta(days=days)
    if match["label"] and min(WEEK.index(match["label"]), 6) != date.weekday():
        raise ValueError("星期与日期不一致")
    period = match["period"]
    if match["relative"] in ("明晚", "今晚"):
        if period or not match["hour"]:
            raise ValueError("晚间时刻不明确")
        period = "晚上"
    if match["hour"] is None:
        return date.isoformat()
    h = clock_number(match["hour"])
    m = 30 if match["half"] else clock_number(match["minute"] or match["extra"])
    if period in ("下午", "晚上", "晚") and 1 <= h <= 11:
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
        r"取消|作废|是否|建议|申请|例如|举例|不延|[？?]|UTC|GMT|美东|转发|转来|听说",
        text,
        re.IGNORECASE,
    ):
        return None
    match = matches[0]
    if (
        not match["year"]
        or match["hour"]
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
    if re.search(
        r"申请延期|申请延至|可申请|例如|举例|假设|能否延期|拟延期|建议延期", quote
    ):
        raise ValueError("请核实是否已正式批准延期及实际截止时间")
    if day := pending_extension(quote):
        raise ValueError(extension_question(day))
    dates = list(DATE.finditer(quote))
    if not dates and not re.search(
        r"截止|延期|提交时间|收件时间|截稿|工作日|下周|\d+月\d+日|\d+[:：]\d+|\d+[点时]前", quote
    ):
        return None
    # Only an explicit old-to-new construction disambiguates a pair of dates.
    if len(dates) == 2:
        old, new = dates
        if re.search(r"(?:由|从)\s*$", quote[: old.start()]) and re.fullmatch(
            r"\s*(?:调整至|调整为|延至|延期至|改为|改至|改到|推迟至|顺延至)\s*",
            quote[old.end() : new.start()],
        ):
            try:
                deadline(old, published)
            except (ValueError, OverflowError) as exc:
                raise ValueError("请核对变更前的截止时间") from exc
            quote = quote[: old.start()] + quote[new.start() :]
            dates = list(DATE.finditer(quote))
    if len(dates) != 1 or re.search(
        r"美东|UTC|GMT|另行通知|未定|待定|另定|(?:或|至|到)\s*\d{1,2}[日号]|暂缓|上课时|工作日|取消截止|截止.{0,6}取消|不再截止|作废|不再收取|尚未确定|[？?]",
        quote,
        re.IGNORECASE,
    ):
        raise ValueError("请补充唯一的完整截止时间，时间请用北京时间 24 小时制")
    match = dates[0]
    rest = quote[match.end() :]
    # Never silently discard a second clock, a malformed suffix or an unknown zone.
    if re.match(
        r"\s*(?:[\d:：+\-]|中午|晚|T\d|Z\b|[（(](?:周|星期))", rest
    ) or re.search(
        rf"下午|晚上|中午|上午|凌晨|半|(?:{CLOCK_NUMBER})(?:[:：]\d|[点时]|月\d+日)",
        quote[: match.start()] + rest,
    ):
        raise ValueError("请核对截止时间，存在多种说法或不完整的时刻")
    if match["short_month"] and published is None:
        raise ValueError("请补充截止年份或通知原发布时间")
    if not match["year"] and published is None:
        raise ValueError("请补充通知原发布时间或包含年份的完整截止时间")
    try:
        return deadline(match, published)
    except (ValueError, OverflowError) as exc:
        raise ValueError("请核对日期、时间和通知发布时间") from exc
