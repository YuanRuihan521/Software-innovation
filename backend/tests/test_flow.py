import json
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from backend import main
from backend.storage import Clause, SavedPlan, Source

BASE = {
    "course": "软件工程",
    "title": "课程设计",
    "term": "2026 秋",
    "cohort": "01",
    "text": "提交两份报告和源代码。截止 2026-12-24 18:00。",
    "published": "2026-12-15T10:00+08:00",
}
UPDATE = {
    "text": "截止改为 2026-12-22 18:00。两份报告允许合并。另交一份视频，至少 5 分钟。",
    "published": "2026-12-16T10:00+08:00",
}


@pytest.fixture
def api(tmp_path, monkeypatch):
    url = os.getenv("KEJI_TEST_POSTGRES")
    if url:
        schema = "keji_test_" + uuid4().hex
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(main, "engine", engine)
    with TestClient(
        main.app, headers={"Authorization": "Bearer " + "a" * 32}
    ) as client:
        yield client
    if url:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
    engine.dispose()


def draft(api, **fields):
    r = api.post("/compare", json=BASE | fields)
    assert r.status_code == 200, r.text
    return r.json()


def confirm(api, p, **fields):
    return api.post(
        f"/proposals/{p['proposal']}/confirm",
        json={"base": p["base"], "request": uuid4().hex} | fields,
    )


def test_flow(api):
    p = draft(api)
    assert api.get("/tasks").json() == []
    v1 = confirm(api, p).json()
    key = v1["id"]
    change = draft(api, task=key, **UPDATE)
    assert change["warnings"] == change["questions"] == []
    v2 = confirm(api, change, request="confirm-2").json()
    assert confirm(api, change, request="confirm-2").json() == v2
    assert confirm(api, change).status_code == 409
    assert v2["version"] == 2
    s = v2["snapshot"]
    assert s["报告份数"]["value"] == 2
    assert s["报告打包"]["action"] == "放宽"
    assert s["视频时长下限"]["value"] == "≥ 300 秒"
    assert s["截止时间"]["value"] == "2026-12-22T18:00+08:00"
    for item in change["diff"]:
        proof = item["new"]["proof"]
        assert UPDATE["text"][proof["start"] : proof["end"]] == proof["quote"]
    cancel = draft(
        api, task=key, text="无需再交源代码。", published="2026-12-17T12:00+08:00"
    )
    assert "源代码" not in confirm(api, cancel).json()["snapshot"]
    restore = api.post(f"/tasks/{key}/restore/1").json()
    assert confirm(api, restore).status_code == 409
    assert (
        confirm(api, restore, reason="核对后恢复").json()["snapshot"] == v1["snapshot"]
    )
    assert [x["version"] for x in api.get(f"/tasks/{key}/history").json()] == [
        4,
        3,
        2,
        1,
    ]


def test_concurrent(api):
    key = confirm(api, draft(api)).json()["id"]
    first = draft(api, task=key, **UPDATE)
    second = draft(api, task=key, text="另交视频。")
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda p: confirm(api, p).status_code, [first, second]))
    assert sorted(codes) == [200, 409]
    assert api.get("/tasks").json()[0]["version"] == 2


def test_same_request(api):
    p = draft(api)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: confirm(api, p, request="retry-id").json(), range(2))
        )
    assert results[0] == results[1] and results[0]["version"] == 1
    assert draft(api)["questions"]


def test_isolation(api):
    key = confirm(api, draft(api)).json()["id"]
    path = f"/tasks/{key}"
    assert (
        api.post("/compare", json=BASE | {"task": key, "cohort": "02"}).status_code
        == 409
    )
    assert draft(api, cohort="02")["matches"] == []
    assert draft(api)["matches"][0]["recommend"]
    alt = {"Authorization": "Bearer " + "b" * 32}
    assert api.get("/tasks", headers=alt).json() == []
    assert api.get(path + "/history", headers=alt).status_code == 404
    assert api.delete(path, headers=alt).status_code == 404
    assert api.delete(path).status_code == 200
    assert api.get("/tasks").json() == []


def test_dates_and_conflict(api):
    p = draft(api, text="截止下周五。", published=None)
    assert p["questions"] and confirm(api, p).status_code == 409
    p = draft(api, text="截止下周五。")
    assert p["snapshot"]["截止时间"]["value"] == "2026-12-25"
    key = confirm(api, p).json()["id"]
    conflict = draft(api, task=key)
    assert conflict["warnings"] and confirm(api, conflict).status_code == 409
    assert confirm(api, conflict, reason="老师口头确认").status_code == 200
    assert draft(api, text="截止 2026-02-30")["questions"]


def test_conflicting_deadlines_require_clarification(api):
    initial = draft(
        api,
        course="计算机音乐",
        cohort="07",
        title="配器练习",
        text="交配器工程及导出的音频，截止2026年12月24日21:00。",
    )
    key = confirm(api, initial).json()["id"]

    conflicted = draft(
        api,
        task=key,
        course="计算机音乐",
        cohort="07",
        title="配器练习",
        text="截止改到2026年12月22日20:00。最终收件时间为2026年12月23日20:00。",
        published="2026-12-16T10:00+08:00",
    )

    assert conflicted["questions"]
    assert any("截止时间" in question for question in conflicted["questions"])
    assert "截止时间" not in {item["field"] for item in conflicted["diff"]}
    assert conflicted["snapshot"]["截止时间"]["value"] == "2026-12-24T21:00+08:00"
    assert confirm(api, conflicted).status_code == 409
    assert api.get("/tasks").json()[0]["version"] == 1


