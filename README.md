# 明朝人物造型资料库

本目录是《明朝那些事儿》动画人物造型资料的独立项目。

## 项目职责边界

本仓库是所有人物相关内容的唯一权威源，负责角色圣经、身份卡、参考图、正式头像与
全身图、风格资产、人物生成/审计代码、测试和文档。

`D:\workspace\tools\ming` 是下游动画编排项目，只读取本项目已批准的人物资料，负责
动作派生、分镜编排、镜头组织、渲染和成片制作。不得在下游复制或建立第二套可编辑的
人物资产。

下游引用必须是带批准记录且 SHA-256 匹配的定稿。定稿缺失、审批状态不明确或哈希
不一致时，下游必须失败关闭，禁止回退到候选图、本地旧副本、备份、隔离文件或任何
临时替代品。

完整职责、引用契约、写入边界和变更流程见
[`docs/PROJECT_RESPONSIBILITIES.md`](docs/PROJECT_RESPONSIBILITIES.md)。

2026-12-06 已完成从 `D:\workspace\tools\ming` 的人物内容迁移：人物参考、
manifest、身份模型、人物专用代码/测试、人物文档及人物生成成果均已归入本库。
迁移结论和验证结果见
[`docs/TOOLS_CHARACTER_MIGRATION_20261206.md`](docs/TOOLS_CHARACTER_MIGRATION_20261206.md)。

## 发布契约

下游只能通过 [`character_refs/_release_manifest.json`](character_refs/_release_manifest.json)
读取已批准且 SHA-256 匹配的人物资产。发布清单由
[`scripts/release_manifest.py`](scripts/release_manifest.py) 构建和校验，完整规则见
[`docs/RELEASE_CONTRACT.md`](docs/RELEASE_CONTRACT.md)。

```powershell
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json

py -3 scripts\release_manifest.py validate `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --require-ready
```

当前 `ready_for_release=false`：584 个发布项中已有 16 个头像/全身图通过审批和哈希
校验，仍有 568 项缺失或未批准。

下游在全局发布尚未完整时，可按明确需求增量校验已批准资产：

```powershell
py -3 scripts\release_manifest.py validate-selection `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --requirements path\to\requirements.json `
  --report path\to\selection-report.json
