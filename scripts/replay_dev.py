"""Replay the development split locally, checking writes independently of versions."""

import argparse
import csv
import io
import json
from datetime import datetime
from uuid import uuid4
from zipfile import ZipFile

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from backend import main
from backend.deadlines import CN


def replay(client, group, reference, verbose):
    context = group["context"]
    task = None
    version = 0
    for material in group["materials"]:
        key = group["id"], material["id"]
        published = material["published"]
        if published:
            published = datetime.fromisoformat(published).replace(tzinfo=CN).isoformat()
        notice = {
            "course": context["course"],
            "term": context["term"],
            "title": context["task"],
            "cohort": context["section"],
            "task": task,
            "text": material["text"],
            "published": published,
        }
        response = client.post("/compare", json=notice)
        response.raise_for_status()
        p = response.json()
        decision = client.post(
            f"/proposals/{p['proposal']}/confirm",
            json={"base": p["base"], "request": uuid4().hex},
        )
        wrote = decision.status_code == 200
        if wrote:
            result = decision.json()
            version, task = result["version"], result["id"]
        elif decision.status_code != 409 or not (p["questions"] or p["warnings"]):
            raise RuntimeError(
                f"{key} unexpected confirmation failure {decision.status_code}"
            )
        row = reference[key]
        expected = row["预期动作"] == "预览"
        matched = version == int(row["处理后生效版"])
        if verbose or wrote != expected or not matched:
            print(
                *key,
                row["预期动作"],
                f"V{version}",
                "写入" if wrote else "未写入",
                *[x["field"] + x["action"] for x in p["diff"]],
                *p["questions"],
                *p["warnings"],
            )
        yield matched, expected and not wrote, wrote and not expected


def run(path, verbose):
    with ZipFile(path) as data:
        inputs = data.read("01_D开发/input/inputs.jsonl").decode("utf-8-sig")
        table = data.read("01_D开发/reference/逐次处理.csv").decode("utf-8-sig")
    reference = {
        (r["组号"], r["导入材料"]): r for r in csv.DictReader(io.StringIO(table))
    }
    main.engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    rows = []
    groups = []
    with TestClient(
        main.app, headers={"Authorization": f"Bearer {uuid4().hex}"}
    ) as client:
        for line in inputs.splitlines():
            steps = list(replay(client, json.loads(line), reference, verbose))
            groups.append(all(step[0] for step in steps))
            rows.extend(steps)
    matched, missed, extra = map(sum, zip(*rows))
    print(
        f"版本一致 {matched}/{len(rows)}，组级版本一致 {sum(groups)}/{len(groups)}，"
        f"应写未写 {missed}，不应写却写入 {extra}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    run(args.archive, args.verbose)
