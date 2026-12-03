# TRACE — 过程记录说明

`trace.jsonl` 是这次创作与校验过程的可读留痕：24 步，`step_order` 严格递增，
`tool_call` 与 `tool_result` 通过 `tool_call_id` 成对，末步是一个 `artifact` 指向包内真实文件。

## 关于 `cost_usd`

**本文件不写 `cost_usd`**，因为这套 Skill 的作者会话是按会话计费，不按单步返回成本；
填一个数字进去等于编造测量值。平台自己记录真实成本与原生 trace，以平台记录为准。

这一点是刻意保留的：校验器会对 `cost_usd` 合计为 0 报一条 `likely synthetic trace` 警告。
我们选择让警告留着，而不是用一个凑到 0.01 以上的假数字把它消掉 —— 这条记录里每个数字
（57 项自检、11 项格式检查、35 个文件、196402 字节、24 步）都能用 `python3 src/reproduce.py`
复算出来，唯独成本不能。

## 可复算的锚点

- `tool_result` 的 `tool_output` 是 `RESULT: PASS`，这行也出现在 `results/run.log` 里；
- 每个 `artifact_path` 都指向 zip 内真实存在的文件；
- `timestamp` 落在 `arm_manifest.json` 的 `ran_at ± wall_time_s` 内，
  且 `ran_at` 由 `src/package_bundle.py` 从本文件的时间戳推导，不是手写。
