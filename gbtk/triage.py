"""失败分诊：把一条失败回执判成「下一步只做一件事」。

为什么需要它：平台上 845e / 232952 那批交付文件，有三种互不相干的死法，
回执却完全一样（``state: error``、``diagnostic`` 为空、没有任何区别信息）：

===========  ==========================================  ==================
死法          表现                                        加内存能救吗
===========  ==========================================  ==================
内存          段数线性累加到 16 GiB 被内核 kill          能，但可能超预算
时间          Stage-2 单段就超过 20 分钟                  不能，只能拆段
栈            单个 2^20 段内部递归爆栈                     不能，只能改段宽
===========  ==========================================  ==================

第三种最关键：它和段数无关，把外层拆得再细也没用。所以分诊必须先判栈，
再判时间，最后才判内存——顺序反了，会给出「加机器」这种完全无效的建议。
"""
from __future__ import annotations

from dataclasses import dataclass

from .record import Record, parse_stderr_signal

#: 平台公开限额，来源见 docs/LIMITS.md。改这里之前先确认上游没变。
DEFAULT_RSS_BUDGET_MB = 16 * 1024
DEFAULT_WALL_BUDGET_S = 30 * 60
#: Stage-2（单段内核回放）单独一道 20 分钟闸，比整体 30 分钟更早触发。
DEFAULT_STAGE2_BUDGET_S = 20 * 60

STACK_MARKERS = ("STACK OVERFLOW", "MAXIMUM RECURSION", "RECURSION DEPTH", "STACK_SPACE")


@dataclass
class Measurement:
    """失败现场的量。不知道的字段留 None，不要填 0。"""

    stage: str = "unknown"          # stage1 / stage2 / local / judge / unknown
    segments: int | None = None     # 交付文件被切成几段
    seconds_per_segment: float | None = None
    rss_per_segment_mb: float | None = None
    diagnostic_lines: int | None = None
    stderr_tail: str = ""
    wall_budget_s: float = DEFAULT_WALL_BUDGET_S
    rss_budget_mb: float = DEFAULT_RSS_BUDGET_MB

    def wall_budget(self) -> float:
        """Stage-2 用 20 分钟闸，其它阶段用整体 30 分钟闸。"""
        if self.stage.lower() in ("stage2", "stage-2", "kernel"):
            return DEFAULT_STAGE2_BUDGET_S
        return self.wall_budget_s


def _action(action: str, reason: str, evidence: list[str], next_step: str) -> dict:
    return {"action": action, "reason": reason, "evidence": evidence, "next": next_step}


