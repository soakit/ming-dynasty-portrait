# 610-620 缺全身图候选

本批以 `review/head_review/state/finalizations.json` 和
`character_refs/_release_approvals.json` 为准，覆盖 18 个 609-882 阶段。
2026-12-09 按“候选全身图必须是正脸，定稿全身图不得删除”的要求重做：
每阶段新增 3 张严格正脸候选，共 54 张；每阶段原有 1 张定稿全身图继续保留。

## 结论

- 生成链路：`new-api-muse / muse-image`
- 输入顺序：`[image1]` 当前阶段定稿头图，`[image2]` 无脸 609 风格板
- 批次：`20261209T091530Z`
- 画布：`736x1312`
- 阶段覆盖：18/18
- 新候选覆盖：54/54
- 唯一 SHA-256：54/54
- 近重复图：0
- 正脸联合门禁通过：54/54
- 身份联合门禁通过：54/54
- 自动失败：0
- 定稿全身图保留：18/18
- 主审阅目录：`review/head_review/candidates/`
- 每阶段新候选：恰好 3 张，另保留 1 张定稿全身图
- 旧非定稿候选隔离：36 张

旧非定稿候选已移入
`review/head_review/rejected_candidates/productions/610_620_missing_figures_20261208/superseded_nonfrontal/`，
不再进入审片池。历史 flare、Muse 原始批次和失败变体保留在
`candidate_alternates/`、`muse_candidates/`、`muse_candidates_revised/`，
只作为生成审计追溯，不是当前活动候选。

## 覆盖角色

| 角色 | 阶段 | 候选 |
| --- | --- | ---: |
| 仇鸾 | 失势 | 3 |
| 张居正 | 青年、首辅、晚年 | 9 |
| 徐阶 | 青年、中年、老年 | 9 |
| 杨博 | 壮年 | 3 |
| 高拱 | 青年、执政、晚年 | 9 |
| 沈炼 | 直谏、流放 | 6 |
| 杨继盛 | 壮年 | 3 |
| 张经 | 总督 | 3 |
| 李天宠 | 巡抚 | 3 |
| 赵文华 | 壮年 | 3 |
| 胡宗宪 | 壮年 | 3 |

## 自动门禁

逐张检查：

- PNG 可解码且尺寸为 `736x1312`
- YuNet 正脸数量为 1
- 人脸面积不少于 `4096` 像素
- 人脸高度不少于全身高度的 `7.5%`
- 鼻尖相对双眼中心偏移不高于 `0.15`
- 双眼滚转角度不高于 `8°`
- 与当前阶段定稿头图的 SFace 相似度不少于 `0.50`
- 角色级身份排名第一
- 第一身份相对第二身份的边际不少于 `0.05`
- 全批 SHA-256 唯一，无近重复

全部 54 张新候选通过以上门禁。沈炼直谏与流放共用同角色身份，因此身份排名
按角色聚合，再单独检查目标阶段相似度，避免把同角色另一阶段误判为竞争者。

## 审阅

启动工作台：

```powershell
py -3 scripts\head_review_app.py
```

打开 `http://127.0.0.1:8765/`，把剧集范围设为 610-620，将资产类型切到
“全身图”。每个目标阶段会显示三张新正脸候选和一张受保护的定稿全身图。
选择新候选后点“定稿此图”。

接触表：

- `frontal_contacts/contact_01.jpg` 至 `contact_06.jpg`

机器数据：

- `manifests/figure_candidates_frontal.csv`
- `reports/frontal_qa.json`
- `reports/frontal_delivery_summary.json`

## 复现

正脸清单一键重建：

```powershell
py -3 scripts\build_610_620_frontal_figures.py plan `
  --stamp 20261209T091530Z
```

工作台测试：

```powershell
py -3 -m unittest tests.test_head_review_app -v
py -3 -m unittest tests.test_build_610_620_frontal_figures -v
node --test tests/test_head_review_ui.mjs
```
