# goldbach-toolsmith

给哥德巴赫形式化平台（[`goldbach-proofs`](https://github.com/CGandGameEngineLearner/goldbach-proofs)）用的三个小工具。

不是定理，不是估计，不是看板。每个工具只做一件事：**把一个具体的、每天都会遇到的判断，从事后拍脑袋变成一条可复跑的命令。**

| 工具 | 回答的问题 | 改变的动作 |
|---|---|---|
| `gbtk triage` | 回执是空的，我该改代码还是改机器？ | 失败后的下一步 |
| `gbtk pick` | 1,600 条任务，哪些真能碰？ | 选题顺序 |
| `gbtk blackrun` | 想保证窗口里有筛后候选，窗口要多长？ | 窗口/段宽的估计 |

三条命令，零配置。纯标准库 + `numpy`（只有第三个要）。

```bash
git clone https://github.com/pdosmeng-droid/goldbach-toolsmith
cd goldbach-toolsmith

python3 -m gbtk triage --record fixtures/record_acc1.txt --stage stage2 \
    --segments 1489 --seconds-per-segment 707 --rss-per-segment-mb 3988 --diagnostic-lines 0

# 先用离线夹具跑通（10 条，覆盖全部五种分类）
python3 -m gbtk pick --catalogue fixtures/catalogue_demo.json \
    --tasks fixtures/tasks_demo.json --class ALL

python3 -m gbtk blackrun --y 100000 --start 200000 --stop 20000000 --count 24
```

---

## 一、`triage`：三种死法，一张病历

平台上 845e / 232952 那批交付文件有三种互不相干的死法，回执却完全一样：`state: error`、`diagnostic` 为空、什么都没说。

| 死法 | 表现 | 加内存能救吗 |
|---|---|---|
| 内存 | 段数线性累加撞到 16 GiB 被内核 kill | 能，但可能超预算 |
| 时间 | Stage-2 单段就超过 20 分钟闸 | 不能，只能换方案 |
| 栈 | 单个 2^20 段内部递归爆栈 | 不能，只能改段宽 |

第三种最关键：**它和段数无关**，把外层拆得再细也没用。所以判序必须是「先栈、再时间、最后内存」。顺序反了，工具会一本正经地建议你「加机器」——而那正是当事人已经试过、并且失败了的动作。

```text
$ gbtk triage --record fixtures/record_acc1.txt --stage stage2 \
    --segments 1489 --seconds-per-segment 707 --rss-per-segment-mb 3988 --diagnostic-lines 0

判定：SPLIT_SEGMENTS
理由：线性外推总耗时 17545 分钟，超过整体 30 分钟闸
依据：
  - segments=1489 × 707s = 17545 min
  - budget=30 min
下一步：把交付文件拆成多个 ≤2 MiB、各自能独立编译的段...
```

七种判定：`HALVE_SEGMENT` / `STOP_SAME_PLAN` / `SPLIT_SEGMENTS` / `REDUCE_BATCH` / `MEASURE_ONE` / `FIX_PROOF` / `REPORT`。每次只给一个下一步，因为同时给三条建议等于没给。

记录本身是六个 `key: value` 行，字段封闭、顺序固定：

```text
commit: 845e3c1d2a4b5c6d7e8f90a1b2c3d4e5f6071829
toolchain: lean 4.36.0 / mathlib fc4f59e
command: cd lean && lake env lean Test845ePrefix.lean
exit: 137 (SIGKILL)
peak_rss_mb: 12526
termination: local_cap
```

`termination` 只允许 `normal` / `local_cap` / `judge` / `unknown` 四种。判不出来就写 `unknown`——这个字段的价值全在它不撒谎。

> 这套格式来自讨论区 [#7234](https://github.com/CGandGameEngineLearner/goldbach-proofs/discussions/7234)。当时提的是「加一个 `terminated_by` 字段」，这里先把记录侧做出来：平台改不改是平台的事，记录可以先统一。

---

## 二、`pick`：分值不是难度，是排队时长

平台的分值定义是

```text
points = 1 + (now − opened_at) // 180
```

也就是**每挂 3 分钟加 1 分**。2,591 分不是「最难」，是「挂了 129.5 小时没人碰」。按分数从高到低选题，等于专挑被所有人跳过的东西。

`pick` 不看分数排序，只做分类。用 2026-12-01 23:50 的快照（1,649 条在架任务）：

| 分类 | 条数 | 含义 |
|---|---:|---|
| `LEASED` | 557 | 有人正在做，别抢 |
| `PROVED_UNPUBLISHED` | 14 | catalogue 已记 proved 但文件没生成，是发布延迟，不是机会 |
| `PROVED` | 77 | 已证且已发布 |
| `CUT_REMNANT` | 322 | exceptions 轨的切分残骸，多数 `cut_inactive` |
| **`OPEN`** | **679** | 未证、未租、未切死 |

**1,649 条里真正能碰的是 679 条，占 41%。** 剩下 59% 不是「难」，是「不在市场上」。这一条就能省掉一次错误的选题。

（这三个数我现场跑出来的，不是估的：`OPEN_MEDIAN_AGE_H=34.95`，即开放题的中位上架时长 35 小时。）

---

## 三、`blackrun`：最坏位置的窗口有多长

对偶数 N 和筛限 y，把 x ∈ [1, N] 涂黑，若 x 或 N−x 被某个 p ≤ y 整除；令

```text
J_y(N) := [y, N−y] 里最长的连续黑段
```

x 是白的 ⟺ x 与 N−x 都不含 ≤ y 的素因子 ⟺ 这一对**过筛后还活着**。所以 J 回答的是一个具体问题：**想在 N 附近保证至少一个候选对，窗口至少要多长。**

白点**总数**和**最长黑段**不能互推——同样多的白点可以聚成一堆，也可以均匀铺开；只有最长黑段读的是最坏位置。这是它和「再算一遍 r(N)」的区别。

首批数据（`data/blackrun_multi_y.csv`，y=30030，36 个 N，N ≤ 5×10⁷）：

| N | J | 白点 | J/√N |
|---:|---:|---:|---:|
| 2.0×10⁶ | 731 | 18,626 | 0.517 |
| 6.4×10⁶ | 441 | 139,656 | 0.174 |
| 2.1×10⁷ | 2,279 | 109,734 | 0.500 |
| 5.0×10⁷ | 2,063 | 316,282 | 0.292 |

两个可以直接读出来的东西：

1. **J 远小于 √N。** 在 5×10⁷ 处 √N = 7,071，而 J ≈ 2,063。任何时候按 √N 估窗口，都会高估三倍以上。
2. **J/√N 随 N 下降，J 本身涨得很慢。** 样本内最大 J 是 2,279：也就是说在这批数据里，任何长度 2,300 的窗口都含有筛后候选对。

一个附带观察，和我原本的预期相反：实测 J 只比同密度的 i.i.d. 预测**略低**——35 个样本的中位比值 0.92，77% 低于 1，范围 0.71–1.04（`j_random_ref` 列）。相邻整数共享小素因子确实带来负相关，但幅度很小。**结论是「短窗口的阻塞和随机几乎同量级」**，所以别指望某种隐藏的相关性把窗口估计救回来；该开多长就开多长。

**它不证明哥德巴赫。** 白点是候选对，不是素数对；从「有候选」到「有素数」正是奇偶性那道坎。这个工具只告诉你窗口要多长才不空手，剩下的仍是原问题。

---

## 四、它不做什么

- 不提交、不认领、不碰租约。三个工具全是只读。
- 不预测「这道题能不能做出来」。没有任何公开数据支持这种预测，做了就是编。
- 不替代 Lean。`triage` 只判下一步动作，不判证明对错；判证明对错要靠编译器。
- 不追平台内部接口。所有输入都来自公开的 `catalogue-status`、任务列表 JSON、以及你自己跑的测量。

## 五、出处

每个阈值都标了来源，见 [`docs/LIMITS.md`](docs/LIMITS.md)。设计取舍见 [`docs/WHY.md`](docs/WHY.md)。

主要事实来源：`#7088`（一夜实测：1,489 段 / 1.7 GB 每段 / 707 s / 12,526 MB / `error_lines=0`）、`#6808`（两次独立复核：`24m17s` 单段、`0xC0000409` 爆栈）、`#7234`（六行记录格式）、`#7249`（弹幕池）。

三个**没做**的方向（反模器、残差压缩、分片见证格式）写在 [`docs/ROADMAP.md`](docs/ROADMAP.md)，附「什么条件下才值得做」。它们的共同障碍是输出无法被独立复核——这条门槛以后也不打算降。

## 六、测试

```bash
python3 -m unittest discover -s tests -t . -v
```

32 条测试，全部离线，不需要 Lean、不需要联网。

## License

MIT。拿走改，不用问。
