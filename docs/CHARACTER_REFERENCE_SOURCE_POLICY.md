# 人物网络参考图与造型表规则

## 生成资产相似度清理

`scripts/audit_reference_similarity.py` 使用 YuNet + SFace 检查 1-608 已生成资产：

- 头像与历史参考图比较，低相似阈值 `0.05`
- 全身图与同阶段生成头像比较，低相似阈值 `0.65`
- 非单脸、无法识别单脸或明显低相似的文件移出项目

检测确认 1-608 旧批次整体不符合 609 风格，已整批移入 `D:\workspace\ming-dynasty-portrait_quarantine\20261205_style_unification_pass2`。首轮阈值检测报告保留在 `character_refs/_asset_quarantine_1_608.json`。

保留的 609 风格批次继续执行 `scripts/audit_cross_identity.py`：

- 非亲属跨人物相似度阈值 `0.80`
- 同一人物跨阶段相似度阈值 `0.50`
- 再隔离 52 个文件、26 个阶段到 `D:\workspace\ming-dynasty-portrait_quarantine\20261205_style_unification_pass3_609`
- 清理报告：`character_refs/_style_cleanup_609_882_pass2.json`
- 清理后审计：`character_refs/_cross_identity_609_882_post_cleanup.json`
- 头像终检：`character_refs/_cross_identity_609_882_heads_final.json`
- 全身图终检：`character_refs/_cross_identity_609_882_figures_final.json`

该轮清理后曾保留 609 统一风格资产 124 张头像、122 张全身图；后续非 609 参考复核又隔离了不合格产物。当前正式目录为 13 张头像、12 张全身图、12/149 个完整阶段，可用 `scripts/audit_project_state.py` 重新核对。该轮头像与全身图的非亲属跨人物相似度违规均为 `0`，头像同人物阶段违规为 `0`。张居正青年／晚年的全身图阶段相似度为 `0.4536`，视觉上骨相、五官方向和服装轮廓一致，只是年龄和胡须改变，经人工复核保留。另有 14 张全身图因小脸或侧脸未被 YuNet 稳定截取，已逐张人工确认其构图和 609 风格。

有明确血缘关系的角色允许保留相承的面部特征，例外组包括明朝朱氏皇族、努尔哈赤家族、严嵩／严世蕃、李成梁／李如松／李如柏、徐达／徐辉祖。无明显血缘关系的角色仍执行跨人物硬阈值。

### 非 609 参考图产物清理

`scripts/cleanup_non609_reference_style.py` 对 `first_episode != 609`、角色圣经中存在参考图且已经生成头像或全身图的阶段执行统一复核：

- 头像参考相似度阈值 `0.30`。
- 目标角色参考排名必须为第 1。
- 头像 609 风格相似度阈值 `0.50`。
- 头像脸区占比阈值 `3%`，且必须恰好检测到一张可用脸。
- 全身图继承同阶段头像的参考结论，并以 609 全身图为风格基线。
- 任何参考图不可测、低相似、非第一名、多脸、小脸或风格不达标的产物均隔离。
- `first_episode=609` 的资产不进入清理范围。

2026-12-06 执行结果为 113 个阶段、226 个产物：

- 高相似度且风格一致、保留待人工审核：3 个产物，其中 2 个头像、1 张全身图。
- 隔离：223 个产物，其中 111 个头像、112 张全身图。
- 报告：`character_refs/_non609_reference_style_cleanup.json`
- 人工审核清单：`docs/NON609_REFERENCE_STYLE_CLEANUP_2026-12-06.md`
- 审核接触表：`character_refs/_non609_reference_style_review_contact.jpg`
- 隔离接触表：`character_refs/_non609_reference_style_quarantine_contact.jpg`
- 隔离目录：`D:\workspace\ming-dynasty-portrait_quarantine\20261206_non609_reference_style_cleanup`

复现命令：

```powershell
py -3 scripts\cleanup_non609_reference_style.py
py -3 scripts\cleanup_non609_reference_style.py --execute
```

### 参考图正确性补充复核

`scripts/curate_no_reference_portraits.py` 处理“图片存在且人物名匹配，但画面并非目标人物”的语义错误。2026-12-06 已确认并移除 33 张高风险参考图：

- 同名异物，如“麻叶”中药植物图。
- 演员照、影视剧截图和舞台剧照。
- 地图、战场、书封、墓地、牌坊、关系图和环境照片。
- 错人物、通用官员图和无来源现代插画。

这些角色统一使用：

- `reference_status = no-reliable-portrait`
- 空 `reference_file` / `reference_url`
- `rejected_reference` 保留原路径、原来源、失败代码、原因和隔离路径
- 完整 `identity_card`
- `portrait_description`，明确标注项目想象与“不主张历史真人长相”

生成时只允许使用 `assets/style/609_style_board_no_face.png`。禁止继续使用 `360-image-search` 结果恢复这些角色身份。