```

该命令不改变全局 `ready_for_release` 的含义，只验证需求文件中的
`library_id + role_id + stage_id + kind` 全部存在并通过完整清单哈希校验。

`609_882` 头像候选-only 审查包位于
[`productions/609_882_head_candidates_20261206/`](productions/609_882_head_candidates_20261206/README.md)。
其中 138 个真实身份阶段拥有头像候选，3 个表现状态复用 prime 身份；
本轮不生成全身图、不安装候选、不写发布审批。

2026-12-07 新增的确定性 609 平涂后处理结果见
[`productions/609_882_head_style_postpass_20261207/`](productions/609_882_head_style_postpass_20261207/README.md)。
最终候选目录为 `heads_style_balanced_final_1792x1024/`，138 张均为
`1792x1024`。中位平面区域占比从 `0.6466` 提升到 `0.7679`，中位边缘密度从
`0.0562` 降到 `0.0471`，80% 像素主色数从 `13.5` 降到 `4`。该包仍是候选，
因为跨角色相似度硬门禁尚未通过。完整结论见
[`docs/STYLE_REFINEMENT_20261207.md`](docs/STYLE_REFINEMENT_20261207.md)。

1-608 集的 609 定稿风格候选位于
[`productions/609_style_heads_1_608_20261207/`](productions/609_style_heads_1_608_20261207/README.md)。
143 张旧正式头像先按正式 SHA-256 从隔离区逐一找回，再统一处理为
`1792x1024`。中位平面区域占比由 `0.6554` 提升到 `0.7447`，中位边缘密度由
`0.0748` 降到 `0.0647`，80% 主色数由 `37` 降到 `6`。该批仍因跨角色差异、
阶段连续性和 10 张单脸检测失败而保持候选状态。详见
[`docs/STYLE_REFINEMENT_1_608_20261207.md`](docs/STYLE_REFINEMENT_1_608_20261207.md)。

1-608 的 10 角色 × 3 候选提示词/模型试点位于
[`productions/609_style_heads_1_608_pilot_20261207/`](productions/609_style_heads_1_608_pilot_20261207/README.md)。
30 张全部完成单脸检测，但只有 6 张通过确定性 609 风格阈值；联合选择仍有 13 个
跨角色冲突。因此没有扩展到全量 143 张，试点结论见该目录
`reports/summary.md`。

同一批 30 张又经过本地 CPU 609 平涂混合处理，未新增生图请求；80% 主色中位
从 `15` 降到 `3`，风格通过从 `6/30` 提升到 `12/30`。身份下限 `0.20` 下联合
选择覆盖 9/10 个角色，张经被自动排除。该结果仍为试点，不能进入发布。

## 当前数据状态

2026-12-06 的项目状态可以通过一条命令重新核对：

```powershell
py -3 scripts\audit_project_state.py
```

当前结果：

- 两套角色圣经共 249 个角色记录、292 个年龄/状态阶段，合并后为 248 个去重人物。
- 参考审计包含 166 条记录：128 条已验证图像记录、38 个无参考图人物。
- 52 张首选馆藏图和 211 张原始网络参考图；图片来源元数据使用仓库相对路径，
  211/211 张图的路径与 SHA-256 全部有效。
- 60 张身份卡覆盖全部 38 个无参考图人物；六维视觉依据之间的最高相似度为
  `0.1594`，低于 `0.30` 硬阈值。
- 正式人物资产目录当前为 13 张头像、12 张全身图，12/149 个阶段完整。
- 发布契约共 584 项，已批准 16 项，缺失 568 项。
- 34 个 Markdown 文档中的本地链接全部有效。

机器快照见
[`character_refs/_project_state.json`](character_refs/_project_state.json)。

## 主要内容

- `character_refs/`
  - 角色圣经
  - 原始网络参考图
  - 52 张 Wikimedia/Wikidata 首选馆藏图
  - 来源清单、验收报告及人物造型总表
- `assets/`
  - 609-882 集统一风格头像与全身图
- `docs/`
  - 来源等级、风格统一和 609 生产流程说明
- `ai_manifests/`
  - 各阶段头像、全身图生成清单
- `models/`
  - 本地人脸检测模型
- `scripts/`
  - 网络参考采集、Wikimedia 首选来源升级、表格生成脚本
- `tests/`
  - 采集、表格、人物清单及生成流程测试

## 最终表格

- `character_refs/人物造型参考总表.xlsx`
- `character_refs/人物造型参考总表.csv`

Excel 包含：

1. `人物造型总表`：248 个去重人物，含参考图预览、图片文件链接、史书依据、可信等级和想象标注。
2. `AI生成阶段图`：角色各年龄、身份/职业阶段的头像与全身图，图片显示在单元格内，旁边提供原图文件链接。
3. `来源统计`
4. `说明`

当前 248 人中，128 条已验证图像记录覆盖 129 个角色 ID（嘉靖帝与朱厚熜合并为一行），38 人因原图不是人物、来源指向错误人物或属于影视演员照而明确标记“无参考图”。核验清单和逐条证据保存在 `character_refs/_reference_audit.json`。

所有预览图都来自本项目内图片文件。点击“打开参考图”“打开头像”或“打开全身图”单元格，可直接打开对应原始文件。

## 规则

- 不用影视剧、电影、演员饰演照或剧照。
- 历史画像优先大型博物馆数字馆藏、Wikidata 与 Wikimedia Commons。
- 有更高等级来源时替换低等级来源。
- 参考图必须先通过人物/雕像和来源核验；核验清单为 `character_refs/_reference_audit.json`，核验报告见 `docs/REFERENCE_AUDIT_2026-12-05.md`。
- 无画像时查史书外貌描述；仍无记载则使用人物特点生成想象设定，并明确标注。
- 无参考图角色使用 `character_refs/_identity_cards.json` 中的完整身份卡，禁止仅用“方脸、浓眉、胡须”这类短句批量套模板。
- 每张无参考图身份卡包含至少 28 词的独特 `identity_read`、至少 100 字的中文审阅 `review_zh`，以及明确说明身份、年龄、服饰和性格如何塑造造型的 `basis.rationale_zh`。
- 每张无参考图卡必须有六维 `visual_basis`：身份压力、社会剪影、年龄与风化、服饰构造、习惯动作、非通用专属细节；每维至少 5 词，且不得跨角色复用一个维度的原文。
- 每张卡必须同时提供 `structure`、`surface`、`bearing` 三类差异锚点：骨相结构、皮相/毛发/痕迹、体态/颈部/行为气场；三类不能互相替代。
- 身份卡审计会对英文 `identity_read` 做归一化词项 Jaccard 检查，相似度超过 `0.42` 直接失败；中文审阅做三字 shingle 检查，相似度超过 `0.20` 直接失败；跨角色重复锚点同样失败。
- 六维视觉依据合并后的词项 Jaccard 相似度不得超过 `0.30`，防止不同角色虽然换了脸型词，却仍得到同一套服装、动作和情绪剪影。
- 禁止把民族、宗教、残障或道德品格编码成脸型；差异必须来自职业功能、年龄、气候、社会地位、服饰、行为与冲突约束。
- 每张身份卡必须明确标记为项目想象，并记录至少三个最近视觉冲突角色及其不可借用的专属特征；负向提示同时写入这些避让特征。
- 无参考图生成只传 `assets/style/609_style_board_no_face.png` 无脸风格板；带头像的示例会污染无关角色身份，不得作为风格图使用。
- `scripts/audit_identity_cards.py` 是生成前硬门槛；`scripts/audit_no_reference_heads.py` 是无参考图候选图的单人脸和跨角色差异硬门槛。
- 嘉靖帝与朱厚熜合并为同一人物；两位汪直分列为西厂宦官与徽商／海盗。
- 禁止把头像脸部裁切、变形或重锁后直接贴到全身图；人物身份必须在生成阶段自然完成。

## 生成资产风格统一与清理

1-608 旧生成批次与 609 风格基准在分辨率、色彩、光照和构图上有系统差异，且全身图存在头像贴图。现已将整个 1-608 旧批次移出项目：

- 隔离目录：`D:\workspace\ming-dynasty-portrait_quarantine\20261205_style_unification_pass2`
- 审计报告：`character_refs/_asset_quarantine_1_608.json`

609 风格批次随后执行跨人物相似度检查：

- 非亲属跨人物硬阈值：`0.80`
- 同一人物跨阶段最低阈值：`0.50`
- 不符合者头像和全身图一起隔离
- 本轮再隔离 52 个文件、26 个阶段
- 清理报告：`character_refs/_style_cleanup_609_882_pass2.json`
- 清理后审计：`character_refs/_cross_identity_609_882_post_cleanup.json`

该轮清理后曾保留 609 统一风格资产 124 张头像、122 张全身图；后续非 609 参考复核又隔离了不合格产物。当前正式目录状态请以本节下方的数据状态命令为准。历史复核结果：

- 非亲属跨人物相似度违规：`0`
- 头像同人物阶段相似度低于 `0.50`：`0`
- 全身图同人物阶段相似度最低为 `0.4536`（张居正青年／晚年）；两张图的骨相、五官方向和服装轮廓一致，仅年龄、胡须与姿态改变，经人工视觉复核保留
- 14 张全身图因小脸或侧脸未被 YuNet 稳定截取，已逐张人工复核为正常 609 风格构图
- 当前 Excel 阶段表中 12 个阶段完整，137 个阶段因缺少统一风格重制图而明确标记“部分缺失”

详细规则见 `docs/CHARACTER_REFERENCE_SOURCE_POLICY.md`。

## 609 高混淆身份底图重建

使用 New API `gpt-image-2.6-flare` 为 609 集冲突最大的 8 个身份各生成 4 张候选，共 32 张。历史画像角色按“历史头部解剖 → 当前 609 风格”顺序传递参考图；无画像角色只传当前 609 风格参考，并明确要求重新设计身份。

- 最终入选报告的哈希、矩阵与来源记录：`character_refs/_identity_rebuild_flare_selection.json`
- 8 张正式头像：`assets/character_heads/`
- 联合筛选：`4^8 = 65,536` 个组合，全部枚举
- 最大两两 SFace 相似度：`0.51958`，低于硬阈值 `0.55`

正式资产哈希与选择报告逐一吻合后才进入表格。32 张未入选候选、8 张重复入选副本、对照图、生成状态以及覆盖前旧文件全部移出项目，保存在：

```text
D:\workspace\ming-dynasty-portrait_quarantine\20261205_style_unification_pass4_candidates
```

## 609 风格阶段补全

生图开始前先清理候选与 QA 图片。2026-12-05 已将 160 张非最终图片
（183.97 MB）移出项目，包括生成候选、生成备份和 contact sheet。

- 隔离目录：`D:\workspace\ming-dynasty-portrait_quarantine\20261205_generated_and_qa_cleanup`
- 哈希清单：`manifest.json` 与 `manifest.csv`
- 核验结果：160/160 文件存在，SHA-256 全部一致

当前项目正式目录保留 13 张头像、12 张全身图，以及生成所需的来源参考图和 Excel 缩略图。`generated/` 已加入 `.gitignore`，后续只有在正式资产入选后才能移出候选区。

阶段资产按角色圣经中的 137 人、149 个阶段计算。补图前先审计正式目录，只生成缺失阶段：

```powershell
py -3 scripts\plan_missing_stage_assets.py --kind heads --candidates 4
```

头像候选用 `gpt-image-2.6-flare` 直写磁盘，提示词统一包含 609 的墨线、平涂、克制配色与深中性背景。历史画像只提供骨相和年龄依据；已有同角色阶段头像时，优先作为唯一身份锚点。

候选必须同时满足以下硬门槛才安装为正式资产：

- 非亲属跨人物 SFace 相似度不高于 `0.55`。
- 同人物跨阶段相似度不低于 `0.50`。
- 每张图只允许一个可用正脸，且人脸面积不低于 `4096` 像素。
- 选择结果写入报告后才原子复制到正式目录；未入选候选最终统一移入隔离区。

```powershell
py -3 scripts\select_stage_asset_candidates.py `
  --manifest generated\stage_completion\missing_stage_heads.csv `
  --candidates-dir generated\stage_completion\heads_candidates `
  --fixed-dir assets\character_heads `
  --output-dir assets\character_heads `
  --report generated\stage_completion\head_selection.json `
  --install
