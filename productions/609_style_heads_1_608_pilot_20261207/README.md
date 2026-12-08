# 1-608 人物头图 609 风格试点

本目录保存已确认的 10 角色 × 3 候选试点，共 30 张。

## 输出

- 候选图：`candidates/`
- 本地 609 平涂混合候选：`local_hybrid/candidates/`
- 联合选择图：`selected/`
- 全部候选接触表：`review/all_candidates.jpg`
- 联合选择接触表：`review/selected.jpg`
- 本地混合联合选择图：`local_hybrid/selected/`
- 本地混合接触表：
  - `local_hybrid/review/all_candidates.jpg`
  - `local_hybrid/review/selected.jpg`
- 生成计划：`plan.json`
- 生成清单：`manifests/pilot_30.csv`
- 审计报告：`reports/pilot_audit.json`
- 正样本校准：`reports/calibration.json`
- 可移植门禁清单：`reports/gate_manifest.json`
- 独立 Skill 审计：`reports/gate_skill_report.json`

## 可复用 Skill

`gate-character-head-candidates` 已安装到：

`C:\Users\Administrator\.codex\skills\gate-character-head-candidates`

对本次真实清单重跑独立门禁：

```powershell
py -3 "$env:USERPROFILE\.codex\skills\gate-character-head-candidates\scripts\audit_candidates.py" `
  --input ".\productions\609_style_heads_1_608_pilot_20261207\reports\gate_manifest.json" `
  --output ".\productions\609_style_heads_1_608_pilot_20261207\reports\gate_skill_report.json"
```

退出码 `0` 表示 `accepted`，`2` 表示 `blocked`，`1` 表示输入或执行错误。

## 二轮返工结果

10 个代表角色已完成定向返工，并在固定硬门禁下取得 `accepted` 联合选择：

`../609_style_heads_1_608_retry_20261207/selected/`

最终最大跨角色相似度为 `0.549094`，最小阶段连续性为 `0.580662`。
该结果仍只进入人工审查，不得跳过发布契约直接安装。

## 候选策略

每个角色都使用：

1. `[image1]`：旧正式头像，锁定身份和阶段。
2. `[image2]`：609 去脸定稿风格板，只用于画法。

- `identity`：`gpt-image-2.6`，身份优先。
- `standard`：`gpt-image-2.6-flare`，身份和平涂平衡。
- `graphic`：`gpt-image-2.6-sunburst`，更强图形化和平涂。

## 结果

- 生成：30/30
- 单脸可测：30/30
- 确定性 609 风格通过：6/30
- 联合组合跨角色违规：13
- 联合组合阶段连续性违规：0
- 联合组合风格复核项：8

按变体：

| 变体 | 模型 | 身份中位 | 身份最高 | 风格通过 |
| --- | --- | ---: | ---: | ---: |
| identity | gpt-image-2.6 | 0.3640 | 0.5091 | 1/10 |
| standard | gpt-image-2.6-flare | 0.4372 | 0.4812 | 2/10 |
| graphic | gpt-image-2.6-sunburst | 0.3728 | 0.5080 | 3/10 |

## 结论

正式结论为 `blocked_no_feasible_combination`。你认可的 10 张图保留在
`selected/`，只作为正样本校准集，不再被后续筛选覆盖。

校准得到的 pilot 专用硬门禁：

- 身份相似度下限：`0.191077`
- 最小平面区域占比：`0.6125`
- 最大边缘密度：`0.0833`
- 最大 80% 主色数：`20`

正式发布门禁没有放宽：非亲属跨角色必须 `<= 0.55`，同角色阶段必须
`>= 0.50`。30 张候选全部可测，24 张通过预筛选，10 个 base 都至少有一张
合格候选；完整枚举 3888 个组合后仍为 0 个可行组合。

最接近但仍被拒绝的组合有 12 个跨角色违规、0 个阶段连续性违规，最高跨角色
相似度为 `0.742911`。该组合只作为返工诊断写入 `best_infeasible`，没有复制到
`feasible_selected/`，也不得安装或进入发布清单。

这次试点没有达到扩大全量的条件：

- 提示词已经明确限制平涂、主色数、微纹理和 3D 光照，但模型仍未稳定执行。
- 三个模型变体没有同时满足身份保持和 609 风格。
- 30 张中位数为主色数 15、平面占比 0.7159、边缘密度 0.0648。
- 本地确定性后处理全量中位为主色数 6、平面占比 0.7447、边缘密度 0.0647。

因此远程多候选重绘暂不建议扩展到全部 143 张。本目录是试点评估材料，不是定稿，
不得安装或进入发布清单。

