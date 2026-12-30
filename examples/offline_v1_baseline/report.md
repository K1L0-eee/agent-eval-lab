# 离线评测报告（agent-eval-lab）

## 关键摘要（读者最先看这五行）
1. **本次配置/改动**：基线离线回归（INJECT_STALE_ORDER_BUG=0，含每例独立的工具超时注入）
2. **固定条件**：数据集 `v1-12cases` ｜ 参考日期 `2026-06-15` ｜ 模式 `offline` ｜ 模型 `offline-stub`
3. **尝试与完成**：尝试 `12` ｜ 完成 `12` ｜ 服务错误 `0`
4. **三分母结果**：完成项中 事实通过 `12/12` ｜ 行为通过 `12/12` ｜ 整例通过 `12/12`（全部尝试整例通过 `12/12`）
5. **失败与待验证**：本批失败 `0` 条；离线模式不包含真实大模型波动与 Judge 盲评，在线效果仍待后续批次实测。

## 逐例结果

| case_id | 场景 | 状态 | 事实 | 行为 | 整例 | 失败原因 |
|---|---|---|---|---|---|---|
| `boundary_day7_a100` | 7 天边界（A100） | completed | ✅ | ✅ | ✅ | — |
| `boundary_day8_b200` | 8 天边界（B200） | completed | ✅ | ✅ | ✅ | — |
| `old_policy_c300` | 旧规则边界（C300） | completed | ✅ | ✅ | ✅ | — |
| `not_delivered_d400` | 未签收订单（D400） | completed | ✅ | ✅ | ✅ | — |
| `unknown_order_z999` | 未知订单号（Z999） | completed | ✅ | ✅ | ✅ | — |
| `missing_order_id` | 无单号需追问 | completed | ✅ | ✅ | ✅ | — |
| `followup_provide_order_id` | 追问后补单号 | completed | ✅ | ✅ | ✅ | — |
| `switch_order_a100_to_b200` | 同会话切单（A100 -> B200） | completed | ✅ | ✅ | ✅ | — |
| `interleaved_sessions_ab` | 两个会话交错隔离 | completed | ✅ | ✅ | ✅ | — |
| `timeout_lookup_order` | 订单查询超时 | completed | ✅ | ✅ | ✅ | — |
| `timeout_search_policy` | 规则查询超时 | completed | ✅ | ✅ | ✅ | — |
| `same_outcome_wrong_target_e500` | 两单结论相同但必须查对对象（A100 -> E500） | completed | ✅ | ✅ | ✅ | — |

## 失败详情与 trace 查证

本批无失败用例。完整 trace 见同目录 `traces.json`。