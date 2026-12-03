# 术语治理

## 三种状态

| status | 来源 | 是否强制 | 何时用 |
|---|---|---|---|
| `locked` | seed 有译名，或人工补译后手动改 | 是，`audit.py` 报错 | 本案例确定要统一的术语 |
| `proposed` | 缩写、重复短语、无译名的 seed | 否，只报 warning | 待人工决定 |

`proposed` 不是"垃圾"：它是待决策队列。交付前应尽量清空与本案例相关的条目，或者在 `qa-report.json` 里明确保留原因。

## 建立流程

1. `extract_terms.py` 先命中 seed 词表（最可靠），再抽缩写与重复短语。
2. 打开 `glossary.csv`，逐条填 `target`；确定的把 `status` 改成 `locked`。
3. 同一概念有多个中文说法时，选**领域惯例 + 全文一致**的那个，其余写进 `variants`。
4. 回到 `glossary.json` 重跑步骤 3–7。术语表变了，掩码不变（术语不参与掩码），但审计会按新表检查。

## 冲突处理

**同词两译**：以 `occurrences` 高、且在标题/摘要中出现的写法为准；另一个降级为 `proposed`，在 `notes` 记一句"与 T00x 冲突，已统一为 X"。

**缩写与全称**：seed 里分别登记 `transmission electron microscopy → 透射电子显微镜` 与 `TEM → TEM`。中文首次出现写"透射电子显微镜（TEM）"，后文用 TEM。`ACRONYMS` 检查会确认缩写没有丢。

**单复数/词形**：词表只登记原形，匹配用词边界，不自动加 `s`。`samples` 不会命中 `sample`。这是有意的：宁可少锁定，也不要错误地把 `sample` 的规则套到 `samples` 上导致译文被迫插入"样品"。

**大小写**：默认不区分；`case_sensitive: true` 只给缩写和基因/蛋白名这类必须区分大小写的条目。

## 禁用变体

`variants` 是**明确不允许**的译法，例如 `nanoparticle → 纳米颗粒` 的 `variants: ["纳米粒子"]`。放进去之前问一句：这个说法在目标领域是否真的错？如果是可接受的同义表达，不要放 —— 否则审计会制造假阳性，反而让人不信任报告。

## 跨学科扩展

`assets/glossary-seed.json` 覆盖材料、化学、力学与通用论文结构。新学科复制一份，保留 `source/target` 两个字段即可，`id` 由脚本重新编号。不要把个人项目里的私有缩写写进公共 seed。
