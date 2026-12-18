"""Extra D-split assertions. Never import this module from application code."""

import csv
from pathlib import Path
from uuid import uuid4

# Check normalized facts, not an exact sentence or ordering of fields.
PERSONAL = {
    "D02": ("每组", "最终视频", "1 份", "作品阐述", "单独的 TXT 文件", "成员清单"),
    "D05": (
        "组长",
        "项目报告",
        "≥ 2500 字",
        "代码库链接",
        "README",
        "根目录",
        "运行说明",
        "演示视频",
        "视频提交方式 链接",
        "≤ 180 秒",
    ),
    "D07": ("上传", "电子版", "实习报告", "盖章反馈表", "在线填写", "实习周记"),
    "D08": ("调研报告", "≥ 10000 字", "完整问卷", "抽样方案", "Q加两位数字"),
    "D09": ("现场视频", "同一条新闻内", "≥ 30 秒", "≥ 3 幅", "≥ 100 字"),
    "D13": ("硬度实验报告", "压痕测量表"),
    "D16": ("纸质版", "实验报告", "已盖章的原始数据页", "报告背面"),
    "D19": ("手绘走访路线图", "1 张", "拍摄清楚", "日志末页", "课程平台"),
    "D20": ("代码仓", "版本历史 保留", "骨架代码", "阶段报告", "2 组", "完整对话记录"),
    "D22": ("方差分析报告", "统计输出"),
}
TEAM = {
    "D02": PERSONAL["D02"],
    "D05": PERSONAL["D05"],
    "D06": ("预算明细", "采购清单"),
    "D08": PERSONAL["D08"],
    "D09": PERSONAL["D09"],
    "D12": ("树木分布图", "树种表", "地图作业区"),
    "D15": ("素描", "图例"),
    "D21": ("展览导语", "展品说明", "可分可合"),
    "D24": ("汇报提纲", "1200 秒", "阅读心得", "每人", "1 页", "A4", "组长"),
    "D28": ("站点客流图", "图例", "A2"),
}
PROMPTS = {
    ("D04", "N02"): ("课程", "班级", "任务", "发布时间", "截止时间"),
    ("D10", "N02"): ("2026-12-22 20:00", "2026-12-23 20:00"),
    ("D15", "N02"): ("2026-12-24", "几点"),
    ("D18", "N03"): ("2026-12-26", "2026-12-27", "裁定"),
    ("D25", "N02"): ("发布者", "原发布时间", "正式要求"),
    ("D27", "N02"): ("考试结束日", "工作日历", "关闭时刻"),
    ("D29", "N02"): ("2026-04-13", "尚未通过"),
    ("D29", "N03"): ("2026-04-27", "尚未参加一辩", "未完成或未通过"),
}


