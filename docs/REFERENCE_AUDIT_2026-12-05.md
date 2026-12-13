# 人物参考图核验记录（2026-12-05）

## 范围与结论

本次核验覆盖 `人物造型参考总表` 中原先有参考图的全部 133 行人物记录。逐图检查后确认：

- 129 张可用：画面为人物画像、人物线描、人物塑像或明确以单个人物为主体的历史插图。
- 4 张不可用：已从表格中移除图片和来源，参考类型改为“无参考图”，并在备注中写明原因。
- 133 条本地图片的来源元数据均可追溯；核验明细和本地文件 SHA-256 保存在 `character_refs/_reference_audit.json`。

核验后的总表共有 248 人，其中 129 人有参考图、119 人采用完全想象设定、4 人因参考图核验失败或不符合来源规则而明确标记“无参考图”。

## 来源核验方法

百度百科来源共 72 条，使用百度百科词条接口逐一核对当前词条标题、封面图 URL 和本地采集记录。所选出的人物记录均能精确匹配。

Wikimedia/Wikidata 来源共 57 条，逐一核对 Commons 文件页标题、说明和图片来源。50 个本地文件与远端原文件 SHA-1 完全一致；7 个大尺寸馆藏原图在项目中保存为缩放副本，使用远端缩略图进行视觉比对，灰度相关性均高于 0.999、PSNR 均高于 52。

其余 4 条来自搜索结果页。原始页面均可访问，图片标题明确指向对应人物；逐图确认画面为人物或人物雕像。

## 移除的参考图

| 人物 | 原来源 | 移除原因 |
| --- | --- | --- |
| 张忠 | Commons `张忠翰的将军池 创建兵团农十师 - panoramio.jpg` | 画面是将军池风景，不含张忠本人或人物雕像 |
| 蒋太后 | Commons `孝洁肃皇后陈氏.jpg` | 文件明确为孝洁肃皇后陈氏，并非蒋太后 |
| 马林 | Commons `SneevlietMerkelbach.jpg` | 文件明确为 Henk Sneevliet 照片，并非明末将领马林 |
| 邵大侠 | 百度百科词条封面 | 封面为现代影视人物特写，反向图搜主要命中演员和影视画面，违反演员照/剧照禁用规则 |

## 防回归机制

`scripts/build_character_reference_table.py` 现在默认读取 `character_refs/_reference_audit.json`。只有同时满足以下条件的图片才能进入总表：

1. 核验状态为 `verified`。
2. `person_or_statue` 为 `true`。
3. 核验记录中的本地文件路径与采集清单中的路径完全一致。

未出现在核验清单中的新图片会按未核验处理，不会自动进入表格。重建总表：

同时，4 个失败角色已从角色圣经中清空 `reference_file` 和 `reference_url`，状态改为 `rejected-reference`；原图路径、来源和失败原因保留在 `rejected_reference` 字段中。后续重新采集参考图时，`apply_manifest_to_bibles` 不会把已拒绝图片重新写回角色圣经。当前生效的头像与全身图 AI 清单也已清空这 4 个角色对应的 `ref_image`。

```powershell
py -3 scripts\build_character_reference_table.py
```

验证核验清单、文件哈希与总表一致性：

```powershell
py -3 -m unittest tests.test_reference_audit
py -3 -m unittest tests.test_build_character_reference_table
```

## 2026-12-06 补充复核

后续目视复核发现，原核验主要证明了“来源页面可访问、标题含人物名”，但不能证明图片画面真的是该人物。本轮重点复核 `609-882` 非 609 参考图，新增判定并移除 33 张高风险图片，包括：

- 同名异物：麻叶中药植物图。
- 影视剧照：王翠翘、夏正、王夫人、赵文华、徐惟学、郑国泰、张差、杜松、李选侍、王化贞、崔呈秀等。
- 非人物肖像：地图、海战图、书封、墓地、牌坊、关系图和环境照片。
- 错人物或通用图：陈东、尼堪外兰、李太后、王大臣、王安、郑贵妃等。

处理结果：

- 33 个角色统一标记为 `no-reliable-portrait`。
- 33 个角色的 `reference_file`、`reference_url` 和图像哈希字段全部清空。
- 33 张原图和 7 张由错误参考图裁出的头像参考已移入
  `D:\workspace\ming-dynasty-portrait_quarantine\20261206_reference_quality_rejection`。
- `_reference_audit.json` 当前保留 `128` 张可用图和 `37` 条拒绝记录。
- `_character_reference_manifest.json` 当前为 `216` 张已收集、`33` 个明确缺失。
- 33 个角色全部补齐项目化 `identity_card` 和 `portrait_description`。
- 身份卡审计：`57/57` 通过，问题 `0`。

人物描述与使用规则：

- `docs/NO_REFERENCE_PORTRAIT_DESCRIPTIONS_2026-12-06.md`
- `character_refs/_no_reference_portrait_curation.json`
- `character_refs/_no_reference_portrait_curation_report.json`

