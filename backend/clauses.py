"""Deliverable names, evidence cues and normalized submission constraints."""

import re

ITEMS = {
    "报告": "报告",
    "源代码": r"(?:源)?代码(?!库|仓|逻辑|分析)|源码",
    "视频": "视频|录像",
    "演示文稿": "PPT|幻灯片|演示文稿",
    "README": r"(?<![a-z])README(?![a-z])",
    "RAW原片": r"RAW\s*原片",
    "A3纸图": r"A3\s*纸图",
    "DWG电子图": r"DWG\s*电子图",
    "成片": "成片",
    "音频": "音频",
    "成员清单": r"(?:TXT\s*)?成员清单",
    "代码分析": "分析代码逻辑|代码分析",
    "原始数据页": "原始数据页|数据页",
    "路线图": "路线图",
    "新闻稿": "新闻稿|文字稿",
    "观察日志": "观察日志",
    "样稿照片": "拍摄实物样稿|样稿照片",
}
ITEMS.update(
    {
        name: re.escape(name)
        for name in [
            "数据集",
            "作品阐述",
            "关系矩阵",
            "闭包计算过程",
            "代码库链接",
            "预算明细",
            "采购清单",
            "反馈表",
            "实习周记",
            "纸质手册",
            "问卷",
            "抽样方案",
            "配图",
            "配器工程",
            "草图",
            "图纸",
            "分布图",
            "树种表",
            "测量表",
            "运行程序",
            "素描",
            "图例",
            "拍摄手记",
            "访谈反思",
            "代码仓",
            "对话记录",
            "展览导语",
            "展品说明",
            "统计输出",
            "例句卡",
            "汇报提纲",
            "阅读心得",
            "政策简报",
            "参考文献",
            "客流图",
            "初稿",
            "终稿",
            "年报点评",
            "计算底表",
        ]
    }
)
PARENTS = {
    "报告打包": "报告",
    "报告份数": "报告",
    "报告字数下限": "报告",
    "报告字数上限": "报告",
    "视频时长下限": "视频",
    "视频时长上限": "视频",
    "数据页位置": "原始数据页",
    "路线图位置": "路线图",
    "变量编码": "问卷",
    "配图数量下限": "配图",
}
CANCEL = re.compile(r"无需|不用|不再|取消|不必|免交|不收|停用|不需要|不交|不提交")
OPTIONAL = re.compile(r"可选|选交|自愿|可以不|可不交|非必交")
REQUIRE = re.compile(
    r"提交|需交|补交|上交|另交|上传|必交|录制|递交|请交|前交|组交|人交|专题交|^交|"
    r"请附(?!上)|再附|^附(?!上)|还要有|加上|在线填|实际运行|分析代码逻辑|请拍摄|也收|"
    r"传到|传教学平台|打包交|交[一两二三四五\d]+份|交两种版本"
)


def clauses(quote):
    # Keep lists together unless the next item introduces a new obligation.
    for part in re.split(
        r"[，,]|但是|但(?=需|要|可|不|取消)|(?<=必交|可选|免交|取消|不收)(?:而|和|、|及)(?=.{1,14}(?:必交|可选|取消|免交|不收))",
        quote,
    ):
        yield part.strip()


def requirement(clause, token, *, model=False):
    """Only infer polarity in the clause that actually names this item."""
    if not re.search(token, clause, re.IGNORECASE) or re.search(
        r"禁止|不得(?!超过)|不要(?!超过)|不可|不允许|不取消|不必取消|并非|是否|建议|任选|照旧|按原定|[?？]|或",
        clause,
    ):
        return None
    if re.search(r"取消|撤销|免除|去掉|不再|不用|无需", clause) and re.search(
        r"限制|格式|上限|下限|字数|时长|份数|命名|打包|压缩|合并|打印|修改|重交|重新",
        clause,
    ):
        return None
    if re.search(
        r"(?:无需|取消|不再|不用|免交|不收).*(?:另交|仍需|还需|必交)|(?:提交|必交).*(?:无需|免交|不收)",
        clause,
    ):
        return None
    if OPTIONAL.search(clause):
        return "可选", "放宽"
    if CANCEL.search(clause) or (model and re.search("撤销|免除|去掉|作废", clause)):
        return None, "取消"
    if re.search(r"可合并|可以|可提交|也行|可交|合并|取消|暂缓", clause):
        return None
    if REQUIRE.search(clause) or (
        model
        and re.search(
            "附上|随附|带上|需提供|须提供|一并提供|请提供|请带|需附|必须包含", clause
        )
    ):
        return "必交", "设置"
    return None


