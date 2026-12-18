"""Deliverable names, evidence cues and normalized submission constraints."""

import re

ITEMS = {
    "报告": r"(?<!开题)报告",
    "开题报告": "开题报告",
    "源代码": r"(?:源)?代码(?!库|仓|逻辑|分析)|源码",
    "视频": "视频|录像",
    "演示文稿": "PPT|幻灯片|演示文稿",
    "README": r"(?<![a-z])README(?![a-z])",
    "RAW原片": r"RAW\s*原片",
    "A3纸图": r"A3\s*纸图",
    "DWG电子图": r"DWG\s*电子图",
    "图纸": "图纸",
    "成片": "成片",
    "音频": "音频",
    "成员清单": r"(?:TXT\s*)?成员清单",
    "代码分析": "分析代码逻辑|代码分析",
    "原始数据页": "原始数据页|数据页",
    "路线图": "路线图",
    "新闻稿": "新闻稿|文字稿",
    "观察日志": "观察日志",
    "选题": r"(?<![多单])选题",
    "阶段练习": "阶段练习",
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
    "配图数量上限": "配图",
    "视频份数": "视频",
    "例句数": "例句卡",
    "每例点评": "例句卡",
    "路线图数量": "路线图",
    "草图视角": "草图",
    "对话数量": "对话记录",
    "说明文件位置": "README",
    "运行说明": "README",
    "视频提交方式": "视频",
    "版本历史": "代码仓",
    "心得篇幅": "阅读心得",
    "心得纸张": "阅读心得",
    "心得作者": "阅读心得",
    "拍摄角度下限": "样稿照片",
    "拍摄角度上限": "样稿照片",
}
# Only normalized labels are sent to the team. A detail has its own proof and
# follows its parent through partial acceptance, cancellation and restoration.
DETAILS = {
    "视频类型": (
        "视频",
        (
            (r"最终(?:版)?视频", "最终视频"),
            (r"演示视频", "演示视频"),
            (r"现场视频", "现场视频"),
        ),
    ),
    "视频提交范围": ("视频", ((r"同一条新闻(?:里|中|内).*视频", "同一条新闻内"),)),
    "视频提交单位": ("视频", ((r"(?:每|各)组(?:提)?交[^，。]*视频", "每组"),)),
    "成员清单格式": (
        "成员清单",
        ((r"单独(?:的)?\s*TXT\s*成员清单", "单独的 TXT 文件"),),
    ),
    "报告类型": (
        "报告",
        (
            (r"项目报告", "项目报告"),
            (r"实习报告", "实习报告"),
            (r"硬度实验报告", "硬度实验报告"),
            (r"纸质实验报告", "实验报告"),
            (r"阶段报告", "阶段报告"),
            (r"方差分析报告", "方差分析报告"),
            (r"调研报告", "调研报告"),
        ),
    ),
    "报告形式": (
        "报告",
        (
            (r"电子(?:版)?(?:实习|实验)?报告", "电子版"),
            (r"纸质(?:版)?(?:实习|实验)?报告", "纸质版"),
        ),
    ),
    "报告提交方式": ("报告", ((r"上传电子(?:版)?(?:实习|实验)?报告", "上传"),)),
    "反馈表要求": ("反馈表", ((r"(?<![未不])盖章(?:的)?反馈表", "盖章反馈表"),)),
    "实习周记提交方式": ("实习周记", ((r"在线填(?:写)?实习周记", "在线填写"),)),
    "问卷要求": ("问卷", ((r"(?<!不)完整(?:的)?问卷", "完整问卷"),)),
    "测量表内容": ("测量表", ((r"压痕测量表", "压痕测量表"),)),
    "原始数据页要求": (
        "原始数据页",
        ((r"(?<![未不])盖章(?:的)?原始数据页", "已盖章的原始数据页"),),
    ),
    "路线图类型": ("路线图", ((r"手绘走访路线图", "手绘走访路线图"),)),
    "源代码内容": ("源代码", ((r"骨架(?:源)?代码", "骨架代码"),)),
    "对话记录要求": ("对话记录", ((r"(?<!不)完整(?:的)?对话记录", "完整对话记录"),)),
    "音频要求": ("音频", ((r"(?<![未不])导出(?:的)?音频", "导出的音频"),)),
    "分布图对象": ("分布图", ((r"树木分布图", "树木分布图"),)),
    "客流图范围": ("客流图", ((r"站点客流图", "站点客流图"),)),
}
PARENTS.update({key: parent for key, (parent, _) in DETAILS.items()})
PARENTS["路线图拍摄要求"] = "路线图"


def details(clause, parent, add):
    for field, (owner, options) in DETAILS.items():
        if owner == parent:
            for pattern, value in options:
                if re.search(pattern, clause, re.IGNORECASE):
                    add(field, value)


CANCEL = re.compile(r"无需|不用|不再|取消|不必|免交|不收|停用|不需要|不交|不提交")
OPTIONAL = re.compile(r"可选|选交|自愿|可以不|可不交|非必交")
REQUIRE = re.compile(
    r"提交|需交|补交|上交|另交|上传|必交|录制|递交|请交|前交|组交|人交|专题交|^交(?!通|易|互|流|际|换|叉|接)|"
    r"请附(?!上)|再附|^附(?!上)|还要有|加上|在线填|实际运行|分析代码逻辑|请拍摄|也收|请在学习平台完成|"
    r"传到|传教学平台|打包交|交[一两二三四五\d]+份|交(?:两|2)种版本"
)


