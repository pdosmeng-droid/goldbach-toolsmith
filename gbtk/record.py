"""六行失败记录：一个能被机器读、能被人抄的失败回执。

平台把三种完全不同的死法（内存、时间、栈）压成同一个 ``state: error``，
于是「证明写错了」和「机器没跑完」在回执上长得一模一样。这个模块只做一件事：
把一次失败固化成六个稳定的 ``key: value`` 行，让下一个人不用重跑就能判断
该怪证明还是该怪机器。

字段是封闭的。同义词、自由发挥、把解释塞进值里，都会让下游脚本失效。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from typing import Any

#: 六个字段，顺序即渲染顺序。改这个元组等于改协议，必须同步 fixtures 与文档。
FIELDS: tuple[str, ...] = (
    "commit",
    "toolchain",
    "command",
    "exit",
    "peak_rss_mb",
    "termination",
)

#: 终止来源。只有这四种；判不出来就写 unknown，不要猜。
TERMINATIONS: tuple[str, ...] = ("normal", "local_cap", "judge", "unknown")

#: 这些值视为「没填」，校验时报缺失。
_BLANK = ("", "-", "?", "n/a", "none", "null", "unknown_pending")


@dataclass
class Record:
    """一次可复跑的失败（或成功）回执。"""

    commit: str
    toolchain: str
    command: str
    exit: str
    peak_rss_mb: str
    termination: str

    def validate(self) -> list[str]:
        """返回问题列表；空列表表示这条记录可以被别人照着复跑。"""
        problems: list[str] = []
        data = asdict(self)
        for key in FIELDS:
            value = str(data.get(key, "")).strip()
            if value.lower() in _BLANK:
                problems.append(f"{key}: 缺失")
        if str(self.termination).strip() not in TERMINATIONS:
            problems.append(
                f"termination: {self.termination!r} 不在 {TERMINATIONS} 里"
            )
        rss = str(self.peak_rss_mb).strip().lower().replace("_", "")
        if rss not in _BLANK and not rss.replace(".", "", 1).isdigit():
            problems.append(f"peak_rss_mb: {self.peak_rss_mb!r} 不是纯数字（单位固定 MB）")
        return problems

    def render(self) -> str:
        """渲染成六行文本，可直接贴进 issue / 讨论区。"""
        data = asdict(self)
        return "\n".join(f"{key}: {str(data[key]).strip()}" for key in FIELDS)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_text(cls, text: str) -> "Record":
        """解析六行文本。键名大小写不敏感，多余行忽略，缺字段留空。"""
        found: dict[str, str] = {}
        for raw in text.splitlines():
            line = raw.strip()
            if not line or ":" not in line:
                continue
            key, _, value = line.partition(":")
            key = key.strip().lower()
            if key in FIELDS and key not in found:
                found[key] = value.strip()
        return cls(**{key: found.get(key, "") for key in FIELDS})


def parse_stderr_signal(text: str) -> str:
    """从退出串里抽出信号名，抽不出就返回空串。

    ``exit`` 字段允许三种写法：``137``、``137 (SIGKILL)``、``0xC0000409``。
    这里只负责归一化，不负责判断含义。
    """
    upper = text.upper()
    for name in ("SIGKILL", "SIGSEGV", "SIGABRT", "SIGTERM", "SIGBUS"):
        if name in upper:
            return name
    stripped = upper.split()[0] if upper.split() else ""
    if stripped.startswith("0XC"):
        return stripped
    if stripped.isdigit():
        code = int(stripped)
        # 128+n 是 shell 对「被信号 n 杀死」的记法
        return {137: "SIGKILL", 139: "SIGSEGV", 134: "SIGABRT", 143: "SIGTERM"}.get(code, "")
    return ""


def load(path: str) -> Record:
    """从 JSON 或六行文本文件读一条记录。"""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if text.lstrip().startswith("{"):
        return Record(**{k: str(v) for k, v in json.loads(text).items() if k in FIELDS})
    return Record.from_text(text)
