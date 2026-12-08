# 609 定稿风格头图后处理

本目录保存 610-882 集非 609 人物头像的 609 风格后处理结果。

## 最终候选

- 最终候选目录：`heads_style_balanced_final_1792x1024/`
- 数量：138 张
- 尺寸：`1792x1024`
- 6 张批次接触表：`contacts_style_balanced_final/`
- 身份与风格审计：`reports/heads_style_balanced_final_1792x1024_audit.json`
- 后处理记录：`reports/postprocess.json`

最终候选保留旧批次已经区分出的面部结构，只对画面执行确定性的双边去细、
PyrMeanShift 平面化、主色数量限制和面部中心回混。它不是把某个 609 人物脸贴到
其他人物上的合成图，也没有再调用模型重新发明人物身份。

## 风格收敛

相对旧 `non_609_head_rebuild/planned/heads_1792x1024`：

| 指标 | 旧批次中位 | 最终候选中位 |
| --- | ---: | ---: |
| 平面区域占比 | 0.6466 | 0.7679 |
| 边缘密度 | 0.0562 | 0.0471 |
| 覆盖 80% 像素的主色数 | 13.5 | 4 |

138 张中有 87 张通过当前确定性 609 风格阈值，51 张因服装、胡须或复杂轮廓仍
标记为 `review_required`。这些图片不是全部视觉定稿。

## 身份边界

尝试以“9 张定稿头图生成去脸风格板 + 多参考重绘”的 138 张模型方案已保留在
`../609_882_head_style_refinement_20261207/` 供审计，但不可使用：

- 跨角色相似度违规为 2713 对，明显高于旧批次。
- 该模型方案会把无关角色脸部收敛成共同脸型。
- 最终候选把跨角色违规降到 247 对，仍然不满足 `<= 0.55` 发布硬门禁。

因此本目录仍是候选，不得安装到 `assets/character_heads/`，不得写入发布批准，
也不得被下游动画项目消费。

## 复现

重新执行确定性后处理：

```powershell
py -3 scripts\flatten_pre609_style.py `
  --source-dir productions\non_609_head_rebuild\planned\heads_1792x1024 `
  --output-dir productions\609_882_head_style_postpass_20261207\heads_1792x1024 `
  --face-original-weight 0.5 `
  --colors 12 `
  --report productions\609_882_head_style_postpass_20261207\reports\postprocess.json
```

最终候选是在该结果上仅对风格门禁失败项再做更紧凑面部保护和更少主色处理，
处理记录见 `reports/reflatten_flagged_final.json`。

## 413 与 400

本次 `http://127.0.0.1:57321/v1/responses` 的 HTTP 413 是本地模型代理重放了
会话历史中的大图，不是人物生图接口失败。后续 `reasoning_content ... HTTP 400`
是网关上游 `deepseek-flash` 的推理字段协议错误，也不是项目图片 API 返回。
整个头图流水线只通过文件路径、状态文件、哈希和元数据进行复核。