DIGITS = {s: i for i, s in enumerate("零一二三四五六七八九")} | {"两": 2}
NUMBER = r"(?:\d+|[一二两三四五六七八九]万|[一二两三四五六七八九]?十[一二三四五六七八九]?|[一二两三四五六七八九])"
LIMIT = re.compile(
    rf"(至少|不少于|不低于|≥|最多|至多|不(?:要|得)?超过|不多于|≤)\s*({NUMBER})\s*(分钟|秒|字|幅)"
    rf"|(?<![\d.])({NUMBER})\s*(分钟|秒|字|幅)起"
)


def number(text):
    if text.isdecimal():
        if len(text) > 6 or int(text) == 0:
            raise ValueError("请核对要求中的数量")
        return int(text)
    if text.endswith("万"):
        return DIGITS[text[0]] * 10000
    if "十" in text:
        tens, ones = text.split("十")
        return DIGITS.get(tens, 1) * 10 + DIGITS.get(ones, 0)
    return DIGITS[text]


def limits(quote, add):
    for match in LIMIT.finditer(quote):
        op, raw, unit, suffix_raw, suffix_unit = match.groups()
        unit = unit or suffix_unit
        n = number(raw or suffix_raw)
        lower = op in (None, "至少", "不少于", "不低于", "≥")
        if unit in ("分钟", "秒") and re.search(ITEMS["视频"], quote):
            field = "视频时长"
            n *= 60 if unit == "分钟" else 1
            unit = "秒"
        elif unit == "字":
            field = (
                "报告字数"
                if "报告" in quote
                else "反思字数"
                if "反思" in quote
                else "文字字数"
            )
        elif unit == "幅" and "配图" in quote:
            field = "配图数量"
        else:
            continue
        add(
            field + ("下限" if lower else "上限"), f"{'≥' if lower else '≤'} {n} {unit}"
        )


def constraints(quote, add):
    if re.search(
        r"[?？]|建议|不得(?!超过)|不允许|不可|暂缓|取消|不再|无需|不用|免交|不收", quote
    ):
        return
    limits(quote, add)
    if re.search(r"报告.*(?:可|允许).*合并", quote):
        add("报告打包", "可合并文件，保留各份内容", "放宽")
    elif re.search(r"(?:须|必须|要求)分(?:成|开).{0,6}文件", quote):
        add("文件组合", "必须分开")
    elif re.search(r"(?:可以|允许|可)合并|放在同一份里也可以", quote):
        add("文件组合", "可分可合", "放宽")
    formats = set(re.findall(r"PDF|JPG|JPEG|PNG|DOCX", quote.upper()))
    if formats and re.search(r"只收|仅限格式|格式仅限", quote):
        add("提交格式", "或".join(sorted(formats)))
    elif len(formats) > 1 and re.search(r"也行|也收|均可|都可以|也可", quote):
        add("提交格式", "或".join(sorted(formats)), "放宽")
    for size in re.finditer(
        r"(?:版面|幅面|纸张|统一按)(?:用|调成|改为|为|最后定的)?\s*([AB][0-6])(?!\d)",
        quote,
        re.IGNORECASE,
    ):
        add("幅面", size[1].upper())
    if re.search(r"变量.*(?:用|为)", quote):
        code = re.search(r"([A-Z])加([一二两三四五\d])位数字", quote)
        if code:
            add("变量编码", code[0])
    if "文件名" in quote and "下划线" in quote:
        names = re.search(
            r"(?:用|为)([\u4e00-\u9fff]{2,8}(?:、[\u4e00-\u9fff]{2,8}){1,4})[，,]",
            quote,
        )
        if names:
            add("文件命名", names[1].replace("、", "_"))
    if "数据页" in quote and re.search(r"贴在报告背面", quote):
        add("数据页位置", "报告背面")
    if "路线图" in quote and "放在日志末页" in quote:
        add("路线图位置", "日志末页")
    if "打包交" in quote:
        add("提交形式", "打包")
