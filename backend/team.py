"""A revocable, version-specific invitation. No evidence, private schedule or identity in exports."""

import hashlib
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Index, Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import mapped_column

from .clauses import ITEMS, PARENTS
from .storage import Base, Proposal, Task

ROLES = {
    "代码维护人": (
        "源代码",
        "数据集",
        "README",
        "代码仓",
        "代码库链接",
        "代码分析",
        "运行程序",
    ),
    "演示负责人": ("视频", "演示文稿", "音频", "配器工程", "成片", "RAW原片"),
}


# Only export known public labels and normalized constraints. Never include free-form
# model names, filenames, evidence or the original notice in a shared sheet.
ROLES["报告整理人"] = tuple(sorted(ITEMS.keys() - set().union(*ROLES.values()))) + (
    "文件组合",
    "幅面",
    "提交格式",
    "提交形式",
    "提交入口",
    "题目套数",
    "单套次数上限",
    "发言时长",
    "提交人",
    "反思字数下限",
    "反思字数上限",
    "文字字数下限",
    "文字字数上限",
)


class Sheet(Base):
    __tablename__ = "sheets"
    __table_args__ = (UniqueConstraint("task", "version"),)
    id = mapped_column(String(32), primary_key=True)
    task = mapped_column(String(32), nullable=False)
    version = mapped_column(Integer, nullable=False)
    body = mapped_column(JSON, nullable=False)


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (
        UniqueConstraint("sheet", "role"),
        Index("ix_receipts_member", "member"),
        Index("ix_receipts_task", "task"),
    )
    id = mapped_column(String(32), primary_key=True)
    task = mapped_column(String(32), nullable=False)
    sheet = mapped_column(String(32), nullable=False)
    role = mapped_column(String(32), nullable=False)
    member = mapped_column(String(64), nullable=False)
    body = mapped_column(JSON, nullable=False)


class Invite(BaseModel):
    code: str = Field(pattern="^[a-f0-9]{32}$")
    version: int = Field(gt=0)
    fingerprint: str = Field(pattern="^[a-f0-9]{16}$")


class Reply(Invite):
    role: Literal["报告整理人", "代码维护人", "演示负责人"]
    status: Literal["已确认", "有疑问"]
    feedback: str = Field(default="", max_length=120)


def create_sheet(db, task, version):
    if task.version != version:
        raise HTTPException(409, "任务已更新，请刷新清单")
    query = select(Sheet).filter_by(task=task.id, version=version)
    sheet = db.scalar(query)
    if sheet:
        return sheet
    sheet = Sheet(
        id=uuid4().hex, task=task.id, version=version, body=confirmed_content(task)
    )
    db.add(sheet)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        sheet = db.scalar(query)
        if not sheet:
            raise
    return sheet


def confirmed_content(task):
    values = {k: v["value"] for k, v in task.snapshot.items()}
    # Custom assignment areas may contain names. Share only public destinations.
    if values.get("提交入口") not in {
        "地图作业区",
        "教学平台",
        "课程平台",
        "学习平台",
        "学员空间",
    }:
        values.pop("提交入口", None)
    roles = {}
    for name, fields in ROLES.items():
        children = [k for k, parent in PARENTS.items() if parent in fields]
        entries = [f"{k} {values[k]}" for k in (*fields, *children) if k in values]
        if entries:
            roles[name] = " · ".join(entries)
    if not roles:
        roles["报告整理人"] = "核对截止时间与提交要求"
    return {
        "number": task.id[:8].upper(),
        "deadline": values.get("截止时间", "待补充"),
        "roles": roles,
    }


def shared_content(db, task):
    # Check on every export/import, even when a sheet predates the notice.
    body = confirmed_content(task)
    prior = task.snapshot.get("截止时间")
    if not prior:
        return body
    pending = db.scalars(
        select(Proposal.body["pending_extension"]).filter_by(
            owner=task.owner, task=task.id, state="pending"
        )
    )
    days = sorted(
        {
            item["date"]
            for item in pending
            if item and item["prior_source"] == prior["proof"]["source"]
        }
    )
    if days:
        date = "、".join(days) if len(days) <= 2 else "多个候选日期"
        warning = f"延期至 {date}，具体截止时刻待核实"
        body["deadline_warning"] = warning
        body["last_confirmed_deadline"] = body["deadline"]
        body["deadline"] = f"{warning}。上次确认值 {body['deadline']}"
    return body


def fingerprint(sheet, content):
    return hashlib.sha256(
        (
            sheet.id
            + str(sheet.version)
            + str(sorted(content["roles"].items()))
            + content["deadline"]
        ).encode()
    ).hexdigest()[:16]


def resolve(db, invite):
    sheet = db.get(Sheet, invite.code)
    if not sheet:
        raise HTTPException(404, "核对单已失效或不在当前服务")
    task = db.scalar(select(Task).filter_by(id=sheet.task).with_for_update())
    if not task or task.version != sheet.version or invite.version != sheet.version:
        raise HTTPException(409, "旧版核对单或回执不可沿用，请获取最新版本")
    content = shared_content(db, task)
    if fingerprint(sheet, content) != invite.fingerprint:
        hint = content.get("deadline_warning", "核对单内容标识已变化")
        raise HTTPException(409, f"{hint}，请向负责人获取最新核对单")
    return sheet


def render(db, sheet, user):
    task = db.get(Task, sheet.task)
    if not task or task.version != sheet.version:
        raise HTTPException(409, "版本已变化，请重新生成核对单")
    content = shared_content(db, task)
    current = fingerprint(sheet, content)
    owner = task.owner == user
    receipts = {}
    for r in db.scalars(select(Receipt).filter_by(sheet=sheet.id)):
        if r.body.get("content_id", fingerprint(sheet, sheet.body)) != current:
            continue
        mine = r.member == user
        receipts[r.role] = {"mine": mine, "status": r.body["status"]}
        if owner or mine:
            receipts[r.role].update({k: r.body[k] for k in ("feedback", "time")})
    return {
        **content,
        "version": sheet.version,
        "code": sheet.id,
        "owner": owner,
        "fingerprint": current,
        "receipts": receipts,
    }


def register(db, reply, user):
    sheet = resolve(db, reply)
    if reply.role not in confirmed_content(db.get(Task, sheet.task))["roles"]:
        raise HTTPException(422, "当前清单没有这项分工")
    if reply.status == "有疑问" and not reply.feedback.strip():
        raise HTTPException(422, "请填写需要核实的内容")
    row = db.scalar(select(Receipt).filter_by(sheet=sheet.id, role=reply.role))
    if row and row.member != user:
        raise HTTPException(409, "该角色已有其他组员登记")
    if not row:
        row = Receipt(
            id=uuid4().hex,
            task=sheet.task,
            sheet=sheet.id,
            role=reply.role,
            member=user,
        )
        db.add(row)
    row.body = {
        "content_id": reply.fingerprint,
        "status": reply.status,
        "feedback": reply.feedback.strip(),
        "time": datetime.now(UTC).isoformat(),
    }
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "角色已被登记，请刷新核对单") from None
    return render(db, sheet, user)
