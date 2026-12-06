# 候选包完成后的仓库收尾路线图

> **面向执行代理：** 必须使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，按任务逐项执行本计划；使用 `- [ ]` 复选框跟踪进度。

**目标：** 将仓库从已经完成的 `609_882` 候选-only 阶段推进到两个角色库都通过完整审查、并且带 SHA-256 绑定的正式发布状态，同时让下游只能通过发布清单读取角色资产。

**架构：** 先收口当前正在进行的图像服务增强；再把 138 张候选的 QA 结果转成人工决策台账，只对拒绝项做定向重做；随后审批并安装头像、生成经审核的全身图，在发布契约中加入三个表现状态的 alias；再强制下游改用发布清单；最后按下游需求分批完成 `1_608`。所有阶段必须失败关闭并可追溯。

**技术栈：** Python 3.14、`unittest`、Pillow、YuNet/SFace、OpenCV/ONNX、现有图像生成服务、JSON/CSV 清单、Markdown 报告、PowerShell。

**规格来源：** `docs/RELEASE_CONTRACT.md`、`docs/PROJECT_RESPONSIBILITIES.md`、`docs/IDENTITY_STAGE_AND_DIFFERENTIATION_POLICY.md`、`docs/superpowers/specs/2026-12-06-609-882-candidate-pass-design.md`。

## 全局约束

- 正式头像和全身图只能存放在各自声明的正式资产目录。
- 下游只能读取 `_release_manifest.json` 中登记、且 SHA-256 匹配的资产。
- 表情、失势、倒台、流放等表现状态必须复用有实体身份的阶段。
- `yan_shifan_fall` 复用 `yan_shifan_prime`。
- `chou_luan_decline` 复用 `chou_luan_prime`。
- `shen_lian_exile` 复用 `shen_lian_prime`。
- 非亲属角色的 SFace 相似度必须 `<= 0.55`。
- 相邻阶段相似度必须 `>= 0.60`；远距离阶段相似度必须 `>= 0.50`。
- 头像必须先完成人工审核，之后才能生成对应全身图。
- 候选图、失败图和隔离图不得进入正式目录或发布清单。
- 遇到 HTTP 413、配额耗尽或鉴权失败时必须立即停止当前批次。
- 凭据不得写入源码、清单、报告、日志、Git 或对话输出。
- 所有代码行为必须先写测试；每个集数波次完成后必须运行全量测试。

## 当前基线

| 项目 | 当前状态 |
|---|---:|
| `609_882` 阶段数 | 149 |
| `1_608` 阶段数 | 143 |
| 发布键总数 | 584 |
| 已批准发布键 | 16 |
| 缺失发布键 | 568 |
| `609_882` 缺口 | 141 个头像 + 141 张全身图 |
| `1_608` 缺口 | 143 个头像 + 143 张全身图 |
| 正式头像 | 13 张 |
| 正式全身图 | 12 张 |
| 完整正式阶段 | 12 个 |
| 已生成身份头像候选 | 138 张 |
| QA 可进入人工初审 | 3 张 |
| QA 判定需重做或重点复核 | 135 张 |
| 候选单脸检测失败 | 0 张 |
| 联系表 | 6 张 |
| 全身图/复用计划 | 138 条待审头像 + 3 条 identity 复用 |

冲突范围最大的一对是 `lu_xiangsheng_prime` 与 `tan_lun_prime`，
相似度为 `0.841802`。同角色最低结果出现在 `xu_jie_elder` 与
`xu_jie_young` 之间，相似度为 `0.369007`。

当前分支另有 3 个尚未提交的图像服务改动：
`ainc-image` 服务接入和并行批次执行。这些改动已通过专项测试，
但在启动下一轮图像生成前必须先完成收口。

---

### 任务 1：收口当前图像服务改动

**文件：**
- 修改：`scripts/generate_images.py`
- 修改：`scripts/teleapi_credentials.py`
- 测试：`tests/test_generate_images.py`

