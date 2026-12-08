# 1-608 人物头图 609 定稿风格修正

本目录保存 1-608 集 143 个正式人物阶段的 609 风格重处理候选。

## 交付内容

- 最终候选：`heads_final_1792x1024/`
- 正式母版恢复件：`masters_1344x768/`
- 5 张批次接触表：`contacts/`
- 交付计划：`delivery_plan.json`
- 风格审计：`reports/style_final.json`
- 身份审计：`reports/cross_identity_final.json`
- 母版哈希恢复记录：`reports/master_collection.json`
- 后处理记录：`reports/postprocess.json`

143 张最终候选全部为 `1792x1024` PNG，哈希唯一。

## 母版来源

仓库当前的 `assets/character_heads_1_608/` 已不存在。143 张旧正式头像保存在项目外
隔离区，不能按文件名随意挑选。本次使用
`character_refs/_character_heads_1_608_metadata.json` 中每张正式图片的 SHA-256
逐一找回母版：

- 期望：143
- 匹配：143
- 缺失：0
- 记录：`reports/master_collection.json`

## 风格变化

| 指标 | 旧正式母版中位 | 最终候选中位 |
| --- | ---: | ---: |
| 平面区域占比 | 0.6554 | 0.7447 |
| 边缘密度 | 0.0748 | 0.0647 |
| 覆盖 80% 像素的主色数 | 37 | 6 |

旧母版只有 14/143 达到当前 609 确定性风格阈值；最终候选为 50/143，其余 93 张
因复杂冠服、头饰、胡须或线条仍标记为 `review_required`。

## 身份边界

最终候选没有通过完整发布硬门禁：

- 可测身份：133
- 检测失败：10
- 非亲属跨角色相似违规：57
- 同角色阶段连续性不足：17

旧母版直接审计为 55 个跨角色违规、9 个检测失败和 18 个阶段连续性问题。因此
本次主要解决的是 609 平涂表面，旧批次已有的身份错误仍必须单独修复。

## 发布边界

- 不得直接覆盖 `assets/character_heads_1_608/`。
- 不得写入 `_release_approvals.json`。
- 不得进入下游动画发布清单。
- 只有通过单脸、跨角色差异、阶段连续性、609 风格和人工复核后才能正式安装。

## 复现

```powershell
py -3 scripts\build_1_608_style_postpass.py collect
py -3 scripts\build_1_608_style_postpass.py build

py -3 scripts\audit_cross_identity.py `
  --bible character_refs\_character_bible_1_608.json `
  --heads-dir productions\609_style_heads_1_608_20261207\heads_final_1792x1024 `
  --report productions\609_style_heads_1_608_20261207\reports\cross_identity_final.json

py -3 scripts\build_1_608_style_postpass.py finalize
```
