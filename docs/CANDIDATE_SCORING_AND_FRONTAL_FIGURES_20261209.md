# 候选评分修正与 610-620 正脸全身图批次

## 1. 严嵩头图异常高分的原因

旧批次把无法测得正脸或身份嵌入的候选降级成“仅风格分”。风格指标本身只读取
平涂比例、边缘密度和主色数，因此一张脸已经不可用于身份比较、但画风平滑的图仍可
拿到 90 分以上。严嵩 `x045/x055/x065/rm18` 等文件就是这种错误路径。

另一个问题是旧质量清单没有算法版本号，修正代码后页面仍会复用历史 94 分结果。

## 2. 当前评分规则

- 质量清单使用 `quality_version=2`；旧版分数自动失效并被重新计算。
- 有角色/阶段参考池的候选必须同时得到可测正脸和身份相似度。
- 正脸不可测记为 `face_unmeasurable`，身份不可测记为
  `identity_unmeasurable`，总分归零并进入不合格。
- 头图风格分由“绝对 609 风格质量”和“与同阶段定稿样本的风格距离”共同计算。
- 风格明显偏离定稿样本时标记 `style_outside_positive_envelope`，总分封顶
  `44.9`，不可能再显示为优秀。
- 尚未审计的新图只显示“未评分”，不再用纯风格分冒充综合分或显示成 `0`。
- 定稿、正式资产、`_release_approvals.json` 记录资产继续受到保护。

严嵩真实复测后，原先没有可测正脸的异常候选从 90 分以上降为 `0.0/reject`；
偏离定稿风格且有身份的候选最高被压到 `44.9`。

相关代码：

- `scripts/audit_review_candidate_quality.py`
- `scripts/head_review_app.py`
- `review/head_review/core.mjs`
- `review/head_review/app.mjs`

## 3. 610-620 全身图规则

本批覆盖 `plan.json` 中的 18 个头图已定稿、全身图未定稿阶段。每个阶段输出三张：

- `f01`：双手自然下垂的正面站姿；
- `f02`：双手交叠腰前的正面礼服站姿；
- `f03`：一足略前的正面行走站姿。

三张都要求脸部严格正对镜头、双眼和鼻尖朝向观众、中性头角、头到脚完整、双脚可见。
负向提示明确禁止三转四、侧脸、转头、低头、遮脸、裁切、多人、身份漂移和服装替换。

自动门禁：

- 画布 `736x1312`；
- YuNet 正脸可测；
- 鼻尖相对双眼中心的归一化偏移 `<= 0.15`；
- 双眼滚转角 `<= 8°`；
- 人脸高度占全身高度 `>= 7.5%`；
- 与同阶段定稿头图 SFace 相似度 `>= 0.50`；
- 必须在全部同批定稿头图中排第一；
- 第一名与第二名身份边际 `>= 0.05`。

定稿全身图不会被移动或删除。旧候选会移入
`review/head_review/rejected_candidates/productions/610_620_missing_figures_20261208/superseded_nonfrontal/`
以便审计和回滚，不再出现在审片页。

## 4. 复现命令

```powershell
py -3 scripts\build_610_620_frontal_figures.py plan `
  --stamp 20261209T091530Z

py -3 scripts\generate_images.py `
  --manifest productions\610_620_missing_figures_20261208\manifests\figure_candidates_frontal.csv `
  --provider new-api-muse `
  --model muse-image `
  --size 736*1312 `
  --output-dir productions\610_620_missing_figures_20261208\frontal_candidates `
  --state-file productions\610_620_missing_figures_20261208\reports\generation_frontal_state.jsonl `
  --max-concurrent 3 `
  --min-interval 15 `
  --retries 3

py -3 scripts\build_610_620_frontal_figures.py audit
py -3 scripts\build_610_620_frontal_figures.py install
```

机器报告：

- `productions/610_620_missing_figures_20261208/reports/frontal_qa.json`
- `productions/610_620_missing_figures_20261208/frontal_contacts/`
- `productions/610_620_missing_figures_20261208/manifests/figure_candidates_frontal.csv`

## 5. 测试

```powershell
py -3 -m unittest tests.test_audit_review_candidate_quality -v
py -3 -m unittest tests.test_head_review_app -v
py -3 -m unittest tests.test_build_610_620_frontal_figures -v
node --test tests/test_head_review_ui.mjs
```