复现命令：

```powershell
py -3 scripts\curate_no_reference_portraits.py
py -3 scripts\curate_no_reference_portraits.py --execute
```

## 2026-12-08 追加复核

仇鸾原先使用的 `character_refs/web_source/chou_luan_reference.webp` 是腾讯新闻页面中的影视人物剧照，
不能作为历史人物参考。该角色现统一标记为 `no-reliable-portrait`：

- 两套角色圣经已清空 `reference_file`、`reference_url` 和参考图哈希。
- 采集清单保留旧来源元数据与拒绝原因，但活动字段已清空。
- 头像和全身图生成清单的 `ref_image` 已清空。
- 总表参考类型已改为“无参考图”。
- 原图已移至可恢复隔离区：
  `D:\workspace\ming-dynasty-portrait_quarantine\20261206_reference_quality_rejection\chou_luan_reference.webp`。
- 仇鸾已补齐项目化身份卡；当轮身份卡总数为 `60`，无参考图人物为 `38`。
- 当轮审计状态为 `166` 条记录、`128` 张已验证图、`38` 条拒绝记录、`211` 张原始网络参考图。

## 2026-12-10 非人物与不可识别参考图清理

总表已经判定为无参考图、但角色圣经仍保留 `reference_file` 的冲突共涉及
`82` 个唯一角色和 `82` 个文件，包括郭子兴、曾铣、胡惟庸、陈友谅等。
这些文件的画面不能通过单人物与目标身份核验，继续保留会让网页和下游生成继续
把非人物或错人物图片当成参考。

本轮处理结果：

- `82` 个文件全部移入
  `D:\workspace\ming-dynasty-portrait_quarantine\20261210_non_person_reference_cleanup\`；
- `82` 个角色统一标记为 `no-reliable-portrait`；
- `reference_file`、`reference_url`、图片 URL、哈希和采集字段全部清空；
- 原路径、SHA-256、来源与拒绝原因保存在 `rejected_reference`；
- 参考审计新增 `82` 条拒绝记录；随后恢复郭子兴、李善长、陈友谅和徐寿辉四张
  用户补充人物参考，当前为 `248` 条记录、`131` 张已验证图、`117` 条拒绝记录；
- 新生成的 `66` 张身份卡全部通过身份卡审计；当前身份卡总数为 `126`；
- 当前原始网络参考图为 `132` 张，且 `132/132` 路径与 SHA-256 一致；
- AI 生成清单移除 `172` 条旧引用；`83` 条当前规划行改为无人物风格板描述模式。

完整角色清单、原文件哈希与隔离路径见
`docs/NON_PERSON_REFERENCE_CLEANUP_20261210.md` 和
`character_refs/_non_person_reference_cleanup_20261210.json`。郭子兴、李善长、陈友谅和徐寿辉的
补充来源、裁剪与哈希见 `docs/USER_REFERENCE_RESTORE_20261210.md`。

复现命令：

```powershell
py -3 scripts\purge_unapproved_references.py
py -3 scripts\purge_unapproved_references.py --execute
py -3 scripts\build_character_reference_table.py
py -3 scripts\audit_project_state.py --output character_refs\_project_state.json
```

## 2026-12-11 赵文华用户指定参考

用户确认 `candidate_01_f1508438.png` 就是赵文华参考图，并明确要求胡宗宪的正式
参考图保持不动。

- 赵文华参考入库：`character_refs/web_source/zhao_wenhua_reference.png`
- 赵文华 SHA-256：
  `f15084381b3f4e8a84d993bf20ba24d26d34edf6837c3fddf45fbce0cfee3abf`
- 赵文华来源：`https://www.baike.com/wiki/%E8%B5%B5%E6%96%87%E5%8D%8E`
- 胡宗宪正式参考保持：
  `character_refs/web_source/hu_zongxian_reference.jpg`
- 胡宗宪 SHA-256：
  `6e2f6d29cfdd32dc9a4737b4c575dbc678be5b010e661ca0dc205cb8bc2342c5`
- `hu_zongxian` 的 baike.com 候选图被用户否认为身份参考，不再采用。

恢复清单、候选决定与文档：

- `character_refs/_user_reference_restore_20261211.json`
- `character_refs/_user_reference_restore_report_20261211.json`
- `character_refs/_baike_candidate_review_20261211.json`
- `docs/USER_REFERENCE_RESTORE_20261211.md`
- `docs/BAIKE_COM_REFERENCE_CANDIDATES_20261210.md`

复现命令：

```powershell
py -3 scripts\restore_user_references.py `
  --spec character_refs\_user_reference_restore_20261211.json `
  --report character_refs\_user_reference_restore_report_20261211.json `
  --markdown docs\USER_REFERENCE_RESTORE_20261211.md `
  --execute
py -3 scripts\build_character_reference_table.py
py -3 scripts\audit_project_state.py --output character_refs\_project_state.json
```
