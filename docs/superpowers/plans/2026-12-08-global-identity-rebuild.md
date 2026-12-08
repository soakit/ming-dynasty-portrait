# 1-608 Global Identity Rebuild Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the conflicting 1-608 character identities, add stage-continuity variants, and select one globally feasible head per all 143 stages under fixed identity, face, style, family, cross-role, and stage gates.

**Architecture:** Treat the existing AINC pass and solved pilot rounds as one measured candidate pool. Derive the conflict graph using exact role IDs and approved family exceptions, rebuild only roles required to break the graph plus all affected multi-stage roles, then run a blood-aware global beam search over explicit candidate paths. Do not overwrite canonical assets.

**Tech Stack:** Python, Pillow, NumPy, ONNX Runtime YuNet/SFace, project `generate_images.py`, project stage-candidate selector, JSON/CSV manifests.

**Spec:** This plan implements the user-approved path from the 2026-12-08 global identity feasibility analysis. Formal gates remain fixed at unrelated cross-role cosine `<= 0.55` and same-role stage cosine `>= 0.50`.

## Global Constraints

- Keep the calibrated identity floor `0.191077`.
- Keep the approved style envelope `flat_ratio >= 0.6125`, `edge_density <= 0.0833`, and `palette_80 <= 20`.
- Exempt only the five approved family groups in `scripts/audit_cross_identity.py`.
- Require exactly one measurable face per selected candidate.
- Produce one selected image for every one of the 143 in-scope stages.
- Preserve all pre-existing candidates and canonical assets.

---

### Task 1: Blood-Aware and Portable Candidate Gates

**Files:**
- Modify: `scripts/audit_1_608_style_full.py`
- Modify: `scripts/select_stage_asset_candidates.py`
- Test: `tests/test_audit_1_608_style_full.py`
- Test: `tests/test_select_stage_asset_candidates.py`

**Interfaces:**
- Produces: `audit_1_608_style_full._pairwise()` classifies approved family pairs as `blood_related` rather than cross-role violations.
- Produces: candidate CSV rows may include an explicit absolute `path`; `select_stage_asset_candidates` uses it before directory lookup.

- [ ] Add a failing test where two approved family roles have high cosine similarity and must not increment cross violations.
- [ ] Run `py -3 -m unittest tests.test_audit_1_608_style_full -v`; expect the family-pair test to fail.
- [ ] Use `scripts.audit_cross_identity.is_blood_related()` in full-audit pairwise classification.
- [ ] Add a failing test where a manifest row with explicit `path` is selected without copying the image into `candidates-dir`.
- [ ] Run `py -3 -m unittest tests.test_select_stage_asset_candidates -v`; expect the explicit-path test to fail.
- [ ] Extend `read_candidate_manifest()` and `run_selection()` to honor explicit paths.
- [ ] Re-run both test modules; expect all tests to pass.

### Task 2: Unified 143-Stage Candidate Pool

**Files:**
- Create: `scripts/build_1_608_identity_rebuild.py`
- Create: `tests/test_build_1_608_identity_rebuild.py`
- Create: `productions/609_identity_global_rebuild_20261208/manifests/baseline_pool.csv`
- Create: `productions/609_identity_global_rebuild_20261208/reports/baseline_pool.json`

**Interfaces:**
- Produces: `build_baseline_pool(...) -> dict[str, Any]` with all 143 bases, existing AINC images, solved pilot selections, and measured gate metadata.
- Produces: `write_pool_outputs(...) -> dict[str, Any]` with a portable CSV containing `name,base_name,path`.

- [ ] Add a failing repository test asserting exactly 143 target bases and at least one candidate for every base.
- [ ] Run the new test; expect failure because the builder does not exist.
- [ ] Implement source discovery for the full AINC pass and solved pilot/round outputs.
- [ ] Measure each candidate for face count, identity similarity, and style metrics.
- [ ] Write the baseline candidate CSV and inventory report atomically.
- [ ] Run builder tests and the real builder; require 143/143 covered bases.