```

头像齐备后再规划全身图：

```powershell
py -3 scripts\plan_missing_stage_assets.py --kind figures
```

最终发布审计：

```powershell
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_heads `
  --report character_refs\_cross_identity_609_heads.json

py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_figures_v1 `
  --asset-type figures `
  --report character_refs\_cross_identity_609_figures.json

py -3 scripts\audit_stage_consistency.py
```

审计报告中的 `ready_for_release=true` 才表示 149 个阶段全部齐备、元数据完整、阶段一致性通过。

### 非 609 参考图产物清理

`scripts/cleanup_non609_reference_style.py` 只处理 `first_episode != 609`、有现存参考图且已有头像或全身图的阶段。头像同时检查参考相似度、参考排名、单脸、脸区占比和 609 风格；全身图继承同阶段头像结论并检查 609 全身图风格。不合格文件移动到项目外隔离区，609 本尊不参与清理。

```powershell
py -3 scripts\cleanup_non609_reference_style.py
py -3 scripts\cleanup_non609_reference_style.py --execute
```

2026-12-06 当前结果：113 个阶段、226 个产物中，保留待审核 3 个，隔离 223 个。审核清单见
`docs/NON609_REFERENCE_STYLE_CLEANUP_2026-12-06.md`，机器报告见
`character_refs/_non609_reference_style_cleanup.json`。

