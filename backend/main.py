import hashlib
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import create_engine, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import team
from .deadlines import CN, extension_question, pending_extension
from .model import supplement
from .planner import Plan, preview
from .rules import (
    CONDITIONAL,
    SCOPE_QUESTION,
    compare,
    extract,
    rank,
    review_checks,
    validate_bounds,
    validate_snapshot,
)
from .storage import Base, Clause, Proposal, Revision, SavedPlan, Source, Task

Label = Annotated[str, Field(min_length=1, max_length=80)]


class Notice(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    course: Label
    term: Label
    cohort: Label
    title: Label
    group: Label | None = None
    lab: Label | None = None
    text: str = Field(min_length=1, max_length=8000)
    published: AwareDatetime | None = None
    kind: Literal["手动补充", "截图识别", "PDF 文本", "通知原文"] = "通知原文"
    page: int | None = Field(default=None, gt=0)
    task: str | None = None

    @model_validator(mode="after")
    def validate_page(self):
        if (self.kind == "PDF 文本") != (self.page is not None):
            raise ValueError("PDF 文本需要真实页码，其他来源请勿指定页码")
        return self


class Decision(BaseModel):
    base: int = Field(ge=0)
    request: str = Field(min_length=8, max_length=64)
    reason: str = Field(default="", max_length=300)
    accepted: list[str] | None = Field(default=None, max_length=32)


class PlanSave(BaseModel):
    version: int = Field(gt=0)
    plan: Plan


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def identity(auth: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]):
    if len(auth.credentials) < 32:
        raise HTTPException(401, "需要有效的本机标识")
    return digest(auth.credentials)


def database():
    with Session(engine, expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(database)]
User = Annotated[str, Depends(identity)]
engine = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///./keji.db"), hide_parameters=True
)


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="课迹", version="0.3.4", lifespan=lifespan)


def owned(db, model, key, user):
    item = db.get(model, key)
    if not item or item.owner != user:
        raise HTTPException(404, "记录不存在")
    return item


def view(t):
    return {"id": t.id, "meta": t.meta, "version": t.version, "snapshot": t.snapshot}


@app.get("/health")
def health():
    return {"status": "ok", "service": "keji", "version": app.version}


@app.get("/tasks")
def tasks(db: DB, user: User):
    return [
        view(t)
        for t in db.scalars(select(Task).filter_by(owner=user).order_by(Task.id))
    ]


@app.get("/tasks/{key}/history")
def history(key: str, db: DB, user: User):
    owned(db, Task, key, user)
    return [
        dict(version=r.version, **r.body)
        for r in db.scalars(
            select(Revision)
            .filter_by(owner=user, task=key)
            .order_by(Revision.version.desc())
        )
    ]


def propose(db, user, key, base, source, **body):
    ref = uuid4().hex
    db.add(Proposal(id=ref, owner=user, task=key, base=base, source=source, body=body))
    db.commit()
    return dict(proposal=ref, task=key, base=base, source=source, **body)