### Task 3: Conflict-Core Role Selection

**Files:**
- Modify: `scripts/build_1_608_identity_rebuild.py`
- Modify: `tests/test_build_1_608_identity_rebuild.py`
- Create: `productions/609_identity_global_rebuild_20261208/reports/conflict_plan.json`

**Interfaces:**
- Produces: `build_conflict_plan(measurements, ...) -> dict[str, Any]`.
- The plan contains the non-family connected components, a deterministic greedy role cover, all multi-stage roles with continuity violations, and the union of stages to rebuild.

- [ ] Add a failing test with a small graph and one approved family edge; expect the family edge excluded from the cover.
- [ ] Implement role-level non-family conflict graph construction and deterministic greedy role cover.
- [ ] Add all roles touched by same-role stage violations to the rebuild scope.
- [ ] Persist conflict evidence and selected role/stage scope.
- [ ] Run the real conflict plan and review the rebuild scope before image requests.

### Task 4: Identity-First Multi-Candidate Generation

**Files:**
- Modify: `scripts/build_1_608_identity_rebuild.py`
- Modify: `tests/test_build_1_608_identity_rebuild.py`
- Create: `productions/609_identity_global_rebuild_20261208/manifests/identity_rebuild_round1.csv`
- Create: `productions/609_identity_global_rebuild_20261208/plan.json`

**Interfaces:**
- Produces three variants per rebuild stage: `geometry`, `balanced`, and `stylized`.
- Uses `new-api-image`, the canonical source master as identity anchor, optional same-role stage anchor, and the 609 style board.

- [ ] Add a failing test asserting each rebuild row has at most three references, a unique name, and an explicit conflict-avoidance lock.
- [ ] Use distinct conflict descriptions from the role's nearest non-family graph neighbors.
- [ ] Generate all stages of a multi-stage role together so stage continuity can be evaluated jointly.
- [ ] Enforce prompt budget before writing the CSV.
- [ ] Generate a representative high-conflict sample and inspect face count, identity, and style.
- [ ] Launch the complete round with concurrency `3` and resumable state.

### Task 5: Candidate Measurement and Global Selection

**Files:**
- Modify: `scripts/build_1_608_identity_rebuild.py`
- Create: `productions/609_identity_global_rebuild_20261208/manifests/combined_pool.csv`
- Create: `productions/609_identity_global_rebuild_20261208/reports/combined_measurements.json`
- Create: `productions/609_identity_global_rebuild_20261208/reports/selection.json`

**Interfaces:**
- Filter candidates by face count `1`, identity floor, style envelope, and measurable embedding.
- Run `select_stage_asset_candidates.select_beam()` with explicit paths, blood-aware cross checks, and partial candidates.

- [ ] Add a failing test proving ineligible candidates are omitted before selection.
- [ ] Merge round candidates with the baseline pool and measure every image.
- [ ] Require at least one eligible candidate for every base before joint search.
- [ ] Run full 143-stage beam search with fixed `0.55` / `0.50` thresholds.
- [ ] If blocked, derive the unresolved conflict roles and generate another targeted round.

### Task 6: Final Technical Delivery

**Files:**
- Create: `productions/609_identity_global_rebuild_20261208/selected/`
- Create: `productions/609_identity_global_rebuild_20261208/review/final_selected.jpg`
- Create: `productions/609_identity_global_rebuild_20261208/reports/final_audit.json`
- Create: `productions/609_identity_global_rebuild_20261208/reports/selection_pairs.json`
- Create: `productions/609_identity_global_rebuild_20261208/README.md`

- [ ] Require `status=accepted`, `selected_count=143`, cross non-family violations `0`, and stage violations `0`.
- [ ] Verify each selected file is PNG, `1792x1024`, single-face, hash unique, and within identity/style gates.
- [ ] Generate an all-selected contact sheet and a conflict-pair report.
- [ ] Document provider, prompts, retries, remaining manual-review boundary, and exact reproduction commands.
- [ ] Run all relevant tests and direct audit commands before reporting completion.