随后复核发现其中 33 张现存参考图本身错误，包括麻叶中药植物图、影视剧截图、地图、书封和通用画像。这 33 个角色已统一标记为 `no-reliable-portrait`，原图和相关裁剪已隔离，并全部补齐项目化身份卡与人物图描述：

- 人物描述：`docs/NO_REFERENCE_PORTRAIT_DESCRIPTIONS_2026-12-06.md`
- 策展数据：`character_refs/_no_reference_portrait_curation.json`
- 双语身份补全：`character_refs/_no_reference_identity_enrichment.json`
- 执行报告：`character_refs/_no_reference_portrait_curation_report.json`
- 工具：`scripts/curate_no_reference_portraits.py`

首轮错误人物图还有蒋太后、张忠等 4 个旧拒绝角色。现已把其中仍缺卡的蒋太后、张忠也纳入策展和双语身份卡流程；2026-12-08 又将剧照误配的仇鸾纳入同一流程，当前 38 个无参考图人物全部有完整身份卡。

```powershell
py -3 scripts\curate_no_reference_portraits.py
py -3 scripts\curate_no_reference_portraits.py --execute
```

### 413 处理

2026-12-05 出现的 `413 Payload Too Large` 来自本地模型代理
`http://127.0.0.1:57321/v1/responses`，上游为
`deepseek-flash / chatCompletions`，不是项目生图接口。会话历史中的内联图片被代理重放后超过上游体积限制。处理方式是停止重试同一会话，保留磁盘上的清单、状态和哈希，从本 README 的命令继续；详见
`docs/413_INCIDENT_20261205.md`。