### 无参考图双语文案与差异化硬门槛

无参考图角色不代表可以随手编一张“古装脸”。身份卡先由用户提供的角色身份、阶段年龄、服饰轮廓和性格经历推导，再写可见造型；不得借用演员、影视截图或同名搜索结果反推历史真人长相。

每张无参考图卡必须满足：

- `review_zh`：至少 100 个中文字符，分别说明骨相、五官、皮相/毛发、体态和服饰如何区分该人物。
- `basis.rationale_zh`：至少 80 个中文字符，并明确覆盖身份、年龄、服饰和性格四类依据。
- `visual_basis`：必须同时包含 `identity_pressure`、`social_silhouette`、`age_and_weathering`、`costume_construction`、`habitual_motion`、`non_generic_detail` 六维，每维至少 5 词。
- `differentiation.anchors.structure`：不可与他人重复的骨相/比例识别点。
- `differentiation.anchors.surface`：不可与他人重复的皮相、毛发、伤痕、年龄或风化识别点。
- `differentiation.anchors.bearing`：不可与他人重复的颈肩、体态、视线或动作识别点。
- `visual_conflicts`：至少三个近似角色及其保留特征，生成负向提示必须携带这些避让项。
- 英文 `identity_read` 仍是生图主提示；中文 `review_zh` 用于人工审阅和发布说明，不替代英文生成字段。

自动审计阈值：

- 英文 `identity_read` 归一化词项 Jaccard 相似度不得高于 `0.42`。
- 中文 `review_zh` 三字 shingle Jaccard 相似度不得高于 `0.20`。
- 六维 `visual_basis` 合并词项 Jaccard 相似度不得高于 `0.30`；任一维度原文也不得跨角色重复。
- 任一角色的三类锚点都必须非空，同一轴上的归一化文本不得跨角色重复。
- `scripts/audit_identity_cards.py` 输出必须为 `accepted` 且 `issues = 0`，否则禁止生成。

数据源与产物：

- 人工补全源：`character_refs/_no_reference_identity_enrichment.json`
- 合并后身份卡：`character_refs/_identity_cards.json`
- 审计报告：`character_refs/_identity_cards_audit.json`
- 中文审阅表：`docs/NO_REFERENCE_PORTRAIT_DESCRIPTIONS_2026-12-06.md`

当前 116 个无参考图人物均有身份卡；共 126 张身份卡参与跨角色差异审计。

## 目标

所有角色都必须先取得可追溯的网络视觉资料，再进入头像、全身图和视频生成。禁止把文字 DNA、旧生成图、影视剧照或同名搜索结果直接当成历史人物依据。

当前覆盖两套角色圣经的 249 个角色记录、292 个年龄/状态阶段；合并同一人物后为 248 个去重人物。人工审阅表为：

- `character_refs/人物造型参考总表.xlsx`
- `character_refs/人物造型参考总表.csv`

“嘉靖帝”和“朱厚熜”在表中合并为“朱厚熜（嘉靖帝）”一行。两位同名的汪直分别显示为“汪直（西厂宦官）”和“汪直（徽商／海盗）”。

## 来源等级

1. **A 级**：大型博物馆数字馆藏、Wikidata P18、Wikimedia Commons、中文维基历史人物条目图。
2. **B 级**：标题明确为画像、坐像、立像、雕像或铜像的搜索结果。
3. **C 级**：百度百科或快懂百科（baike.com）历史人物词条图，仅用于补缺，发布前必须人工核验。
4. **D 级**：可核实的正史外貌记载，如《明史》原文。
5. **E 级**：没有可靠画像和史载外貌，根据人物身份、年龄、性格及服饰特点生成想象设定。

同一人物存在多个来源时，A 级优先替换 B/C 级。影视剧、电影截图、演员饰演照、宣传剧照不得进入表格或生成链路。

当前已在 Wikimedia/Wikidata 批量核查并替换 52 个角色为 A 级来源，其中 7 条元数据明确注明来自故宫博物院、南京博物院或其他博物馆馆藏。

2026-12-05 首轮已逐图核验 133 条原参考图，当时保留 129 条并移除 4 条。2026-12-06 的补充复核又移除 33 条错误参考图，2026-12-08 再移除仇鸾的影视人物剧照；2026-12-10 隔离了角色圣经中仍残留、但总表未接受的 82 张非人物或无法证明身份的参考图，包括郭子兴，随后按用户直接来源恢复郭子兴、李善长、陈友谅和徐寿辉。2026-12-11 用户确认赵文华的 baike.com 候选图 `candidate_01_f1508438.png` 为正式参考，胡宗宪继续使用原有 Commons 参考图且未改动。当前汇总为 248 条审计记录、132 条已验证图像记录、116 个无参考图人物。baike.com 的其余补缺候选另存 `character_refs/_review_candidates/2026-12-10_baike_com/`，在人工确认前不计入已验证数量；处理记录见 `docs/BAIKE_COM_REFERENCE_CANDIDATES_20261210.md` 和 `docs/USER_REFERENCE_RESTORE_20261211.md`。核验明细、本地文件 SHA-256 与来源页面记录在 `character_refs/_reference_audit.json`，完整结论见 `docs/REFERENCE_AUDIT_2026-12-05.md`、`docs/REFERENCE_IMAGE_RECHECK_2026-12-06.md`、`docs/NON_PERSON_REFERENCE_CLEANUP_20261210.md`、`docs/USER_REFERENCE_RESTORE_20261210.md` 和 `docs/USER_REFERENCE_RESTORE_20261211.md`。