@app.post("/compare")
def analyze(
    notice: Notice,
    db: DB,
    user: User,
    use_model: bool = False,
    scope_proposal: str | None = None,
):
    meta = notice.model_dump(
        include={"course", "cohort", "term", "title", "lab", "group"}
    )
    source = digest(user + notice.model_dump_json(exclude={"task"}))
    changes, questions = extract(notice, source)
    ranked = rank(notice, changes, db.scalars(select(Task).filter_by(owner=user)))
    if notice.task:
        task = owned(db, Task, notice.task, user)
        if not any(t["id"] == task.id for t in ranked):
            raise HTTPException(409, "课程、学期、班级、实验或小组不符")
        key, base, old, meta = task.id, task.version, task.snapshot, task.meta
    else:
        key, base, old = digest("new" + source)[:32], 0, {}
    # Scope is an explicit decision for one unchanged notice and task version.
    if scope_proposal:
        prior = owned(db, Proposal, scope_proposal, user)
        if (
            not prior.body.get("scope_prompt")
            or prior.source != source
            or prior.task != key
            or prior.base != base
            or SCOPE_QUESTION not in questions
            or db.execute(
                update(Proposal)
                .filter_by(id=prior.id, state="pending")
                .values(state="clarified")
            ).rowcount
            != 1
        ):
            raise HTTPException(409, "适用范围确认已失效，请重新比对")
        questions.remove(SCOPE_QUESTION)
    if use_model and questions:
        model_status = "规则检测到待澄清内容，暂不调用外部模型"
    else:
        model_status = (
            supplement(notice, source, changes, questions) if use_model else ""
        )
    snapshot, diff, warnings, timing = compare(old, changes)
    # Dependencies change with the selection. Only the final snapshot is binding.
    questions.extend(validate_bounds(snapshot))
    duplicate = (not base and db.get(Task, key)) or db.scalar(
        select(Revision).filter_by(task=key, source=source)
    )
    scope_prompt = None
    if any("不一致" in q for q in questions):
        outcome = "拦截"
    elif questions:
        outcome = "待澄清"
        if questions == [SCOPE_QUESTION] and diff and not duplicate and not timing:
            scope_prompt = "\n".join(
                line.strip()
                for line in notice.text.splitlines()
                if CONDITIONAL.search(line)
            )
            if notice.published:
                when = notice.published.astimezone(CN).date().isoformat()
                scope_prompt = f"{when} 发布的通知是否适用于当时的你？\n{scope_prompt}"
    elif duplicate or (not diff and changes and not warnings):
        outcome = "重复不变"
        questions.append(
            "这份通知已经确认过" if duplicate else "与当前清单相同，保留现行版"
        )
    elif not diff:
        outcome = "无候选"
        questions.append("没有新的可确认条款，请核对原文或手动补充")
    elif timing == "旧通知不覆盖":
        outcome = timing
        questions.append("旧通知不能覆盖较新的条款，请核实发布时间或从版本历史恢复")
    else:
        outcome = timing or ("待澄清" if warnings else "预览")
    extension = None
    prior_due = old.get("截止时间")
    day = pending_extension(notice.text)
    if (
        day
        and prior_due
        and questions == [extension_question(day)]
        and not duplicate
        and timing != "旧通知不覆盖"
        and day >= prior_due["value"][:10]
    ):
        published = prior_due["proof"].get("published")
        if (
            not published
            or not notice.published
            or notice.published >= datetime.fromisoformat(published)
        ):
            extension = {"date": day, "prior_source": prior_due["proof"]["source"]}
    if SCOPE_QUESTION in questions or outcome in ("拦截", "旧通知不覆盖", "重复不变"):
        snapshot, diff = old, []
    return propose(
        db,
        user,
        key,
        base,
        source,
        meta=meta,
        snapshot=snapshot,
        diff=diff,
        questions=questions,
        warnings=warnings,
        matches=ranked,
        model_status=model_status,
        outcome=outcome,
        pending_extension=extension,
        scope_prompt=scope_prompt,
        scope_confirmed=bool(scope_proposal),
        **review_checks(old, snapshot),
    )


@app.post("/tasks/{key}/restore/{version}")
def restore(key: str, version: int, db: DB, user: User):
    task = owned(db, Task, key, user)
    rev = db.scalar(select(Revision).filter_by(task=key, version=version, owner=user))
    if not rev or version >= task.version:
        raise HTTPException(409, "请选择旧版本")
    snapshot = rev.body["snapshot"]
    old = task.snapshot
    diff = [
        {"field": k, "action": "恢复", "old": old.get(k), "new": snapshot.get(k)}
        for k in sorted(old.keys() | snapshot.keys())
        if old.get(k) != snapshot.get(k)
    ]
    return propose(
        db,
        user,
        key,
        task.version,
        uuid4().hex,
        meta=task.meta,
        snapshot=snapshot,
        diff=diff,
        questions=[] if diff else ["内容相同"],
        warnings=[f"将按 V{version} 创建新版本"],
        matches=[],
    )


@app.post("/proposals/{ref}/reject")
def reject(ref: str, db: DB, user: User):
    owned(db, Proposal, ref, user)
    if (
        db.execute(
            update(Proposal).filter_by(id=ref, state="pending").values(state="rejected")
        ).rowcount
        != 1
    ):
        raise HTTPException(409, "该候选已处理")
    db.commit()
    return {"state": "rejected"}


