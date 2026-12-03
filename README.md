# literature-translation

面向科研文献的翻译 Skill：**术语锁定 + 不可译内容占位符保护 + 段落级双语对齐 + 确定性审计**。

它不靠"让模型更小心"，而是把模型不该碰的东西先抽走：

1. **切块**给每段一个稳定编号 `P001…`，代码块与独立公式保留位置但不翻译。
2. **术语表**从原文抽取并区分 `locked` / `proposed`，`locked` 的译名会被写成断言，不通过就报错。
3. **占位符**替换引用、图表指向、数量单位、行内公式、DOI/URL —— 模型看不到这些字符，也就改不动。
4. **回填**后逐段核对占位符是否原样回来，并比对数字多重集、引用、图表编号、表格形状。
5. **组装**成 `result.json` + `bilingual.md` + `alignment.csv`，每段都能指回原文。

## 1. 目录结构

```
SKILL.md                          # 入口：触发条件、7 步流程、result.json 契约、异常处理
CHANGELOG.md                      # 版本变更
README.md                         # 本文件
GITHUB_URL.txt                    # 公开仓库地址
TRACE.md                          # trace 的读法与 cost_usd 为何留空
Dockerfile                        # 容器内复跑：CMD ["python3", "src/reproduce.py"]
requirements.txt                  # 空依赖（只写可选 PDF 提取器的说明）

references/
  workflow.md                     # 完整流程、批大小估算、失败重试、并行与预算
  terminology-governance.md       # 术语抽取、锁定、双语映射、冲突处置、词表维护
  segmentation-and-alignment.md   # 切块规则、跨页跨栏、段号约定、对齐格式
  protected-spans.md              # 保护项分类、占位符命名、恢复与校验
  qa-checks.md                    # 9 类硬错误 + 4 类警告的判定口径
  output-contract.md              # result.json 逐字段说明与状态三档
  failure-handling.md             # 扫描件、公式图片、混排、残缺原文的处置

scripts/
  translib.py                     # 共享原语：切块、占位符、数字/引用抽取、编码回退
  intake.py                       # 材料 → 块 + 段号 + sha256 + 语言判定
  extract_terms.py                # 建术语表（seed / acronym / phrase）
  protect.py                      # 保护项 → ⟦Sxx⟧ 占位符
  render_prompt.py                # 按批渲染翻译 prompt（带 locked 术语与衔接上下文）
  apply_translation.py            # 模型 JSONL → 回填占位符 → applied.json
  audit.py                        # 确定性审计，硬错误 exit 1
  assemble.py                     # 产出 result.json / bilingual.md / alignment.csv
  selfcheck.py                    # 57 项回归

assets/
  glossary-seed.json              # 74 条科研通用双语词条（结构词、材料、表征、统计）
  protected-patterns.json         # 11 类占位符保护规则（引用、图表、数量、公式、DOI…）
  style-rules.json                # 10 条机器可读风格规则

examples/demo-case/
  input/case.md                   # 最小输入示例（TiO2 薄膜摘要 + 结果段）
  output/                         # 示例输出：result.json / bilingual.md / alignment.csv
                                  #          glossary.json / qa-report.json / prompt 批次
tests/
  fixtures/case-a.md              # 摘要型案例（含引用、图表指向、数量单位）
  fixtures/case-a.translations.jsonl
  fixtures/case-b.md              # 含表格与独立公式的案例
  fixtures/case-b.translations.jsonl

environment/resources.yaml        # 运行时、依赖、文件角色、输出路径声明
schemas/                          # 平台 schema 副本（arm-manifest / characterization / trace-step）
src/
  reproduce.py                    # 唯一入口：结构校验 + 回归 + 格式门
  build_install.py                # 生成 skills/ 安装副本
  format_check.py                 # 格式门：JSON/YAML/frontmatter/链接/包体积/编码
  arm_validate.py                 # 按官方 schema 校验 arm_manifest 与 characterization
  package_bundle.py               # 生成 trace、回填校验和、打 dist/*.zip
skills/                           # 安装副本（由 build_install.py 生成，平台装到 /skills/weekly-skill）
results/                          # 跑出来的清单与报告（run.log / skill_manifest.json / format-check.json）
trace/trace.jsonl                 # 过程记录（step_order 严格递增）
```

## 2. 依赖与快速自查

**运行时**：Python ≥ 3.8，**零第三方依赖**（`attr`/`yaml`/`jsonschema` 都不需要）。
`pdftotext` 或 `pypdf` 只在输入是 PDF 时可选；两者都没有时 `intake.py` 明确失败并要求先 OCR，不猜内容。

```bash
python3 src/reproduce.py
```

依次执行：必需文件与 frontmatter 校验 → `scripts/selfcheck.py`（57 项）→ `build_install.py` 重建 `skills/` → `format_check.py`（8 项）→ `arm_validate.py`（官方 schema）。全绿才 `RESULT: PASS` 并 exit 0，同时刷新 `results/run.log`、`results/skill_manifest.json`、`results/format-check.json`。

只想跑回归：

```bash
python3 scripts/selfcheck.py     # SELFCHECK: 57 checks, 0 failed
```

最小调用示例见 `examples/demo-case/`，输出中所有文件都标注为示例，不是正式案例结果。

## 3. 一次完整翻译怎么跑

