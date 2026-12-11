# 621-882 人物头图候选交付

日期：2026-12-09

## 范围

- 剧集：`621-882`
- 唯一人物阶段：`132`
- 角色：`128`
- 当前严格候选池：`1,283` 张，`132/132` 阶段
- 当前联合交付：`132 × 3 = 396` 张，联合门禁 `accepted`
- 当前候选目录：`selected_621_882_strict/`
- 候选池：`candidates/` 与已有获批风格候选合并
- 隔离区：
  `review/head_review/rejected_candidates/quality_below_70_621_882/`

当前范围以审片台角色库、分场和角色出现集数为准。全量角色库存在少量重复卡片，
因此界面中的卡片数不等于唯一人物阶段数。

## 固定验收门禁

- PNG `1792×1024`
- 每阶段恰好选出 `3` 张
- 每张评分 `>= 70`
- 每张只有一个可测正脸
- 脸区至少 `4096` 像素
- 无边缘、平涂、色板、身份或图像可读性硬失败
- 当前 `621-882` 交付的 396 张 SHA-256 全部唯一
- 有可测身份锚点时，身份相似度至少 `0.191077`
- 非亲属跨角色余弦不超过 `0.55`
- 同角色跨阶段余弦不低于 `0.50`

无脸风格板以及本身无法由 YuNet/SFace 稳定测量的参考锚点，按
`identity_optional` 记录；单脸、风格、跨角色和阶段连续性门禁仍执行。

## 严格质量结果

- 严格合格阶段：`132 / 132`
- 严格合格候选：`1,283`
- 每阶段至少 3 张严格合格候选
- 当前活动候选池未保护低质候选：`0`
- 受保护历史/正式资产低分：`39`，不参与自动移动
- `621-882` 最终交付：`396 / 396`
- `621-882` 最终最低分：`70.0`
- `621-882` 最终中位分：`84.8`
- `621-882` 最终最高分：`97.7`
- `621-882` SHA-256 唯一：`396 / 396`

每组第一张固定为联合门禁代表图；其余两张使用实测风格距离选择，优先保持同组
`flat_ratio`、`edge_density`、`palette_80`、明度和饱和度一致，不再只按分数硬取。
已定稿资产按候选 ID、内容 SHA-256 和同角色阶段记录自动继承，必要时应保留为
“已定稿归档”，不会被最新三选覆盖成待定稿。

海盗汪直使用两套来源各生成三张：历史参考图组和“高相似但风格错误图”几何锚点组。
最终只保留历史参考图组：

- `wang_zhi_prime__refstyle_c02.png`：94.0，联合代表图
- `wang_zhi_prime__refstyle_c01.png`：91.3，风格距离 0.093431
- `wang_zhi_prime__refstyle_c03.png`：89.0，风格距离 0.113586

几何锚点组的历史参考身份为 `0.148–0.185`，低于 `0.191077`，已移入
`review/head_review/rejected_candidates/wang_zhi_anchorstyle_identity_failed_20261210/`。

本轮累计隔离未保护不合格候选 `799` 张，全部保留原相对路径，可恢复。
隔离清单与评分证据见：

- `review/head_review/quality_621_882_cleanup.json`
- `review/head_review/quality_621_882_quarantine_inventory.json`

旧隔离区中存在 765 张更早批次图片，当前质量清单没有其逐图评分来源；清单以
`review` 状态明确标出，不把它们混入本轮合格或已审计候选。

## 定向补强

严格审计先后发现 `nurhaci_prime`、`yu_dayou_prime`、
`zhang_xianzhong_prime`、`zhao_zhenji_prime`、`zu_dashou_prime`
等阶段不足。处理方式包括：

1. 用新 AINC 接口生成 24 张平涂身份候选；
2. 对保脸蒙版、背景均值漂移和边缘软化做多轮参数搜索；
3. 使用 `restore_head_candidates.py` 将可测原脸细节回填到过平涂版本；
4. 对已达标的 Nurhaci 基准做轻度抗锯齿，补齐唯一缺口；
5. 每轮新增候选后重新全量评分，未放宽任何阈值。

24 张 `quality_retry_final.jsonl` 请求全部成功；失败、过平滑或仍不合格的产物
未进入最终交付。

## 最终文件验收

`scripts/manage_621_882_quality.py verify` 报告：