2026-12-08 的重复故障已确认是供应商 nginx 拒绝超大上游请求。Codex++ 本地
`helperMaxRequestBodyMib` 已为 128 MiB，继续调大无效。根治保护会把内联
base64 图片落盘、按 SHA-256 去重并替换为本地路径引用，不再向上游发送图片
字节；安装和验证方式见
`docs/413_ROOT_CAUSE_AND_GUARD_20261208.md`。

## 重建表格

```powershell
py -3 scripts\build_character_reference_table.py
```

## 候选评分与质量淘汰

审片页会把 `review/head_review/candidate_quality.json` 中的评分绑定到每张候选图：

- 综合分为 0–100；
- 有可靠参考脸时，按身份匹配 45%、风格一致度 40%、面部质量 15% 计分；
- 有参考池但身份或正脸不可测时直接判为不合格，纯风格分不能再冒充综合高分；
- 头图风格一致度同时比较绝对 609 风格指标与同阶段定稿样本，明显偏离时总分封顶 44.9；
- 没有可靠参考脸时，按风格一致度 60%、面部质量 40% 计分，并在详情中明确标注；
- 候选卡按“已定稿优先，其余按分数从高到低”展示；
- 头图与全身图分别使用 `1792×1024` 和 `736×1312` 的格式与风格门槛；
- `review/head_review/candidates/` 中生成的全身候选会进入页面“全身图”视图。

后台刚生成、尚未进入质量清单的新图只显示“未评分”，不会再显示成 `0` 或纯风格高分；下一次审计会将其固化。

先生成审计报告，不移动文件：

```powershell
py -3 scripts\audit_review_candidate_quality.py --workers 4
```

确认报告后执行淘汰：

```powershell
py -3 scripts\audit_review_candidate_quality.py --workers 4 --apply
```

明显不合格的候选会从审片源目录移入
`review/head_review/rejected_candidates/`，页面不再展示；审计记录保留原路径、SHA-256、评分、分项指标和淘汰原因。已定稿候选、正式发布资产和 `selected/` 资产永远受保护，即使自动指标偏低也不会移动。

## 测试

```powershell
py -3 -m unittest tests.test_collect_character_references
py -3 -m unittest tests.test_reference_audit
py -3 -m unittest tests.test_build_character_reference_table
py -3 -m unittest tests.test_cleanup_non609_reference_style
py -3 -m unittest tests.test_curate_no_reference_portraits
py -3 scripts\audit_project_state.py
py -3 -m unittest discover -s tests
```