def test_conditional_notice_scope_requires_confirmation(api):
    proposal = draft(
        api,
        text="尚未通过的同学请于2026-12-24 18:00前提交报告。",
    )
    assert any("条件性适用范围" in question for question in proposal["questions"])
    assert confirm(api, proposal).status_code == 409
    assert api.get("/tasks").json() == []


def test_reject(api):
    p = draft(api)
    assert api.post(f"/proposals/{p['proposal']}/reject").status_code == 200
    assert confirm(api, p).status_code == 409
    assert api.get("/tasks").json() == []


def test_scope_in_text_and_orphan_clauses(api):
    assert confirm(api, draft(api, text="仅限02班提交报告。")).status_code == 409
    assert confirm(api, draft(api, text="两份报告可以合并。")).status_code == 409
    p = draft(api, text="01班提交12份报告。")
    assert p["snapshot"]["报告份数"]["value"] == 12


def test_screenshot_notice(api):
    p = draft(
        api, kind="截图识别", text="截止改为 2026-12-2317:00。\n另交一份演示文稿。"
    )
    assert p["snapshot"]["演示文稿"]["value"] == "必交"
    assert p["snapshot"]["截止时间"]["value"] == "2026-12-23T17:00+08:00"


def test_plan(api):
    def window(day, start, end):
        return {
            k: f"2026-12-{day}T{v}:00+08:00"
            for k, v in [("start", start), ("end", end)]
        }

    data = {
        "deadline": "2026-12-22T18:00+08:00",
        "free": [window(20, 19, 22), window(21, 19, 21), window(22, 16, 18)],
        "jobs": [
            {"name": "代码", "minutes": 60},
            {"name": "报告", "minutes": 120},
            {"name": "视频", "minutes": 120, "after": ["代码"]},
            {"name": "复核", "minutes": 60, "after": ["报告", "视频"]},
        ],
    }
    res = api.post("/plan", json=data).json()
    assert res["ok"] and res["blocks"][-1]["name"] == "提交缓冲"
    data["locked"] = [window(21, 20, 21)]
    fail = api.post("/plan", json=data).json()
    assert not fail["ok"] and fail["missing"] == 30
    data["jobs"][0]["after"] = ["视频"]
    assert "循环" in api.post("/plan", json=data).json()["detail"]
    assert (fail["available"], fail["required"]) == (360, 390)
    assert fail["locked"][0]["locked"]
    assert fail["locked"][0]["start"].startswith("2026-12-21T20:00")


def test_core_records_are_private_versioned_and_deleted(api):
    key = confirm(api, draft(api)).json()["id"]
    with Session(main.engine) as db:
        assert db.scalar(select(func.count()).select_from(Source)) == 1
        assert db.scalar(select(func.count()).select_from(Clause)) >= 2

    payload = {
        "version": 1,
        "plan": {
            "deadline": "2026-12-22T18:00+08:00",
            "free": [
                {
                    "start": "2026-12-21T19:00+08:00",
                    "end": "2026-12-21T22:00+08:00",
                }
            ],
            "jobs": [{"name": "finish", "minutes": 60}],
        },
    }
    saved = api.post(f"/tasks/{key}/plans", json=payload)
    assert saved.status_code == 200 and saved.json()["preview"]["ok"]
    assert len(api.get(f"/tasks/{key}/plans").json()) == 1
    assert (
        api.post(f"/tasks/{key}/plans", json=payload | {"version": 2}).status_code
        == 409
    )
    other = {"Authorization": "Bearer " + "b" * 32}
    assert api.get(f"/tasks/{key}/plans", headers=other).status_code == 404

    assert api.delete(f"/tasks/{key}").status_code == 200
    with Session(main.engine) as db:
        for model in (Source, Clause, SavedPlan):
            assert db.scalar(select(func.count()).select_from(model)) == 0


def test_matching_requires_clear_winner(api):
    first = draft(api, group="A组")
    confirm(api, first)
    second = draft(api, group="B组")
    confirm(api, second)
    match = draft(api)["matches"]
    assert len(match) == 2
    assert all(not item["recommend"] for item in match)
    assert abs(match[0]["score"] - match[1]["score"]) < 0.15


def test_model_is_skipped_when_rules_find_conflict(api, monkeypatch):
    initial = draft(api)
    key = confirm(api, initial).json()["id"]
    monkeypatch.setenv("KEJI_MODEL_URL", "https://example.invalid/chat/completions")
    monkeypatch.setenv("KEJI_MODEL_NAME", "test")
    monkeypatch.setenv("KEJI_MODEL_KEY", "mock")

    def unexpected_call(*args, **kwargs):
        raise AssertionError("ambiguous notices must not be sent to the model")

    monkeypatch.setattr(httpx, "post", unexpected_call)
    response = api.post(
        "/compare?use_model=true",
        json=BASE
        | {
            "task": key,
            "text": "截止改到2026-12-22 18:00。最终收件时间为2026-12-23 18:00。",
            "published": "2026-12-16T10:00+08:00",
        },
    ).json()
    assert response["questions"]
    assert "暂不调用外部模型" in response["model_status"]
    assert "截止时间" not in {item["field"] for item in response["diff"]}


