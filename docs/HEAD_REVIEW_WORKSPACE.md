# 1-882 全域人物图定稿台

## 用途

本地网页审阅完整明代人物库，默认覆盖第 1-882 集，并可选择任意起止集数区间。页面同时展示：

- 已核验的历史参考图，或“无可靠参考图”说明；
- 角色身份骨相、服饰、表演气质与中文造型描述；
- 当前正式版、609 定稿风格、重建修正、初轮候选和页面重生成候选；
- 每个角色的年龄或状态阶段，以及首次出现集和已知分镜出现集；
- 头图和全身图类型切换，仅展示实际存在资产的阶段。

全身图只展示实际存在文件的阶段。

## 参考图硬门槛

网页只展示同时满足以下条件的参考图：

1. `character_refs/_reference_audit.json` 中存在该角色的审计记录；
2. 审计状态为 `verified`；
3. `person_or_statue` 明确为 `true`；
4. 审计指定的首选本地文件存在；
5. 文件当前 SHA-256 与审计哈希完全一致。

页面使用审计清单中的首选参考图路径，不直接信任角色圣经里可能过时的
`reference_file`。未进入审计清单、审计拒绝、非人物图、文件缺失或哈希不一致时，
页面只显示“无可靠参考图”和具体原因，并拒绝为该文件生成媒体 URL。

## 启动

在项目根目录运行：

```powershell
py -3 scripts\head_review_app.py
```

默认打开：

```text
http://127.0.0.1:8765/
```