**接口：**
- 消费：现有 provider 抽象和 DPAPI 凭据加载器。
- 产出：`ainc-image`、`--max-concurrent`，以及并行执行时的配额停止行为。

- [ ] **步骤 1：在当前工作区重跑专项测试**

```powershell
py -3 -m unittest tests.test_generate_images -q
```

预期：69 项图像生成测试全部通过。

- [ ] **步骤 2：确认源码和报告路径中不存在真实密钥**

```powershell
rg -n "AINC_IMAGE_KEY\s*=|ainc_image_key\s*=" scripts tests
```

预期：只出现环境变量名和 DPAPI 加载器名，不出现真实值。

- [ ] **步骤 3：验证新 provider 契约**

```powershell
py -3 -m unittest `
  tests.test_generate_images.GenerateImageTests.test_ainc_provider_uses_dedicated_gpt_image_contract `
  tests.test_generate_images.GenerateImageTests.test_ainc_generate_image_prepares_reference_as_data_urls `
  tests.test_generate_images.GenerateImageTests.test_batch_generates_in_parallel_when_requested `
  tests.test_generate_images.GenerateImageTests.test_parallel_batch_stops_scheduling_after_quota_exhaustion `
  -v
```

预期：provider URL、模型、尺寸、有序 data URL、并发和配额停止测试全部通过。

- [ ] **步骤 4：运行全量测试**

```powershell
py -3 -m unittest discover -s tests -q
```

预期：0 失败。

- [ ] **步骤 5：只提交图像服务相关文件**

```powershell
git add scripts/generate_images.py scripts/teleapi_credentials.py tests/test_generate_images.py
git commit -m "feat: add ainc image provider and parallel batches"
```

---

### 任务 2：建立候选人工审查决策台账

**文件：**
- 新建：`scripts/review_609_882_candidate_pass.py`
- 新建：`tests/test_review_609_882_candidate_pass.py`
- 新建：`productions/609_882_head_candidates_20261206/review/decisions.json`
- 新建：`productions/609_882_head_candidates_20261206/review/queue.json`
- 新建：`productions/609_882_head_candidates_20261206/review/queue.md`

**接口：**
- 消费：`reports/qa.json`、`reports/candidate_inventory.json`、`reports/figure_plan.json` 和 `contacts/*.jpg`。
- 产出：
  - `build_review_queue(qa_report: Mapping[str, Any], inventory: Mapping[str, Any]) -> dict[str, Any]`
  - `write_review_packet(queue: Mapping[str, Any], output_dir: Path) -> dict[str, Any]`
  - CLI 命令 `build` 和 `status`。

决策文件结构：

```json
{
  "schema_version": 1,
  "items": [
    {
      "base_name": "jingwen_prime",
      "role_id": "jingwen",
      "stage_id": "prime",
      "decision": "pending",
      "reason": "",
      "reviewer": "",
      "reviewed_at": null
    }
  ]
}
```

允许的决策值：`approve`、`rebuild`、`reuse_existing`、`reject`。

- [ ] **步骤 1：先写失败的候选队列测试**

```python
def test_review_queue_covers_each_candidate_once(self) -> None:
    queue = module.build_review_queue(qa, inventory)
    names = [item["base_name"] for item in queue["items"]]
    self.assertEqual(len(names), 138)
    self.assertEqual(len(names), len(set(names)))

def test_review_queue_orders_highest_conflict_roles_first(self) -> None:
    queue = module.build_review_queue(qa, inventory)
    self.assertEqual(
        {item["role_id"] for item in queue["items"][:2]},
        {"lu_xiangsheng", "tan_lun"},
    )
```

- [ ] **步骤 2：运行测试并确认 RED**

```powershell
py -3 -m unittest tests.test_review_609_882_candidate_pass -v
```

预期：失败，因为审查模块尚不存在。

- [ ] **步骤 3：实现确定的排序规则**

候选按以下顺序排列：

1. 最大跨角色相似度降序；
2. 被拒绝的配对数降序；
3. 首次登场集数升序；
4. base name 升序。

每个队列项包含：

- base name、角色 ID、显示名、阶段 ID、首次登场集数；
- 当前 QA 状态和人脸数量；
- 最大跨角色相似度及冲突 base names；
- 候选图直接路径；
- 联系表路径和所属波次；
- 决策模板。

- [ ] **步骤 4：原子写入审查文档**

写入 `queue.json`、`queue.md` 和 `decisions.json`；遇到重复或缺失候选时失败关闭。

- [ ] **步骤 5：运行 CLI 并核对数量**

```powershell
py -3 scripts\review_609_882_candidate_pass.py build
py -3 scripts\review_609_882_candidate_pass.py status
```

预期：

```json
{"items":138,"pending":138,"approved":0,"rebuild":0,"reuse":0,"reject":0}
```

- [ ] **步骤 6：提交任务 2**

```powershell
git add scripts/review_609_882_candidate_pass.py tests/test_review_609_882_candidate_pass.py productions/609_882_head_candidates_20261206/review
git commit -m "feat: create 609-882 candidate review ledger"
```

---

### 任务 3：对拒绝候选做定向身份重做

**文件：**
- 新建：`scripts/plan_609_882_candidate_remediation.py`
- 新建：`tests/test_plan_609_882_candidate_remediation.py`
- 消费：`productions/609_882_head_candidates_20261206/review/decisions.json`
- 新建：`productions/609_882_head_candidates_20261206/remediation/plan.json`
- 新建：`productions/609_882_head_candidates_20261206/remediation/manifests/*.csv`

**接口：**
- 消费：人工标记为 `rebuild` 的决策、QA 冲突图、身份卡和角色圣经。
- 产出：
  - `build_remediation_plan(decisions: Mapping[str, Any], qa: Mapping[str, Any], bible: Mapping[str, Any]) -> dict[str, Any]`
  - `write_remediation_batches(plan: Mapping[str, Any], output_dir: Path) -> dict[str, Any]`

- [ ] **步骤 1：先写失败的目标选择测试**

```python
def test_rebuild_plan_only_contains_human_marked_items(self) -> None:
    plan = module.build_remediation_plan(decisions, qa, bible)
    self.assertEqual(
        {item["base_name"] for item in plan["items"]},
        {"lu_xiangsheng_prime", "tan_lun_prime"},
    )

def test_rebuild_prompt_reserves_nearest_conflict_traits(self) -> None:
    plan = module.build_remediation_plan(decisions, qa, bible)
    item = plan["items"][0]
    self.assertEqual(item["max_conflict"]["role_id"], "tan_lun")
    self.assertIn("strong square face", item["negative_prompt"])
```

- [ ] **步骤 2：运行测试并确认 RED**

```powershell
py -3 -m unittest tests.test_plan_609_882_candidate_remediation -v
```

预期：失败，因为重做规划器尚不存在。

- [ ] **步骤 3：生成定向替换候选**

对每个人工选择重做的角色：

- 最多生成 3 张定向候选；
- 使用该角色最强的、已批准或可靠历史参考；
- 在负向提示中加入相似度最高冲突角色的全部保留特征；
- 保持 `16*9`、单人、深色中性背景和 609 墨线平涂风格；
- 每个阶段生成满 3 张后停止。

- [ ] **步骤 4：联合筛选替换候选**

复用现有 beam selection 逻辑，为每个重做角色选出一张候选。
只要任一非亲属角色对超过 `0.55`，或同角色阶段对低于连续性门槛，
整组组合就必须失败。

- [ ] **步骤 5：生成第二轮人工审查联系表**

写入：

```text
remediation/review/batch_01_candidates.jpg
remediation/review/batch_01_reference_pairs.jpg
remediation/review/batch_01_report.json
```

状态保持 `awaiting_human_review`；不得安装正式文件。

- [ ] **步骤 6：提交任务 3**

```powershell
git add scripts/plan_609_882_candidate_remediation.py tests/test_plan_609_882_candidate_remediation.py productions/609_882_head_candidates_20261206/remediation
git commit -m "feat: plan targeted identity remediation"
```

---

### 任务 4：在发布契约中加入表现状态复用

**文件：**
- 修改：`character_refs/_release_libraries.json`
- 修改：`scripts/release_manifest.py`
- 修改：`tests/test_release_manifest.py`
- 修改：`docs/RELEASE_CONTRACT.md`

**接口：**
- 消费：表现状态对应的 prime 正式资产。
- 产出：引用 prime 文件与哈希的 alias 发布键，不创建新图片。

在角色库配置中加入 stage alias 列表：

```json
{
  "library_id": "609_882",
  "stage_aliases": [
    {
      "role_id": "yan_shifan",
      "stage_id": "fall",
      "source_stage_id": "prime"
    },
    {
      "role_id": "chou_luan",
      "stage_id": "decline",
      "source_stage_id": "prime"
    },
    {
      "role_id": "shen_lian",
      "stage_id": "exile",
      "source_stage_id": "prime"
    }
  ]
}
```

- [ ] **步骤 1：先写失败的 alias 测试**

```python
def test_release_alias_resolves_to_prime_asset_hash(self) -> None:
    manifest, report = module.build_release_manifest(...)
    fall = next(
        item for item in manifest["assets"]
        if item["role_id"] == "yan_shifan" and item["stage_id"] == "fall"
    )
    prime = next(
        item for item in manifest["assets"]
        if item["role_id"] == "yan_shifan" and item["stage_id"] == "prime"
    )
    self.assertEqual(fall["sha256"], prime["sha256"])
    self.assertEqual(fall["alias_of"], "609_882:yan_shifan:prime")

def test_alias_requires_source_kind_to_exist(self) -> None:
    with self.assertRaisesRegex(module.ReleaseManifestError, "alias source"):
        module.build_release_manifest(...)
```

- [ ] **步骤 2：运行测试并确认 RED**

```powershell
py -3 -m unittest tests.test_release_manifest.ReleaseAliasTests -v
```

预期：失败，因为 `stage_aliases` 尚不支持。

- [ ] **步骤 3：实现 alias 展开**

对每个 alias 和每种 `kind`：

- 要求源阶段在同一角色库、同一角色下存在；
- 要求源正式资产已经批准；
- 生成使用请求阶段键的发布记录；
- 从源资产复制路径和 SHA-256；
- 写入 `alias_of`；
- 拒绝重复 alias 目标和 alias 链。

- [ ] **步骤 4：验证 alias 感知的增量发布校验**

```powershell
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json
py -3 scripts\release_manifest.py validate `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json
```

预期：alias 与直接资产使用同一套哈希校验，且不需要新增图片文件。

- [ ] **步骤 5：提交任务 4**

```powershell
git add character_refs/_release_libraries.json scripts/release_manifest.py tests/test_release_manifest.py docs/RELEASE_CONTRACT.md
git commit -m "feat: support presentation-state release aliases"
```

---

### 任务 5：安装已审核的 609-882 头像并生成全身图

**文件：**
- 消费：`productions/609_882_head_candidates_20261206/review/decisions.json`
- 消费：`productions/609_882_head_candidates_20261206/remediation/review/*`
- 修改：`character_refs/_release_approvals.json`
- 修改：`assets/character_heads/*`
- 修改：`assets/character_figures_v1/*`
- 新建：`productions/609_882_formal_completion/` 下的审批报告

**接口：**
- 消费：人工批准的头像决策和 alias 定义。
- 产出：已批准的正式头像/全身图对，以及更新后的发布记录。

- [ ] **步骤 1：只安装人工批准的头像**

对每个 `approve` 决策：

- 将候选复制到 `assets/character_heads/<base>.png`；
- 运行单脸、脸区面积、跨人物差异和阶段连续性审计；
- 写入人工批准报告；
- 追加带哈希的审批记录。

对每个 `reuse_existing` 决策，只建立 alias，不复制文件。

- [ ] **步骤 2：拒绝为未审核头像生成全身图**

```powershell
py -3 scripts\plan_missing_stage_assets.py --kind figures
```

预期：只有已批准阶段才会产生全身图请求。

- [ ] **步骤 3：按六个波次生成并审核全身图**

沿用以下分段：

```text
609-620
621-630
631-700
701-750
751-810
811-882
```

每个全身图波次必须：

1. 为每个已批准阶段生成一张强候选；
2. 验证头像到全身图的身份一致性；
3. 验证全身构图、脚部可见和中性背景；
4. 运行跨角色与同角色阶段检查；
5. 生成人工审查联系表；
6. 只有审批通过才安装；
7. 重建发布清单。

- [ ] **步骤 4：验证 `609_882` 完成**

```powershell
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_heads `
  --report character_refs\_cross_identity_609_heads.json
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_figures_v1 `
  --asset-type figures `
  --report character_refs\_cross_identity_609_figures.json
py -3 scripts\audit_stage_consistency.py
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json
```

预期：149 个 `609_882` 阶段键全部可解析，其中 6 个表现状态键通过 alias 提供。

- [ ] **步骤 5：每个波次完成后提交**

```powershell
git add assets character_refs/_release_approvals.json productions/609_882_formal_completion
git commit -m "feat: complete approved 609-882 character wave"
```

---

### 任务 6：强制下游只通过发布清单读取角色资产

**文件：**
- 下游修改：`D:\workspace\tools\ming\scripts\portrait_assets.py`
- 下游测试：`D:\workspace\tools\ming\tests\test_portrait_assets.py`
- 下游修改：目前直接调用 `resolve_asset` 的脚本。

**接口：**
- 消费：`validate-selection` 和 `_release_manifest.json`。
- 产出：`resolve_release_asset(library_id, role_id, stage_id, kind) -> Path`。

- [ ] **步骤 1：先写失败的下游解析器测试**

```python
def test_resolver_rejects_unapproved_candidate_even_when_file_exists(self) -> None:
    with self.assertRaisesRegex(ReleaseAssetError, "not approved"):
        module.resolve_release_asset(
            "609_882", "lu_bing", "prime", "head"
        )
```

- [ ] **步骤 2：实现清单查找和哈希校验**

解析器必须：

- 从 `MING_DYNASTY_PORTRAIT_ROOT` 加载 `_release_manifest.json`；
- 按精确四元组查找；
- 验证文件仍位于允许的正式目录；
- 每次生产调用都验证 SHA-256；
- 对 `alias_of` 直接解析源文件，不复制；
- 键缺失、存在歧义或哈希不匹配时立即失败。

- [ ] **步骤 3：删除静默直接路径回退**

当前直接读取 `assets/character_heads/...` 或
`character_refs/...` 的脚本必须改为调用发布解析器。

- [ ] **步骤 4：验证下游测试**

```powershell
py -3 -m unittest tests.test_portrait_assets tests.test_build_609_quality_v4 -v
```

预期：候选目录和隔离目录被拒绝；已批准 alias 能正常解析。

- [ ] **步骤 5：在下游仓库提交**

```powershell
git add scripts/portrait_assets.py tests/test_portrait_assets.py scripts
git commit -m "feat: resolve characters through release manifest"
```

---

### 任务 7：完成 `1_608` 角色库

**文件：**
- 新建：`productions/1_608_completion/plan.json`
- 新建：`productions/1_608_completion/manifests/*.csv`
- 修改：`assets/character_heads_1_608/*`
- 修改：`assets/character_figures_v1_1_608/*`
- 修改：`character_refs/_release_approvals.json`

**接口：**
- 消费：`_character_bible_1_608.json`、已验证参考图和身份卡。
- 产出：143 组已批准的头像/全身图阶段对。

- [ ] **步骤 1：按集数建立完整波次计划**

将 143 个 `1_608` 阶段按下游实际消费顺序划分波次。
每个波次记录角色 ID、阶段 ID、首次集数、参考等级和预期输出对。

- [ ] **步骤 2：先头像，后全身图**

每个波次：

1. 为每个阶段生成一张强头像候选；
2. 运行单脸和跨人物差异审计；
3. 生成人工审查联系表；
4. 只安装已批准头像；
5. 审批后再规划全身图。

- [ ] **步骤 3：头像审批后生成全身图**

使用已批准的同阶段头像作为身份锚点，
使用 609 风格板作为风格参考生成全身图候选。

- [ ] **步骤 4：逐波验证**

```powershell
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_heads_1_608 `
  --report character_refs\_cross_identity_1_608_heads.json
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_figures_v1_1_608 `
  --asset-type figures `
  --report character_refs\_cross_identity_1_608_figures.json
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json
```

预期：143 个 `1_608` 阶段键全部可解析。

- [ ] **步骤 5：每个波次完成后提交**

```powershell
git add assets/character_heads_1_608 assets/character_figures_v1_1_608 character_refs/_release_approvals.json productions/1_608_completion
git commit -m "feat: complete approved 1-608 character wave"
```

---

### 任务 8：最终发布门禁

**文件：**
- 修改：`README.md`
- 修改：`docs/RELEASE_CONTRACT.md`
- 修改：`character_refs/_project_state.json`
- 修改：`character_refs/_release_manifest.json`
- 修改：`character_refs/_release_manifest_report.json`

**接口：**
- 消费：两个已完成角色库和下游发布清单解析器。
- 产出：`ready_for_release=true` 的最终可审计发布包。

- [ ] **步骤 1：要求全局发布完成**

```powershell
py -3 scripts\release_manifest.py validate `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --require-ready
```

预期：返回 0，584/584 个键全部可解析。

- [ ] **步骤 2：验证 alias 和全部哈希**

```powershell
py -3 scripts\release_manifest.py validate-selection `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --requirements productions\final_release_requirements.json `
  --report productions\final_release_validation.json
```

预期：所有直接资产和表现状态 alias 均通过。

- [ ] **步骤 3：运行最终审计**

```powershell
py -3 scripts\audit_identity_cards.py
py -3 scripts\audit_stage_consistency.py
py -3 scripts\audit_project_state.py --output character_refs\_project_state.json
py -3 -m unittest discover -s tests -q
```

预期：

- 身份卡审计通过；
- 阶段一致性审计通过；
- 项目状态 `accepted`，本地链接无断链；
- 全量测试通过。

- [ ] **步骤 4：验证下游端到端**

在干净环境中设置 `MING_DYNASTY_PORTRAIT_ROOT` 指向本仓库，
运行下游 609 和 1-608 冒烟测试。

预期：所有需要角色资产的场景均通过发布清单解析，且不触发任何本地回退。

- [ ] **步骤 5：提交并推送发布结果**

```powershell
git add README.md docs character_refs assets productions
git commit -m "release: publish complete character asset library"
git push origin codex/p0-p1-release-contract
```

## 优先级顺序

1. 任务 1：收口当前图像服务改动。
2. 任务 2：建立人工审查决策台账。
3. 任务 3：只重做被拒绝的候选。
4. 任务 4：在正式安装前实现表现状态 alias。
5. 任务 5：安装安全头像并生成已批准全身图。
6. 任务 6：移除下游直接路径回退。
7. 任务 7：完成 `1_608`。
8. 任务 8：要求 `ready_for_release=true`。

## 完成标准

- 584/584 个发布键通过校验。
- `ready_for_release=true`。
- 不存在重复、通用或未解析的身份对。
- 所有表现状态都通过 alias 解析。
- 所有正式文件都有审批报告和匹配的 SHA-256。
- 下游测试证明候选图、隔离文件和本地旧副本无法进入生产。
- 本仓库和下游仓库全量测试全部通过。
