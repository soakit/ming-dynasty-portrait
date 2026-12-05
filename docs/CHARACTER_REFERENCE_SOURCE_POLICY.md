# 人物网络参考图与造型表规则

## 生成资产相似度清理

`scripts/audit_reference_similarity.py` 使用 YuNet + SFace 检查 1-608 已生成资产：

- 头像与历史参考图比较，低相似阈值 `0.05`
- 全身图与同阶段生成头像比较，低相似阈值 `0.65`
- 非单脸、无法识别单脸或明显低相似的文件移出项目

本轮共隔离 40 个文件，报告为 `character_refs/_asset_quarantine_1_608.json`。隔离文件保存在项目外的可恢复目录 `D:\workspace\ming-dynasty-portrait_quarantine\20261205_reference_similarity_pass1`。

## 目标

所有角色都必须先取得可追溯的网络视觉资料，再进入头像、全身图和视频生成。禁止把文字 DNA、旧生成图、影视剧照或同名搜索结果直接当成历史人物依据。

当前覆盖两套角色圣经的 249 个角色键、278 个年龄/状态阶段。人工审阅表为：

- `character_refs/人物造型参考总表.xlsx`
- `character_refs/人物造型参考总表.csv`

“嘉靖帝”和“朱厚熜”在表中合并为“朱厚熜（嘉靖帝）”一行。两位同名的汪直分别显示为“汪直（西厂宦官）”和“汪直（徽商／海盗）”。

## 来源等级

1. **A 级**：大型博物馆数字馆藏、Wikidata P18、Wikimedia Commons、中文维基历史人物条目图。
2. **B 级**：标题明确为画像、坐像、立像、雕像或铜像的搜索结果。
3. **C 级**：百度百科历史人物词条主图，仅用于补缺，发布前必须人工核验。
4. **D 级**：可核实的正史外貌记载，如《明史》原文。
5. **E 级**：没有可靠画像和史载外貌，根据人物身份、年龄、性格及服饰特点生成想象设定。

同一人物存在多个来源时，A 级优先替换 B/C 级。影视剧、电影截图、演员饰演照、宣传剧照不得进入表格或生成链路。

当前已在 Wikimedia/Wikidata 批量核查并替换 52 个角色为 A 级来源，其中 7 条元数据明确注明来自故宫博物院、南京博物院或其他博物馆馆藏。

## 落盘位置

- 原始网络参考：`character_refs/web_source/`
- 馆藏/Commons 首选图：`character_refs/preferred_refs/`
- 首选来源清单：`character_refs/preferred_refs/_manifest.json`
- 原始来源清单：`character_refs/web_source/_character_reference_manifest.json`
- 完整性报告：`character_refs/web_source/_character_reference_report.json`
- 元数据审计：`character_refs/web_source/_image_metadata.json`

Excel 的“图像预览”列直接嵌入单元格，不是只放图片路径。无可靠单人画像的单元格显示“无可靠画像”。

`AI生成阶段图` 工作表按“角色 × 年龄/身份阶段”列出已有生成资源：

- 292 张头像
- 291 张全身图
- 头像与全身图均嵌入预览单元格
- 相邻单元格提供可点击的原始图片文件链接
- 张璁老年全身图缺失，表中明确标为“部分缺失”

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
