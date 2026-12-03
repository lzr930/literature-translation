# 异常处理

原则：**能译多少交多少，不能译的写清楚**。不猜、不补、不用原文冒充译文。

| 情况 | 检测方式 | 行为 | 交付标记 |
|---|---|---|---|
| 空文件 / 全是空白 | `intake.py` 返回 2 | 不进入翻译 | `status: failed`，`reason` |
| PDF 无文字层（扫描件） | `pdftotext`/`pypdf` 返回空 | 停止，要求 OCR | `intake-report.json` 记录 `extractor` 与原因 |
| 图片公式 / 图表 | 文本层无 `$…$` | 保留图片位置说明 | 段 `notes` 标 `UNCERTAIN: 公式为图片` |
| 中英混排 | `language: mixed` | 先问翻译方向；默认译英文部分 | `intake-report.warnings` |
| 术语表冲突 | 同一 `source` 两个 `target` | 取 locked + 高频者，另一个降 proposed | `glossary.json` 保留两条 |
| 引用编号无法解析 | `citations()` 为空但原文有 `ref.` | 原样保留，标不确定 | `uncertainty` 条目 |
| 模型返回非 JSONL | `apply_translation.py` 解析失败 | 该批重试一次；仍失败则缺段 | `status: partial` |
| 超出时间/请求预算 | 已译段数 < 总段数 | 先组装 partial，列剩余段号 | `status: partial` |
| 表格跨页断成两块 | `TABLE_SHAPE` 行数异常 | 合并后再译，或在 notes 说明 | 段 `notes` |
| 编码混乱 | `read_text` 回退 GB18030 仍失败 | 用替换字符读出并警告 | `intake-report.warnings` |

## 重试策略

- 单批失败：重试 1 次，prompt 不变。
- 单段占位符错误：只重译该段，附上"占位符必须原样出现"的提醒。
- 连续 2 次失败：停止重试，标 `UNCERTAIN`，把原文与失败原因写进 `notes`，让人接管。
- 网络/服务错误：整批重试，不消耗段落预算；记录在 trace 里。

## 部分交付

`assemble.py` 在缺段时写 `status: partial`，并在 `result.json.stats.missing` 与 `qa.checks[COVERAGE].segments` 里列出段号。交付说明必须包含：

1. 已译段号区间；
2. 未译段号与原因；
3. 哪些结论依赖未译部分（若有）。

这比"看起来完整但漏了一段"有用得多。
