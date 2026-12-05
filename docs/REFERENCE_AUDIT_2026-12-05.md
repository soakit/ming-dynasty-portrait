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
