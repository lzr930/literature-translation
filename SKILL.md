---
name: literature-translation
description: Translate research papers and academic material into paragraph-aligned bilingual output while locking terminology and protecting numbers, citations, equations and cross-references. Use when the user asks to translate a paper, abstract, methods section, figure caption or full manuscript, asks for 双语对照 / 中英对照 / 文献翻译 / 全文翻译, or complains that a previous translation drifted in terminology, dropped a citation, merged paragraphs or changed a number. Do not use for summarising a paper, answering questions about it, or polishing text that is already in the target language.
---

# 文献翻译：术语锁定 + 占位符保护 + 段落对齐

把一篇真实文献（或明确的章节区间）翻成可复核的双语对照稿。三件事必须同时成立：

1. **术语稳** —— 同一术语在标题、摘要、正文、图注、表格里用同一个译名，术语表是**被执行**的，不是写在提示里的建议。
2. **段落全** —— 每一段有稳定编号，不漏、不重、不错位；译文与原文逐段对齐。
3. **关系准** —— 数字、单位、引用编号、图表指向、公式在翻译前后逐字节一致。

做法不是"让模型更小心"，而是把不可翻译的部分先抽出来变成占位符，翻完再放回去，最后用脚本核对。模型只负责它真正该负责的部分：把可翻译的文字译成中文。

## 何时用 / 何时不用

**用**：翻译摘要、引言、方法、结果、讨论、图注、表格、审稿回复、基金申请书；中英双向；长文分段续译；已有译稿的术语一致性回扫。

**不用**：总结文献、回答文献里的问题、润色已经是中文的稿子、翻译纯代码或纯数据文件。

如果用户只要"大概讲讲这篇讲了什么"，不要触发本 Skill —— 那是阅读任务，不是翻译任务。

## 评测环境入口：`/input` → `/app/work` → `/app/output`

无人值守运行时，材料与落盘位置是固定契约，不要自带案例、不要预制答案：

| 位置 | 用途 |
|---|---|
| `/input/case.json`、`/input/task.md` | 实际输入。`case.json` 里的 `case_id` 与材料路径是真值来源，标签不能代替内容 |
| `/app/work` | 中间产物：切块、术语表、占位符、逐批 JSONL、审计报告 |
| `/app/output` | 交付物：`result.json`、`bilingual.md`、`alignment.tsv`、`glossary.json`、`qa-report.json` |

```bash
# 1) 先读 case.json，拿到 case_id 与材料真实路径（材料可能是 PDF，没有预抽取文本层）
python scripts/intake.py --input /input/<材料文件> --out /app/work --case-id <case_id>
# 2) 之后每步把 --out 指向 /app/work，最后一步 --out 指向 /app/output
```

- `case_id` 一律取输入里的值；输入没有就取材料文件名，不要自造。
- 材料读不出文字（扫描件、图片公式、加密 PDF）：`intake.py` 报 `failed` 并写明原因，不猜内容；此时 `result.json` 的 `status` 记 `partial`/`failed`。
- 预算 64 次模型请求 / 900 秒 / 单次 16384 tokens：先落盘能交付的部分，再逐批补全，不要等全译完才写文件。
- 没有可用模型时，保留切块、占位符、审计与 `missing` 标记，`status` 记 `partial`，并在 `uncertainty` 里列出未译段号。

## 七个步骤

所有命令在 Skill 根目录执行，输出统一落在 `work/` 与 `output/`（评测环境里用 `/app/work`、`/app/output`）。纯标准库，无需安装依赖。

### 1. 切块 — `scripts/intake.py`

```bash
python scripts/intake.py --input case.md --out work --case-id case-01
```

- 读 `.md` / `.txt` / `.pdf`（PDF 需 `pdftotext` 或 `pypdf`；没有文字层会**明确失败**，不伪造）。
- 产出 `work/source.json`（块 + sha256 + 语言）、`work/segments.jsonl`（P001… 逐段）、`work/intake-report.json`（警告）。
- 代码块与独立公式块保留位置但标记 `translatable: false`，保证编号连续。

### 2. 建术语表 — `scripts/extract_terms.py`

```bash
python scripts/extract_terms.py --source work/source.json \
    --glossary assets/glossary-seed.json --out work/glossary.json
```

- 三个来源：`seed`（人工词表，直接 `locked`）、`acronym`（文中缩写）、`phrase`（重复出现的 2–4 词名词短语）。
- `locked` 有译名，`proposed` 等你填。同时生成 `glossary.csv` 供人编辑。
- **必须做的判断**：把 `proposed` 里与本案例相关的条目补上译名并改成 `locked`（编辑 `glossary.json` 的 `status` 与 `target`），否则审计只会给警告，术语一致性没有保证。

### 3. 保护 — `scripts/protect.py`

```bash
python scripts/protect.py --source work/source.json \
    --patterns assets/protected-patterns.json --out work/protected.json
```

把引用 `[1,2]`、图表指向 `Fig. 2a`、数量 `62.3%`、`21.7 m2/g`、公式 `$...$`、DOI/URL 替换成 `⟦S01⟧` 这类占位符。翻译模型看到的文本里**没有这些字符**，也就改不动它们。

### 4. 逐批翻译 — `scripts/render_prompt.py` + 模型

```bash
python scripts/render_prompt.py --protected work/protected.json \
    --glossary work/glossary.json --segments all --out work/prompts
```

每个 prompt 含：本批命中的 locked 术语、前一段末尾的衔接上下文、风格规则、输出 JSONL 形状。然后：

