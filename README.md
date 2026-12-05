# 明朝人物造型资料库

本目录是《明朝那些事儿》动画人物造型资料的独立项目。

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

所有预览图都来自本项目内图片文件。点击“打开参考图”“打开头像”或“打开全身图”单元格，可直接打开对应原始文件。

## 规则

- 不用影视剧、电影、演员饰演照或剧照。
- 历史画像优先大型博物馆数字馆藏、Wikidata 与 Wikimedia Commons。
- 有更高等级来源时替换低等级来源。
- 无画像时查史书外貌描述；仍无记载则使用人物特点生成想象设定，并明确标注。
- 嘉靖帝与朱厚熜合并为同一人物；两位汪直分列为西厂宦官与徽商／海盗。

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

清理后项目内只保留 609 统一风格资产：124 张头像、122 张全身图。Excel 中 246 张阶段预览全部嵌入单元格。复核结果：

- 非亲属跨人物相似度违规：`0`
- 头像同人物阶段相似度低于 `0.50`：`0`
- 全身图同人物阶段相似度最低为 `0.4536`（张居正青年／晚年）；两张图的骨相、五官方向和服装轮廓一致，仅年龄、胡须与姿态改变，经人工视觉复核保留
- 14 张全身图因小脸或侧脸未被 YuNet 稳定截取，已逐张人工复核为正常 609 风格构图
- Excel 阶段表中 122 个阶段完整，170 个阶段因缺少统一风格重制图而明确标记“部分缺失”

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

## 重建表格

```powershell
py -3 scripts\build_character_reference_table.py
```

## 测试

```powershell
py -3 -m unittest tests.test_collect_character_references
py -3 -m unittest tests.test_build_character_reference_table
py -3 -m unittest discover -s tests
```