def test_per_change_review(api):
    key = confirm(api, draft(api)).json()["id"]
    p = draft(api, task=key, **UPDATE)
    for invalid in ([], ["伪造字段"], ["视频时长下限"]):
        assert confirm(api, p, accepted=invalid).status_code == 422
    result = confirm(api, p, accepted=["截止时间"], request="select-one").json()
    assert result["snapshot"]["截止时间"]["value"].startswith("2026-12-22")
    assert "视频" not in result["snapshot"] and "报告打包" not in result["snapshot"]
    assert confirm(api, p, accepted=["视频"], request="select-one").status_code == 409
    assert len(api.get(f"/tasks/{key}/history").json()[0]["diff"]) == 1


def test_team(api):
    member = {"Authorization": "Bearer " + "b" * 32}
    other = {"Authorization": "Bearer " + "c" * 32}
    key = confirm(api, draft(api)).json()["id"]
    path = f"/tasks/{key}/sheet/"
    sheet = api.post(path + "1").json()
    assert "proof" not in str(sheet) and "meta" not in sheet and "snapshot" not in sheet
    assert api.post(path + "1", headers=member).status_code == 404
    invite = {k: sheet[k] for k in ("version", "fingerprint", "code")}
    assert (
        api.post("/team/import", json=invite, headers=member).json()["roles"]
        == sheet["roles"]
    )
    assert (
        api.post("/team/import", json=invite | {"fingerprint": "0" * 16}).status_code
        == 409
    )
    data = invite | {"role": "报告整理人", "status": "有疑问", "feedback": "需复核"}
    saved = api.post("/team/receipt", json=data, headers=member).json()
    assert saved["receipts"]["报告整理人"]["mine"]
    assert api.post("/team/receipt", json=data, headers=member).status_code == 200
    assert api.post("/team/receipt", json=data, headers=other).status_code == 409
    assert "需复核" not in api.post("/team/import", json=invite, headers=other).text
    assert api.post(path + "1").json()["receipts"]["报告整理人"]["feedback"] == "需复核"
    confirm(api, draft(api, task=key, **UPDATE))
    assert api.post("/team/receipt", json=data, headers=member).status_code == 409
    assert api.post("/team/import", json=invite, headers=member).status_code == 409
    assert api.post(path + "2").json()["receipts"] == {}
    api.delete(f"/tasks/{key}")
    assert api.post("/team/import", json=invite, headers=member).status_code == 404


@pytest.mark.parametrize("mode", ["good", "timeout", "bad"])
def test_model(api, monkeypatch, mode):
    for k, v in {
        "URL": "https://example.invalid/chat/completions",
        "NAME": "test",
        "KEY": "mock",
    }.items():
        monkeypatch.setenv("KEJI_MODEL_" + k, v)
    calls = []

    def fake(url, **kwargs):
        calls.append(kwargs["json"]["messages"][1]["content"])
        if mode == "timeout":
            raise httpx.TimeoutException("timeout")
        content = json.dumps(
            {
                "items": [
                    {"field": "视频", "value": "必交", "quote": "附上视频。"},
                    {"field": "报告", "value": "可选", "quote": "捏造报告。"},
                ]
            }
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {"message": {"content": content if mode == "good" else "oops"}}
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake)
    text = "附上视频。截止 2026-12-22。"
    assert "视频" not in draft(api, text=text)["snapshot"]
    assert not calls
    r = api.post("/compare?use_model=true", json=BASE | {"text": text}).json()
    assert calls == [text]
    assert ("视频" in r["snapshot"]) == (mode == "good")
    assert "报告" not in r["snapshot"] and "截止时间" in r["snapshot"]
    assert api.get("/tasks").json() == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("系统于2027年12月31日24:00关闭。", "2028-01-01T00:00+08:00"),
        ("改成2028年2月29日中午12点截稿。", "2028-02-29T12:00+08:00"),
        ("2027年2月28日17:05前打包交。", "2027-02-28T17:05+08:00"),
        ("2027-01-06 08:00收齐。", "2027-01-06T08:00+08:00"),
        ("2027年1月6日8点收。", "2027-01-06T08:00+08:00"),
    ],
)
def test_extended_deadlines(api, text, expected):
    p = draft(api, text=text)
    assert not p["questions"]
    assert p["snapshot"]["截止时间"]["value"] == expected


@pytest.mark.parametrize(
    "text",
    [
        "截止2027-01-01 24:01。",
        "截止2027-01-01 20:30或21:30。",
        "延至2027年1月2日，时刻另定。",
        "截止9999-12-31 24:00。",
        "截止2027-01-03。最迟2027-01-04收稿。",
        "截止2027-01-01 12:3。",
        "截止2027-01-01 24:00。最终收件时间为2027-01-02 01:00。",
    ],
)
def test_unclear_time_excludes_candidate(api, text):
    p = draft(api, text="提交草图。" + text)
    assert "截止时间" not in p["snapshot"] and p["questions"]
    assert confirm(api, p, reason="已看过", accepted=["草图"]).status_code == 409


def test_scope_and_forwarded_updates(api):
    meta = {"course": "力学实验", "title": "实验三 受力"}
    p = draft(api, **meta, text="力学实验 01班 · 实验三 受力\n交草图。")
    task = confirm(api, p).json()["id"]
    for text in (
        "光学实验 01班 · 实验三 受力\n交报告。",
        "实验四报告改为2027年1月5日提交。",
        "转来的消息说截止2027年1月9日。",
    ):
        update = draft(api, **meta, text=text, published=None, task=task)
        assert (
            update["questions"]
            and confirm(api, update, reason="复核").status_code == 409
        )