def drawing_versions(quote):
    """Only collapse an umbrella drawing label when both versions are named."""
    names = ("DWG电子图", "A3纸图")
    if (
        re.search(r"交\s*(?:两|2)种版本", quote)
        and all(re.search(ITEMS[name], quote, re.IGNORECASE) for name in names)
        and not re.search(
            r"无需|不用|不再|取消|不必|禁止|不交|建议|是否|可选|任选|或者|[?？]", quote
        )
    ):
        return names
    return ()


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


BOUND_FIELDS = (
    "视频时长",
    "报告字数",
    "反思字数",
    "文字字数",
    "配图数量",
    "拍摄角度",
    "单套次数",
)


def bound(field, n, unit, lower):
    if unit == "分钟":
        n, unit = n * 60, "秒"
    return field + ("下限" if lower else "上限"), f"{'≥' if lower else '≤'} {n} {unit}"


def limits(quote, add):
    for part in clauses(quote):
        attempts = re.search(
            rf"每套(?:题)?(?:最多|至多|不超过)(?:可)?(?:提交|作答)?\s*({NUMBER})\s*次",
            part,
        )
        if attempts:
            add(*bound("单套次数", number(attempts[1]), "次", False))
        angles = re.search(
            rf"(至少|不少于|最多|至多)(?:覆盖|拍摄)?\s*({NUMBER})\s*个角度", part
        )
        if angles:
            add(
                *bound(
                    "拍摄角度", number(angles[2]), "个", angles[1] in ("至少", "不少于")
                )
            )

    for match in LIMIT.finditer(quote):
        op, raw, unit, suffix_raw, suffix_unit = match.groups()
        unit = unit or suffix_unit
        n = number(raw or suffix_raw)
        lower = op in (None, "至少", "不少于", "不低于", "≥")
        if unit in ("分钟", "秒") and re.search(ITEMS["视频"], quote):
            field = "视频时长"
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
        add(*bound(field, n, unit, lower))


def remove_limits(quote, add):
    for part in clauses(quote):
        match = re.fullmatch(
            r"(?:本次)?(?:取消|撤销|去掉)(视频时长|报告字数|配图数量)(上限|下限|限制)[。；！]?",
            part,
        )
        if match:
            for suffix in ["上限", "下限"] if match[2] == "限制" else [match[2]]:
                add(match[1] + suffix, None, "取消")


def constraints(quote, add, previous_quote=""):
    remove_limits(quote, add)
    if re.search(
        r"[?？]|建议|不得(?!超过)|不允许|不可|暂缓|取消|不再|无需|不用|免交|不收", quote
    ):
        return
    limits(quote, add)
    sets = re.search(rf"({NUMBER})套题(?:都在.{{1,12}}完成|[，,。；！]|$)", quote)
    if sets:
        add("题目套数", number(sets[1]))
    entry = re.search(
        r"(?:在|传到|传)(学员空间|学习平台|教学平台|课程平台|[\u4e00-\u9fff]{1,6}作业区)(?:完成|[。！；，,]|$)",
        quote,
    )
    if entry:
        add("提交入口", entry[1])
    if "草图" in quote and "正面和侧面" in quote:
        add("草图视角", "正面和侧面")
    if "README" in quote.upper() and "根目录" in quote:
        add("说明文件位置", "根目录")
    if "README" in quote.upper() and re.search(
        r"(?:写清|说明|列出)运行(?:方法|步骤)", quote
    ):
        add("运行说明", "必写")
    if "视频链接" in quote and re.search("附|提交|上传", quote):
        add("视频提交方式", "链接")
    if re.search("含(?:版本|提交)?历史的代码仓", quote):
        add("版本历史", "保留")
    if "阅读心得" in quote or (
        "阅读心得" in previous_quote
        and requirement(previous_quote, ITEMS["阅读心得"]) == ("必交", "设置")
    ):
        page = re.search(rf"每(?:个)?人写({NUMBER})页([AB][0-6])纸", quote)
        if page:
            add("心得作者", "每人")
            add("心得篇幅", f"{number(page[1])} 页")
            add("心得纸张", page[2])
    if re.search("组长.{0,40}(?:提交|交齐)", quote):
        add("提交人", "组长")
    for pattern, field, unit in (
        (rf"交({NUMBER})份(?:最终)?视频", "视频份数", "份"),
        (rf"附({NUMBER})张(?:手绘)?(?:走访)?路线图", "路线图数量", "张"),
        (rf"({NUMBER})组(?:完整)?对话记录", "对话数量", "组"),
        (rf"共({NUMBER})例", "例句数", "例"),
        (rf"每例(?:写)?({NUMBER})句点评", "每例点评", "句"),
        (rf"发言({NUMBER})分钟", "发言时长", "秒"),
    ):
        hit = re.search(pattern, quote)
        if hit and (field not in ("例句数", "每例点评") or "例句卡" in quote):
            amount = number(hit[1]) * (60 if unit == "秒" else 1)
            add(field, f"{amount} {unit}")
    if re.search(r"报告.*(?:可|允许).*合并", quote):
        add("报告打包", "可合并文件，保留各份内容", "放宽")
    elif re.search(r"(?:须|必须|要求)分(?:成|开).{0,6}文件", quote):
        add("文件组合", "必须分开")
    elif re.search(r"(?:可以|允许|可)合并|放在同一份里也可以", quote):
        add("文件组合", "可分可合", "放宽")
    formats = set(re.findall(r"PDF|JPG|JPEG|PNG|DOCX", quote.upper()))
    if formats and re.search(
        r"只收|仅限格式|格式仅限|(?:文件|附件)?仅限\s*(?:PDF|JPG|JPEG|PNG|DOCX)",
        quote,
        re.IGNORECASE,
    ):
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
        if re.search(r"拍(?:摄)?清楚", quote):
            add("路线图拍摄要求", "拍摄清楚")
    if "打包交" in quote:
        add("提交形式", "打包")