class Acceptance:
    def __init__(self):
        self.results = []
        self.member = {"Authorization": f"Bearer {uuid4().hex}"}

    def check(self, category, key, version, content, expected):
        missing = [part for part in expected if part not in content]
        self.results.append(
            [
                category,
                *key,
                version,
                "缺少" + "、".join(missing) if missing else "通过",
                content,
            ]
        )

    def step(self, client, group, key, p, decision, snapshot):
        name, step = key
        version = (
            decision.json()["version"] if decision.status_code == 200 else p["base"]
        )
        if key in PROMPTS:
            assert decision.status_code == 409
            text = " ".join(
                [*p["questions"], *p["warnings"], p.get("scope_prompt") or ""]
            )
            # Never include the quoted condition line from the notice in the report.
            self.check(
                "追问",
                key,
                version,
                "、".join(x for x in PROMPTS[key] if x in text),
                PROMPTS[key],
            )
        if key == ("D05", "N01"):
            for field, start, end, cue in (
                ("报告", 18, 51, "提交项目报告"),
                ("报告字数下限", 51, 63, "至少2500字"),
            ):
                proof = snapshot[field]["proof"]
                assert proof == p["snapshot"][field]["proof"]
                assert proof["source"] == p["source"] and proof["page"] == 2
                assert (proof["start"], proof["end"]) == (start, end) and cue in proof[
                    "quote"
                ]
                self.check(
                    "引文", key, version, f"{field} 第2页 [{start},{end})", [field]
                )
        if name == "D26":
            fields = {"DWG电子图", "截止时间"}
            if step == "N01":
                fields.add("A3纸图")
                for item in snapshot.values():
                    evidence = item["proof"]
                    assert evidence["page"] == 2 and evidence["source"] == p["source"]
                    assert (evidence["start"], evidence["end"]) == (17, 59)
            else:
                assert [(x["field"], x["action"]) for x in p["diff"]] == [
                    ("A3纸图", "取消")
                ]
                original = client.get(f"/tasks/{p['task']}/history").json()[1][
                    "snapshot"
                ]
                assert all(snapshot[k] == original[k] for k in fields)
            assert set(snapshot) == fields and snapshot["DWG电子图"]["value"] == "必交"
            assert snapshot["截止时间"]["value"] == "2026-12-19T08:30+08:00"
            self.check("图纸", key, version, "、".join(sorted(fields)), ["DWG电子图"])
        if name == "D28":
            for field in ("客流图", "客流图范围"):
                proof = snapshot[field]["proof"]
                assert proof["page"] == 2 and (proof["start"], proof["end"]) == (17, 50)
                assert "前交站点客流图和图例" in proof["quote"]
                if step == "N01":
                    assert proof["source"] == p["source"]
            if step == "N02":
                assert [x["field"] for x in p["diff"]] == ["幅面"]
            if step == "N03":
                assert p["outcome"] == "旧通知不覆盖" and not p["diff"]
            size = snapshot["幅面"]["value"]
            assert size == ("A4" if step == "N01" else "A2")
            self.check(
                "图件", key, version, f"站点客流图 第2页 [17,50) · 幅面 {size}", [size]
            )
        if step != group["materials"][-1][
            "id"
        ] or name not in PERSONAL.keys() | TEAM.keys() | {"D10"}:
            return
        task = p["task"]
        history = client.get(f"/tasks/{task}/history").json()
        assert history[0]["snapshot"] == snapshot and history[0]["version"] == version
        values = " · ".join(f"{k} {v['value']}" for k, v in snapshot.items())
        if name in PERSONAL:
            self.check("清单", key, version, values, PERSONAL[name])
        if name == "D10":
            self.check("附加", key, version, values, ["导出的音频"])
        if name == "D07":
            assert "纸质手册" not in snapshot
        if name == "D16":
            assert "备份" not in values
        owner = client.post(f"/tasks/{task}/sheet/{version}").raise_for_status().json()
        invite = {k: owner[k] for k in ("code", "version", "fingerprint")}
        member = (
            client.post("/team/import", json=invite, headers=self.member)
            .raise_for_status()
            .json()
        )
        assert not member["owner"] and member["version"] == version
        assert not (member.keys() & {"proof", "meta", "snapshot", "source"})
        assert all(member[k] == owner[k] for k in ("roles", "deadline", "version"))
        assert (
            member.get("last_confirmed_deadline", member["deadline"])
            == snapshot["截止时间"]["value"]
        )
        roles = " | ".join(f"{k} {v}" for k, v in member["roles"].items())
        if name == "D15":
            assert (
                version == 1
                and member["last_confirmed_deadline"] == "2026-12-21T09:00+08:00"
            )
            assert (
                "2026-12-24" in member["deadline_warning"]
                and "待核实" in member["deadline_warning"]
            )
            assert (
                "上次确认值" in member["deadline"]
                and "2026-12-24T" not in member["deadline"]
            )
        if name == "D12":
            assert version == 2 and member["deadline"] == "2026-12-24T12:00+08:00"
        if name == "D07":
            assert "纸质手册" not in roles
        expected = TEAM[name] if name in TEAM else PERSONAL.get(name, ("导出的音频",))
        self.check(
            "组内" if name in TEAM else "扩展组内",
            key,
            version,
            member["deadline"] + " | " + roles,
            expected,
        )

    def save(self, path):
        with Path(path).open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(["检查", "组号", "材料", "生效版本", "结果", "核对内容"])
            writer.writerows(self.results)
        failed = [row[:5] for row in self.results if row[4] != "通过"]
        assert len(self.results) == 43 and not failed, (len(self.results), failed)
        print(
            "清单 10/10，组内 10/10，扩展组内 7/7，追问 8/8，引文 2/2，附加 1/1，图纸和图件 5/5"
        )