def test_limits_cancellation_and_partial_review(api):
    p = draft(
        api,
        text="提交报告和视频。报告正文不少于一万字。视频30秒起，视频不要超过三分钟。",
    )
    s = p["snapshot"]
    assert s["报告字数下限"]["value"] == "≥ 10000 字"
    assert s["视频时长下限"]["value"] == "≥ 30 秒"
    assert s["视频时长上限"]["value"] == "≤ 180 秒"
    assert confirm(api, p, accepted=["视频时长上限"]).status_code == 422
    key = confirm(api, p).json()["id"]
    invalid = draft(
        api, task=key, text="视频至少4分钟。", published=UPDATE["published"]
    )
    assert invalid["questions"] and confirm(api, invalid).status_code == 409
    cancel = draft(api, task=key, text="不收视频了。", published=UPDATE["published"])
    assert confirm(api, cancel, accepted=["视频"]).status_code == 422
    assert set(confirm(api, cancel).json()["snapshot"]) == {"报告", "报告字数下限"}


def test_relax_and_cancel_specific_items(api):
    p = draft(
        api,
        text="交纸质手册、RAW 原片、A3纸图和DWG电子图。请实际运行程序。只收PDF。须分成两个文件。",
    )
    task = confirm(api, p).json()["id"]
    p = draft(
        api,
        task=task,
        text="不收RAW原片。A3纸图取消。停用纸质手册。运行程序可选。PDF和JPG均可。可以合并。",
        published=UPDATE["published"],
    )
    operations = {x["field"]: x["action"] for x in p["diff"]}
    assert operations == {
        "RAW原片": "取消",
        "A3纸图": "取消",
        "纸质手册": "取消",
        "运行程序": "放宽",
        "提交格式": "放宽",
        "文件组合": "放宽",
    }
    s = confirm(api, p).json()["snapshot"]
    assert s["DWG电子图"]["value"] == "必交"
    assert s["运行程序"]["value"] == "可选"
    assert set(s["提交格式"]["value"].split("或")) == {"PDF", "JPG"}


def test_old_paper_size_cannot_overwrite_without_review(api):
    key = confirm(api, draft(api, text="版面用A2。")).json()["id"]
    p = draft(api, task=key, text="幅面改为A3。", published="2026-12-14T12:00+08:00")
    assert p["warnings"] and confirm(api, p).status_code == 409
    assert api.get("/tasks").json()[0]["snapshot"]["幅面"]["value"] == "A2"


@pytest.fixture
def model_items(monkeypatch):
    items = []
    for k, v in {
        "URL": "https://example.invalid/chat/completions",
        "NAME": "test",
        "KEY": "mock",
    }.items():
        monkeypatch.setenv("KEJI_MODEL_" + k, v)

    def fake(url, **kwargs):
        assert items, "unexpected model request"
        content = json.dumps({"items": items})
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx, "post", fake)
    return items


def model_draft(api, text, **kwargs):
    response = api.post("/compare?use_model=true", json=BASE | {"text": text} | kwargs)
    assert response.status_code == 200
    return response.json()


def test_model_new_fields_evidence_and_consent(api, model_items):
    due = "最迟2027年3月1日24:00收稿。"
    note = "请附上调研笔记。"
    model_items.extend(
        [
            {"field": "截止时间", "value": "2027年3月1日24:00", "quote": due},
            {"field": "调研笔记", "value": "必交", "quote": note},
            {"field": "报告", "value": "可选", "quote": "提交报告。"},
            {"field": "笔记", "value": "必交", "quote": note},
            {"field": "未知", "quote": "提交报告。", "extra": True},
            None,
        ]
    )
    text = "提交报告。\n  " + note + due
    p = model_draft(api, text)
    assert set(p["snapshot"]) == {"报告", "交付物·调研笔记", "截止时间"}
    assert p["snapshot"]["报告"]["value"] == "必交"
    assert p["snapshot"]["截止时间"]["value"] == "2027-03-02T00:00+08:00"
    for key in ("交付物·调研笔记", "截止时间"):
        proof = p["snapshot"][key]["proof"]
        assert (
            proof["model"] == "test"
            and text[proof["start"] : proof["end"]] == proof["quote"]
        )
    assert confirm(api, p).status_code == 422
    assert api.get("/tasks").json() == []
    saved = confirm(api, p, accepted=["报告", "交付物·调研笔记"]).json()
    assert "截止时间" not in saved["snapshot"]
    key = saved["id"]
    sheet = api.post(f"/tasks/{key}/sheet/1").json()
    assert "调研笔记" not in str(sheet)
    model_items[:] = [{"field": "调研笔记", "value": "取消", "quote": "撤销调研笔记。"}]
    cancelled = model_draft(
        api, "撤销调研笔记。", task=key, published=UPDATE["published"]
    )
    assert cancelled["diff"][0]["action"] == "取消"
    assert set(
        confirm(api, cancelled, accepted=["交付物·调研笔记"]).json()["snapshot"]
    ) == {"报告"}