- 按批把 prompt 交给模型，要求**只输出 JSONL**：`{"id": "P001", "target": "...", "notes": ""}`。
- 把各批结果按行合并成 `work/translations.jsonl`。
- 模型返回的解释性文字、markdown 代码围栏都要剥掉，只留 JSON 行。
- 中文目标时，`target` 里保留 `⟦Sxx⟧` 原样，不要翻译、不要重排、不要补空格。

**批大小**：默认 6000 字符/批。900 秒预算下，一篇 8000 词论文约 8–12 批，留出重试余量；不要一次把全文塞进一个请求。

### 5. 回填 — `scripts/apply_translation.py`

```bash
python scripts/apply_translation.py --protected work/protected.json \
    --translations work/translations.jsonl --out work/applied.json
```

占位符换回原文，逐段记录 `missing / duplicated / unknown`。缺译的段落标 `status: missing`，**不会**用原文冒充译文。

### 6. 审计 — `scripts/audit.py`

```bash
python scripts/audit.py --source work/source.json --applied work/applied.json \
    --glossary work/glossary.json --out work/qa-report.json
```

错误（必须修）：

| 检查 | 含义 |
|---|---|
| `COVERAGE` | 有段落没译 |
| `ORDER` | 段号不连续/乱序 |
| `PLACEHOLDER` | 占位符丢失、重复、凭空出现 |
| `NUMBERS` | 数字多重集变了（增、删、改） |
| `CITATIONS` | 引用标记对不上 |
| `CROSSREFS` | 图/表/节编号对不上 |
| `TABLE_SHAPE` | 表格行列数变了 |
| `UNTRANSLATED` | 目标语言里仍是原文 |
| `GLOSSARY_LOCKED` | locked 术语没按译名译，或用了禁用变体 |

警告（人工判断）：`LENGTH_RATIO`、`SENTENCE_PARITY`、`ACRONYMS`、`GLOSSARY_PROPOSED`。

修法：只重译失败段落，把新的 JSONL 行合并回 `translations.jsonl` 再跑 5–6，不要整篇重来。

### 7. 组装 — `scripts/assemble.py`

```bash
python scripts/assemble.py --source work/source.json --applied work/applied.json \
    --glossary work/glossary.json --qa work/qa-report.json --out output
```

产出：

- `output/result.json` —— 机器契约：`case_id`、`status`（success/partial/failed）、逐段原文/译文、术语表、QA、不确定项、修改记录。
- `output/bilingual.md` —— 人读的双语对照，每段带 `P00x` 编号与保护项统计。
- `output/alignment.tsv` —— 段落级映射，方便 CAT 工具或表格复核。
- `output/glossary.json`、`output/qa-report.json` —— 决策与审计留痕。

## 输出契约（result.json）

```json
{
  "schema_version": "literature-translation/1.0",
  "case_id": "case-01",
  "status": "success",
  "target_language": "zh",
  "segments": [{"id": "P001", "type": "para", "source": "...", "target": "...",
                "protected": {"citation": 2, "quantity": 3}, "notes": ""}],
  "glossary": {"locked": 74, "entries": []},
  "qa": {"passed": true, "errors": 0, "warnings": 1, "checks": []},
  "uncertainty": [{"segment_id": "P007", "note": "UNCERTAIN: ..."}],
  "change_log": [{"segment_id": "P001", "preserved": {"citation": 2}}]
}
```

`status` 的三档：全部译完且无错误 = `success`；有缺段或有错误 = `partial`；一段都没译 = `failed`。**不允许**把 partial 写成 success。

## 术语表格式

```json
{"entries": [
  {"id": "T001", "source": "specific surface area", "target": "比表面积",
   "status": "locked", "case_sensitive": false, "variants": ["比表面"],
   "occurrences": 3, "segments": ["P003", "P005"]}
]}
```

- `locked` 才会被强制；`proposed` 只统计。
- `variants` 是**禁用译法**，出现即报错。不要把可接受的同义词放进去。
- 领域词表在 `assets/glossary-seed.json`，按学科增补；不要改 `id` 的编号规则。

## 异常处理

| 情况 | 行为 |
|---|---|
| PDF 无文字层 / 扫描件 | `intake.py` 返回 failed 并说明原因，要求 OCR；不猜内容 |
| 公式、表格是图片 | 在 `intake-report.json` 标注；译文中保留图片占位说明，不重造公式 |
| 表格跨页断开 | 按块处理，行列数由 `TABLE_SHAPE` 校验；断行处在 `notes` 标注 |
| 中英混排原文 | `language: mixed` 警告；先确认翻译方向再继续 |
| 术语表内部冲突（同词两译） | 以 `locked` 且 `occurrences` 高者为准，另一个降为 `proposed` 并在报告里列出 |
| 引用/编号无法解析 | 保持原样，不重新编号；记入 `uncertainty` |
| 超长文超出预算 | 先交付已译部分的 `partial` 结果，明确剩余段号；不要静默截断 |
| 模型返回非 JSONL | 丢弃该批重试一次；仍失败则记 `failed` 段，不用自由文本填充 |

## 自检

```bash
python scripts/selfcheck.py
```

57 项：两个完整案例的端到端、确定性、占位符/数字/术语/表格/缺段的负例、编码回退、空输入，
以及结果可移植性（`source.path` 不得是本机绝对路径）与字符统计。全部 `ok` 才算这套包可用。

## 边界

- 只做翻译，不做文献解读、不做事实核查、不补原文没有的内容。
- 不保证文学性；保证的是术语、结构、数字、引用与原文一致。
- 中文译名以 `glossary.json` 为准；词表没覆盖的领域术语由译者判断并记入 `notes`。
- 扫描件、加密 PDF、图片公式需要外部 OCR/解析器，本 Skill 不内置模型。

版本 1.0.0。改动见 `CHANGELOG.md`。
