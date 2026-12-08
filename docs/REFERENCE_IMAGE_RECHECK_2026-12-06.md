# 人物雕像与影视截图复核（2026-12-06）

## 结论

本轮只处理两个问题：

1. 现有“雕像/塑像”参考里，是否还能找到更清晰、且人物身份可追溯的版本。
2. 被判定为影视剧截图、演员照或舞台剧照的图片，是否有误判。

生产参考表没有直接改动。邓子龙铜像和本轮新找到的汪直铜像先进入
`character_refs/_review_candidates/2026-12-06/`，避免未经最终质量签收就把新图接入生成链路。

## 雕像复核

| 人物 | 当前图 | 尺寸 | 复核结果 | 建议 |
| --- | --- | ---: | --- | --- |
| 铁铉 | `character_refs/preferred_refs/tie_xuan_reference.jpg` | 1066×1675 | Wikimedia Commons 原始文件，CC BY 3.0，画面是铁公祠内铁铉铜像。另找到邓州双忠祠 700×525 的新立像照片，但脸部像素仍少于现有图。 | 保留。新立像只作为不同角度旁证，不能提高身份脸部清晰度。 |
| 徐有贞 | `character_refs/web_source/xu_youzhen_reference.jpg` | 700×1078 | 标题明确为“徐有贞塑像”，但来源是低等级素材站。苏州市方志办另有 425×710 的“徐有贞像”线描，但该页把生年写成 1047（与通行生年 1407 冲突），不能据此升级。 | 保留待替换。没有找到更清晰且身份证据更可靠的雕像图。 |
| 汪直 | `character_refs/web_source/wang_zhi_reference.jpg` | 660×860 | **关键修正：现有文件是现代彩色人物图，不是铜像。** 平户观光协会“历史之道”页面实际提供 1800×1200 王直铜像原图；九州国立博物馆振兴财团页面按广场到松浦史料博物馆的顺序明确列出王直。 | 新增官方原图为候选。它是身份和媒介类型上的实质升级；正式写回前还需裁切并复核站点图片使用条款。 |
| 邓子龙 | 原图已拒绝并隔离 | 540×720 | 原新闻照环境占比过高；找到明确为邓子龙铜像的 906×1006 图，面积约为原图 2.34 倍。顺天市提供、아주경제转载的安装前照片 534×800 可独立确认雕像身份，但分辨率更低。 | 新增为候选。来源仍是 B/C 级，需二次签收后再写回生产清单。 |
| 静闻 | 原图已拒绝并隔离 | 960×1280 | 寺庙环境中的雕像/景观照，来源不能证明雕像对应静闻本人。 | 继续无参考图。 |

“常遇春坐像”等参考属于中国传统人物画的坐像构图，不是三维雕像。`坐像` 一词不能单独作为“人物雕塑”的证据。

### 可查看的候选

- 十张雕像候选对比表：
  [`statue_candidates_contact.jpg`](../character_refs/_review_candidates/2026-12-06/statue_candidates_contact.jpg)
- 第二轮更清晰图对照表：
  [`statue_candidates_round2_contact.jpg`](../character_refs/_review_candidates/2026-12-06/statue_candidates_round2_contact.jpg)
