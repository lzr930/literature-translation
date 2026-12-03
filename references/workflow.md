# 工作流与预算

## 数据流

```
case.md
  │ intake.py
  ├─ source.json        块、sha256、语言、警告
  └─ segments.jsonl     P001…（仅可翻译块）
        │ extract_terms.py
        ├─ glossary.json / glossary.csv
        │ protect.py
        ├─ protected.json   masked + spans
        │ render_prompt.py
        ├─ prompts/P001-P00n.md
        │ （模型逐批翻译）
        ├─ translations.jsonl
        │ apply_translation.py
        ├─ applied.json
        │ audit.py
        ├─ qa-report.json
        │ assemble.py
        └─ output/{result.json,bilingual.md,alignment.csv,glossary.json,qa-report.json}
```

每一步的产物都是纯 JSON/JSONL，可以单独检查、单独重跑。除了第 4 步，全流程不依赖模型。

## 批次策略

- 默认 `--max-chars 6000`。这是**掩码后**字符数，中文译文通常比原文短，实际输出 token 更少。
- 一批内保留 locked 术语子集；跨批的术语靠全局 `glossary.json` 保证，不靠上下文记忆。
- 每批带上一段末尾 160 字符作为衔接，解决跨段指代；不要带整篇前文（浪费预算且引入漂移）。
- 长文按章节边界切批：`--segments P001-P020`，让批边界尽量落在标题上。

## 预算（平台 64 请求 / 900 秒）

| 文档规模 | 建议批次 | 备注 |
|---|---|---|
| 摘要 + 图注（<1500 字） | 1 | 单批完成 |
| 方法/结果一节（3000–6000 字） | 2–4 | 按小节切 |
| 全文（8000–12000 词） | 8–12 | 留 2 次重试 |

超预算时的优先级：**先交付已译段落的 partial 结果**（`assemble.py` 会写 `status: partial` 并列出缺段），再继续补译。绝不静默截断，也不用摘要冒充全文。

## 重跑与续译

1. `translations.jsonl` 是唯一的译文真相源，按 `id` 追加/覆盖。
2. 只重译失败段：从 `qa-report.json` 取 `segments` 列表，`--segments P003,P007` 重新渲染 prompt。
3. 合并新行时保持一行一个 JSON、UTF-8、无 BOM；重复 id 会被 `apply_translation.py` 记为 duplicate（后者覆盖前者，但会警告）。
4. 重跑 5→6→7，不要重跑 1–3：切块与掩码是确定性的，重跑只会白花时间。

## 确定性

- `intake.py`、`protect.py`、`audit.py`、`assemble.py` 对同一输入产生同样输出（除 `result.json.generated_at`）。
- 审计报告里的统计值可以逐条复算：数字多重集、引用列表、占位符计数都在中间文件里。
- `selfcheck.py` 里有一条 `protection is deterministic`，就是防止有人改正则后悄悄改变切分。