表格生成器默认读取核验清单并采用 fail-closed 策略：核验状态不是 `verified`、画面确认字段不是 `true`，或本地文件路径与清单不一致时，图片不会进入总表。

## 落盘位置

- 原始网络参考：`character_refs/web_source/`
- 馆藏/Commons 首选图：`character_refs/preferred_refs/`
- 首选来源清单：`character_refs/preferred_refs/_manifest.json`
- 原始来源清单：`character_refs/web_source/_character_reference_manifest.json`
- 完整性报告：`character_refs/web_source/_character_reference_report.json`
- 元数据审计：`character_refs/web_source/_image_metadata.json`；所有路径必须相对仓库根目录，避免迁移后失效

如外部工具生成了绝对路径，执行：

```powershell
py -3 scripts\canonicalize_image_metadata.py `
  character_refs\web_source\_image_metadata.json
```

`scripts/audit_project_state.py` 会同时检查 214 张来源图的路径、文件存在性与 SHA-256。

Excel 的“图像预览”列直接嵌入单元格，不是只放图片路径。无可靠单人画像的单元格显示“无可靠画像”。

`AI生成阶段图` 工作表按“角色 × 年龄/身份阶段”列出已有生成资源。当前正式目录状态：

- 13 张头像
- 12 张全身图
- 头像与全身图均嵌入预览单元格
- 相邻单元格提供可点击的原始图片文件链接
- 12 个阶段头像与全身图均完整，137 个阶段因统一风格重制资产缺失而在表中明确标记“部分缺失”

609 高混淆身份的 32 张候选经过全组合 SFace 筛选，只把 8 张最终头像留在项目。入选哈希与相似度矩阵保存在 `character_refs/_identity_rebuild_flare_selection.json`；未入选候选、重复入选副本、对照图、状态文件和覆盖前备份保存在 `D:\workspace\ming-dynasty-portrait_quarantine\20261205_style_unification_pass4_candidates`。

## 图表字段

- 人物、角色 ID、首登场
- 参考类型
- 长相描述
- 服饰与年龄
- 史书依据、图像/资料依据
- 来源链接
- 可信等级
- 是否含想象
- 备注

有史书原文的条目必须写明篇名、原文和来源链接。无史载时，描述会明确写明“未见可靠单人画像或可核实正史外貌记载”，再给出想象设定。

## 首选来源采集

```powershell
py -3 scripts\collect_preferred_references.py `
  --proxy http://127.0.0.1:10808 `
  --workers 1
```

指定人物补查：

```powershell
py -3 scripts\collect_preferred_references.py `
  --proxy http://127.0.0.1:10808 `
  --only jiajing `
  --only zhang_juzheng `
  --only qi_jiguang
```

仅根据已下载首选图重建清单：

```powershell
py -3 scripts\collect_preferred_references.py --existing-only `
  --proxy http://127.0.0.1:10808
```

## 表格生成

```powershell
py -3 scripts\build_character_reference_table.py
```

表格生成器会：

1. 优先读取 `preferred_refs/_manifest.json`。
2. 合并同一人物的多个角色 ID。
3. 排除影视剧和泛场景图。
4. 对低级别补缺图执行单脸检测；零脸、多脸和场景图不进入图片列。
5. 将预览图嵌入 Excel 单元格。

## 验收

```powershell
py -3 scripts\build_character_reference_table.py
py -3 scripts\audit_cross_identity.py `
  --cross-threshold 0.80 `
  --stage-threshold 0.50 `
  --report character_refs\_cross_identity_609_882_heads_final.json
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_figures_v1 `
  --cross-threshold 0.80 `
  --stage-threshold 0.50 `
  --report character_refs\_cross_identity_609_882_figures_final.json
py -3 -m unittest tests.test_build_character_reference_table
py -3 -m unittest tests.test_collect_character_references
py -3 -m unittest discover -s tests
```

硬性要求：

- 表格中不得出现影视剧、电影、演员照或剧照
- 有更高等级来源时必须替换低等级来源
- 图片必须嵌入 Excel 单元格
- 史书描述必须给出篇名、原文与来源
- 想象设定必须明确标记
- “嘉靖帝”和“朱厚熜”不得拆成两行