- 汪直平户官方铜像 1800×1200 候选：
  [`wang_zhi_hirado_official_1800x1200.jpg`](../character_refs/_review_candidates/2026-12-06/wang_zhi_hirado_official_1800x1200.jpg)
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
- 王直铜像 1800×1200 官方原图：
  [平户观光协会图片](https://www.hirado-net.com/facility/img/rekishinomichi_02.jpg)
- 徐有贞线描与生年冲突页：
  [苏州市地方志编纂委员会办公室](https://dfzb.suzhou.gov.cn/dfzb/szdq/201508/a1dbab91fe8e4859bf16528fcfd6ea89.shtml)
- 邓子龙 906×1006 候选来源页：
  [百度百科 TA 说](https://wapbaike.baidu.com/tashuo/browse/content?id=dfe13240be847b68beb97f50)
- 邓子龙铜像揭幕的官方报道：
  [江西新闻网](https://jiangxi.jxnews.com.cn/system/2024/11/14/020698362.shtml)
- 邓子龙铜像安装前照片（顺天市提供）：
  [아주경제](https://www.ajunews.com/view/20200721183228377)

## 影视截图复核

以下图片继续拒绝，不恢复为人物身份参考：

| 角色 | 隔离文件 | 尺寸 | 复核判断 |
| --- | --- | ---: | --- |
| 崔呈秀 | `cui_chengxiu_reference.jpg` | 400×330 | 已定位为 2006 年电视剧《天下》中高田昊饰演的崔呈秀；画面另有“兵部尚书 崔呈秀”字标。角色识别正确，但演员剧照仍禁止作为历史长相依据。 |
| 杜松 | `du_song_reference.webp` | 454×256（1.773:1） | 影视战争画面，不能证明画面人物是杜松。 |
| 李选侍 | `li_xuanshi_reference.webp` | 900×825 | 戏曲舞台演员剧照，不是历史肖像。 |
| 王翠翘 | `wang_cuiqiao_reference.jpg` | 601×400 | 已定位为 2015 年电视剧《抗倭英雄戚继光》中原子霏饰演的王翠翘；角色匹配，但仍是演员剧照。 |
| 王夫人 | `wang_furen_reference.jpg` | 640×444 | 《红楼梦》相关内容中的影视人物照，与戚继光夫人王氏无关。 |
| 王化贞 | `wang_huazhen_reference.jpg` | 397×262 | 历史纪录片/影视战争画面；同角色可检索到 2007 年《前清秘史》中雷牧的饰演记录，但本图没有角色字标，不能反推为历史长相。 |
| 夏正 | `xia_zheng_reference.jpg` | 640×360（16:9） | 多人影视剧截图，无法证明画面中人物是夏正。 |
| 徐惟学 | `xu_weixue_reference.jpg` | 640×907 | 影视人物截图，与徐惟学真实长相无可靠对应。 |
| 张差 | `zhang_cha_reference.jpg` | 950×599 | 来源文章自行注明后续为一组《大明嫔妃》图片；这是错配的影视素材，不是张差历史肖像。 |
| 赵文华 | `zhao_wenhua_reference.jpg` | 580×294（1.973:1） | 已定位为 2003 年电视剧《胭脂红》中姚安濂饰演的赵文华；角色匹配，但仍是演员剧照。 |
| 郑国泰 | `zheng_guotai_reference.jpg` | 600×414 | 多人影视画面；可检索到 2007 年《明宫谜案》苗克饰郑国泰，但本图没有可锁定人物的字标，不能作为身份参考。 |
| 邵大侠 | `character_refs/web_source/shao_daxia_reference.webp` | 见现有审计 | 百科封面为现代影视人物特写，反向搜索主要命中演员和影视画面。 |

隔离图对比表：
[`media_recheck_contact.jpg`](../character_refs/_review_candidates/2026-12-06/media_recheck_contact.jpg)

第二轮带剧目/人物注记的对比表：
[`media_recheck_round2_contact.jpg`](../character_refs/_review_candidates/2026-12-06/media_recheck_round2_contact.jpg)

第二轮复核后的准确结论是：

- 崔呈秀、王翠翘、赵文华并非“认错角色”，而是正确角色的现代演员饰演照；按项目规则仍必须拒绝。
- 王夫人、张差属于明确的人物/素材错配。
- 杜松、王化贞、夏正、徐惟学、郑国泰、邵大侠无法从画面本身建立可靠历史身份。
- 没有任何一张影视截图可以恢复为历史人物参考。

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

完整审计报告可通过以下命令重新生成到临时目录：

```powershell
py -3 C:\Users\Administrator\.codex\skills\prevent-codex-413\scripts\audit_session_payloads.py `
  --days 3 --latest 20 --fail-on-risk --output .\tmp\413-session-audit.json
```

## 验证

```powershell
py -3 -m unittest tests.test_reference_audit tests.test_build_character_reference_table tests.test_curate_no_reference_portraits tests.test_reference_image_recheck
py -3 -m unittest discover -s tests
```

结果：定向参考链路 36 个测试通过；完整测试集 345 个测试通过，0 个失败。

候选图元数据由 `prevent-codex-413` 的
`scripts/image_metadata.py` 以只读磁盘方式生成，未向当前会话内联图片、base64
或 data URL。
