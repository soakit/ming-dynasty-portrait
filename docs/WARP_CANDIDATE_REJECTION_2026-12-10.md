# 头图拉伸候选清理

## 规则

头图候选只要经过 `warp_*` 几何拉伸，即视为硬失败，不进入评分候选、联合门禁或前三推荐，即使身份相似度或画面评分更高也不例外。

审计脚本会写入 `geometric_warp_not_allowed`，质量门禁和身份联合门禁都会拒绝该候选。

## 本次清理

- 从 621-700 与 621-882 两个当前候选目录移除 385 张 `__warp_` 拉伸图。
- 删除区：`review/head_review/rejected_candidates/user_deleted/geometric_warp_20261210/`
- 删除清单：`productions/621_882_head_candidates_20261209/reports/geometric_warp_prune_20261210.json`
- 清理后两个候选目录剩余 `__warp_` 文件数均为 0。

## 复核结果

- `quality_621_882.json` 与 `candidate_quality.json` 中不再包含拉伸候选。
- 621-882 严格三图清单共 396 张，验证通过。
- 621-700 严格三图清单共 168 张，验证通过。
- 两个审核服务返回的 `/api/data` 均不包含 `__warp_` 引用。
- 非拉伸候选的联合诊断仍显示 17 组身份/阶段区分冲突；这些位置保持未批准状态，不能用拉伸图补齐，也不能降低固定阈值。

## 回归测试

```powershell
py -3 -m unittest `
  tests.test_head_review_app `
  tests.test_manage_621_882_quality `
  tests.test_audit_review_candidate_quality `
  tests.test_prune_warp_variants `
  tests.test_select_identity_rebuild_candidates `
  tests.test_diagnose_joint_gate_conflicts

node --test tests/test_head_review_ui.mjs
```

结果：Python 107 项测试和前端 13 项测试全部通过。
