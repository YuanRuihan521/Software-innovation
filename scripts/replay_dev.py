"""Replay only the D split, keeping the reference outside the extraction path."""

import argparse
import csv
import io
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from backend import main

CN = ZoneInfo("Asia/Shanghai")


def action_of(proposal):
    if proposal.get("outcome"):
        return proposal["outcome"]
    # Older builds did not expose a decision code. Do not infer a successful
    # clarification from an empty preview or an unspecified warning.
    questions = "".join(proposal["questions"])
    if "不一致" in questions:
        return "拦截"
    if questions and not questions.startswith(("没有新的", "这份通知已经")):
        return "待澄清"
    if proposal["warnings"]:
        return "待裁定"
    if proposal["diff"]:
        return "预览"
    return "重复不变" if "已经确认" in questions else "无候选"


def check_boundaries(snapshot, tests):
    failed = []
    for test in tests:
        field = {"图片数量": "配图数量", "文字长度": "文字字数"}.get(
            test["字段"], test["字段"]
        )
        suffix = "下限" if test["限制"].startswith("≥") else "上限"
        actual = snapshot.get(field + suffix, {}).get("value", "")
        match = re.fullmatch(r"([≤≥])\s*(\d+)\s*(\S+)", actual)
        n = int(test["测试值"])
        if match and match[3] == test["单位"]:
            passed = n >= int(match[2]) if match[1] == "≥" else n <= int(match[2])
            if passed == (test["应当满足"].lower() == "true"):
                continue
        failed.append(field + suffix + str(n))
    return failed


def replay(client, group, reference, boundaries, audit=None):
    context = group["context"]
    task = None
    version = 0
    snapshot = {}
    for material in group["materials"]:
        key = group["id"], material["id"]
        published = material["published"]
        if published:
            dt = datetime.fromisoformat(published)
            published = (dt if dt.tzinfo else dt.replace(tzinfo=CN)).isoformat()
        notice = {
            "course": context["course"],
            "term": context["term"],
            "title": context["task"],
            "cohort": context["section"],
            "task": task,
            "text": material["text"],
            "published": published,
        }
        if audit:
            # Transcription replay only. In the development pack the body of a
            # two-page PDF is on page 2, independently of the expected results.
            if material["format"] == "pdf" and material["pages"] == 2:
                notice.update(kind="PDF 文本", page=2)
            elif material["format"] == "png":
                notice.update(kind="截图识别")
        response = client.post("/compare", json=notice)
        response.raise_for_status()
        p = response.json()
        assert p["base"] == version
        before = client.get("/tasks").json()
        existing = next((t for t in before if t["id"] == p["task"]), None)
        assert (
            (existing["version"], existing["snapshot"]) == (version, snapshot)
            if existing
            else not version
        )
        decision = client.post(
            f"/proposals/{p['proposal']}/confirm",
            json={"base": p["base"], "request": uuid4().hex},
        )
        wrote = decision.status_code == 200
        if wrote:
            saved = decision.json()
            assert saved["version"] == version + 1
            version, task, snapshot = saved["version"], saved["id"], saved["snapshot"]
        elif decision.status_code != 409 or not (p["questions"] or p["warnings"]):
            raise RuntimeError(
                f"{key} unexpected confirmation failure {decision.status_code}"
            )
        after = client.get("/tasks").json()
        if not wrote:
            assert after == before
        else:
            assert saved in after
        row = reference[key]
        expected = row["预期动作"]
        action = action_of(p)
        proofs = [d["new"]["proof"] for d in p["diff"]]
        invalid = sum(
            not (
                x["quote"]
                and x["source"] == p["source"]
                and 0 <= x["start"] < x["end"] <= len(notice["text"])
                and notice["text"][x["start"] : x["end"]] == x["quote"]
            )
            for x in proofs
        )
        if audit:
            if wrote:
                assert p["snapshot"] == snapshot
            audit.step(client, group, key, p, decision, snapshot)
        yield {
            "group": key[0],
            "step": key[1],
            "expected": expected,
            "action": action,
            "preview": p["base"],
            "version": version,
            "expected_version": int(row["处理后生效版"]),
            "preview_ok": p["base"] == int(row["预览时生效版"]),
            "version_ok": version == int(row["处理后生效版"]),
            "missed": expected == "预览" and not wrote,
            "extra": expected != "预览" and wrote,
            "http": decision.status_code,
            "proofs": len(proofs),
            "invalid_proofs": invalid,
            "boundary_count": len(boundaries[key]),
            "boundary_errors": check_boundaries(snapshot, boundaries[key]),
            "snapshot": {k: v["value"] for k, v in snapshot.items()},
            "preview_changes": {x["field"]: x["action"] for x in p["diff"]},
            "questions": p["questions"],
            "warnings": p["warnings"],
        }


