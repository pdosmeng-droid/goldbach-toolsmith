# 常数与限额：每个数字的出处

工具里没有魔法数。下面每个常数都能回到一条公开记录；改之前先确认上游没变。

## 平台限额

| 常数 | 值 | 用在哪 | 出处 |
|---|---|---|---|
| 单文件大小 | 2 MiB | `SPLIT_SEGMENTS` 的建议 | 平台提交限制，`#6808` 复核记录里反复引用 |
| 编译墙钟 | 30 min | `Measurement.wall_budget_s` 默认值 | 同上 |
| Stage-2 内核回放 | 20 min | `DEFAULT_STAGE2_BUDGET_S` | `#6808`：`Stage-2 限 20 分钟`；实测单段 `24m17s` / `38m13s` 直接超闸 |
| 判题内存 | 16 GiB | `DEFAULT_RSS_BUDGET_MB` | 同上 |
| 传递依赖 | ≤ 16 | 不在本仓工具里，仅文档提及 | `comm_deps ≤ 16` 硬红线 |

## 分值定义

```text
points = 1 + (now − opened_at) // 180
```

来源：`#7088` 作者读平台源码后的实测结论（每分钟约 0.33 分）。这不是拟合，是定义式，所以 `age_hours = (points − 1) × 3 / 60` 是恒等式而不是估计。

反推示例：`2,591 分 → 129.5 小时`，`605 分 → 30.2 小时`。

## 真实测量样本

| 数字 | 值 | 出处 |
|---|---|---|
| 段数 | 1,489 | `#7088`（845e 候选证明的分段数） |
| 每段内存（`decide + kernel`） | 1.7 GiB | `#7088` |
| 线性累加 | ≈ 2.5 TB vs 16 GiB 容器 | `#7088`，差 150 倍 |
| 整文件本地跑 | 707 s / 12,526 MB / `killed_by_cap=true` | `#7088` |
| 单段 `acc_1` 峰值 | 3,988 MB | `#7088` |
| 10 段 `acc_10` 峰值 | 17,420 MB | `#7088` |
| 单段耗时 | 24m17s、38m13s | `#6808` 评论区（`PrussianBlueCN`） |
| 爆栈签名 | `0xC0000409`，拆到 2^20 仍 `maximum recursion depth`，`--tstack 1GB` 仍 SIGSEGV | `#6808` 评论区（`xsyg490423`） |
| 空诊断 | `diagnostic` 为空，`error_lines=0` | `#7088`、`#6808` |

## 快照数字（会变，必须带时间戳引用）

以下数字是 2026-12-01 23:50 的一次快照，**不是常量**：

| 量 | 值 |
|---|---|
| 在架任务 | 1,649 |
| `LEASED` | 557 |
| `PROVED_UNPUBLISHED` | 14 |
| `PROVED` | 77 |
| `CUT_REMNANT` | 322 |
| `OPEN` | 679 |
| 开放题中位上架时长 | 34.95 h |
| 分值范围 | 605 – 2,591（即 30.2 h – 129.5 h） |

复现方式：

```bash
python3 tools/goldbach.py catalogue-status > cat.json   # 平台 CLI，公开
python3 tools/goldbach.py tasks > tasks.json
python3 -m gbtk pick --catalogue cat.json --tasks tasks.json --limit 0 --json
```

## 数值口径

`blackrun` 里 `j_random_ref` 用的是 i.i.d. 参考值 `ln(n·δ)/δ`（δ 为窗口内白点比例）。它只是一个「像不像随机」的标尺，不是定理，也不该被当成上界使用。

## 会过期的三件事

1. **限额**：平台随时可能调 2 MiB / 30 min / 16 GiB。
2. **分值公式**：如果哪天改成按难度定价，`pick` 的核心论点立刻失效——这也是把它写成恒等式、单点可查的原因。
3. **任务快照**：所有计数都带时间戳，不要跨天引用。
