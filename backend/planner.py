from datetime import timedelta
from graphlib import CycleError, TopologicalSorter
from math import ceil

from pydantic import AwareDatetime, BaseModel, Field, model_validator

HALF = timedelta(minutes=30)


class Window(BaseModel):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def check(self):
        if self.start >= self.end or self.end - self.start > timedelta(days=31):
            raise ValueError("单个时段应在 31 天内，结束时间须晚于开始时间")
        return self


class Job(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    minutes: int = Field(gt=0, le=14400)
    after: list[str] = Field(default_factory=list, max_length=50)


class Plan(BaseModel):
    deadline: AwareDatetime
    free: list[Window] = Field(min_length=1, max_length=50)
    locked: list[Window] = Field(default_factory=list, max_length=50)
    jobs: list[Job] = Field(min_length=1, max_length=50)


def preview(plan: Plan):
    deps = {j.name: set(j.after) for j in plan.jobs}
    if (
        len(deps) != len(plan.jobs)
        or "提交缓冲" in deps
        or any(d - deps.keys() for d in deps.values())
    ):
        raise ValueError("工作名称重复、使用保留名称或前置工作不存在")
    try:
        order = list(TopologicalSorter(deps).static_order())
    except CycleError as exc:
        raise ValueError("存在循环依赖，请核对前置工作") from exc
    sizes = {j.name: ceil(j.minutes / 30) for j in plan.jobs}
    sizes["提交缓冲"] = 1
    deps["提交缓冲"] = set(order)
    # Backward pass gives the latest start along the longest dependent chain.
    latest = {}
    for key in reversed(order + ["提交缓冲"]):
        latest[key] = (
            min((latest[x] for x in latest if key in deps[x]), default=plan.deadline)
            - sizes[key] * HALF
        )
    slots = set()
    for w in plan.free:
        t = w.start.replace(minute=w.start.minute // 30 * 30, second=0, microsecond=0)
        if t < w.start:
            t += HALF
        while t + HALF <= min(w.end, plan.deadline):
            if not any(t < lock.end and lock.start < t + HALF for lock in plan.locked):
                slots.add(t)
            t += HALF
    missing = max(0, sum(sizes.values()) - len(slots)) * 30
    summary = {
        "available": len(slots) * 30,
        "required": sum(sizes.values()) * 30,
        "locked": [
            {"start": w.start, "end": w.end, "name": "锁定时段", "locked": True}
            for w in plan.locked
        ],
    }
    blocks = []
    finish = {}
    while len(finish) < len(sizes):
        key = min(
            (k for k in sizes if k not in finish and deps[k] <= finish.keys()),
            key=latest.get,
        )
        earliest = max((finish[k] for k in deps[key]), default=None)
        for t in sorted(slots):
            if earliest and t < earliest:
                continue
            span = {t + i * HALF for i in range(sizes[key])}
            if span <= slots:
                slots -= span
                finish[key] = t + sizes[key] * HALF
                blocks.append({"name": key, "start": t, "end": finish[key]})
                break
        else:
            return {
                **summary,
                "ok": False,
                "missing": missing,
                "blocks": blocks,
                "message": f"当前策略未排出「{key}」，需要连续 {sizes[key] * 30} 分钟"
                + (f"，至少缺 {missing} 分钟" if missing else "，请调整连续时段"),
            }
    return {
        **summary,
        "ok": True,
        "missing": 0,
        "blocks": sorted(blocks, key=lambda b: b["start"]),
        "message": f"已预留 30 分钟提交缓冲，剩余 {len(slots) * 30} 分钟",
    }