## 本地混合结果

对原始 30 张候选再做一次 CPU 本地 609 平涂压缩，不调用生图 API：

- 平面区域占比中位：`0.7159 → 0.7821`
- 边缘密度中位：`0.0648 → 0.0593`
- 80% 主色数中位：`15 → 3`
- 风格通过：`6/30 → 12/30`

在身份下限 `0.20` 下联合选择：

- 选中角色：9/10
- 张经被自动排除：所有候选均低于身份下限
- 跨角色违规：4
- 阶段连续性违规：1
- 风格复核项：6
- 选中身份最低：0.2194

本地混合明显改善了 609 平涂度，但仍不能称为全部通过。下一轮应只针对
以下失败项做小范围提示词/参考图返工：

- 张经：身份分低于 `0.20`
- 朱元璋晚年阶段连续性：`0.4753`
- 朱元璋洪武帝 <> 朱棣永乐帝：`0.7338`
- 于谦 <> 张辅：`0.5871`
- 王守仁平叛 <> 唐寅：`0.5535`
- 王守仁悟道 <> 唐寅：`0.5606`

仍有 6 张选中候选只因 `edge_density_above_609` 进入风格复核。

## AINC 1-608 全量候选

根据人工确认“试点基本可用”，已把 10 角色试点扩展到 1-608 范围内的全部
143 个非复用人物阶段。全量请求使用：

- 提供方：`ainc-image`
- 模型：`gpt-image-2.6`
- 输出：`1792x1024` PNG
- 参考：每位人物阶段一张旧正式头像，作为唯一身份锚点
- 命名：`candidates/<base_name>__ainc.png`

AINC GPT Image 每次只接受一张参考图，因此 609 风格板不再作为第二张图片
传入，而是以明确的手绘平涂、6-9 大色块、硬边阴影、深炭背景和单脸正面半身
规则写入提示词。现有 30 张试点 `__identity`、`__standard`、`__graphic`
候选保持不变。

相关文件：

- 清单：`manifests/full_ainc_143.csv`
- 计划：`manifests/full_ainc_143_plan.json`
- 覆盖计划：`reports/full_ainc_coverage_plan.json`
- 生成状态：`generation/full_ainc_state.jsonl`
- 最终审计：`reports/full_ainc_audit.json`
- 批次接触表：`review/full_ainc_*.jpg`

复现命令：

```powershell
py -3 scripts\build_1_608_style_full.py

py -3 scripts\generate_images.py `
  --manifest productions\609_style_heads_1_608_pilot_20261207\manifests\full_ainc_143.csv `
  --output-dir productions\609_style_heads_1_608_pilot_20261207\candidates `
  --state-file productions\609_style_heads_1_608_pilot_20261207\generation\full_ainc_state.jsonl `
  --max-concurrent 3 --min-interval 15 --timeout 300 --retries 3

py -3 scripts\audit_1_608_style_full.py
```

该 AINC 批次仍是 `candidate_only_not_approved`，不得直接覆盖正式资源或写入
发布审批。

### AINC 全量结果

实际生成结果为：

- 图片：`143/143`
- 分辨率：`143/143` 为 `1792x1024`
- 唯一 SHA-256：`143/143`
- 提供方/模型：`143/143` 为 `ainc-image / gpt-image-2.6`
- 清单状态：`inventory_complete_review_required`

YuNet/SFace 与确定性风格审计：

| 指标 | 结果 |
| --- | ---: |
| 单脸检测通过 | 128/143 |
| 风格预筛选通过 | 75/143 |
| 身份可测 | 128/143 |
| 身份相似度中位 | 0.720514 |
| 身份相似度最低 | 0.454184 |
| 低于 pilot 身份下限 | 0/128 |
| 非亲属跨角色 `> 0.55` | 274 对 |
| 同角色阶段 `< 0.50` | 12 对 |

15 张 YuNet 检测失败均可在接触表中看到清晰单脸，属于风格化后的检测器失败，
不是多脸或空图。68 张风格复核项主要来自复杂冠服、胡须与线条细节；37 张同时
超过平面占比、边缘密度和主色数三个阈值。

跨角色和阶段连续性违规说明：本批严格保留旧正式母版的身份，因此旧批次已有的
相似身份问题也被继承下来。它完成了 1-608 全量候选生成和可审查交付，但仍是
候选集，不可直接安装、审批或进入发布清单。

- 审计：`reports/full_ainc_audit.json`
- 门禁清单：`reports/full_ainc_gate_manifest.json`
- 接触表：`review/full_ainc_001_074.jpg` 至
  `review/full_ainc_519_608.jpg`
