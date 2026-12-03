# 输出契约

## result.json

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `schema_version` | string | 是 | 固定 `literature-translation/1.0` |
| `case_id` | string | 是 | 与输入标识一致，缺省取文件名 |
| `skill` | object | 是 | `{name, version}` |
| `status` | enum | 是 | `success` / `partial` / `failed` |
| `target_language` | string | 是 | `zh` 或 `en` |
| `source` | object | 是 | `path/sha256/language/chars/blocks/segments` |
| `stats` | object | 是 | 段数、已译、缺段、字符数、占位符数、术语数、QA 计数 |
| `segments` | array | 是 | 逐段：`id/block_id/type/status/source/target/notes/protected/source_chars/target_chars` |
| `glossary` | object | 是 | 摘要 + 条目（含 status） |
| `qa` | object | 是 | `passed/strict_passed/errors/warnings/checks` |
| `uncertainty` | array | 是 | `[{segment_id, note}]`，来自 `notes` 以 `UNCERTAIN` 开头的段 |
| `change_log` | array | 是 | 每段保留了哪些类别的保护项 |
| `generated_at` | string | 是 | UTC ISO-8601 |
| `generator` | string | 是 | `scripts/assemble.py` |

## status 判定

```
translated == 0                      → failed
missing > 0 或 qa.passed == false    → partial
否则                                  → success
```

`partial` 必须同时满足：有内容可交付、缺段明确列出、QA 错误未清零。把 `partial` 写成 `success` 属于伪造完成度，评审可直接判定无效。

## bilingual.md

每段两栏式排版：

```
## P003 · para

**原文 / Source**

<原文>

**译文 / Target**

<译文>

`preserved:` citation×2, crossref×1, quantity×4
`note:` UNCERTAIN: …
```

段号是锚点，第三方可按 `P003` 回到 `alignment.tsv` 或原文定位。`preserved` 行让审阅者一眼看到这段有多少个不可翻译项被保住。

## alignment.tsv

```
segment_id	type	status	source	target
P001	heading	ok	# Effect of …	# 退火温度…
```

一行一段；字段内制表符替换为空格、换行替换为 `\n`。可直接导入 Excel 或 CAT 工具做逐段校对。

## glossary.json

最终术语表，含 `locked`/`proposed` 与出现位置。它是"译名决策记录"，不是建议清单：交付后若要改译名，应改这份文件并重跑审计，而不是只改译文。

## 最小示例

`examples/demo-case/` 有一组完整输入与期望输出，`examples/minimal-call.md` 给出从零到 `result.json` 的最短命令序列。示例输出明确标注为示例，不是正式案例答案。
