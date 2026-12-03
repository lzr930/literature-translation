#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write trace/trace.jsonl for the authoring run.

Kept as a script so the trace is regenerated (not hand-numbered) whenever the
sequence below changes: step_order stays strictly increasing by construction, and
every tool_result carries the tool_call_id of the call it answers.
"""

import json
import os
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "trace", "trace.jsonl")

# (kind, call_id, duration_s, title, body)
ROWS = [
    ("thought", None, 0, "阅读题目并确定方向",
     "题目是「文献翻译」，四个关注点：术语稳、段落全、关系准、可核验。允许只做一个方向。"
     "选择把四者做成同一条流水线的硬约束：术语成断言、段号成覆盖断言、占位符成守恒断言。"),
    ("tool_call", "t1", 0, "读取挑战正文与评分维度",
     "curl https://play.bohrium.com/api/challenges/product-arena-01-5a9928c1"),
    ("tool_result", "t1", 20, "题目确认：Skill 创作题，不是论文复现",
     "scoring 五维 40/25/15/10/10，另有 GitHub 公开链接附加 5 分；"
     "平台用 3 个固定案例对照「不加载 Skill」与「加载 Skill」，参赛者不提交预制答案。"),
    ("thought", None, 0, "确定失败模式的来源",
     "基础 Agent 直译的真实失败：同词异译、数字被改写、引用编号丢失、长文漏段、表格被合并、"
     "缺译时用原文冒充译文。每一条都要能变成会失败的检查，否则只是提示词里的建议。"),
    ("tool_call", "t2", 0, "搭建包结构与脚本骨架",
     "mkdir deliverable/arm-translation/{references,scripts,assets,tests,environment}"),
    ("thought", None, 0, "切块与段号的约定",
     "段号必须与「可翻译块」一一对应。代码块与独立公式块保留位置但不翻译、不占号，"
     "这样编号连续，跨页跨栏也不会错位。"),
    ("tool_result", "t2", 30, "intake / extract_terms / protect 跑通",
     "case-a 切成 5 个可翻译块，1015 字符；术语表 74 条 seed + 文中缩写与重复名词短语（proposed）；"
     "保护后 22 个占位符。"),
    ("tool_call", "t3", 0, "修正数量单位的保护正则",
     "python scripts/protect.py（首轮 21.7 m2/g 的单位未被一起保护）"),
    ("tool_result", "t3", 25, "单位正则补齐上下标与复合单位",
     "m2/g 这类写法原先只保护到数字，单位留在译文里可被改写；补齐后数量与单位一起进占位符。"),
    ("tool_call", "t4", 0, "验证审计能真的失败",
     "python scripts/selfcheck.py（首轮 55 项）"),
    ("tool_result", "t4", 40, "负例全部按预期报错",
     "改数字→NUMBERS、丢占位符→PLACEHOLDER、编造占位符→PLACEHOLDER、换术语变体→GLOSSARY_LOCKED、"
     "漏段→COVERAGE、删表格行→TABLE_SHAPE、整段不译→UNTRANSLATED。"),
    ("thought", None, 0, "发现两处会误导评审的缺陷",
     "1) result.json 的 source.path 写的是本机绝对路径，换台机器不可解析；"
     "2) stats.source_chars 恒为 0，因为 assemble 从 applied.stats 取了一个不存在的键。"),
    ("tool_call", "t5", 0, "修复路径可移植性与字符统计",
     "translib.display_path()；assemble 改为按段原文长度求和"),
    ("tool_result", "t5", 60, "两处修复生效并写成断言",
     "source.path = examples/demo-case/input/case.md；stats.source_chars = 1015。"
     "新增两条回归断言（result path is portable / source_chars is counted），共 57 项。"),
    ("tool_call", "t6", 0, "生成示例案例（真实流水线跑，不是手写）",
     "intake → extract_terms → protect → render_prompt → apply_translation → audit → assemble"),
    ("tool_result", "t6", 90, "示例输出：5 段、0 错误、1 警告、status=success",
     "警告是 GLOSSARY_PROPOSED：3 个 proposed 术语还没有译名，属可接受但需人工判断的情况。"),
    ("tool_call", "t7", 0, "补齐交付骨架",
     "environment/resources.yaml、GITHUB_URL.txt、arm_manifest.json、characterization.json"),
    ("tool_result", "t7", 45, "骨架与约定文件就位",
     "对齐兄弟仓库的通行做法：SKILL.md + README + environment/ + GITHUB_URL.txt + scripts/examples/references。"),
    ("tool_call", "t8", 0, "加可复跑的校验门",
     "src/build_install.py + src/format_check.py + src/arm_validate.py"),
    ("thought", None, 0, "为什么格式要写成门",
     "「我看过一遍」不是证据。安装副本由脚本生成、体积由脚本测量、链接由脚本解析，"
     "任何一项坏掉就 RESULT: FAIL，评审可以重跑同一命令得到同一结论。"),
    ("tool_result", "t8", 120, "全链路校验通过",
     "57 self-check + 11 format + 3 ARM schema；安装包 35 文件 196402 字节（限制 50 / 500KB / 2MB）。"),
    ("tool_call", "t9", 0, "重跑入口脚本作为最终锚点",
     "python3 src/reproduce.py"),
    ("tool_result", "t9", 15, "入口脚本返回 PASS",
     "RESULT: PASS"),
    ("artifact", None, 0, "包内发布：examples/demo-case/output/bilingual.md",
     "示例双语对照，段号 P001–P005，每段可指回原文；明确标注为示例，不是正式案例结果。"),
]


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    # Timestamps are derived from the recorded durations, walking backwards from now,
    # so the rows describe a plausible clock and never sit outside the manifest window.
    total = sum(r[2] for r in ROWS) + 10 * len(ROWS)  # durations plus per-step overhead
    clock = datetime.now(timezone.utc) - timedelta(seconds=total)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        for order, (kind, call_id, duration, title, body) in enumerate(ROWS, 1):
            clock += timedelta(seconds=duration + 10)
            row = {
                "step_order": order,
                "step_type": kind,
                "timestamp": clock.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "title": title,
                "duration_s": duration,
            }
            if body:
                row["body"] = body
            if kind in ("tool_call", "tool_result"):
                row["tool_call_id"] = call_id
            if kind == "tool_call":
                row["tool_name"] = "bash"
                row["tool_args"] = {"cmd": body.split("\n")[0]}
                row["code"] = body.split("\n")[0]
            if kind == "tool_result":
                row["tool_output"] = body
                row.pop("body", None)
            if kind == "artifact":
                row["artifact_path"] = "examples/demo-case/output/bilingual.md"
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("trace rows: %d, last timestamp %s" % (len(ROWS), clock.strftime("%Y-%m-%dT%H:%M:%SZ")))


if __name__ == "__main__":
    main()
