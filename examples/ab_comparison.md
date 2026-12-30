# A/B 版本逐例回归对比报告

- **A 版**：`examples\offline_v1_fault_demo\results.csv`（A版(基线/故障)）
- **B 版**：`examples\offline_v1_baseline\results.csv`（B版(新版/修复)）
- **对齐用例数**：`12`

## 分类汇总
- 📈 **新增通过**：`2` ['same_outcome_wrong_target_e500', 'switch_order_a100_to_b200']
- 📉 **新增失败（退化）**：`0` []
- ⚠️ **持续失败**：`0` []
- — **持续通过**：`10`

## 逐例对齐表

| case_id | A版(基线/故障) | B版(新版/修复) | 变化 |
|---|---|---|---|
| `boundary_day7_a100` | ✅ | ✅ | — 持续通过 |
| `boundary_day8_b200` | ✅ | ✅ | — 持续通过 |
| `followup_provide_order_id` | ✅ | ✅ | — 持续通过 |
| `interleaved_sessions_ab` | ✅ | ✅ | — 持续通过 |
| `missing_order_id` | ✅ | ✅ | — 持续通过 |
| `not_delivered_d400` | ✅ | ✅ | — 持续通过 |
| `old_policy_c300` | ✅ | ✅ | — 持续通过 |
| `same_outcome_wrong_target_e500` | ❌ | ✅ | 📈 新增通过 |
| `switch_order_a100_to_b200` | ❌ | ✅ | 📈 新增通过 |
| `timeout_lookup_order` | ✅ | ✅ | — 持续通过 |
| `timeout_search_policy` | ✅ | ✅ | — 持续通过 |
| `unknown_order_z999` | ✅ | ✅ | — 持续通过 |
