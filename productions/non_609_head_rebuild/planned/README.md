# 非 609 头图生成复核包

本目录包含 611-882 集中缺失身份阶段的头图候选。文件仅用于人工复核，
没有写入 `_release_approvals.json`，也不得被下游动画项目直接消费。

## 交付内容

- `heads_1792x1024/`
  - 138 张最终复核图，全部为 `1792x1024` PNG。
  - 使用镜像边缘补足横向背景，再以 Lanczos 缩放到统一尺寸，不裁切人物。
- `candidates/`
  - 138 张模型原始输出，保留生成尺寸和哈希链。
- `contacts/`
  - `batch_01.jpg` 至 `batch_06.jpg`，按原计划批次排列，含中文姓名、
    角色 ID、阶段和首次出场集数。
- `reports/generation_report.json`
  - 生成数量、来源 provider、尺寸、SHA-256、缺失项和重复项检查。
- `reports/wide_normalization.json`
  - 每张图从原始尺寸到宽幅尺寸的源/目标哈希。
- `reports/identity_audit_v3.json`
  - 149 个当前阶段头图的 YuNet/SFace 身份审计。

## 生成结果

- 计划范围：138 个真实身份阶段。
- 原始生成：138/138。
- 宽幅交付：138/138，尺寸全部为 `1792x1024`。
- 缺图：0。
- 额外文件：0。
- 损坏图片：0。
- 精确重复：0。
- 主生成 provider：`ainc-image / gpt-image-2.6`，136 张。
- 重构图 fallback：`new-api-image / gpt-image-2.6-flare`，2 张
  （`hu_zongxian_prime`、`sun_chuanting_prime`）。

`chou_luan_decline`、`shen_lian_exile` 和 `yan_shifan_fall` 是表现状态，
复用已有 prime 身份图，不单独生成。

## 当前审计结论

身份审计覆盖当前 149 个阶段头图，缺失为 0，但结果仍为
`status=rejected`，因此这批图片不能视为批准资产：

- 人脸检测异常：6 张被 YuNet 报出多个重叠候选，主要发生在胡须、
  帽翅和内部裁剪框；没有发现画面里真的出现第二个可确认人物。
- 跨角色相似度：368 对高于 `0.55` 硬阈值。
- 同角色阶段连续性：2 对低于阈值。
- 参考图排名：2 张未把本人参考排在第一位。

最高相似对和完整逐项数据见
[`reports/identity_audit_v3.json`](reports/identity_audit_v3.json)。
人工复核时应优先处理高相似对、阶段连续性告警和参考排名告警。

## 复核顺序

1. 打开 `contacts/batch_01.jpg` 至 `contacts/batch_06.jpg` 做整批视觉审核。
2. 对照 `plan.json` 和 `identity_audit_v3.json` 标记需要重建的角色。
3. 单张确认后，再走正式资产安装和发布审批流程。
4. 任何未批准图片都不得复制到 `assets/character_heads/`。

## 重建命令

单角色重建示例：

```powershell
py -3 scripts\generate_images.py `
  --manifest productions\non_609_head_rebuild\planned\manifests\geometry_retry_newapi.csv `
  --output-dir productions\non_609_head_rebuild\planned\candidates `
  --state-file productions\non_609_head_rebuild\planned\candidates\_geometry_retry_newapi_state.jsonl `
  --provider new-api-image `
  --model gpt-image-2.6-flare `
  --max-concurrent 2 `
  --overwrite
```

恢复主批次：

```powershell
py -3 scripts\generate_images.py `
  --manifest productions\non_609_head_rebuild\planned\manifests\generation_single_reference.csv `
  --output-dir productions\non_609_head_rebuild\planned\candidates `
  --state-file productions\non_609_head_rebuild\planned\candidates\_generation_state.jsonl `
  --provider ainc-image `
  --model gpt-image-2.6 `
  --max-concurrent 3
```