def triage(record: Record, m: Measurement) -> dict:
    """返回 ``{action, reason, evidence, next}``；一次只给一个下一步。"""
    signal = parse_stderr_signal(record.exit)
    blob = f"{record.exit} {m.stderr_tail}".upper()
    # Windows 下栈缓冲溢出被记为 0xC0000409（STATUS_STACK_BUFFER_OVERRUN），
    # 它和 SIGSEGV 是同一类事件，必须进同一条分支。
    stack_signal = signal in ("SIGSEGV", "SIGBUS") or signal.startswith("0XC000040")

    # 1. 栈：与段数无关，先判。判错会把「拆段」当成万能药。
    if stack_signal or any(mark in blob for mark in STACK_MARKERS):
        width = ""
        if m.stderr_tail:
            width = "（stderr 已出现栈/递归字样）"
        return _action(
            "HALVE_SEGMENT",
            "单个段内部崩在栈上，不是段数累加问题" + width,
            [
                f"exit={record.exit} → signal={signal or '未识别'}",
                f"segments={m.segments} 与是否爆栈无关：2^20 单段即可复现",
                "实测记录：拆到单步 2^20 段仍报 maximum recursion depth，--tstack 1GB 仍 SIGSEGV",
            ],
            "把段宽减半（segments ×2，每段变量数 −1），先只跑一个段确认能过；不要加内存、不要拆外层批次。",
        )

    # 2. 干净退出：没有失败可诊。
    if record.termination == "normal" and record.exit.strip() in ("0", ""):
        return _action(
            "REPORT",
            "这次是正常退出，不是失败样本",
            [f"termination=normal, exit={record.exit or '0'}"],
            "把耗时与峰值 RSS 记进表，继续下一段。",
        )

    # 3. 单段就超时：拆段无用，方案本身不成立。
    budget = m.wall_budget()
    if m.seconds_per_segment is not None and m.seconds_per_segment >= budget:
        return _action(
            "STOP_SAME_PLAN",
            f"单段 {m.seconds_per_segment:.0f}s 已经吃满 {budget:.0f}s 闸，拆段不会变快",
            [
                f"seconds_per_segment={m.seconds_per_segment:.0f}s ≥ budget={budget:.0f}s",
                f"stage={m.stage}",
                "实测记录：单段 24m17s / 38m13s，Stage-2 闸 20 分钟",
            ],
            "换方案：降段内工作量（更小的段宽或更弱的每段命题），而不是增加段数。",
        )

    # 4. 总量超时：段可以拆，时间线性叠加。
    if m.segments is not None and m.seconds_per_segment is not None:
        total = m.segments * m.seconds_per_segment
        if total > m.wall_budget_s:
            return _action(
                "SPLIT_SEGMENTS",
                f"线性外推总耗时 {total/60:.0f} 分钟，超过整体 {m.wall_budget_s/60:.0f} 分钟闸",
                [
                    f"segments={m.segments} × {m.seconds_per_segment:.0f}s = {total/60:.0f} min",
                    f"budget={m.wall_budget_s/60:.0f} min",
                ],
                "把交付文件拆成多个 ≤2 MiB、各自能独立编译的段，让每段单独过闸；不要试图一次跑完。",
            )

    # 5. 内存：只有能证明增量线性时才外推，否则只能先测一段。
    if m.rss_per_segment_mb is not None and m.segments is not None:
        projected = m.rss_per_segment_mb * m.segments
        if projected > m.rss_budget_mb:
            return _action(
                "REDUCE_BATCH",
                f"按每段 {m.rss_per_segment_mb:.0f} MB 线性外推需 {projected/1024:.1f} GiB，超过 {m.rss_budget_mb/1024:.0f} GiB",
                [
                    f"rss_per_segment_mb={m.rss_per_segment_mb:.0f} × segments={m.segments} = {projected/1024:.1f} GiB",
                    "实测记录：acc_1 峰值 3,988 MB；acc_10 峰值 17,420 MB（10 段近线性）",
                ],
                "减少单次提交覆盖的段数（batch 降到 8 段以内），并实测 rss(1)/rss(2) 确认外推成立；不成立就退回 MEASURE_ONE。",
            )

    # 6. 空诊断 + 来源未知：没有信息，只能先补一次测量。
    if (m.diagnostic_lines in (0, None)) and record.termination in ("judge", "unknown"):
        return _action(
            "MEASURE_ONE",
            "回执里没有任何 Lean 诊断，无法区分「证错」与「机器不够」",
            [
                f"diagnostic_lines={m.diagnostic_lines}",
                f"termination={record.termination}",
                "进程被内核 kill 时不会产生 Lean 错误，所以空 diagnostic 对两种死法都没有区分力",
            ],
            "只跑一个段，串行、本地、记录耗时与峰值 RSS 三件套；拿到数再回来分诊。",
        )

    # 7. 有诊断：这是证明本身的问题。
    return _action(
        "FIX_PROOF",
        "有 Lean 诊断且不像资源问题，应视为证明/类型错误",
        [f"exit={record.exit}", f"diagnostic_lines={m.diagnostic_lines}"],
        "按首条诊断修类型或补引理；不要调机器参数。",
    )
