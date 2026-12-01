"""黑段尺：测量「多长的窗口一定含有筛后候选对」。

定义（只依赖初等筛，不依赖任何猜想）：

    对偶数 N 和筛限 y，把 x ∈ [1, N] 涂黑，若 x 或 N−x 被某个 p ≤ y 整除。
    J_y(N) := [y, N−y] 里最长的连续黑段长度。

一个 x 是白的，等价于 x 与 N−x 都不含 ≤ y 的素因子——也就是「过筛后仍活着
的一对」。所以 J_y(N) 回答的是一个具体问题：

    想在 N 附近保证至少一个候选对，窗口至少要开多长？

这不是平均界。白点**总数**与**最长黑段**不能互推：同样多的白点可以聚成一堆，
也可以均匀铺开；只有最长黑段读的是最坏位置。

它也不证明哥德巴赫。白点是候选对，不是素数对；从「有候选」到「有素数」
正是筛法过不去的那道坎（奇偶性）。
"""
from __future__ import annotations

import math

try:  # numpy 只在这个工具里需要，其它两个工具纯标准库
    import numpy as np
except ImportError:  # pragma: no cover - 环境缺 numpy 时给出可读提示
    np = None


def _require_numpy() -> None:
    if np is None:  # pragma: no cover
        raise SystemExit("blackrun 需要 numpy：pip install numpy")


def sieve_mask(limit: int, y: int):
    """返回长度 limit+1 的布尔数组，True 表示被 ≤ y 的素数整除（0、1 记 True）。"""
    _require_numpy()
    if y < 2:
        raise ValueError("y 必须 ≥ 2")
    if limit < 2:
        raise ValueError("limit 必须 ≥ 2")
    mask = np.zeros(limit + 1, dtype=bool)
    mask[0:2] = True
    is_prime = np.ones(y + 1, dtype=bool)
    is_prime[0:2] = False
    for i in range(2, int(y**0.5) + 1):
        if is_prime[i]:
            is_prime[i * i :: i] = False
    primes = np.flatnonzero(is_prime)
    for p in primes:
        mask[p::p] = True
    return mask, int(primes.size)


def longest_black_run(mask, n: int, y: int) -> tuple[int, int]:
    """返回 (最长内部黑段 J, 白点数)。窗口为 [y, n−y]，不含两端。"""
    _require_numpy()
    lo, hi = y, n - y
    if hi < lo:
        return 0, 0
    forward = mask[lo : hi + 1]
    mirror = mask[hi : lo - 1 : -1]
    black = forward | mirror
    white = np.flatnonzero(~black)
    if white.size == 0:
        return hi - lo + 1, 0
    gaps = np.diff(white) - 1
    longest = int(gaps.max()) if gaps.size else 0
    # 两端贴边也算黑段：窗口起点前、终点后都是连续黑
    longest = max(longest, int(white[0]), int(black.size - 1 - white[-1]))
    return longest, int(white.size)


def _predicted_run(n: int, white: int) -> float:
    """i.i.d. 参考值：最长黑段 ≈ ln(n·δ)/δ，δ 为白点比例。

    只用来判断实测值是不是「和随机一样」；偏离这个数才说明有结构。
    """
    if white <= 0 or n <= 0:
        return float("nan")
    delta = white / n
    if delta >= 1:
        return 0.0
    return math.log(max(n * delta, 2.0)) / delta


def scan(y: int, samples: list[int]) -> list[dict]:
    """对一组 N 计算 J，按 N 升序返回。"""
    _require_numpy()
    top = max(samples)
    mask, nprimes = sieve_mask(top, y)
    rows: list[dict] = []
    for n in sorted(samples):
        if n % 2:
            n += 1
        if n <= 2 * y:
            continue
        j, white = longest_black_run(mask, n, y)
        rows.append(
            {
                "y": y,
                "n": n,
                "primes": nprimes,
                "black_run": j,
                "white": white,
                "density": round(white / (n - 2 * y + 1), 6) if white else 0.0,
                "j_over_sqrt_n": round(j / math.sqrt(n), 4),
                "j_random_ref": round(_predicted_run(n - 2 * y + 1, white), 1),
            }
        )
    return rows


def geometric_samples(lo: int, hi: int, count: int) -> list[int]:
    """在 [lo, hi] 上取几何间隔的偶数样本，避免只用线性步长漏掉尺度变化。"""
    if count < 2:
        return [lo + (lo % 2)]
    ratio = (hi / lo) ** (1.0 / (count - 1))
    out = []
    for i in range(count):
        n = int(round(lo * ratio**i))
        out.append(n + (n % 2))
    return sorted(set(out))
