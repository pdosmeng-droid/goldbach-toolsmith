"""领题筛：1,600 条任务里，哪些真的能碰。

平台的分值不是难度，是排队时长：``points = 1 + (now - opened_at) // 180``。
所以 2,591 分不是「最难」，是「挂了 5 天没人碰」。按分数从高到低选题，
等于专挑被所有人跳过的东西——而很多人第一次进平台就是这么选的。

这个模块只做分类，不做推荐排序：把「已证但没发布 / 正被租走 / cut 残骸 /
真开放」分开，让人类自己看剩下的那几十条。
"""
from __future__ import annotations

from dataclasses import dataclass

#: points 每 +1 对应的秒数，见 docs/LIMITS.md（读源码实测）。
SECONDS_PER_POINT = 180

#: 分类结果的固定枚举，顺序即严重程度，用于优先级判断。
CLASSES = (
    "LEASED",              # 有人正在做，别抢
    "PROVED_UNPUBLISHED",  # 已证但文件没生成，是发布延迟，不是机会
    "PROVED",              # 已证且已发布
    "CUT_REMNANT",         # exceptions 轨的切分残骸，多为 cut_inactive
    "OPEN",                # 真正可以试的
)


@dataclass
class Decision:
    task_id: str
    cls: str
    points: int
    age_hours: float
    track: str
    reason: str

    def as_row(self) -> dict:
        return {
            "task_id": self.task_id,
            "class": self.cls,
            "points": self.points,
            "age_hours": round(self.age_hours, 2),
            "track": self.track,
            "reason": self.reason,
        }


def age_hours_from_points(points: int) -> float:
    """由分值反推上架时长（小时）。

    这是恒等式而非估计：``points`` 的定义就是每 3 分钟加 1。
    用它可以把「高难度」的错觉当场拆掉。
    """
    return max(0, points - 1) * SECONDS_PER_POINT / 3600.0


def classify(tasks: list[dict], gaps: list[dict], assignments: dict) -> list[Decision]:
    """把任务列表分类。三个数据源都来自平台公开接口。"""
    gap_index = {g["id"]: g for g in gaps}
    leased = set(assignments)
    out: list[Decision] = []
    for task in tasks:
        tid = task["id"]
        gap = gap_index.get(tid, {})
        proved = bool(gap.get("proved"))
        generated = bool(gap.get("generated"))
        points = int(task.get("points", 1))
        track = task.get("track", "")

        if tid in leased:
            cls, reason = "LEASED", "租约未释放"
        elif proved and not generated:
            cls, reason = "PROVED_UNPUBLISHED", "catalogue 已记 proved，但文件未生成（发布延迟）"
        elif proved and generated:
            cls, reason = "PROVED", "已证且已发布"
        elif track == "exceptions":
            cls, reason = "CUT_REMNANT", "exceptions 轨的切分残骸，多数为 cut_inactive"
        else:
            cls, reason = "OPEN", "未证、未租、未切死"

        out.append(
            Decision(
                task_id=tid,
                cls=cls,
                points=points,
                age_hours=age_hours_from_points(points),
                track=track,
                reason=reason,
            )
        )
    return out


def summarize(decisions: list[Decision]) -> dict:
    """按类别计数，外加 OPEN 的中位上架时长。"""
    counts = {name: 0 for name in CLASSES}
    for d in decisions:
        counts[d.cls] = counts.get(d.cls, 0) + 1
    open_ages = sorted(d.age_hours for d in decisions if d.cls == "OPEN")
    median = 0.0
    if open_ages:
        mid = len(open_ages) // 2
        median = open_ages[mid] if len(open_ages) % 2 else (open_ages[mid - 1] + open_ages[mid]) / 2
    counts["TOTAL"] = len(decisions)
    counts["OPEN_MEDIAN_AGE_H"] = round(median, 2)
    return counts
