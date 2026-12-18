"""Additional regression cases constructed from the review topics, not A's private set."""

import json
from pathlib import Path

import pytest

from backend.tests.test_flow import BASE, UPDATE, confirm, draft


@pytest.mark.parametrize(
    "condition",
    [
        "审核未通过的学生",
        "未提交者",
        "尚未完成作业的同学",
        "仅适用于重修生",
        "只面向补考学生",
        "若你尚未参加一辩",
        "只限已获批准的同学",
        "未通过审核的同学",
    ],
)
def test_eligibility(api, condition):
    body = BASE | {"text": condition + "，请在2026年12月24日18时前提交报告。"}
    p = api.post("/compare?use_model=true", json=body).json()
    assert p["outcome"] == "待澄清" and condition in p["scope_prompt"]
    assert not p["diff"] and not p["snapshot"] and "暂不调用" in p["model_status"]
    assert confirm(api, p, reason="本人确认").status_code == 409
    q = api.post("/compare?scope_proposal=" + p["proposal"], json=body).json()
    assert (
        q["scope_confirmed"] and q["outcome"] == "预览" and not api.get("/tasks").json()
    )
    assert confirm(api, q).json()["version"] == 1


@pytest.mark.parametrize(
    "text",
    [
        "提交报告，格式仅限PDF。",
        "仅限格式为PDF，提交报告。",
        "提交报告，文件仅限 PDF。",
    ],
)
def test_format_is_not_a_person(api, text):
    p = draft(api, text=text)
    assert not p["scope_prompt"] and p["snapshot"]["提交格式"]["value"] == "PDF"
    assert confirm(api, p).status_code == 200


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("请于12月24日中午12点前交报告。", "2026-12-24T12:00+08:00"),
        ("截止时间为2026 年 12 月 24 日 18：30。", "2026-12-24T18:30+08:00"),
        ("截止2026年12月24日（星期四）下午三点半。", "2026-12-24T15:30+08:00"),
        ("截止本周五晚上8点。", "2026-12-18T20:00+08:00"),
        ("请明天中午12点前提交报告。", "2026-12-16T12:00+08:00"),
        ("截止2026年12月31日24时。", "2027-01-01T00:00+08:00"),
        (
            "提交截止时间从2026年12月20日18时调整至2026年12月22日20时。",
            "2026-12-22T20:00+08:00",
        ),
        ("作业改至2026年12月28日23:59。", "2026-12-28T23:59+08:00"),
        ("截止2026-12-23（周三） 18:00。", "2026-12-23T18:00+08:00"),
    ],
)
def test_explicit_deadline(api, text, expected):
    p = draft(api, text=text)
    assert not p["questions"] and p["snapshot"]["截止时间"]["value"] == expected
    assert confirm(api, p).status_code == 200


@pytest.mark.parametrize(
    ("text", "published"),
    [
        ("截止12月24日20:00。", None),
        ("明晚8点前提交。", None),
        ("截止2026年12月24日（周三）18时。", BASE["published"]),
        ("截止2026年12月24日，具体时间另行通知。", BASE["published"]),
        ("截止2026年12月24日晚上。", BASE["published"]),
        ("截止2026-12-24 24:01。", BASE["published"]),
        ("截止2026年12月24日或25日。", BASE["published"]),
        ("截止2026年12月22日18时或2026年12月23日18时。", BASE["published"]),
        ("截止2026年12月24日美东时间13:30。", BASE["published"]),
        ("可申请延期至2026年12月26日18时。", BASE["published"]),
        ("例如可延至2026年12月26日18时。", BASE["published"]),
    ],
)
def test_uncertain_deadline_does_not_advance(api, text, published):
    original = confirm(api, draft(api)).json()
    p = draft(api, task=original["id"], text="另交视频。" + text, published=published)
    assert p["questions"] and not p["scope_prompt"]
    assert "截止时间" not in {x["field"] for x in p["diff"]}
    assert confirm(api, p, reason="已核实", accepted=["视频"]).status_code == 409
    assert api.get("/tasks").json() == [original]