也可以使用：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_head_review.ps1
```

不自动打开浏览器：

```powershell
py -3 scripts\head_review_app.py --no-browser
```

指定端口：

```powershell
py -3 scripts\head_review_app.py --port 8877
```

## 操作流程

1. 在左侧输入起始集和结束集，或使用“全部 / 1–608 / 609–882 / 有分镜”快捷区间；也可以检索姓名、身份、服饰和描述。
2. 点候选图选中该阶段的定稿候选。候选选择会保存在当前浏览器。
3. 候选图右下角的文件夹按钮可在 Windows 资源管理器中定位原图；弹窗内也提供“打开文件夹”。
4. 候选卡或详情弹窗内的“删除”会把无用候选移入可恢复隔离区；已定稿候选、正式资产和发布审批涉及的图片不能删除。
5. 点阶段内“定稿此图”，或使用底部“批量提交定稿”。
6. 如果候选不可用，点阶段内“重新生成”；需要处理多个阶段时，先勾选阶段，再使用底部“批量重生成”。
7. “选中当前待定阶段”可把当前筛选结果中的全部未定稿阶段一次加入生成队列。

资产类型、起止集、检索词和定稿状态会自动保存在当前浏览器，刷新页面或下次打开时自动恢复。

页面重生成任务在后台顺序运行，完成后自动回流为新候选。每个任务的状态保存在 `review/head_review/state/jobs/`。

## 数据来源

角色与阶段来自两个权威角色库：

```text
character_refs/_character_bible_1_608.json
character_refs/_character_bible.json
```

剧集出现关系来自 `ai_manifests/第X集_manifest.csv`。当前仓库已有 611-630 的分镜清单，其余集按人物首次出现集参与区间筛选。
角色不会出现在首次出现集之前的区间；仅在台词中被提前提及不视为已经登场。

1–608 头图候选来自：

```text
productions/609_style_heads_1_608_20261207/heads_final_1792x1024/
productions/609_style_heads_1_608_20261207/heads_face_safe_1792x1024/
productions/609_style_heads_1_608_pilot_20261207/candidates/
productions/609_style_heads_1_608_pilot_20261207/local_hybrid/candidates/
productions/609_style_heads_1_608_retry_20261207/candidates/
productions/609_style_heads_1_608_round3_20261207/candidates/
productions/609_style_heads_1_608_round4_20261207/candidates/
productions/609_style_heads_1_608_round5_20261207/candidates/
productions/609_style_heads_1_608_round6_20261207/candidates/
```

609-882 头图候选按以下顺序合并，并按 SHA-256 去重：

```text
assets/character_heads/
productions/609_882_head_style_postpass_20261207/heads_style_balanced_final_1792x1024/
productions/non_609_head_rebuild/planned/heads_1792x1024/
productions/609_882_head_candidates_20261206/candidates/
productions/609_882_head_style_refinement_20261207/candidates/
productions/609_identity_global_rebuild_20261208/candidates/
productions/609_identity_global_rebuild_20261208/*_candidates/
review/head_review/candidates/
```

候选文件名同时支持基础名、`<基础名>__<变体>.png` 和带批次前缀的
`<批次>__<基础名>__<变体>.png`。因此 AINC 全量、局部混合、返工轮次和
身份重建定向修复中的候选都会进入对应阶段，不再只读取
`<基础名>.png`。完全相同的文件只展示一次。

同一角色同时出现在 1-608 与 609-882 两个角色库时，页面按 `role_id`
合并为一张人物卡，但保留两个角色库中所有匹配阶段和候选图；人物卡头部优先
采用 609-882 的身份描述。仅筛选 1-608 时仍展示早期版本，全范围不会因同一
`role_id` 而丢掉另一套角色库的候选。

全身图来自：

```text
assets/character_figures_v1/
assets/character_figures_v1_1_608/
```

没有对应文件的阶段不会生成占位卡片，也不会出现在对应图类型中。

表现状态复用规则：

| 状态阶段 | 复用身份 |
|---|---|
| 仇鸾·失势 | 仇鸾·专权 |
| 沈炼·流放 | 沈炼·直谏 |
| 严世蕃·末路 | 严世蕃·专横 |

## 输出与边界

提交定稿后写入：

```text
review/head_review/finalized_heads/<role_id>_<stage_id>.png
review/head_review/finalized_figures/<role_id>_<stage_id>.png
review/head_review/state/finalizations.json
```

定稿记录包含资产类型、候选来源、源路径、SHA-256、定稿路径和时间。页面重生成结果写入：

```text
review/head_review/candidates/
```

页面删除的候选按每次操作写入独立可恢复事件目录：

```text
review/head_review/rejected_candidates/user_deleted/<时间戳>__<事件ID>/
  deletion.json
  files/<原始相对路径>
```

`deletion.json` 保留资产键、候选 ID、来源、原路径、SHA-256 和删除时间。
删除接口会重新校验候选归属与文件哈希，并在移动前拒绝已定稿、正式资产、
`selected/`、`finalized_heads/`、`finalized_figures/` 以及发布审批哈希对应的图片。

页面会同时读取 `character_refs/_release_approvals.json`。已经通过正式审批且文件哈希匹配的头图或全身图会直接显示为“已定稿”，并计入顶部进度与“已定稿”筛选；本轮在页面中新提交的定稿则记录在 `review/head_review/state/finalizations.json`。

正式审批同样适用于全身图。页面内新提交的全身图定稿写入 `review/head_review/finalized_figures/`。

本工作台的本轮定稿目录是人工审批的暂存边界。它不会直接覆盖 `assets/character_heads/`，也不会改写 `character_refs/_release_approvals.json` 或发布清单。需要进入下游正式库时，继续使用仓库现有的发布审批与哈希校验流程。

## 候选评分与质量淘汰

页面通过 `review/head_review/candidate_quality.json` 为每张候选图显示 0–100 综合分，以及身份匹配、风格一致度和面部质量分项。候选卡默认按“已定稿优先，其余综合分从高到低”排列；弹窗会显示计分权重、身份参考状态和硬门槛结果。

若后台生成刚写入新候选、尚未来得及重跑全量审计，页面只显示“未评分”，
不会把纯风格测量显示成 `0` 或综合高分。下一次质量审计会固化身份、面部与
参考风格指标；临时状态不会触发文件淘汰。

头像与全身图使用各自的格式门槛：头图为 `1792×1024`，全身图为
`736×1312`。全身图不会套用头像的脸区面积下限，但仍要求恰好检测到一张脸；
竖版风格门槛为平涂比例不低于 `0.52`、边缘密度不高于 `0.09`、主色数不高于
`20`。页面“全身图”视图会显示 `review/head_review/candidates/` 中由页面或批量任务生成的
`*__figure__*.png` 候选。

首次生成或候选池更新后运行：

```powershell
py -3 scripts\audit_review_candidate_quality.py --workers 4
```

默认命令只生成以下两个审计文件，不移动图片：

```text
review/head_review/candidate_quality.json
review/head_review/candidate_quality_report.json
```

确认报告后执行淘汰：

```powershell
py -3 scripts\audit_review_candidate_quality.py --workers 4 --apply
```

硬门槛与候选选择规则保持一致：单脸、脸区不小于 4096 像素、`1792×1024`、身份相似度不低于 `0.191077`、平涂比例不低于 `0.6125`、边缘密度不高于 `0.0833`、主色数不高于 `20`。有参考池但身份或正脸不可测的候选直接判为不合格；头图还会与同阶段定稿样本比较风格包络，明显偏离时总分封顶 `44.9`。触发门槛的非保护候选会移入 `review/head_review/rejected_candidates/`，不会出现在页面中；原路径、SHA-256、评分、指标和原因均保留在报告中。

以下资产始终受保护：`state/finalizations.json` 记录的已定稿候选、`_release_approvals.json` 记录的正式资产、`assets/`、`selected/`、`finalized_heads/`、`finalized_figures/`，以及明确位于 `heads_final*` 或 `heads_style_balanced_final*` 的文件。即使自动指标触发硬门槛，也不会移动这些文件。

## 测试

```powershell
py -3 -m unittest tests.test_head_review_app -v
py -3 -m unittest tests.test_audit_review_candidate_quality -v
node --test tests/test_head_review_ui.mjs
```

浏览器验收覆盖：

- 真实数据加载：默认覆盖 1–882 集、264 位有现成候选的人物、292 个头图阶段；
- 候选选择与底部操作栏；
- 候选卡与详情弹窗删除、保护候选拒绝、隔离记录和页面自动刷新；
- 390px 移动端无横向溢出；
- 参考图、候选缩略图和弹窗原图路由；
- 定稿复制、候选归属校验和 SHA-256 记录；
- 单张/批量后台生成任务与状态持久化。