- Status: `accepted`
- Expected selected: `396`
- Selected: `396`
- Unique SHA-256: `396`
- Minimum score: `70.0`
- Required size: `1792×1024`
- Required face count: `1`
- Issue count: `0`

报告：

- `reports/high_quality_selection_621_882_strict.json`
- `reports/selection_verification_621_882_strict.json`

## 联合身份门禁

`qualified_all_measurement_v6.csv` 对全部严格合格候选进行 SFace 测量，
全量 v6 的联合状态为 `accepted`：

- Status: `accepted`
- Stages: `132/132`
- Cross-role violations: `0`
- Maximum cross-role cosine: `0.548362`
- Minimum same-role stage cosine: `0.512567`

v5 的不可满足核心 `nurhaci_prime`、`wang_jiabing_prime`、
`zhu_changluo_prime` 和 `zhu_youjian_prime` 已通过恢复并重新复核合格候选解除，
没有修改身份、风格、跨角色或阶段连续性阈值。

`621-700` 子范围已单独通过：

- Status: `accepted`
- Stages: `56/56`
- Cross-role violations: `0`
- Maximum cross-role cosine: `0.540322`
- Minimum same-role stage cosine: `0.512567`

报告位于
`productions/621_700_head_candidates_20261209/reports/qualified_621_700_joint_gate_v1.json`。

## 接触表

- `review/selected_621_630.jpg`
- `review/selected_631_700.jpg`
- `review/selected_701_750.jpg`
- `review/selected_751_810.jpg`
- `review/selected_811_882.jpg`

## 主要工件

- `plan.json`：132 阶段、128 角色及提示词计划
- `manifests/quality_retry_final.csv`：AINC 定向补强请求
- `generation/quality_retry_final.jsonl`：24/24 成功生成日志
- `reports/high_quality_selection_621_882_strict.json`：396 张来源、排名、分数与哈希
- `reports/selection_verification_621_882_strict.json`：最终文件验收
- `reports/qualified_accepted_measurements_v6.json`：全部严格合格候选身份测量
- `reports/qualified_refstyle_wang_zhi_joint_gate_v7.json`：当前联合身份硬门禁
- `review/head_review/candidate_quality_report.json`：全量评分
- `review/head_review/quality_621_882.json`：阶段级严格合格覆盖

## 复现

```powershell
py -3 scripts\audit_review_candidate_quality.py --workers 4
py -3 scripts\manage_621_882_quality.py audit
py -3 scripts\manage_621_882_quality.py cleanup
py -3 scripts\manage_621_882_quality.py cleanup --apply
py -3 scripts\manage_621_882_quality.py select `
  --joint-report productions\621_882_head_candidates_20261209\reports\qualified_refstyle_wang_zhi_joint_gate_v7.json `
  --selection-root productions\621_882_head_candidates_20261209\selected_621_882_strict `
  --selection-report productions\621_882_head_candidates_20261209\reports\high_quality_selection_621_882_strict.json `
  --verification-report productions\621_882_head_candidates_20261209\reports\selection_verification_621_882_strict.json
py -3 scripts\manage_621_882_quality.py verify `
  --selection-report productions\621_882_head_candidates_20261209\reports\high_quality_selection_621_882_strict.json `
  --verification-report productions\621_882_head_candidates_20261209\reports\selection_verification_621_882_strict.json
py -3 scripts\manage_621_882_quality.py identity-manifest --all-qualified `
  --identity-manifest productions\621_882_head_candidates_20261209\manifests\qualified_all_measurement_v6.csv

py -3 scripts\manage_621_882_quality.py audit --start-episode 621 `
  --end-episode 700 --output review\head_review\quality_621_700.json
py -3 scripts\manage_621_882_quality.py identity-manifest --all-qualified `
  --start-episode 621 --end-episode 700 `
  --output review\head_review\quality_621_700.json `
  --identity-template productions\621_882_head_candidates_20261209\manifests\selected_q01_measurement.csv `
  --identity-manifest productions\621_700_head_candidates_20261209\manifests\qualified_all_measurement.csv
```

## 审查边界

本目录是可审查候选交付，不写入正式 `assets/`，也不改变发布清单。自动门禁证明画布、
单脸、风格、身份可测性、跨角色差异和阶段连续性；历史 likeness、服饰准确性和最终
美术取舍仍由人工定稿。
