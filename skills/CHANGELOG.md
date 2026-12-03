# 变更记录

## 1.0.0

首个公开版本。解决的问题按优先级排序：

**术语稳**
- `extract_terms.py` 从三个来源建表：人工词表（`locked`）、文中缩写、重复出现的 2–4 词名词短语（`proposed`）。
- `audit.py` 的 `GLOSSARY_LOCKED` 检查**真正执行**词表：locked 术语的译名必须出现在该段译文里，`variants` 里列的禁用译法出现即报错。术语表不是提示词里的建议，是能失败的断言。

**段落全**
- `intake.py` 把原文切成块并分配稳定编号 `P001…`，代码块与独立公式块**保留位置但不翻译**，所以编号连续、可对齐。
- 缺段不会静默补原文：`apply_translation.py` 标 `status: missing`，`audit.py` 报 `COVERAGE` 错，`assemble.py` 把结果降级为 `partial`。
- 重复 id、乱序同样报错（`ORDER`）。

**关系准**
- `protect.py` 在送进模型之前，把引用 `[1,2]`、图表指向 `Fig. 2a`、数量 `62.3%`、`21.7 m2/g`、行内公式、DOI/URL 换成 `⟦S01⟧` 占位符。模型看不到这些字符，也就改不动。
- `apply_translation.py` 逐段记录占位符的 `missing / duplicated / unknown`；`audit.py` 另做数字多重集比对（`NUMBERS`）、引用比对（`CITATIONS`）、图表编号比对（`CROSSREFS`）、表格形状比对（`TABLE_SHAPE`）。

**可核验**
- `result.json` 每段带原文、译文、保护项计数、备注，段号与原文块一一对应。
- `bilingual.md` 与 `alignment.csv` 是同一份数据的两种视图，可直接指回原文。
- 所有中间产物落在 `work/`，同一输入重复运行结果逐字节一致（`sha256` 写进 `source.json`）。

**工程**
- 纯标准库，无第三方依赖；`pdftotext` / `pypdf` 仅作为 PDF 文本层的可选提取器，缺失时明确失败而不是猜内容。
- `scripts/selfcheck.py` 57 项回归：两个案例端到端、确定性、占位符/数字/术语/表格/缺段负例、编码回退、空输入。
- `src/build_install.py` 从本包生成 `skills/` 安装副本，`src/format_check.py` 校验安装包体积与格式，`src/reproduce.py` 串联全部检查，任一失败即 exit 1。
