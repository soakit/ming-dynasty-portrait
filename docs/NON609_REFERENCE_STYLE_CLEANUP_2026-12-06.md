# 非 609 参考图与产物清理

生成时间：`2026-12-06T08:16:13+08:00`

## 结论

- 审核项：`3`
- 隔离项：`223`
- 头像相似度阈值：`0.30`
- 609 风格相似度阈值：`0.50`
- 头像脸区占比阈值：`3.00%`

## 高相似度且风格一致，待人工审核

| 角色 | 阶段 | 类型 | 参考相似度 | 参考排名 | 609 风格相似度 | 脸区占比 | 文件 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| 徐洪 | prime | 头像 | 0.436 | 1 | 0.581 | 5.60% | `D:/workspace/ming-dynasty-portrait/assets/character_heads/xu_hong_prime.png` |
| 张献忠 | prime | 全身图 | 0.347 | 不适用 | 0.534 | 2.77% | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhang_xianzhong_prime.png` |
| 张献忠 | prime | 头像 | 0.523 | 1 | 0.595 | 10.79% | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhang_xianzhong_prime.png` |

## 已判定隔离

| 角色 | 阶段 | 类型 | 参考相似度 | 609 风格相似度 | 原因 | 文件 |
| --- | --- | --- | ---: | ---: | --- | --- |
| 高拱 | elder | 全身图 | 0.663 | 0.505 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/gao_gong_elder.png` |
| 高拱 | elder | 头像 | 0.401 | 0.511 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/gao_gong_elder.png` |
| 高拱 | prime | 全身图 | 0.692 | 0.536 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/gao_gong_prime.png` |
| 高拱 | prime | 头像 | 0.287 | 0.614 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/gao_gong_prime.png` |
| 高拱 | young | 全身图 | 0.669 | 0.526 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/gao_gong_young.png` |
| 高拱 | young | 头像 | 0.360 | 0.623 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/gao_gong_young.png` |
| 杨博 | prime | 全身图 | 0.595 | 0.488 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yang_bo_prime.png` |
| 杨博 | prime | 头像 | 0.217 | 0.566 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yang_bo_prime.png` |
| 张居正 | elder | 全身图 | 0.673 | 0.441 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhang_juzheng_elder.png` |
| 张居正 | elder | 头像 | 0.340 | 0.612 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhang_juzheng_elder.png` |
| 张居正 | prime | 全身图 | 0.673 | 0.455 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhang_juzheng_prime.png` |
| 张居正 | prime | 头像 | 0.232 | 0.567 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhang_juzheng_prime.png` |
| 张居正 | young | 全身图 | 0.700 | 0.432 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhang_juzheng_young.png` |
| 张居正 | young | 头像 | 0.185 | 0.864 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhang_juzheng_young.png` |
| 杨继盛 | prime | 全身图 | 0.707 | 0.475 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yang_jisheng_prime.png` |
| 杨继盛 | prime | 头像 | 0.253 | 0.579 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yang_jisheng_prime.png` |
| 李天宠 | prime | 全身图 | 0.526 | 0.410 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/li_tianchong_prime.png` |
| 李天宠 | prime | 头像 | 0.333 | 0.752 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/li_tianchong_prime.png` |
| 张经 | prime | 全身图 | 0.719 | 0.430 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhang_jing_prime.png` |
| 张经 | prime | 头像 | 0.278 | 0.882 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhang_jing_prime.png` |
| 赵文华 | prime | 全身图 | 0.317 | 0.461 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhao_wenhua_prime.png` |
| 赵文华 | prime | 头像 | 0.282 | 0.772 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhao_wenhua_prime.png` |
| 胡宗宪 | prime | 全身图 | 0.611 | 0.418 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/hu_zongxian_prime.png` |
| 胡宗宪 | prime | 头像 | 0.238 | 0.581 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/hu_zongxian_prime.png` |
| 俞大猷 | elder | 全身图 | 0.563 | 0.507 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yu_dayou_elder.png` |
| 俞大猷 | elder | 头像 | 0.248 | 0.647 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yu_dayou_elder.png` |
| 俞大猷 | prime | 全身图 | 0.543 | 0.537 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yu_dayou_prime.png` |
| 俞大猷 | prime | 头像 | 0.286 | 0.904 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yu_dayou_prime.png` |
| 汪直 | prime | 全身图 | 0.721 | 0.500 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_zhi_prime.png` |
| 汪直 | prime | 头像 | 0.260 | 0.623 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_zhi_prime.png` |
| 徐惟学 | prime | 全身图 | 0.610 | 0.631 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/xu_weixue_prime.png` |
| 徐惟学 | prime | 头像 | 0.148 | 0.609 | identity_similarity_below_threshold, reference_not_top1, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/xu_weixue_prime.png` |
| 徐乾学 | prime | 全身图 | 0.430 | 0.500 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/xu_qianxue_prime.png` |
| 徐乾学 | prime | 头像 | 0.068 | 0.924 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/xu_qianxue_prime.png` |
| 陈东 | prime | 全身图 | 0.372 | 0.610 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/chen_dong_prime.png` |
| 陈东 | prime | 头像 | 不可测 | 0.673 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/chen_dong_prime.png` |
| 罗龙文 | prime | 全身图 | 0.375 | 0.556 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/luo_longwen_prime.png` |
| 罗龙文 | prime | 头像 | 0.132 | 0.605 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/luo_longwen_prime.png` |
| 麻叶 | prime | 全身图 | 0.480 | 0.580 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/ma_ye_prime.png` |
| 麻叶 | prime | 头像 | 不可测 | 0.886 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/ma_ye_prime.png` |
| 王翠翘 | prime | 全身图 | 0.615 | 0.366 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_cuiqiao_prime.png` |
| 王翠翘 | prime | 头像 | 0.146 | 0.601 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_cuiqiao_prime.png` |
| 毛海峰 | prime | 全身图 | 0.612 | 0.637 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/mao_haifeng_prime.png` |
| 毛海峰 | prime | 头像 | 不可测 | 0.677 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/mao_haifeng_prime.png` |
| 夏正 | prime | 全身图 | 0.566 | 0.592 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/xia_zheng_prime.png` |
| 夏正 | prime | 头像 | 0.211 | 0.708 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/xia_zheng_prime.png` |
| 徐洪 | prime | 全身图 | 0.266 | 0.444 | identity_similarity_below_threshold, style_similarity_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/xu_hong_prime.png` |
| 王本固 | prime | 全身图 | 0.483 | 0.454 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_bengu_prime.png` |
| 王本固 | prime | 头像 | 不可测 | 0.546 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_bengu_prime.png` |
| 戚继光 | prime | 全身图 | 0.640 | 0.554 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/qi_jiguang_prime.png` |
| 戚继光 | prime | 头像 | 0.015 | 0.680 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/qi_jiguang_prime.png` |
| 谭纶 | prime | 全身图 | 0.409 | 0.561 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/tan_lun_prime.png` |
| 谭纶 | prime | 头像 | 0.417 | 0.604 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/tan_lun_prime.png` |
| 王夫人 | prime | 全身图 | 0.517 | 0.537 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_furen_prime.png` |
| 王夫人 | prime | 头像 | -0.036 | 0.890 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_furen_prime.png` |
| 王世贞 | prime | 全身图 | 0.783 | 0.403 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_shizhen_prime.png` |
| 王世贞 | prime | 头像 | 0.197 | 0.559 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_shizhen_prime.png` |
| 邹应龙 | prime | 全身图 | 0.661 | 0.624 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zou_yinglong_prime.png` |
| 邹应龙 | prime | 头像 | 0.212 | 0.695 | identity_similarity_below_threshold, reference_not_top1, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zou_yinglong_prime.png` |
| 何心隐 | prime | 全身图 | 0.492 | 0.595 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/he_xinyi_prime.png` |
| 何心隐 | prime | 头像 | 0.276 | 0.706 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/he_xinyi_prime.png` |
| 林润 | prime | 全身图 | 0.553 | 0.485 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/lin_run_prime.png` |
| 林润 | prime | 头像 | 不可测 | 0.552 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/lin_run_prime.png` |
| 海瑞 | prime | 全身图 | 0.569 | 0.459 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/hai_rui_prime.png` |
| 海瑞 | prime | 头像 | 0.164 | 0.614 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/hai_rui_prime.png` |
| 顾璘 | prime | 全身图 | 0.602 | 0.481 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/gu_lin_prime.png` |
| 顾璘 | prime | 头像 | 0.188 | 0.564 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/gu_lin_prime.png` |
| 殷士儋 | prime | 全身图 | 0.379 | 0.509 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yin_shidan_prime.png` |
| 殷士儋 | prime | 头像 | 0.277 | 0.593 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yin_shidan_prime.png` |
| 朱载垕 | prime | 全身图 | 0.294 | 0.397 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/longqing_prime.png` |
| 朱载垕 | prime | 头像 | 0.389 | 0.558 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/longqing_prime.png` |
| 俺答 | prime | 全身图 | 0.538 | 0.538 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/anda_prime.png` |
| 俺答 | prime | 头像 | 不可测 | 0.434 | identity_unmeasurable, style_similarity_below_threshold, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/anda_prime.png` |
| 王崇古 | prime | 全身图 | 0.781 | 0.531 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_chonggu_prime.png` |
| 王崇古 | prime | 头像 | 0.221 | 0.558 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_chonggu_prime.png` |
| 赵全 | prime | 全身图 | 0.632 | 0.957 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhao_quan_prime.png` |
| 赵全 | prime | 头像 | 不可测 | 0.756 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhao_quan_prime.png` |
| 冯保 | prime | 全身图 | 0.485 | 0.787 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/feng_bao_prime.png` |
| 冯保 | prime | 头像 | 0.167 | 0.672 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/feng_bao_prime.png` |
| 朱翊钧 | prime | 全身图 | 0.758 | 0.457 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wanli_prime.png` |
| 朱翊钧 | prime | 头像 | 0.227 | 0.434 | identity_similarity_below_threshold, style_similarity_below_threshold, reference_not_top1, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wanli_prime.png` |
| 李太后 | prime | 全身图 | 0.677 | 0.603 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/li_taihou_prime.png` |
| 李太后 | prime | 头像 | 不可测 | 0.840 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/li_taihou_prime.png` |
| 王大臣 | prime | 全身图 | 0.553 | 0.564 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_dachen_prime.png` |
| 王大臣 | prime | 头像 | 0.297 | 0.880 | identity_similarity_below_threshold, reference_not_top1, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_dachen_prime.png` |
| 王锡爵 | prime | 全身图 | 0.626 | 0.435 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_xijue_prime.png` |
| 王锡爵 | prime | 头像 | 0.326 | 0.551 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_xijue_prime.png` |
| 张四维 | prime | 全身图 | 0.572 | 0.459 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhang_siwei_prime.png` |
| 张四维 | prime | 头像 | 0.207 | 0.620 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhang_siwei_prime.png` |
| 申时行 | prime | 全身图 | 0.620 | 0.440 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/shen_shixing_prime.png` |
| 申时行 | prime | 头像 | 0.118 | 0.602 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/shen_shixing_prime.png` |
| 丰臣秀吉 | prime | 全身图 | 0.500 | 0.581 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/toyotomi_hideyoshi_prime.png` |
| 丰臣秀吉 | prime | 头像 | 0.272 | 0.906 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/toyotomi_hideyoshi_prime.png` |
| 加藤清正 | prime | 全身图 | 0.601 | 0.898 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/kato_kiyomasa_prime.png` |
| 加藤清正 | prime | 头像 | 0.178 | 0.747 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/kato_kiyomasa_prime.png` |
| 小西行长 | prime | 全身图 | 0.521 | 0.520 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/konishi_yukinaga_prime.png` |
| 小西行长 | prime | 头像 | 不可测 | 0.596 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/konishi_yukinaga_prime.png` |
| 岛津义弘 | prime | 全身图 | 0.731 | 0.594 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/shimazu_yoshihiro_prime.png` |
| 岛津义弘 | prime | 头像 | 0.120 | 0.704 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/shimazu_yoshihiro_prime.png` |
| 李舜臣 | prime | 全身图 | 0.652 | 0.541 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yi_sun_sin_prime.png` |
| 李舜臣 | prime | 头像 | 0.249 | 0.881 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yi_sun_sin_prime.png` |
| 李昖 | prime | 全身图 | 0.518 | 0.453 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/seonjo_prime.png` |
| 李昖 | prime | 头像 | 0.225 | 0.619 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/seonjo_prime.png` |
| 石星 | prime | 全身图 | 0.640 | 0.471 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/shi_xing_prime.png` |
| 石星 | prime | 头像 | 不可测 | 0.659 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/shi_xing_prime.png` |
| 祖承训 | prime | 全身图 | 0.831 | 0.535 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zu_chengxun_prime.png` |
| 祖承训 | prime | 头像 | 不可测 | 0.911 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zu_chengxun_prime.png` |
| 柳成龙 | prime | 全身图 | 0.598 | 0.465 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/ryu_seong_ryong_prime.png` |
| 柳成龙 | prime | 头像 | 0.284 | 0.509 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/ryu_seong_ryong_prime.png` |
| 沈惟敬 | prime | 全身图 | 不可测 | 0.516 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/shen_weijing_prime.png` |
| 沈惟敬 | prime | 头像 | 不可测 | 0.638 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/shen_weijing_prime.png` |
| 李如柏 | prime | 全身图 | 0.503 | 0.536 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/li_rubai_prime.png` |
| 李如柏 | prime | 头像 | 0.259 | 0.603 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/li_rubai_prime.png` |
| 吴惟忠 | prime | 全身图 | 0.617 | 0.492 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wu_weizhong_prime.png` |
| 吴惟忠 | prime | 头像 | 0.379 | 0.677 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wu_weizhong_prime.png` |
| 刘綎 | prime | 全身图 | 0.734 | 0.600 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/liu_ting_prime.png` |
| 刘綎 | prime | 头像 | 0.064 | 0.738 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/liu_ting_prime.png` |
| 董一元 | prime | 全身图 | 0.815 | 0.585 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/dong_yiyuan_prime.png` |
| 董一元 | prime | 头像 | 不可测 | 0.662 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/dong_yiyuan_prime.png` |
| 陈璘 | prime | 全身图 | 0.703 | 0.524 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/chen_lin_prime.png` |
| 陈璘 | prime | 头像 | 0.316 | 0.777 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/chen_lin_prime.png` |
| 邓子龙 | prime | 全身图 | 0.671 | 0.611 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/deng_zilong_prime.png` |
| 邓子龙 | prime | 头像 | 不可测 | 0.847 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/deng_zilong_prime.png` |
| 郑贵妃 | prime | 全身图 | 0.594 | 0.480 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zheng_guifei_prime.png` |
| 郑贵妃 | prime | 头像 | 不可测 | 0.634 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zheng_guifei_prime.png` |
| 朱常洛 | prime | 全身图 | 0.545 | 0.374 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhu_changluo_prime.png` |
| 朱常洛 | prime | 头像 | 0.401 | 0.540 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhu_changluo_prime.png` |
| 王家屏 | prime | 全身图 | 0.612 | 0.524 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_jiabing_prime.png` |
| 王家屏 | prime | 头像 | 0.207 | 0.550 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_jiabing_prime.png` |
| 汤显祖 | prime | 全身图 | 0.691 | 0.514 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/tang_xianzu_prime.png` |
| 汤显祖 | prime | 头像 | 0.211 | 0.565 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/tang_xianzu_prime.png` |
| 顾宪成 | prime | 全身图 | 0.674 | 0.458 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/gu_xiancheng_prime.png` |
| 顾宪成 | prime | 头像 | 0.268 | 0.888 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/gu_xiancheng_prime.png` |
| 高攀龙 | prime | 全身图 | 0.530 | 0.393 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/gao_panlong_prime.png` |
| 高攀龙 | prime | 头像 | 0.269 | 0.582 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/gao_panlong_prime.png` |
| 赵南星 | prime | 全身图 | 0.612 | 0.566 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhao_nanxing_prime.png` |
| 赵南星 | prime | 头像 | 0.321 | 0.652 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhao_nanxing_prime.png` |
| 沈一贯 | prime | 全身图 | 0.605 | 0.583 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/shen_yiguan_prime.png` |
| 沈一贯 | prime | 头像 | 0.397 | 0.596 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/shen_yiguan_prime.png` |
| 朱常洵 | prime | 全身图 | 0.621 | 0.518 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhu_changxun_prime.png` |
| 朱常洵 | prime | 头像 | 0.243 | 0.545 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhu_changxun_prime.png` |
| 皦生光 | prime | 全身图 | 0.659 | 0.648 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/jiao_shengguang_prime.png` |
| 皦生光 | prime | 头像 | 不可测 | 0.581 | identity_unmeasurable, reference_rank_unavailable, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/jiao_shengguang_prime.png` |
| 郑国泰 | prime | 全身图 | 0.664 | 0.474 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zheng_guotai_prime.png` |
| 郑国泰 | prime | 头像 | 0.236 | 0.841 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zheng_guotai_prime.png` |
| 叶向高 | prime | 全身图 | 0.617 | 0.474 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/ye_xianggao_prime.png` |
| 叶向高 | prime | 头像 | 0.016 | 0.569 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/ye_xianggao_prime.png` |
| 张差 | prime | 全身图 | 0.619 | 0.531 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhang_cha_prime.png` |
| 张差 | prime | 头像 | 0.186 | 0.866 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhang_cha_prime.png` |
| 王之寀 | prime | 全身图 | 0.500 | 0.456 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_zhicai_prime.png` |
| 王之寀 | prime | 头像 | 不可测 | 0.547 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_zhicai_prime.png` |
| 李成梁 | prime | 全身图 | 0.673 | 0.540 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/li_chengliang_prime.png` |
| 李成梁 | prime | 头像 | 0.082 | 0.900 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/li_chengliang_prime.png` |
| 王杲 | prime | 全身图 | 0.728 | 0.581 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_gao_prime.png` |
| 王杲 | prime | 头像 | 不可测 | 0.694 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_gao_prime.png` |
| 阿台 | prime | 全身图 | 0.743 | 0.670 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/atai_prime.png` |
| 阿台 | prime | 头像 | 不可测 | 0.909 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/atai_prime.png` |
| 觉昌安 | prime | 全身图 | 0.528 | 0.580 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/giocangga_prime.png` |
| 觉昌安 | prime | 头像 | 0.255 | 0.635 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/giocangga_prime.png` |
| 努尔哈赤 | prime | 全身图 | 0.654 | 0.617 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/nurhaci_prime.png` |
| 努尔哈赤 | prime | 头像 | 0.155 | 0.908 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/nurhaci_prime.png` |
| 塔克世 | prime | 全身图 | 0.600 | 0.581 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/taksi_prime.png` |
| 塔克世 | prime | 头像 | 0.093 | 0.630 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/taksi_prime.png` |
| 尼堪外兰 | prime | 全身图 | 0.521 | 0.578 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/nikan_wailan_prime.png` |
| 尼堪外兰 | prime | 头像 | 不可测 | 0.662 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/nikan_wailan_prime.png` |
| 杜松 | prime | 全身图 | 0.691 | 0.549 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/du_song_prime.png` |
| 杜松 | prime | 头像 | 0.258 | 0.710 | identity_similarity_below_threshold, reference_not_top1, expected_one_face_got_2 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/du_song_prime.png` |
| 杨镐 | prime | 全身图 | 0.667 | 0.571 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yang_hao_prime.png` |
| 杨镐 | prime | 头像 | 0.123 | 0.616 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yang_hao_prime.png` |
| 李选侍 | prime | 全身图 | 0.485 | 0.523 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/li_xuanshi_prime.png` |
| 李选侍 | prime | 头像 | 0.243 | 0.681 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/li_xuanshi_prime.png` |
| 杨涟 | prime | 全身图 | 0.403 | 0.519 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yang_lian_prime.png` |
| 杨涟 | prime | 头像 | 0.203 | 0.596 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yang_lian_prime.png` |
| 朱由校 | prime | 全身图 | 0.329 | 0.465 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhu_youxiao_prime.png` |
| 朱由校 | prime | 头像 | 0.216 | 0.850 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhu_youxiao_prime.png` |
| 王安 | prime | 全身图 | 0.318 | 0.479 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_an_prime.png` |
| 王安 | prime | 头像 | 0.046 | 0.572 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_an_prime.png` |
| 王化贞 | prime | 全身图 | 0.586 | 0.482 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wang_huazhen_prime.png` |
| 王化贞 | prime | 头像 | 0.224 | 0.588 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wang_huazhen_prime.png` |
| 孙承宗 | prime | 全身图 | 0.750 | 0.529 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/sun_chengzong_prime.png` |
| 孙承宗 | prime | 头像 | 0.151 | 0.604 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/sun_chengzong_prime.png` |
| 毛文龙 | prime | 全身图 | 0.777 | 0.561 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/mao_wenlong_prime.png` |
| 毛文龙 | prime | 头像 | 0.034 | 0.893 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/mao_wenlong_prime.png` |
| 魏忠贤 | prime | 全身图 | 0.613 | 0.614 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wei_zhongxian_prime.png` |
| 魏忠贤 | prime | 头像 | 0.083 | 0.674 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wei_zhongxian_prime.png` |
| 客氏 | prime | 全身图 | 0.563 | 0.891 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/ke_shi_prime.png` |
| 客氏 | prime | 头像 | 不可测 | 0.629 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/ke_shi_prime.png` |
| 代善 | prime | 全身图 | 0.716 | 0.541 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/daishan_prime.png` |
| 代善 | prime | 头像 | 0.022 | 0.947 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/daishan_prime.png` |
| 多尔衮 | prime | 全身图 | 0.299 | 0.529 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/dorgon_prime.png` |
| 多尔衮 | prime | 头像 | 0.207 | 0.612 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/dorgon_prime.png` |
| 皇太极 | prime | 全身图 | 0.706 | 0.603 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/hong_taiji_prime.png` |
| 皇太极 | prime | 头像 | 0.034 | 0.678 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/hong_taiji_prime.png` |
| 朱由检 | prime | 全身图 | 0.598 | 0.478 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhu_youjian_prime.png` |
| 朱由检 | prime | 头像 | 0.115 | 0.524 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhu_youjian_prime.png` |
| 崔呈秀 | prime | 全身图 | 0.628 | 0.520 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/cui_chengxiu_prime.png` |
| 崔呈秀 | prime | 头像 | 0.274 | 0.598 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/cui_chengxiu_prime.png` |
| 钱谦益 | prime | 全身图 | 0.663 | 0.417 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/qian_qianyi_prime.png` |
| 钱谦益 | prime | 头像 | 0.160 | 0.548 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/qian_qianyi_prime.png` |
| 温体仁 | prime | 全身图 | 0.540 | 0.446 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/wen_tiren_prime.png` |
| 温体仁 | prime | 头像 | 0.148 | 0.901 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/wen_tiren_prime.png` |
| 孔有德 | prime | 全身图 | 0.645 | 0.550 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/kong_youde_prime.png` |
| 孔有德 | prime | 头像 | 0.201 | 0.642 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/kong_youde_prime.png` |
| 曹文诏 | prime | 全身图 | 0.551 | 0.587 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/cao_wenzhao_prime.png` |
| 曹文诏 | prime | 头像 | 不可测 | 0.739 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/cao_wenzhao_prime.png` |
| 洪承畴 | prime | 全身图 | 0.673 | 0.578 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/hong_chengchou_prime.png` |
| 洪承畴 | prime | 头像 | 0.061 | 0.905 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/hong_chengchou_prime.png` |
| 陈奇瑜 | prime | 全身图 | 0.696 | 0.436 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/chen_qiyu_prime.png` |
| 陈奇瑜 | prime | 头像 | 不可测 | 0.557 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/chen_qiyu_prime.png` |
| 卢象升 | prime | 全身图 | 0.766 | 0.565 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/lu_xiangsheng_prime.png` |
| 卢象升 | prime | 头像 | 0.141 | 0.576 | identity_similarity_below_threshold, reference_not_top1, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/lu_xiangsheng_prime.png` |
| 孙传庭 | prime | 全身图 | 0.759 | 0.497 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/sun_chuanting_prime.png` |
| 孙传庭 | prime | 头像 | 0.281 | 0.454 | identity_similarity_below_threshold, style_similarity_below_threshold, reference_not_top1, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/sun_chuanting_prime.png` |
| 周延儒 | prime | 全身图 | 0.681 | 0.427 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/zhou_yanru_prime.png` |
| 周延儒 | prime | 头像 | 不可测 | 0.523 | identity_unmeasurable, reference_rank_unavailable, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/zhou_yanru_prime.png` |
| 杨嗣昌 | prime | 全身图 | 0.777 | 0.517 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/yang_sichang_prime.png` |
| 杨嗣昌 | prime | 头像 | 0.015 | 0.879 | identity_similarity_below_threshold, reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/yang_sichang_prime.png` |
| 熊文灿 | prime | 全身图 | 0.802 | 0.460 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/xiong_wencan_prime.png` |
| 熊文灿 | prime | 头像 | 0.331 | 0.533 | reference_not_top1 | `D:/workspace/ming-dynasty-portrait/assets/character_heads/xiong_wencan_prime.png` |
| 静闻 | prime | 全身图 | 0.786 | 0.550 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/jingwen_prime.png` |
| 静闻 | prime | 头像 | 不可测 | 0.580 | identity_unmeasurable, reference_rank_unavailable | `D:/workspace/ming-dynasty-portrait/assets/character_heads/jingwen_prime.png` |
| 徐霞客 | prime | 全身图 | 0.657 | 0.527 | paired_head_rejected | `D:/workspace/ming-dynasty-portrait/assets/character_figures_v1/xu_xiake_prime.png` |
| 徐霞客 | prime | 头像 | 0.329 | 0.389 | style_similarity_below_threshold, reference_not_top1, head_face_area_below_threshold | `D:/workspace/ming-dynasty-portrait/assets/character_heads/xu_xiake_prime.png` |

## 口径

- `first_episode=609` 的 609 本尊永不进入清理范围。
- 头像以角色自己的参考图做人脸相似度基准，并要求目标角色参考排名第一。
- 全身图继承同阶段头像的参考结论，并以 609 全身图为风格基线。
- 参考图不可测、脸数不为 1、脸区过小、目标参考非第一名，均不列为高置信审核项。
- 隔离操作为可恢复移动，不物理销毁文件。