@app.post("/proposals/{ref}/confirm")
def confirm(ref: str, decision: Decision, db: DB, user: User):
    p = owned(db, Proposal, ref, user)
    body = p.body
    accepted = sorted(set(decision.accepted)) if decision.accepted is not None else None

    def replay():
        r = db.scalar(select(Revision).filter_by(owner=user, request=decision.request))
        if r:
            if (
                r.id != ref
                or r.version != decision.base + 1
                or r.body["reason"] != decision.reason
                or r.body.get("accepted") != accepted
            ):
                raise HTTPException(409, "请求编号已用于其他变更")
            return {
                "id": r.task,
                "version": r.version,
                "meta": body["meta"],
                "snapshot": r.body["snapshot"],
            }

    previous = replay()
    if previous:
        return previous
    if (
        decision.base != p.base
        or body["questions"]
        or (body["warnings"] and not decision.reason.strip())
    ):
        raise HTTPException(409, "请重新比对、补充材料或填写裁定理由")
    if accepted is None and any(
        x["action"] != "恢复" and "model" in x["new"]["proof"] for x in body["diff"]
    ):
        raise HTTPException(422, "含模型建议，请通过 accepted 明确选择要接受的变更")
    conflict = HTTPException(409, "版本已变化或该通知已处理，请刷新后重新比对")
    try:
        claimed = db.execute(
            update(Proposal)
            .filter_by(id=ref, state="pending")
            .values(state="confirmed")
        ).rowcount
        if not claimed:
            db.rollback()
            prior = replay()
            if prior:
                return prior
            raise conflict
        version = p.base + 1
        snapshot = body["snapshot"].copy()
        diff = body["diff"]
        if accepted is not None:
            fields = {item["field"] for item in diff}
            if (
                not accepted
                or not set(accepted) <= fields
                or (
                    any(x["action"] == "恢复" for x in diff) and set(accepted) != fields
                )
            ):
                raise HTTPException(422, "请选择有效变更，恢复时需保留完整快照")
            for item in diff:
                field = item["field"]
                if field not in accepted:
                    if item["old"]:
                        snapshot[field] = item["old"]
                    else:
                        snapshot.pop(field, None)
            diff = [x for x in diff if x["field"] in accepted]
        if issue := next(validate_snapshot(snapshot), None):
            raise HTTPException(409 if accepted is None else 422, issue)
        if p.base == 0:
            db.add(
                Task(
                    id=p.task,
                    owner=user,
                    version=version,
                    snapshot=snapshot,
                    meta=body["meta"],
                )
            )
        elif (
            db.execute(
                update(Task)
                .filter_by(id=p.task, owner=user, version=p.base)
                .values(version=version, snapshot=snapshot)
            ).rowcount
            != 1
        ):
            raise conflict
        db.add(
            Revision(
                id=ref,
                owner=user,
                task=p.task,
                version=version,
                source=p.source,
                request=decision.request,
                body={
                    "snapshot": snapshot,
                    "diff": diff,
                    "accepted": accepted,
                    "reason": decision.reason,
                    "scope_confirmed": body.get("scope_confirmed", False),
                    "confirmed": datetime.now(UTC).isoformat(),
                },
            )
        )
        source_rows = []
        for item in diff:
            new_item = item.get("new")
            if not new_item:
                continue
            proof = new_item["proof"]
            source_row = db.scalar(
                select(Source).filter_by(
                    owner=user,
                    task=p.task,
                    fingerprint=proof["source"],
                )
            )
            if source_row is None:
                source_row = Source(
                    id=uuid4().hex,
                    owner=user,
                    task=p.task,
                    version=version,
                    fingerprint=proof["source"],
                    kind=proof["kind"],
                    page=proof.get("page"),
                    published=proof.get("published"),
                )
                db.add(source_row)
            source_rows.append((item, new_item, source_row))
        for item, new_item, source_row in source_rows:
            db.add(
                Clause(
                    id=uuid4().hex,
                    owner=user,
                    task=p.task,
                    version=version,
                    source=source_row.id,
                    field=item["field"],
                    action=item["action"],
                    value=new_item.get("value"),
                    proof=new_item["proof"],
                )
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        prior = replay()
        if prior:
            return prior
        raise conflict
    return {
        "id": p.task,
        "version": version,
        "meta": body["meta"],
        "snapshot": snapshot,
    }


@app.delete("/tasks/{key}")
def remove(key: str, db: DB, user: User):
    owned(db, Task, key, user)
    db.execute(delete(Task).filter_by(id=key, owner=user))
    for model in (Revision, Proposal, Clause, Source, SavedPlan):
        db.execute(delete(model).filter_by(task=key, owner=user))
    for model in (team.Receipt, team.Sheet):
        db.execute(delete(model).filter_by(task=key))
    db.commit()
    return {"deleted": True}


@app.post("/tasks/{key}/sheet/{version}")
def export_sheet(key: str, version: int, db: DB, user: User):
    task = owned(db, Task, key, user)
    return team.render(db, team.create_sheet(db, task, version), user)


@app.post("/team/import")
def import_sheet(data: team.Invite, db: DB, user: User):
    return team.render(db, team.resolve(db, data), user)


@app.post("/team/receipt")
def receipt(data: team.Reply, db: DB, user: User):
    return team.register(db, data, user)


@app.post("/plan")
def plan(data: Plan, user: User):
    try:
        return preview(data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/tasks/{key}/plans")
def save_plan(key: str, data: PlanSave, db: DB, user: User):
    task = owned(db, Task, key, user)
    if task.version != data.version:
        raise HTTPException(409, "Task version changed")
    result = jsonable_encoder(preview(data.plan))
    item = SavedPlan(
        id=uuid4().hex,
        owner=user,
        task=key,
        version=data.version,
        body={"input": data.plan.model_dump(mode="json"), "preview": result},
    )
    db.add(item)
    db.commit()
    return {"id": item.id, "version": item.version, **item.body}


@app.get("/tasks/{key}/plans")
def plans(key: str, db: DB, user: User):
    owned(db, Task, key, user)
    return [
        {"id": item.id, "version": item.version, **item.body}
        for item in db.scalars(
            select(SavedPlan).filter_by(task=key, owner=user).order_by(SavedPlan.id)
        )
    ]
