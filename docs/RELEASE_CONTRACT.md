# 人物资产发布契约

本契约是下游动画项目读取正式人物资产的唯一机器入口。任何动作、分镜、渲染或成片
流程都不得按文件名猜测资产，也不得使用候选图、旧副本或本地回退。

## 权威文件

- `character_refs/_release_libraries.json`
  - 声明角色库、角色圣经和正式资产目录。
- `character_refs/_release_approvals.json`
  - 人工审批账本，按精确路径和 SHA-256 绑定资产。
- `character_refs/_release_manifest.json`
  - 供下游只读消费的便携发布清单。
- `character_refs/_release_manifest_report.json`
  - 完整审计结果，记录期望数量、已批准数量及全部缺失项。
- `scripts/release_manifest.py`
  - 唯一清单构建与校验命令。

## 发布键

每个发布资产由四元组唯一标识：

```text
library_id / role_id / stage_id / kind
```

`kind` 只允许：

- `head`
- `figure`

`library_id` 必须在 `_release_libraries.json` 中声明。当前包含：

- `609_882`
- `1_608`

## 审批账本

`_release_approvals.json` 的每条记录必须包含：

- `library_id`
- `role_id`
- `stage_id`
- `kind`
- `path`：相对仓库根目录的正式资产路径
- `sha256`
- `approval_report`：相对仓库根目录的审批报告
- `approval_report_sha256`
- `operator`
- `reason`
- `approved_at`：带时区的 ISO-8601 时间

头像只能位于对应库声明的 `head_root`，全身图只能位于 `figure_root`。绝对路径、
目录穿越、候选目录、重复四元组、未知角色或阶段、审批报告变化和文件哈希变化都会
使构建失败。

## 构建与校验

```powershell
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json

py -3 scripts\release_manifest.py validate `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json
```

构建成功后：

- `_release_manifest.json` 只包含已经通过审批的资产。
- `_release_manifest_report.json` 必须逐项列出所有缺失资产。
- 只有 `ready_for_release=true` 才表示对应角色库的全部头像和全身图都已批准。

发布验收必须使用：

```powershell
py -3 scripts\release_manifest.py validate `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --require-ready
```

## 下游读取流程

1. 从 `MING_DYNASTY_PORTRAIT_ROOT` 解析人物库根目录。
2. 读取根目录下的 `character_refs/_release_manifest.json`。
3. 按 `library_id + role_id + stage_id + kind` 查找唯一资产。
4. 校验清单中的相对路径仍位于允许的正式目录。
5. 校验文件 SHA-256 与清单一致。
6. 任一步失败立即停止该角色或镜头，不得搜索旧副本、候选目录或隔离目录。

下游不得复制正式资产作为第二权威版本，也不得直接修改发布清单。

## 增量发布校验

当全局发布尚未完成时，下游可按实际镜头或任务需要校验精确资产集合：

```powershell
py -3 scripts\release_manifest.py validate-selection `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --requirements path\to\requirements.json `
  --report path\to\selection-report.json
```

需求文件格式：

```json
{
  "schema_version": 1,
  "assets": [
    {
      "library_id": "609_882",
      "role_id": "jiajing",
      "stage_id": "prime",
      "kind": "head"
    }
  ]
}
```

规则：

- 先验证完整发布清单及每个正式文件的 SHA-256。
- 只要求需求文件中的四元组全部存在，不要求 `ready_for_release=true`。
- 重复需求、未知字段、缺失资产或哈希不匹配均失败关闭。
- 任一需求缺失时统一报告全部缺失项。
- 不得回退到其他阶段、其他 kind、其他库、候选目录或本地旧副本。

候选-only 的 `609_882` 头像审查包位于
`productions/609_882_head_candidates_20261206/`，其中
`reports/approved_selection_example.json` 可直接用于验证当前 16 个已批准资产。

## 当前发布状态

当前契约覆盖两个角色库，共 584 个头像/全身图发布项：

- 已批准并通过哈希校验：16
- 缺失或尚未批准：568
- `ready_for_release=false`

已批准的 16 项来自 2026-12-05 人工确认的 8 组 609 身份头像和全身图。其余资产必须
完成审批记录并重新构建清单后才能进入下游生产。
