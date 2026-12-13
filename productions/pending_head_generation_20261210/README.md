# 未定稿头图九候选生成包

日期：2026-12-10

## 范围

本批从审片台实际定稿状态解析，覆盖 1-882 集中的全部未定稿头图阶段：

| 角色库 | 阶段 | 候选 | 接触表 |
|---|---:|---:|---:|
| 1-608 | 128 | 1,152 | 13 |
| 609-882 | 122 | 1,098 | 13 |
| 合计 | 250 | 2,250 | 26 |

每个阶段固定 9 张候选：

- geometry：3 轮，`gpt-image-2.6-sunburst`
- balanced：3 轮，`gpt-image-2.6-flare`
- stylized：3 轮，`gpt-image-2.6`

2250 个 SHA-256 全部唯一。候选目录仍属于审查边界，没有覆盖
`assets/`、正式发布清单或人工定稿记录。

## 主交付目录

- `productions/1_608_pending_head_candidates_20261210/`
- `productions/609_pending_head_candidates_20261210/`

每个主目录包含：

- `manifests/round1.csv`、`round2.csv`、`round3.csv`
- `candidates/round1/`、`round2/`、`round3/`
- `generation/round1.jsonl`、`round2.jsonl`、`round3.jsonl`
- `reports/roundN_generation_verification.json`
- `review/all_candidates_NN.jpg`
- `review/stage_candidates.csv`
- `review/index.html`

审片入口：

- [1-608 九候选审片索引](../1_608_pending_head_candidates_20261210/review/index.html)
- [609-882 九候选审片索引](../609_pending_head_candidates_20261210/review/index.html)

## 文件门禁

六轮均通过 `head_skill.py verify`：

- expected 366 或 384 / valid 相同
- 每阶段每轮恰好 3 个模型变体
- 1792x1024 PNG
- 无重复 SHA-256
- `issues=[]`

汇总证据见 `reports/generation_summary.json`。

## 身份边界

原计划已明确标记 95 个 description-mode 或既有 identity-optional 阶段。
联合测量又证实 46 个历史参考锚点本身无法被 YuNet 定位正脸。其候选均保留
单脸、画布、风格、跨角色和阶段连续性检查，只豁免不可计算的参考相似度。

逐图证据：

- `reports/identity_optional_unmeasurable_anchor_evidence.json`

没有降低身份下限 `0.191077`、跨角色上限 `0.55` 或阶段连续性下限 `0.50`。

## 联合门禁状态

主候选池、既有严格合格候选及 12 组定向冲突修复共同进入联合门禁：

- measurement records：3683
- expected bases：250
- eligible candidates：3094
- constraints：899144
- `unmet_bases=[]`
- `selected_count=0`
- MILP：`The problem is infeasible`

因此本包不能声明 250 阶段存在一个通过全局联合约束的统一三选集合。

当前最小增量冲突证据：

```text
xu_shouhui_prime stylized
vs xu_tai_prime stylized
cosine = 0.558362
```

报告：

- `reports/selection_all_seeds.json`
- `reports/conflict_diagnosis_repair13_trigger.json`

## 定向冲突修复

门禁阻塞后已执行多组针对性修复，新增多套显式结构排斥提示词：

| 批次 | 阶段 | 图片 | 结果 |
|---|---:|---:|---|
| repair1 | 3 | 27 | 通过，组内 max cross 0.493 |
| repair2 | 2 | 18 | 通过，组内 max cross 0.419 |
| repair3 | 1 | 9 | 通过 |
| repair4 | 4 | 36 | 通过，完整 beam max cross 0.544 |
| repair5 | 5 | 45 | 通过，max cross 0.368，stage min 0.631 |
| repair6 | 2 | 18 | 7 张朱高煦候选严格合格 |
| repair7 | 2 | 18 | 9 张陈友谅候选严格合格 |
| repair8 | 2 | 18 | 仅用于扩大全局候选池 |
| repair9 | 4 | 36 | 仅用于扩大全局候选池 |
| repair10 | 2 | 18 | AINC 完成，组内 max cross 0.119 |
| repair11 | 3 | 27 | 盛庸 9 张合格；刘球/铁铉身份组未通过 |
| repair12 | 2 | 18 | AINC 完成，组内 max cross 0.162 |
| repair13 | 4 | 8 | 部分完成；随后 AINC 额度耗尽 |

这些修复目录位于同级 `pending_head_conflict_repair*_20261210/`。

## 供应商中断

最初 freeshengtu/new-api 返回 HTTP 403：

```text
insufficient_user_quota
剩余额度: $0.000000
```

随后按用户要求切换 AINC。repair10–12 使用 `ainc-image` 和
`gpt-image-2.6` 完成。旧 key 在 repair13 首先返回：

```text
HTTP 403 key_expired
```

用户更换 key 后，新 key 已安全写入 DPAPI 并通过指纹校验。源站从
Cloudflare 530 恢复后，repair13 成功生成 8 张：

- 冯胜 3 张，但未通过严格身份门禁
- 郭子兴 3 张，但未通过严格身份门禁
- 王岳 2 张，可用于扩大全局候选池

继续请求时 AINC 返回 `HTTP 402 insufficient_quota`。repair13 未完成，
仅已完成的 8 张进入部分测量。证据见：

- `reports/provider_quota_report.json`
- `reports/freeshengtu_retry_20261211.json`
- `reports/ainc_key_expiry_20261211.json`
- `reports/ainc_service_status_20261211.json`
- `reports/ainc_quota_after_repair13_20261211.json`

## 复现

```powershell
py -3 productions\pending_head_generation_20261210\run_selection.py
py -3 productions\pending_head_generation_20261210\build_review_package.py
py -3 -m unittest tests.test_diagnose_joint_gate_conflicts -v
```

主轮次续跑示例：

```powershell
py -3 scripts\generate_images.py `
  --manifest productions\609_pending_head_candidates_20261210\manifests\round1.csv `
  --output-dir productions\609_pending_head_candidates_20261210\candidates\round1 `
  --state-file productions\609_pending_head_candidates_20261210\generation\round1.jsonl `
  --max-concurrent 3 --min-interval 5 --timeout 300 --retries 2 `
  --max-consecutive-failures 3
```

## 交付边界

这 2250 张主候选已完整生成、审片可读且文件门禁通过。它们仍需人工按历史
likeness、服饰准确性、镜头表演和最终美术意图定稿。联合三选门禁当前被明确
记录为不可行，不能把候选包描述成正式定稿或发布资产。