def test_two_drawing_versions_retain_only_dwg(api):
    p = draft(
        api, text="零件图纸交两种版本，DWG电子图和A3纸图，2026年12月19日08:30收齐。"
    )
    first = confirm(api, p).json()
    assert set(first["snapshot"]) == {"截止时间", "DWG电子图", "A3纸图"}
    q = draft(
        api,
        task=first["id"],
        text="A3纸图这一项取消，电子图按原定时间交。",
        published=UPDATE["published"],
    )
    assert [(x["field"], x["action"]) for x in q["diff"]] == [("A3纸图", "取消")]
    second = confirm(api, q).json()
    assert second["snapshot"] == {
        k: v for k, v in first["snapshot"].items() if k != "A3纸图"
    }
    assert (
        api.get("/tasks/" + first["id"] + "/history").json()[1]["snapshot"]
        == first["snapshot"]
    )
    sheet = api.post("/tasks/" + first["id"] + "/sheet/2").json()
    assert "DWG电子图 必交" in str(sheet["roles"]) and "图纸 必交" not in str(
        sheet["roles"]
    )
    assert "图纸" in draft(api, text="请提交图纸。")["snapshot"]
    assert "图纸" in draft(api, text="图纸交两种版本，其他要求稍后通知。")["snapshot"]
    alternate = draft(api, text="图纸交2种版本，DWG 电子图和A3 纸图。")
    assert set(alternate["snapshot"]) == {"DWG电子图", "A3纸图"}


def test_header_not_obligation_and_stale_size(api):
    meta = {"course": "交通规划", "title": "站点客流图"}
    header = "交通规划 01班 · 站点客流图\n"
    body = "2026年12月26日14:00前交站点客流图和图例，版面用A4。"
    p = draft(api, **meta, text=header + body)
    for name in ("客流图", "客流图范围"):
        assert p["snapshot"][name]["proof"]["quote"] == body
    t = confirm(api, p).json()
    q = draft(
        api,
        **meta,
        task=t["id"],
        text=header + "统一按最后定的A2出图，覆盖之前的幅面要求。",
        published=UPDATE["published"],
    )
    assert [x["field"] for x in q["diff"]] == ["幅面"]
    saved = confirm(api, q).json()
    r = draft(
        api,
        **meta,
        task=t["id"],
        text=header + "原先A4看不清，幅面调成A3。",
        published="2026-12-16T09:00+08:00",
    )
    assert r["outcome"] == "旧通知不覆盖" and not r["diff"]
    assert confirm(api, r, reason="使用旧版").status_code == 409
    assert api.get("/tasks").json() == [saved]
    sheet = api.post("/tasks/" + t["id"] + "/sheet/2").json()
    assert "幅面 A2" in str(sheet["roles"]) and "站点客流图" in str(sheet["roles"])
    assert not draft(api, **meta, text=header + "下次上课讲解。")["diff"]


@pytest.mark.parametrize(
    ("series", "dates"),
    [
        (0, ["2018-09-22T00:00", "2018-10-20T00:00"]),
        (1, ["2026-04-06T00:00", "2026-04-15T18:00", "2026-05-05T00:00"]),
    ],
)
def test_packaged_public_demos(api, series, dates):
    source = (
        Path(__file__).resolve().parents[2] / "android/app/src/main/assets/demos.json"
    )
    meta = json.loads(source.read_text(encoding="utf8"))[series]
    notices = meta.pop("notices")
    key = None
    for version, (notice, due) in enumerate(zip(notices, dates, strict=True), 1):
        body = meta | {
            "text": notice["text"],
            "task": key,
            "published": notice["published"].replace(" ", "T") + "+08:00",
        }
        p = api.post("/compare", json=body).json()
        if series == 1 and version > 1:
            assert notice["published"][:10] in p["scope_prompt"] and not p["diff"]
            assert confirm(api, p).status_code == 409
            p = api.post("/compare?scope_proposal=" + p["proposal"], json=body).json()
            assert (
                p["scope_confirmed"]
                and api.get("/tasks").json()[0]["version"] == version - 1
            )
        assert p["outcome"] == "预览"
        t = confirm(api, p).json()
        key = t["id"]
        s = t["snapshot"]
        assert t["version"] == version and s["截止时间"]["value"] == due + "+08:00"
        if not series:
            assert (
                s["题目套数"]["value"] == 2 and s["单套次数上限"]["value"] == "≤ 3 次"
            )
        elif version == 3:
            assert set(s) == {"初稿", "终稿", "选题", "开题报告", "截止时间"}
