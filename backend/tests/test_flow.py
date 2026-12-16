from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend import main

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
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(main, "engine", engine)
    with TestClient(
        main.app, headers={"Authorization": "Bearer " + "a" * 32}
    ) as client:
        yield client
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
