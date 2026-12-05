# 明朝人物造型资料库

本目录是《明朝那些事儿》动画人物造型资料的独立项目。

## 主要内容

- `character_refs/`
  - 角色圣经
  - 原始网络参考图
  - 52 张 Wikimedia/Wikidata 首选馆藏图
  - 来源清单、验收报告及人物造型总表
- `assets/`
  - 1-608 集头像与全身图
  - 609-882 集头像与全身图
- `generated/identity_rebuild/`
  - 已生成的替代头像候选与选取记录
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

## 1-608 生成资产首轮清理

使用 `scripts/audit_reference_similarity.py` 对 1-608 的 143 个阶段头像与全身图执行身份相似度和单脸检测。

- 头像对照历史参考图，阈值 `0.05`
- 全身图对照同阶段生成头像，阈值 `0.65`
- 非单脸、无法提取人脸或低于阈值者移出项目
- 本轮隔离 40 个文件：23 个头像、17 张全身图
- 隔离目录：`D:\workspace\ming-dynasty-portrait_quarantine\20261205_reference_similarity_pass1`
- 审计报告：`character_refs/_asset_quarantine_1_608.json`

清理后剩余 269 张头像、274 张全身图；缺失阶段在 Excel 中标记为“部分缺失”。

详细规则见 `docs/CHARACTER_REFERENCE_SOURCE_POLICY.md`。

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