def test_model_relaxation_and_rejected_fabrications(api, model_items):
    model_items.extend(
        [
            {"field": "文件组合", "value": "可分可合", "quote": "允许合为一个文件。"},
            {"field": "提交格式", "value": "PDF或PNG", "quote": "PDF与PNG都接受。"},
            {"field": "视频", "value": "必交", "quote": "附上视频。"},
            {"field": "账号", "value": "必交", "quote": "请提供账号。"},
            {"field": "数据集", "value": "必交", "quote": "不建议附上数据集。"},
            {
                "field": "截止时间",
                "value": "2027-01-02",
                "quote": "最迟2027年1月1日收稿。",
            },
            {"field": "报告", "value": "取消", "quote": "请提供报告。"},
        ]
    )
    p = model_draft(
        api,
        "允许合为一个文件。PDF与PNG都接受。附上视频。附上视频。请提供账号。不建议附上数据集。最迟2027年1月1日收稿。请提供报告。",
    )
    assert {item["field"]: item["action"] for item in p["diff"]} == {
        "文件组合": "放宽",
        "提交格式": "放宽",
    }


def test_model_conflict_cannot_be_confirmed(api, model_items):
    model_items.extend(
        [
            {"field": "调研笔记", "value": "必交", "quote": "请附上调研笔记。"},
            {"field": "调研笔记", "value": "可选", "quote": "调研笔记可选。"},
        ]
    )
    p = model_draft(api, "请附上调研笔记。调研笔记可选。提交报告。")
    assert p["questions"] and set(p["snapshot"]) == {"报告"}
    assert confirm(api, p, accepted=["报告"]).status_code == 409


def test_skip_model_on_scope_and_mixed_deadline_conflicts(api, model_items):
    for text in (
        "仅对未通过的同学开放。提交草图。",
        "截止2027-01-01。最晚2027-01-02收稿。",
    ):
        p = model_draft(api, text)
        assert "暂不调用" in p["model_status"] and p["questions"]
        assert confirm(api, p).status_code == 409


def test_mixed_obligations_and_no_unintended_cancellation(api):
    p = draft(api, text="报告必交和视频可选。")
    assert p["snapshot"]["报告"]["value"] == "必交"
    assert p["snapshot"]["视频"]["value"] == "可选"
    key = confirm(api, p).json()["id"]
    p = draft(
        api,
        task=key,
        text="取消视频时长限制。报告不用重新提交。会议改到2027-01-03。",
        published=UPDATE["published"],
    )
    assert not p["diff"] and confirm(api, p).status_code == 409


def test_model_does_not_invent_new_field_from_partial_name(api, model_items):
    model_items.extend(
        [
            {"field": "记录册", "value": "必交", "quote": "请附上实验记录册。"},
            {"field": "附上实验记录册", "value": "必交", "quote": "请附上实验记录册。"},
            {"field": "报告", "value": "取消", "quote": "撤销报告格式限制。"},
        ]
    )
    p = model_draft(api, "请附上实验记录册。撤销报告格式限制。")
    assert p["questions"] and not p["diff"] and not p["warnings"]


def test_scope_confirmation_separate_from_version_write(api, model_items):
    key = confirm(
        api, draft(api, text="初稿和终稿请在2027年1月1日24:00前递交。")
    ).json()["id"]
    text = "仅对尚未通过的同学重开。选题、初稿和终稿请在2027年1月9日24:00前全部提交。"
    body = BASE | {"task": key, "text": text, "published": UPDATE["published"]}
    p = api.post("/compare?use_model=true", json=body).json()
    assert p["outcome"] == "待澄清" and "尚未通过" in p["scope_prompt"]
    assert not p["diff"] and p["snapshot"] == api.get("/tasks").json()[0]["snapshot"]
    assert confirm(api, p, reason="确认适用").status_code == 409
    path = "/compare?scope_proposal=" + p["proposal"]
    assert api.post(path, json=body | {"text": text + "交报告。"}).status_code == 409
    assert (
        api.post(
            path, json=body, headers={"Authorization": "Bearer " + "b" * 32}
        ).status_code
        == 404
    )
    revised = api.post(path, json=body).json()
    assert revised["scope_confirmed"] and revised["outcome"] == "预览"
    assert revised["snapshot"]["截止时间"]["value"] == "2027-01-10T00:00+08:00"
    assert "选题" in revised["snapshot"]
    assert api.get("/tasks").json()[0]["version"] == 1
    assert api.post(path, json=body).status_code == 409
    assert confirm(api, revised).json()["version"] == 2
    assert api.get(f"/tasks/{key}/history").json()[0]["scope_confirmed"]
    again = draft(api, task=key, text="仅对尚未通过的同学，补交草图。")
    assert again["scope_prompt"] and not again["diff"]


def test_confirmation_not_reusable_for_conflict_or_newer_version(api):
    key = confirm(api, draft(api)).json()["id"]
    for text in (
        "仅对02班提交视频。",
        "仅对未通过的同学。截止2027年1月1日。最终收件时间为2027年1月2日。",
    ):
        p = draft(api, task=key, text=text)
        assert not p["scope_prompt"] and p["questions"]
        assert (
            api.post(
                "/compare?scope_proposal=" + p["proposal"],
                json=BASE | {"task": key, "text": text},
            ).status_code
            == 409
        )
    body = BASE | {"task": key, "text": "仅对未通过的同学，补交视频。"}
    p = api.post("/compare", json=body).json()
    assert p["scope_prompt"]
    assert confirm(api, draft(api, task=key, **UPDATE)).status_code == 200
    assert (
        api.post("/compare?scope_proposal=" + p["proposal"], json=body).status_code
        == 409
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2027年1月1日下午3点半收齐。", "2027-01-01T15:30+08:00"),
        ("提交入口关闭时间为2027年1月1日晚上9点。", "2027-01-01T21:00+08:00"),
        ("交稿时间为2027-01-01 上午9时15分。", "2027-01-01T09:15+08:00"),
        ("截止2027年1月1日中午12点半。", "2027-01-01T12:30+08:00"),
        ("下周五晚上交。", None),
        ("截止2027年1月1日晚上12点。", None),
        ("截止2027年1月1日中午2点。", None),
        ("截止2027年1月1日24点半。", None),
    ],
)
def test_nonstandard_clock(api, text, expected):
    p = draft(api, text=text)
    assert p["snapshot"].get("截止时间", {}).get("value") == expected
    assert bool(p["questions"]) == (expected is None)


