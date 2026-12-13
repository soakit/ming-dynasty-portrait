# baike.com 正脸参考候选（2026-12-10）

## 结论

本批从 `621-882` 当前仍走描述模式的 `56` 个阶段行、去重后的 `55` 个角色中，
保留下载并复核了
`26` 个角色目录、`75` 张本地图片。按固定视觉门禁，得到 `12` 个可直接进入
人工审核的单正脸候选：

| 角色 | role id | 尺寸 | 脸区占比 | 正脸分 |
| --- | --- | ---: | ---: | ---: |
| 张经 | `zhang_jing` | 900x1497 | 1.76% | 0.661 |
| 赵文华 | `zhao_wenhua` | 906x1172 | 5.00% | 0.700 |
| 胡宗宪 | `hu_zongxian` | 270x332 | 5.61% | 0.599 |
| 徐渭 | `xu_wei` | 578x881 | 23.16% | 0.739 |
| 王翠翘 | `wang_cuiqiao` | 400x580 | 9.41% | 0.650 |
| 邹应龙 | `zou_yinglong` | 500x600 | 11.30% | 0.910 |
| 何心隐 | `he_xinyi` | 486x636 | 4.81% | 0.776 |
| 林润 | `lin_run` | 533x639 | 12.99% | 0.917 |
| 殷士儋 | `yin_shidan` | 524x724 | 1.31% | 0.664 |
| 邓子龙 | `deng_zilong` | 532x798 | 7.17% | 0.631 |
| 李三才 | `li_sancai` | 625x420 | 4.64% | 0.873 |
| 王杲 | `wang_gao` | 819x1215 | 0.90% | 0.787 |

2026-12-11 用户复核确认：

- `zhao_wenhua` 采用本批
  `candidate_01_f1508438.png`，已入库为
  `character_refs/web_source/zhao_wenhua_reference.png`，SHA-256
  `f15084381b3f4e8a84d993bf20ba24d26d34edf6837c3fddf45fbce0cfee3abf`。
- `hu_zongxian` 的 baike.com 候选图不采用；胡宗宪继续使用原有
  `character_refs/web_source/hu_zongxian_reference.jpg`，哈希
  `6e2f6d29cfdd32dc9a4737b4c575dbc678be5b010e661ca0dc205cb8bc2342c5`
  保持不变。

候选根目录：
`character_refs/_review_candidates/2026-12-10_baike_com/roles/`

完整逐图证据：
`character_refs/_review_candidates/2026-12-10_baike_com/manifest.json`

## 联系表

- [可用候选 1](../character_refs/_review_candidates/2026-12-10_baike_com/contact_01.jpg)
- [可用候选 2](../character_refs/_review_candidates/2026-12-10_baike_com/contact_02.jpg)
- [可用候选 3](../character_refs/_review_candidates/2026-12-10_baike_com/contact_03.jpg)
- [未过自动门禁的人工复核 1](../character_refs/_review_candidates/2026-12-10_baike_com/unresolved_contact_01.jpg)
- [未过自动门禁的人工复核 2](../character_refs/_review_candidates/2026-12-10_baike_com/unresolved_contact_02.jpg)
- [未过自动门禁的人工复核 3](../character_refs/_review_candidates/2026-12-10_baike_com/unresolved_contact_03.jpg)

## 固定门禁

- 页面标题必须匹配人物名或已登记别名。
- 泛化姓名必须命中专属历史上下文；同名现代人物会被拒绝。
- 演员、影视、电影、电视剧、剧照、游戏、漫画等题注不进入候选。
- 起义、战役、路线图、地图和群像题注不进入候选。
- YuNet 必须恰好检测到一张脸。
- 脸区至少 `4096` 像素，并至少占全图 `0.25%`。
- 基于五官关键点的正脸几何分至少 `0.55`。
- 历史群像只有在主脸面积至少为第二张脸的 `1.65` 倍、题注确认人物身份且主脸为
  正脸时，才允许裁切为单人参考；原图与裁切框均保留。

## 未完成部分

首轮全量抓取在下载 `26` 个角色素材后，baike.com 返回验证码中间页。验证码没有被
绕过；随后使用 `--recover-existing` 对已下载图片完成本地复核。

- `8` 个角色已有图片，但未通过当前单脸/正脸门禁，保留在人工复核联系表中：
  `wang_zhi`、`wang_bengu`、`wang_chonggu`、`zhao_quan`、`wang_xijue`、
  `zu_chengxun`、`shen_weijing`、`du_song`。
- `35` 个角色在验证码出现前没有完成图片下载，需在站点恢复可访问后继续：
  `xu_hai`、`xu_weixue`、`chen_dong`、`ma_ye`、`mao_haifeng`、`xia_zheng`、
  `xu_hong`、`wang_furen`、`shao_daxia`、`li_taihou`、`wang_dachen`、
  `shi_xing`、`ma_gui`、`zheng_guifei`、`jiao_shengguang`、
  `zheng_guotai`、`zhang_cha`、`atai`、`giocangga`、`nikan_wailan`、
  `yang_hao`、`ma_lin`、`li_xuanshi`、`wang_an`、`wang_huazhen`、
  `ke_shi`、`cui_chengxiu`、`kong_youde`、`zhang_xianzhong`、
  `cao_wenzhao`、`chen_qiyu`、`gao_yingxiang`、`zhou_yanru`、
  `xiong_wencan`、`jingwen`。

由于中断发生在首轮报告落盘之前，当前恢复包的 `source_page` 是角色名对应的
baike.com 入口，未能保留每个最终 `wikiid` 页面地址和图片题注。因此本包不能直接
升级为 `verified`，只能作为 C 级人工审核候选。

## 复现

站点可正常访问后，重新执行：

```powershell
py -3 scripts\collect_baike_com_reference_candidates.py `
  --output-dir character_refs\_review_candidates\2026-12-10_baike_com `
  --workers 4 `
  --max-images 12
```

如中途被安全中间页打断，可对已下载图片执行无网络恢复复核：

```powershell
py -3 scripts\collect_baike_com_reference_candidates.py `
  --recover-existing `
  --output-dir character_refs\_review_candidates\2026-12-10_baike_com
```

本流程只写 `_review_candidates`，不改角色圣经、参考审计、发布清单或生成清单。
