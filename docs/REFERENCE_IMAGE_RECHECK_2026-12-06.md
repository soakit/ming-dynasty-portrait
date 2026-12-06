# 人物雕像与影视截图复核（2026-12-06）

## 结论

本轮只处理两个问题：

1. 现有“雕像/塑像”参考里，是否还能找到更清晰、且人物身份可追溯的版本。
2. 被判定为影视剧截图、演员照或舞台剧照的图片，是否有误判。

生产参考表没有直接改动。更清晰的邓子龙铜像图先进入
`character_refs/_review_candidates/2026-12-06/`，避免未经最终质量签收就把新图接入生成链路。

## 雕像复核

| 人物 | 当前图 | 尺寸 | 复核结果 | 建议 |
| --- | --- | ---: | --- | --- |
| 铁铉 | `character_refs/preferred_refs/tie_xuan_reference.jpg` | 1066×1675 | Wikimedia Commons 原始文件，CC BY 3.0，画面是铁公祠内铁铉铜像。 | 保留。未找到分辨率更高的同身份公开来源。 |
| 徐有贞 | `character_refs/web_source/xu_youzhen_reference.jpg` | 700×1078 | 标题明确为“徐有贞塑像”，但来源是低等级素材站。 | 保留待替换。没有找到更清晰且来源等级更高的雕像图。 |
| 汪直 | `character_refs/web_source/wang_zhi_reference.jpg` | 660×860 | 画面为日本平户“历史之道”王直铜像；平户观光协会、松浦史料博物馆及九州国立博物馆振兴财团资料均能确认该铜像存在。 | 保留。检索到的官方图只有 270×181，其他候选为 729×765、825×448、700×502，均不能明显改善单人脸部信息。 |
| 邓子龙 | 原图已拒绝并隔离 | 540×720 | 原新闻照环境占比过高；本轮找到一张明确为邓子龙铜像的 906×1006 图，面积约为原图 2.34 倍。 | 新增为候选。来源是百度百科 TA 说文章，身份标题明确，但仍应按 B/C 级来源二次签收后再写回生产清单。 |
| 静闻 | 原图已拒绝并隔离 | 960×1280 | 寺庙环境中的雕像/景观照，来源不能证明雕像对应静闻本人。 | 继续无参考图。 |

“常遇春坐像”等参考属于中国传统人物画的坐像构图，不是三维雕像。`坐像` 一词不能单独作为“人物雕塑”的证据。

### 可查看的候选

- 十张雕像候选对比表：
  [`statue_candidates_contact.jpg`](../character_refs/_review_candidates/2026-12-06/statue_candidates_contact.jpg)
- 邓子龙 906×1006 铜像候选：
  [`deng_zilong_statue_906x1006.jpg`](../character_refs/_review_candidates/2026-12-06/deng_zilong_statue_906x1006.jpg)
- 元数据与 SHA-256：
  [`_image_metadata.json`](../character_refs/_review_candidates/2026-12-06/_image_metadata.json)

### 来源

- 铁铉铜像：
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:%E6%B5%8E%E5%8D%97%E5%A4%A7%E6%98%8E%E6%B9%96%E5%85%AC%E5%9B%AD%E9%93%81%E5%85%AC%E7%A5%A0%E9%93%81%E9%93%89%E9%93%9C%E5%83%8F.JPG)
- 王直像的官方地点说明：
  [平户观光协会“历史之道”](https://www.hirado-net.com/area/detail.php?id=39)、
  [九州国立博物馆振兴财团](https://www.kyukoku.or.jp/road/20101207.html)
- 邓子龙 906×1006 候选来源页：
  [百度百科 TA 说](https://wapbaike.baidu.com/tashuo/browse/content?id=dfe13240be847b68beb97f50)
- 邓子龙铜像揭幕的官方报道：
  [江西新闻网](https://jiangxi.jxnews.com.cn/system/2024/11/14/020698362.shtml)

## 影视截图复核

以下图片继续拒绝，不恢复为人物身份参考：

| 角色 | 隔离文件 | 尺寸 | 复核判断 |
| --- | --- | ---: | --- |
| 崔呈秀 | `cui_chengxiu_reference.jpg` | 400×330 | 现代影视演员特写。 |
| 杜松 | `du_song_reference.webp` | 454×256（1.773:1） | 影视战争画面，不能证明画面人物是杜松。 |
| 李选侍 | `li_xuanshi_reference.webp` | 900×825 | 戏曲舞台演员剧照，不是历史肖像。 |
| 王翠翘 | `wang_cuiqiao_reference.jpg` | 601×400 | 影视演员剧照。 |
| 王夫人 | `wang_furen_reference.jpg` | 640×444 | 《红楼梦》相关内容中的影视人物照，与戚继光夫人王氏无关。 |
| 王化贞 | `wang_huazhen_reference.jpg` | 397×262 | 影视战争画面，不是历史肖像。 |
| 夏正 | `xia_zheng_reference.jpg` | 640×360（16:9） | 多人影视剧截图，无法证明画面中人物是夏正。 |
| 徐惟学 | `xu_weixue_reference.jpg` | 640×907 | 影视人物截图，与徐惟学真实长相无可靠对应。 |
| 张差 | `zhang_cha_reference.jpg` | 950×599 | 影视剧场景截图，不是张差历史肖像。 |
| 赵文华 | `zhao_wenhua_reference.jpg` | 580×294（1.973:1） | 影视演员剧照。 |
| 郑国泰 | `zheng_guotai_reference.jpg` | 600×414 | 多人影视剧截图，无法证明目标人物。 |
| 邵大侠 | `character_refs/web_source/shao_daxia_reference.webp` | 见现有审计 | 百科封面为现代影视人物特写，反向搜索主要命中演员和影视画面。 |

隔离图对比表：
[`media_recheck_contact.jpg`](../character_refs/_review_candidates/2026-12-06/media_recheck_contact.jpg)

检索过程中还发现过：

- 徐有贞的影视剧截图和来源不明的线描图。
- 赵文华的传统服饰插画。
- 一部分现代内容站重新发布的“历史图片”。

这些图缺少同时代或博物馆级出处，不能因为画面更“像古代人物”就替换上来。本轮没有发现能推翻现有拒绝结论的依据。

## 413 与 400 说明

`413 Payload Too Large` 的失败端点是本地
`http://127.0.0.1:57321/v1/responses`，进程为
`D:\Program Files\Codex++\codex-plus-plus.exe`，上游是 `deepseek-flash` 的
`chatCompletions`。这不是项目图片 API，也不是候选图片损坏。

会话载荷审计结果为：

- 最近扫描 20 个会话；
- 20 个达到 critical；
- 风险结论为 `critical`；
- 当前线程不应继续以同一条历史做大量图片重试。

另一次 `400 reasoning_content must be passed back` 属于 DeepSeek thinking
模式的协议兼容错误，与 413 不同。它出现在代理/子线程调用链，不应被误诊为人物图来源问题。

完整审计报告：
[`413-session-audit.json`](../tmp/413-session-audit.json)

## 验证

```powershell
py -3 -m unittest tests.test_reference_audit tests.test_build_character_reference_table tests.test_curate_no_reference_portraits
py -3 -m unittest discover -s tests
```

结果：定向参考链路 32 个测试通过；完整测试集 327 个测试通过，0 个失败。

候选图元数据由 `prevent-codex-413` 的
`scripts/image_metadata.py` 以只读磁盘方式生成，未向当前会话内联图片、base64
或 data URL。