def test_numeric_requirements_and_dependent_cancellation(api):
    p = draft(
        api,
        text="两套题都在学员空间完成，每套最多提交三次。请拍摄实物样稿，至少覆盖四个角度。请交草图正面和侧面。",
    )
    s = p["snapshot"]
    assert s["单套次数上限"]["value"] == "≤ 3 次"
    assert s["拍摄角度下限"]["value"] == "≥ 4 个"
    assert s["草图视角"]["value"] == "正面和侧面"
    assert s["题目套数"]["value"] == 2
    assert confirm(api, p, accepted=["拍摄角度下限"]).status_code == 422
    key = confirm(api, p).json()["id"]
    cancel = draft(api, task=key, text="不收草图。", published=UPDATE["published"])
    assert {d["field"] for d in cancel["diff"]} == {"草图", "草图视角"}


def test_limit_removal_does_not_cancel_deliverable(api):
    p = draft(api, text="提交视频，至少30秒，最多5分钟。")
    key = confirm(api, p).json()["id"]
    change = draft(
        api, task=key, text="取消视频时长上限。", published=UPDATE["published"]
    )
    s = confirm(api, change).json()["snapshot"]
    assert set(s) == {"视频", "视频时长下限"}
    assert s["视频时长下限"]["value"] == "≥ 30 秒"


def test_structured_model_bound_rechecks_quantity_and_direction(api, model_items):
    q = "视频控制在三分钟以内。"
    model_items.extend(
        [
            {"field": "视频时长上限", "value": "三分钟以内", "quote": q},
            {"field": "视频时长下限", "value": "三分钟以内", "quote": q},
            {"field": "报告字数下限", "value": "900字以上", "quote": "报告800字以上。"},
        ]
    )
    p = model_draft(api, "提交报告和视频。" + q + "报告800字以上。")
    assert set(p["snapshot"]) == {"报告", "视频", "视频时长上限"}
    item = p["snapshot"]["视频时长上限"]
    assert item["value"] == "≤ 180 秒" and item["proof"]["model"] == "test"
    assert confirm(api, p).status_code == 422
    assert confirm(api, p, accepted=["视频", "视频时长上限"]).status_code == 200


def test_same_publication_clarifies_but_older_notice_is_blocked(api):
    key = confirm(api, draft(api)).json()["id"]
    same = draft(api, task=key, text="提交时间改到2027-01-02 20:00。")
    assert same["outcome"] == "待澄清" and "同时发布" in same["warnings"][0]
    assert confirm(api, same).status_code == 409
    old = draft(
        api,
        task=key,
        text="截止2027-01-03。另交视频。",
        published="2026-12-01T12:00+08:00",
    )
    assert old["outcome"] == "旧通知不覆盖" and not old["diff"]
    assert confirm(api, old, reason="测试").status_code == 409
    assert api.get("/tasks").json()[0]["version"] == 1


def test_material_details_and_model_ambiguous_bound(api, model_items):
    p = draft(
        api,
        text="请提交含版本历史的代码仓。请附README，写清运行步骤。再附视频链接。阅读心得也收。每个人写两页A4纸。",
    )
    s = p["snapshot"]
    assert not p["questions"]
    assert s["版本历史"]["value"] == "保留" and s["运行说明"]["value"] == "必写"
    assert s["视频提交方式"]["value"] == "链接"
    assert s["心得篇幅"]["value"] == "2 页" and s["心得纸张"]["value"] == "A4"
    q = "视频三分钟以内，视频五分钟以内。"
    model_items.append({"field": "视频时长上限", "value": "三分钟以内", "quote": q})
    assert "视频时长上限" not in model_draft(api, "提交视频。" + q)["snapshot"]


def test_review_document_details_create_neutral_candidates(api):
    text = "报告字数不少于1500字。README 放在根目录，写清运行步骤。"
    blocked = draft(api, text=text + "截止周五晚。")
    assert len(blocked["questions"]) == 1 and "截止时间" in blocked["questions"][0]
    assert (
        confirm(
            api, blocked, accepted=list(blocked["snapshot"]), reason="已核实"
        ).status_code
        == 409
    )
    assert api.get("/tasks").json() == []
    p = draft(api, text=text + "截止 2026-12-25 18:00。", kind="手动补充")
    assert not p["questions"] and not p["warnings"]
    assert p["dependencies"] == {
        "报告字数下限": "报告",
        "说明文件位置": "README",
        "运行说明": "README",
    }
    for child, parent in p["dependencies"].items():
        assert p["snapshot"][parent]["value"] == "未注明是否必交"
        assert p["snapshot"][child]["proof"] == p["snapshot"][parent]["proof"]
    selected = list(p["snapshot"])
    assert (
        confirm(api, p, accepted=[f for f in selected if f != "README"]).status_code
        == 422
    )
    result = confirm(api, p, accepted=selected).json()
    assert result["version"] == 1 and result["snapshot"] == p["snapshot"]