```bash
# 1 切块
python3 scripts/intake.py --input case.md --out work --case-id case-01
# 2 建术语表（然后把 proposed 里相关的补成 locked）
python3 scripts/extract_terms.py --source work/source.json \
    --glossary assets/glossary-seed.json --out work/glossary.json
# 3 保护
python3 scripts/protect.py --source work/source.json \
    --patterns assets/protected-patterns.json --out work/protected.json
# 4 渲染 prompt，分批交给模型，只收 JSONL
python3 scripts/render_prompt.py --protected work/protected.json \
    --glossary work/glossary.json --segments all --out work/prompts
# 5 回填
python3 scripts/apply_translation.py --protected work/protected.json \
    --translations work/translations.jsonl --out work/applied.json
# 6 审计（硬错误 exit 1）
python3 scripts/audit.py --source work/source.json --applied work/applied.json \
    --glossary work/glossary.json --out work/qa-report.json
# 7 组装
python3 scripts/assemble.py --source work/source.json --applied work/applied.json \
    --glossary work/glossary.json --qa work/qa-report.json --out output
```

修错只重译失败段落，把新行合并回 `work/translations.jsonl` 再跑 5–7，不整篇重来。

## 4. 与其他方案的区别（可验证的增量）

| 环节 | 基础 Agent 直译 | 本 Skill |
|---|---|---|
| 术语 | 每段各自决定，常见同词异译 | 词表 `locked` 后成断言，`GLOSSARY_LOCKED` 不过就失败 |
| 数字/单位 | 会被"顺手"改写或换算 | 翻前抽成占位符，翻后比对数字多重集 |
| 引用/图表 | 编号易丢、易重排 | `CITATIONS` / `CROSSREFS` 逐段比对 |
| 长文 | 漏段、并段不易发现 | 段号 `P001…` + `COVERAGE` / `ORDER` 硬错误 |
| 表格 | 行列被合并 | `TABLE_SHAPE` 比对行列数 |
| 缺译 | 用原文冒充译文 | 标 `missing`，状态降级 `partial`，不伪装成功 |
| 可复核 | 只有一段连续译文 | `alignment.csv` 段级映射 + 每段保护项计数 |

差异不是靠自述，而是靠 `scripts/audit.py` 的失败断言和 `scripts/selfcheck.py` 的负例证明：把译文改坏（改数字、丢占位符、换术语变体、漏段、删表格行），审计必须报对应的错误码。

## 5. 适用范围与已知限制

**适用**：摘要 / 引言 / 方法 / 结果 / 讨论 / 图注 / 表格 / 审稿回复 / 基金申请书；中英双向；长文分段续译；已有译稿的术语一致性回扫。

**不适用**：总结文献、回答文献里的问题、润色已是中文的稿子、翻译纯代码或纯数据文件。

限制，逐条说清：

- **不内置模型**。第 4 步的翻译由调用方（Agent 或人）完成，本 Skill 负责"喂什么"和"收回来怎么验"。所以质量下限由占位符与审计保证，上限仍取决于译者。
- **扫描件与公式图片**不做 OCR。没有文字层就直接失败并说明原因，需要外部 OCR。
- **术语表的覆盖面**取决于 `assets/glossary-seed.json` 与案例领域。词表没覆盖的领域术语只能记进 `notes`，审计给 `GLOSSARY_PROPOSED` 警告而不是错误。
- **强依赖断言可被绕过**：若译者把 locked 译名硬塞进不合适的句子，`GLOSSARY_LOCKED` 会通过但译文变差。脚本校验的是守恒与一致，不是文采。
- **警告类检查需人工判断**：`LENGTH_RATIO`、`SENTENCE_PARITY`、`ACRONYMS` 只提示，不阻断。
- **跨页断表**：断行位置在 `notes` 标注，脚本只能校验行列数，无法判断语义是否被切断。

## 6. 打包限制

`skills/` 是提交给评测的安装副本，只放评测接收的类型：`.md .json .py .yaml .txt .csv`。

平台预检的实测结论（平台自己返回的 `execLog`）：

| 类型 | 结果 |
|---|---|
| `.json` `.md` `.py` `.yaml` `.txt` `.csv` | 通过 |
| `.jsonl` | `unsupported Skill resource`，退回重交 |
| `.tsv` | 同上 |

结构性原因：`--outputs` 目录会被整体拷成包内 `outputs/` 与 `results/` 两份，同一文件被检查两次，
所以一个违规文件报两条、整次 `execStatus=failed`（不扣次数，但该 attempt 记 0 分）。
因此本包不产出任何 `.jsonl`：段级映射是 `alignment.csv`，译文答案以 JSON 数组承载。

## 7. 维护信息

- 版本：`1.0.1`，改动见 `CHANGELOG.md`。
- 术语表：改 `assets/glossary-seed.json` 增补学科词条，不要改 `id` 编号规则；案例内的临时术语改 `work/glossary.json`。
- 保护规则：改 `assets/protected-patterns.json`。新增单位/符号时同步 `scripts/translib.py` 里 `number_unit` 的字符类，两处不一致会导致保护与审计口径不同。
- 段号约定：`P%03d` 按**可翻译块**顺序编号，代码块与公式块不占号。改切块规则会让旧的对齐文件失效，需重跑第 1 步。
- 自查：任何改动后跑 `python3 src/reproduce.py`，必须 `RESULT: PASS`。
- 安装：`skills/` 是生成的安装副本，不要手改；改根目录的文件后重跑 `src/build_install.py`。