def table(archive, name):
    text = archive.read("01_D开发/reference/" + name + ".csv").decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def run(path, reference_path, verbose, log, audit_path=None):
    audit = None
    if audit_path:
        from scripts.acceptance import Acceptance

        audit = Acceptance()
    with ZipFile(path) as data:
        inputs = data.read("01_D开发/input/inputs.jsonl").decode("utf-8-sig")
    with ZipFile(reference_path or path) as answers:
        reference = {(r["组号"], r["导入材料"]): r for r in table(answers, "逐次处理")}
        boundaries = defaultdict(list)
        for r in table(answers, "边界值"):
            boundaries[r["组号"], r["材料号"]].append(r)
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    rows = []
    groups = []
    with (
        patch.object(main, "engine", engine),
        TestClient(
            main.app, headers={"Authorization": f"Bearer {uuid4().hex}"}
        ) as client,
    ):
        for line in inputs.splitlines():
            steps = list(replay(client, json.loads(line), reference, boundaries, audit))
            groups.append(all(x["version_ok"] and x["preview_ok"] for x in steps))
            rows.extend(steps)
    engine.dispose()
    if len(rows) != len(reference) or {(r["group"], r["step"]) for r in rows} != set(
        reference
    ):
        raise ValueError("输入与参考答案的材料编号不一致")
    if audit:
        audit.save(audit_path)
        assert all(groups) and all(
            r["action"] == r["expected"]
            and not any(
                (r["missed"], r["extra"], r["invalid_proofs"], r["boundary_errors"])
            )
            for r in rows
        )
    if log:
        with Path(log).open("w", encoding="utf-8") as output:
            for r in rows:
                print(json.dumps(r, ensure_ascii=False), file=output)
    for r in rows:
        if (
            verbose
            or not r["version_ok"]
            or r["action"] != r["expected"]
            or r["boundary_errors"]
            or r["invalid_proofs"]
        ):
            print(
                r["group"],
                r["step"],
                r["expected"],
                "→",
                r["action"],
                "V",
                r["version"],
                *r["boundary_errors"],
                *r["questions"],
                *r["warnings"],
            )

    def total(name):
        return sum(r[name] for r in rows)

    print(
        f"预览版本 {total('preview_ok')}/{len(rows)}，处理后版本 {total('version_ok')}/{len(rows)}，组级版本 {sum(groups)}/{len(groups)}，"
        f"动作 {sum(r['action'] == r['expected'] for r in rows)}/{len(rows)}，应写未写 {total('missed')}，误写 {total('extra')}，"
        f"数值边界失败 {sum(len(r['boundary_errors']) for r in rows)}/{total('boundary_count')}，引文定位失败 {total('invalid_proofs')}/{total('proofs')}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument(
        "--reference", help="修订版参考答案 ZIP，默认使用输入包中的答案"
    )
    parser.add_argument("--log", help="写入本地逐步 JSONL，包含清单内容，请勿上传")
    parser.add_argument(
        "--audit", help="逐项核对阶段 3 清单、组员接收及追问，写入脱敏 CSV"
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    run(args.archive, args.reference, args.verbose, args.log, args.audit)