@pytest.mark.parametrize("limit", ["报告字数不少于1500字", "报告正文至少1500字"])
def test_review_preserves_existing_and_explicit_document_choices(api, limit):
    p = draft(api, text="报告可选。提交README。")
    task = confirm(api, p).json()
    q = draft(api, task=task["id"], text=limit + "。readme 放在根目录。")
    assert not q["questions"] and not q["warnings"]
    assert {row["field"] for row in q["diff"]} == {"报告字数下限", "说明文件位置"}
    saved = confirm(api, q, accepted=["报告字数下限", "说明文件位置"]).json()[
        "snapshot"
    ]
    for name in ("报告", "README"):
        assert saved[name] == task["snapshot"][name]


def test_review_deselect_orphan_and_keep_valid_change(api):
    p = draft(api, text="两份报告可以合并。提交视频。")
    assert not p["questions"] and p["dependencies"] == {"报告打包": "报告"}
    assert confirm(api, p, accepted=["报告打包", "视频"]).status_code == 422
    assert set(confirm(api, p, accepted=["视频"]).json()["snapshot"]) == {"视频"}


def test_review_partial_bounds_and_cancelled_children(api):
    p = draft(api, text="提交视频。视频至少30秒，最多60秒。")
    key = confirm(api, p).json()["id"]
    q = draft(
        api, task=key, text="视频至少70秒，最多90秒。", published=UPDATE["published"]
    )
    assert not q["questions"] and q["bounds"] == ["视频时长"]
    assert confirm(api, q, accepted=["视频时长下限"]).status_code == 422
    cancel = draft(api, task=key, text="不收视频了。", published=UPDATE["published"])
    assert cancel["dependencies"] == p["dependencies"]
    assert confirm(api, cancel, accepted=["视频"]).status_code == 422
    assert confirm(api, cancel).json()["snapshot"] == {}


def test_review_initial_report_limit_preserves_mandatory_report(api):
    p = draft(api, text="报告不少于一万字，附问卷。各组在2026年12月27日12:00前交。")
    assert not p["questions"] and p["snapshot"]["报告"]["value"] == "必交"
    assert confirm(api, p, accepted=list(p["snapshot"])).status_code == 200


def member_import(api, sheet, *, receipt=False):
    body = {k: sheet[k] for k in ("code", "version", "fingerprint")}
    if receipt:
        body.update(role="报告整理人", status="已确认")
    return api.post(
        "/team/receipt" if receipt else "/team/import",
        json=body,
        headers={"Authorization": "Bearer " + "b" * 32},
    )


def test_pending_extension_updates_cached_sheet_not_task(api):
    task = confirm(api, draft(api, text="提交图例。截止2026-12-21 09:00。")).json()
    key = task["id"]
    path = f"/tasks/{key}/sheet/"
    prior = api.post(path + "1").json()
    assert member_import(api, prior, receipt=True).status_code == 200
    p = draft(
        api,
        task=key,
        text="延期至2026年12月24日，具体收件时刻另定。",
        published=UPDATE["published"],
    )
    assert "2026-12-24" in p["questions"][0] and "几点" in p["questions"][0]
    assert confirm(api, p, reason="先沿用").status_code == 409
    assert api.get("/tasks").json() == [task]
    assert api.get(f"/tasks/{key}/history").json()[0]["snapshot"] == task["snapshot"]
    for receipt in (False, True):
        refused = member_import(api, prior, receipt=receipt)
        assert refused.status_code == 409 and "待核实" in refused.json()["detail"]
    current = api.post(path + "1").json()
    received = member_import(api, current).json()
    for sheet in (current, received):
        assert sheet["version"] == 1 and sheet["receipts"] == {}
        assert sheet["last_confirmed_deadline"] == "2026-12-21T09:00+08:00"
        assert "上次确认值" in sheet["deadline"] and "待核实" in sheet["deadline"]
        assert sheet["deadline_warning"] == "延期至 2026-12-24，具体截止时刻待核实"
        assert "2026-12-24T" not in str(sheet) and "23:59" not in str(sheet)
    assert member_import(api, current, receipt=True).status_code == 200
    extra = draft(api, task=key, text="另交素描。")
    assert confirm(api, extra).status_code == 200
    assert (
        api.post(path + "2").json()["deadline_warning"] == current["deadline_warning"]
    )
    updated = draft(
        api,
        task=key,
        text="截止时间改为2026-12-24 16:00。",
        published="2026-12-17T08:00+08:00",
    )
    assert confirm(api, updated).status_code == 200
    new = api.post(path + "3").json()
    assert "deadline_warning" not in new and new["deadline"] == "2026-12-24T16:00+08:00"


def test_extension_ignores_wrong_scope_older_or_rejected_notices(api):
    key = confirm(api, draft(api)).json()["id"]
    path = f"/tasks/{key}/sheet/1"
    text = "延至2026-12-27。具体时刻待定。"
    for prefix, published in (
        ("仅限02班", UPDATE["published"]),
        ("", "2026-12-10T09:00+08:00"),
        ("转发消息，", None),
    ):
        p = draft(api, task=key, text=prefix + text, published=published)
        assert not p["pending_extension"]
        assert "deadline_warning" not in api.post(path).json()
    p = draft(api, task=key, text=text, published=UPDATE["published"])
    assert "截止时间" not in [x["field"] for x in p["diff"]]
    assert "deadline_warning" in api.post(path).json()
    assert api.post(f"/proposals/{p['proposal']}/reject").status_code == 200
    assert "deadline_warning" not in api.post(path).json()


def test_public_destination_and_subject_survive_deadline_update(api):
    first = draft(
        api, text="交树木分布图和树种表。请传到地图作业区。截止2026-12-25 19:00。"
    )
    key = confirm(api, first).json()["id"]
    p = draft(
        api,
        task=key,
        text="改为2026年12月24日中午12点截稿。",
        published=UPDATE["published"],
    )
    assert confirm(api, p).status_code == 200
    owner = api.post(f"/tasks/{key}/sheet/2").json()
    member = member_import(api, owner).json()
    assert member["roles"] == owner["roles"] and not member["owner"]
    assert member["deadline"] == "2026-12-24T12:00+08:00"
    assert all(
        x in member["roles"]["报告整理人"]
        for x in ("树木分布图", "树种表", "地图作业区")
    )
    private = confirm(api, draft(api, text="提交报告。请传到某某同学作业区。")).json()
    assert "提交入口" in private["snapshot"]
    assert "某某同学" not in api.post(f"/tasks/{private['id']}/sheet/1").text


def test_distinct_obligation_and_word_count_evidence(api):
    intro = "甲" * 17 + "\n"
    sentence = "组长在2027年10月16日15:30前提交项目报告和代码库链接。"
    limit = "报告正文至少3500字。"
    p = draft(api, text=intro + sentence + limit, kind="PDF 文本", page=2)
    saved = confirm(api, p).json()
    history = api.get(f"/tasks/{saved['id']}/history").json()
    for record in (p, saved, history[0]):
        for field, value, start, end, quote in (
            ("报告", "必交", 18, 51, sentence),
            ("报告字数下限", "≥ 3500 字", 51, 63, limit),
        ):
            item = record["snapshot"][field]
            proof = item["proof"]
            assert item["value"] == value and proof["source"] == p["source"]
            assert (proof["page"], proof["start"], proof["end"], proof["quote"]) == (
                2,
                start,
                end,
                quote,
            )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "每组交一份最终视频及单独的 TXT 成员清单。",
            ["最终视频", "每组", "1 份", "单独的 TXT 文件"],
        ),
        ("再附演示视频链接，视频最多三分钟。", ["演示视频", "链接", "≤ 180 秒"]),
        (
            "上传电子实习报告和盖章反馈表，在线填写实习周记。",
            ["电子版", "实习报告", "上传", "盖章反馈表", "在线填写"],
        ),
        ("交完整问卷和抽样方案。", ["完整问卷", "抽样方案"]),
        (
            "在同一条新闻内加上现场视频，30秒起。",
            ["同一条新闻内", "现场视频", "≥ 30 秒"],
        ),
        ("交硬度实验报告和压痕测量表。", ["硬度实验报告", "压痕测量表"]),
        ("提交纸质实验报告，附盖章的原始数据页。", ["纸质版", "已盖章的原始数据页"]),
        (
            "再附一张手绘走访路线图，拍清楚放在日志末页。",
            ["手绘走访路线图", "拍摄清楚", "日志末页", "1 张"],
        ),
        (
            "交阶段报告、骨架代码和两组完整对话记录。",
            ["阶段报告", "骨架代码", "完整对话记录", "2 组"],
        ),
        ("交方差分析报告和统计输出。", ["方差分析报告", "统计输出"]),
        ("提交导出的音频和站点客流图。", ["导出的音频", "站点客流图"]),
    ],
)
def test_details_in_preview_history_and_member_sheet(api, text, expected):
    p = draft(api, text=text)
    result = confirm(api, p, accepted=list(p["snapshot"])).json()
    key = result["id"]
    history = api.get(f"/tasks/{key}/history").json()[0]
    assert history["snapshot"] == p["snapshot"] == result["snapshot"]
    received = member_import(api, api.post(f"/tasks/{key}/sheet/1").json()).json()
    assert all(s in str(received["roles"]) for s in expected)
    assert "proof" not in received and text not in str(received)


def test_qualified_item_cancellation_removes_details(api):
    p = draft(api, text="交演示视频链接和报告。")
    assert confirm(api, p, accepted=["视频类型", "报告"]).status_code == 422
    key = confirm(api, p).json()["id"]
    stop = draft(
        api, task=key, text="不再提交演示视频。", published=UPDATE["published"]
    )
    assert confirm(api, stop, accepted=["视频"]).status_code == 422
    assert set(confirm(api, stop).json()["snapshot"]) == {"报告"}
    assert "视频" not in api.post(f"/tasks/{key}/sheet/2").text


def test_no_positive_detail_for_negated_qualifiers(api):
    p = draft(api, text="提交未盖章的反馈表和不完整的问卷。")
    assert set(p["snapshot"]) == {"反馈表", "问卷"}


def test_survey_report_type_cites_heading_and_body(api):
    heading = "软件工程 01班 · 需求调研"
    body = "报告至少800字，附完整问卷。"
    p = draft(api, title="需求调研", text=heading + "\n" + body)
    assert p["snapshot"]["报告类型"]["proof"]["quote"] == heading + "\n" + body
    assert p["snapshot"]["报告字数下限"]["proof"]["quote"] == body
