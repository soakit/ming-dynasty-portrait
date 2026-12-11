import {
  candidateDeletionState,
  filterReviewRoles,
  normalizeReviewFilters,
  projectReviewDataForKind,
  qualityScoreValue,
  stageHasCandidate,
} from "./core.mjs";

const DRAFT_KEY = "ming-head-review-drafts-v1";
const FILTER_KEY = "ming-head-review-filters-v2";
const STATUS_LABELS = {
  all: "全部阶段",
  pending: "待定稿",
  finalized: "已定稿",
};
const QUALITY_GRADE_LABELS = {
  excellent: "优秀",
  good: "良好",
  review: "可审",
  weak: "偏弱",
  reject: "不合格",
  protected: "定稿保留",
};
const QUALITY_REASON_LABELS = {
  face_count_not_one: "检测到的人脸数不是 1",
  face_area_below_floor: "人脸区域过小",
  image_size_not_1792x1024: "图像尺寸不符合头图标准",
  image_size_not_736x1312: "图像尺寸不符合全身图标准",
  image_unmeasurable: "图片无法读取或测量",
  identity_below_positive_floor: "身份与参考图差异过大",
  flat_ratio_below_positive_floor: "平涂比例低于风格下限",
  edge_density_above_positive_ceiling: "线条/纹理密度高于风格上限",
  palette_80_above_positive_ceiling: "主色数量高于风格上限",
};
Object.assign(QUALITY_REASON_LABELS, {
  identity_unmeasured: "身份尚未测量",
  identity_unmeasurable: "身份无法测量",
  face_unmeasured: "面部尚未测量",
  face_unmeasurable: "面部无法测量",
  style_outside_positive_envelope: "风格偏离该角色定稿样本",
});
const INITIAL_SAVED_FILTERS = loadSavedFilters();

const state = {
  data: null,
  assetKind: INITIAL_SAVED_FILTERS?.assetKind || "head",
  filters: {
    startEpisode: null,
    endEpisode: null,
    query:
      typeof INITIAL_SAVED_FILTERS?.query === "string"
        ? INITIAL_SAVED_FILTERS.query
        : "",
    status: INITIAL_SAVED_FILTERS?.status || "all",
  },
  drafts: loadDrafts(),
  regenSelection: new Set(),
  modal: null,
  pollTimer: null,
  jobDismissed: false,
  rangeTimer: null,
};

const elements = {
  episodeStart: document.querySelector("#episode-start"),
  episodeEnd: document.querySelector("#episode-end"),
  resetEpisodeRange: document.querySelector("#reset-episode-range"),
  rangePresets: document.querySelector("#range-presets"),
  episodeRangeNote: document.querySelector("#episode-range-note"),
  search: document.querySelector("#people-search"),
  clearSearch: document.querySelector("#clear-search"),
  statusFilters: document.querySelector("#status-filters"),
  resetFilters: document.querySelector("#reset-filters"),
  roleList: document.querySelector("#role-list"),
  resultTitle: document.querySelector("#result-title"),
  resultSubtitle: document.querySelector("#result-subtitle"),
  heroStats: document.querySelector("#hero-stats"),
  progressText: document.querySelector("#header-progress-text"),
  progressRing: document.querySelector("#header-progress-ring"),
  progressPercent: document.querySelector("#header-progress-percent"),
  dock: document.querySelector("#selection-dock"),
  dockSelected: document.querySelector("#dock-selected-count"),
  dockRegen: document.querySelector("#dock-regen-count"),
  bulkFinalize: document.querySelector("#bulk-finalize"),
  bulkRegenerate: document.querySelector("#bulk-regenerate"),
  clearDock: document.querySelector("#clear-dock"),
  clearRegen: document.querySelector("#clear-regen-selection"),
  selectVisiblePending: document.querySelector("#select-visible-pending"),
  mobileFilterToggle: document.querySelector("#mobile-filter-toggle"),
  mobileFilterCount: document.querySelector("#mobile-filter-count"),
  filterPanel: document.querySelector("#filter-panel"),
  modal: document.querySelector("#image-modal"),
  modalCandidateImage: document.querySelector("#modal-candidate-image"),
  modalTitle: document.querySelector("#modal-title"),
  modalRole: document.querySelector("#modal-role"),
  modalReference: document.querySelector("#modal-reference"),
  modalMeta: document.querySelector("#modal-meta"),
  modalDescription: document.querySelector("#modal-description"),
  modalSelect: document.querySelector("#modal-select"),
  modalDelete: document.querySelector("#modal-delete"),
  modalOpenFolder: document.querySelector("#modal-open-folder"),
  modalOpenFull: document.querySelector("#modal-open-full"),
  jobTray: document.querySelector("#job-tray"),
  jobTitle: document.querySelector("#job-title"),
  jobSubtitle: document.querySelector("#job-subtitle"),
  jobProgress: document.querySelector("#job-progress"),
  dismissJob: document.querySelector("#dismiss-job"),
  toastStack: document.querySelector("#toast-stack"),
  assetTabs: [...document.querySelectorAll("[data-asset-kind]")],
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function loadDrafts() {
  try {
    const value = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}");
    return new Map(Object.entries(value));
  } catch {
    return new Map();
  }
}

function loadSavedFilters() {
  try {
    const value = JSON.parse(localStorage.getItem(FILTER_KEY) || "null");
    return value && typeof value === "object" ? value : null;
  } catch {
    return null;
  }
}

function saveFilters() {
  localStorage.setItem(
    FILTER_KEY,
    JSON.stringify({
      assetKind: state.assetKind,
      startEpisode: state.filters.startEpisode,
      endEpisode: state.filters.endEpisode,
      query: state.filters.query,
      status: state.filters.status,
    }),
  );
}

function saveDrafts() {
  localStorage.setItem(DRAFT_KEY, JSON.stringify(Object.fromEntries(state.drafts)));
}

function projectedDataForKind(kind = state.assetKind) {
  return projectReviewDataForKind(state.data ?? { roles: [] }, kind);
}

function allStages(data = null) {
  const projected = data ?? projectedDataForKind();
  return (projected.roles ?? []).flatMap((role) =>
    role.stages.map((stage) => ({ role, stage })),
  );
}

function allStagesForKind(kind) {
  return allStages(projectedDataForKind(kind));
}

function currentKindMeta() {
  return (
    state.data?.asset_kinds?.find((item) => item.id === state.assetKind) ?? {
      id: state.assetKind,
      label: state.assetKind,
      available_count: 0,
    }
  );
}

function currentKindSummary() {
  return (
    state.data?.kind_summaries?.[state.assetKind] ?? {
      role_count: 0,
      stage_count: 0,
      candidate_count: 0,
      finalized_count: 0,
    }
  );
}

function stageContext(assetKey) {
  return allStages().find(({ stage }) => stage.asset_key === assetKey) ?? null;
}

function selectedCandidateFor(stage) {
  const draftId = state.drafts.get(stage.asset_key);
  if (stageHasCandidate(stage, draftId)) {
    return stage.candidates.find((candidate) => candidate.id === draftId);
  }
  if (stageHasCandidate(stage, stage.finalization?.candidate_id)) {
    return stage.candidates.find(
      (candidate) => candidate.id === stage.finalization.candidate_id,
    );
  }
  return null;
}

function selectedDraftItems() {
  const items = [];
  for (const { stage } of allStages()) {
    const candidateId = state.drafts.get(stage.asset_key);
    if (stageHasCandidate(stage, candidateId)) {
      items.push({ asset_key: stage.asset_key, candidate_id: candidateId });
    }
  }
  return items;
}

function currentFilteredRoles() {
  return filterReviewRoles(projectedDataForKind(), state.filters);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: options.body ? { "Content-Type": "application/json" } : undefined,
    ...options,
  });
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    throw new Error(payload?.error || `请求失败（HTTP ${response.status}）`);
  }
  return payload;
}

async function loadData({ quiet = false } = {}) {
  try {
    const data = await api("/api/data");
    state.data = data;
    const restored = normalizeReviewFilters(loadSavedFilters(), data);
    state.assetKind = restored.assetKind;
    state.filters.startEpisode = restored.startEpisode;
    state.filters.endEpisode = restored.endEpisode;
    state.filters.query = restored.query;
    state.filters.status = restored.status;
    elements.search.value = restored.query;
    elements.clearSearch.hidden = !restored.query;
    pruneDraftSelections();
    renderAll();
    if (!quiet) {
      announce("人物档案与候选图已载入。", "success");
    }
  } catch (error) {
    elements.roleList.innerHTML = `
      <div class="empty-state">
        <div>
          <p class="eyebrow">LOAD FAILED</p>
          <h2>无法载入审片数据</h2>
          <p>${escapeHtml(error.message)}</p>
        </div>
      </div>
    `;
    elements.resultTitle.textContent = "载入失败";
    elements.resultSubtitle.textContent = error.message;
  }
}

function pruneDraftSelections() {
  const valid = new Set();
  const validRegenerationAssets = new Set();
  for (const kind of state.data.asset_kinds?.map((item) => item.id) ?? ["head"]) {
    for (const { stage } of allStagesForKind(kind)) {
      for (const candidate of stage.candidates) {
        valid.add(`${stage.asset_key}:${candidate.id}`);
      }
      if (kind === "head") {
        validRegenerationAssets.add(stage.asset_key);
      }
    }
  }
  let changed = false;
  for (const [assetKey, candidateId] of state.drafts.entries()) {
    if (!valid.has(`${assetKey}:${candidateId}`)) {
      state.drafts.delete(assetKey);
      changed = true;
    }
  }
  if (changed) {
    saveDrafts();
  }
  for (const assetKey of state.regenSelection) {
    if (!validRegenerationAssets.has(assetKey)) {
      state.regenSelection.delete(assetKey);
    }
  }
}

function renderAll() {
  if (!state.data) {
    return;
  }
  if (state.filters.startEpisode == null || state.filters.endEpisode == null) {
    state.filters.startEpisode = state.data.episode_range.start;
    state.filters.endEpisode = state.data.episode_range.end;
  }
  renderAssetTabs();
  renderEpisodeRange();
  renderSummary();
  renderStatusCounts();
  renderRoles();
  renderDock();
  updateMobileFilterLabel();
}

function renderAssetTabs() {
  for (const tab of elements.assetTabs) {
    const relatedKind = tab.dataset.assetKind;
    const kindMeta = state.data.asset_kinds?.find(
      (item) => item.id === relatedKind,
    );
    const count = kindMeta?.stage_count ?? 0;
    const active = relatedKind === state.assetKind;
    const countLabel = tab.querySelector("small");
    if (countLabel) {
      countLabel.textContent =
        count > 0 ? `${count} 个阶段 · ${kindMeta.finalized_count} 已定稿` : "暂无";
    }
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-pressed", String(active));
    tab.disabled = count === 0;
  }
  elements.roleList.dataset.assetView = state.assetKind;
}

function renderEpisodeRange() {
  const { start, end, manifest_episodes: manifestEpisodes } =
    state.data.episode_range;
  elements.episodeStart.min = String(start);
  elements.episodeStart.max = String(end);
  elements.episodeEnd.min = String(start);
  elements.episodeEnd.max = String(end);
  elements.episodeStart.value = String(state.filters.startEpisode);
  elements.episodeEnd.value = String(state.filters.endEpisode);
  elements.episodeRangeNote.textContent =
    `全库 ${start}–${end} 集；${manifestEpisodes.length} 集已有分镜清单，` +
    "其余集按人物首次出现与已知出现记录筛选。";
  for (const button of elements.rangePresets.querySelectorAll("button")) {
    button.classList.toggle(
      "active",
      Number(button.dataset.rangeStart) === state.filters.startEpisode &&
        Number(button.dataset.rangeEnd) === state.filters.endEpisode,
    );
  }
}

function renderSummary() {
  const summary = currentKindSummary();
  const kindLabel = currentKindMeta().label;
  const progress = summary.stage_count
    ? Math.round((summary.finalized_count / summary.stage_count) * 100)
    : 0;
  elements.heroStats.innerHTML = `
    <div class="hero-stat">
      <span>相关人物</span>
      <strong>${summary.role_count}</strong>
      <small>角色 / 身份</small>
    </div>
    <div class="hero-stat">
      <span>${escapeHtml(kindLabel)}阶段</span>
      <strong>${summary.stage_count}</strong>
      <small>含年龄与状态变体</small>
    </div>
    <div class="hero-stat">
      <span>候选图</span>
      <strong>${summary.candidate_count}</strong>
      <small>全部展示 · 自动评分</small>
    </div>
    <div class="hero-stat">
      <span>已定稿</span>
      <strong>${summary.finalized_count}</strong>
      <small>本轮入选 ${progress}%</small>
    </div>
  `;
  elements.progressText.textContent = `${summary.finalized_count} / ${summary.stage_count}`;
  elements.progressPercent.textContent = `${progress}%`;
  elements.progressRing.style.setProperty("--progress", `${progress * 3.6}deg`);
  elements.progressRing.setAttribute("aria-valuenow", String(progress));
}

function stageStatus(stage) {
  if (stage.finalization) {
    return "finalized";
  }
  return "pending";
}

function renderStatusCounts() {
  const stages = filterReviewRoles(projectedDataForKind(), {
    ...state.filters,
    status: "all",
  }).flatMap((role) => role.stages);
  const finalized = stages.filter((stage) => stage.finalization).length;
  const pending = stages.length - finalized;
  document.querySelector("#status-count-all").textContent = String(stages.length);
  document.querySelector("#status-count-pending").textContent = String(pending);
  document.querySelector("#status-count-finalized").textContent = String(finalized);
  for (const button of elements.statusFilters.querySelectorAll("[data-status]")) {
    button.classList.toggle("active", button.dataset.status === state.filters.status);
  }
}

function renderRoles() {
  const roles = currentFilteredRoles();
  const stageCount = roles.reduce((total, role) => total + role.stages.length, 0);
  const candidates = roles.flatMap((role) =>
    role.stages.flatMap((stage) => stage.candidates),
  );
  const scoredCount = candidates.filter((candidate) =>
    Number.isFinite(candidate.quality?.score),
  ).length;
  const selectedEpisodes = `${state.filters.startEpisode}–${state.filters.endEpisode}`;
  const kindLabel = currentKindMeta().label;
  elements.resultTitle.textContent = `${kindLabel} · ${STAGE_LABELS[state.filters.status]} · ${roles.length} 位人物`;
  elements.resultSubtitle.textContent =
    `剧集 ${selectedEpisodes}，共 ${stageCount} 个${kindLabel}阶段、` +
    `${candidates.length} 张候选；${scoredCount} 张已有评分。`;

  if (roles.length === 0) {
    elements.roleList.innerHTML = `
      <div class="empty-state">
        <div>
          <p class="eyebrow">NO MATCH</p>
          <h2>当前筛选没有人物</h2>
          <p>换一组剧集，或清空检索条件。</p>
          <button class="secondary-button compact" type="button" data-reset-inline>
            重置筛选
          </button>
        </div>
      </div>
    `;
    return;
  }

  elements.roleList.innerHTML = roles.map(renderRole).join("");
  document.querySelector("#result-title").scrollIntoView({ block: "nearest" });
}

const STAGE_LABELS = {
  ...STATUS_LABELS,
};

function renderReference(role) {
  const reference = role.reference ?? {};
  if (reference.kind === "image") {
    return `
      <a class="reference-panel" href="${escapeHtml(reference.full_url)}" target="_blank" rel="noopener" aria-label="打开${escapeHtml(role.display_name)}历史参考原图">
        <img src="${escapeHtml(reference.thumb_url)}" alt="${escapeHtml(role.display_name)}历史参考图" loading="lazy" />
        <span class="reference-label">
          <span>历史参考图</span>
          <span>${escapeHtml(reference.status || "")}</span>
        </span>
      </a>
    `;
  }
  return `
    <div class="reference-panel">
      <div class="reference-missing">
        <div>
          <span>参</span>
          <strong>无可靠参考图</strong>
          <small>${escapeHtml(reference.reason || "以项目身份卡作为造型依据")}</small>
        </div>
      </div>
    </div>
  `;
}

function renderRole(role) {
  const description = role.description ?? {};
  const expandedDescription =
    description.review_zh ||
    description.portrait_description ||
    "暂无更详细的中文造型说明。";
  return `
    <article class="role-card" data-role-id="${escapeHtml(role.role_id)}">
      <header class="role-header">
        ${renderReference(role)}
        <div class="role-summary">
          <div class="role-title-row">
            <div>
              <div class="role-name">
                <h3>${escapeHtml(role.display_name)}</h3>
                <code>${escapeHtml(role.role_id)}</code>
              </div>
              <div class="episode-badges" style="margin-top: 11px">
                <span class="badge">${escapeHtml(role.library_label || role.library_id || "")}</span>
                <span class="badge accent">首现 第 ${role.first_episode} 集</span>
                ${role.appearances
                  .map((episode) => `<span class="badge">第 ${episode} 集</span>`)
                  .join("")}
              </div>
            </div>
            <div class="role-badges">
              <span class="badge">${role.stages.length} 个阶段</span>
              <span class="badge">${role.stages.reduce((sum, stage) => sum + stage.candidate_count, 0)} 张候选</span>
            </div>
          </div>
          <dl class="role-description">
            <div class="description-item">
              <dt>身份骨相</dt>
              <dd>${escapeHtml(description.identity_dna || "未记录")}</dd>
            </div>
            <div class="description-item">
              <dt>服饰轮廓</dt>
              <dd>${escapeHtml(description.costume || "未记录")}</dd>
            </div>
            <div class="description-item">
              <dt>表演气质</dt>
              <dd>${escapeHtml(description.archetype || "未记录")}</dd>
            </div>
            <div class="description-item">
              <dt>参考等级</dt>
              <dd>${escapeHtml(description.reference_status || "未记录")}</dd>
            </div>
          </dl>
          <details class="description-details">
            <summary>展开中文造型审阅说明</summary>
            <p>${escapeHtml(expandedDescription)}</p>
          </details>
        </div>
      </header>
      <div class="stages">
        ${role.stages.map((stage) => renderStage(role, stage)).join("")}
      </div>
    </article>
  `;
}

function renderStage(role, stage) {
  const selected = selectedCandidateFor(stage);
  const selectedId = selected?.id || "";
  const isHead = stage.kind === "head";
  const canRegenerate = isHead && Boolean(stage.can_regenerate);
  const checked = canRegenerate && state.regenSelection.has(stage.asset_key);
  const finalized = Boolean(stage.finalization);
  const appearances = stage.appearances
    .map((episode) => `第 ${episode} 集`)
    .join(" · ");
  const scoredCandidates = stage.candidates.filter(
    (candidate) => Number.isFinite(candidate.quality?.score),
  );
  const bestScore = scoredCandidates.length
    ? Math.max(...scoredCandidates.map((candidate) => candidate.quality.score))
    : null;
  return `
    <section class="stage" data-asset-key="${escapeHtml(stage.asset_key)}">
      <header class="stage-header">
        <div class="stage-heading">
          ${
            canRegenerate
              ? `<label class="stage-check-label" title="勾选此阶段以批量重新生成">
                  <input type="checkbox" data-regen-check="${escapeHtml(stage.asset_key)}" ${checked ? "checked" : ""} />
                  <span class="stage-check" aria-hidden="true"></span>
                </label>`
              : '<span class="stage-check-placeholder" aria-hidden="true"></span>'
          }
          <div class="stage-title">
            <h4>${escapeHtml(stage.stage_label)}</h4>
            <div class="stage-meta">
              <span>${escapeHtml(stage.age || "年龄未记")}</span>
              <span>${escapeHtml(appearances)}</span>
              <span>${stage.candidate_count} 张候选</span>
              ${bestScore == null ? "" : `<span>最高 ${formatScore(bestScore)} 分</span>`}
              ${finalized ? `<span>已定稿 · ${escapeHtml(stage.finalization.candidate_source || "已归档")}</span>` : "<span>待定稿</span>"}
            </div>
          </div>
        </div>
        <div class="stage-actions">
          <button
            class="primary-button"
            type="button"
            data-finalize-stage="${escapeHtml(stage.asset_key)}"
            ${selectedId ? "" : "disabled"}
          >${finalized ? "更新定稿" : "定稿此图"}</button>
          ${
            canRegenerate
              ? `<button
                  class="secondary-button"
                  type="button"
                  data-regenerate-stage="${escapeHtml(stage.asset_key)}"
                >重新生成</button>`
              : ""
          }
        </div>
      </header>
      ${
        canRegenerate && stage.presentation_reuse
          ? `
        <div class="reuse-note">
          此表现状态按身份连续性复用上一阶段头图；重新生成会生成该身份的基础阶段，并自动回流为新候选。
        </div>
      `
          : ""
      }
      ${
        stage.candidates.length
          ? `<div class="candidate-grid">${stage.candidates
              .map((candidate) =>
                renderCandidate(role, stage, candidate, selectedId),
              )
              .join("")}</div>`
          : `
        <div class="empty-candidates">
          <p>当前阶段没有可用资产。</p>
        </div>
      `
      }
    </section>
  `;
}

function renderCandidate(role, stage, candidate, selectedId) {
  const selected = candidate.id === selectedId;
  const finalized = stage.finalization?.candidate_id === candidate.id;
  const deletion = candidateDeletionState(candidate);
  const quality = candidate.quality;
  const qualityScore = qualityScoreValue(quality);
  const hasScore = qualityScore != null;
  const qualityGrade =
    quality?.protected && (quality?.disqualifying_failures ?? []).length
      ? "protected"
      : quality?.grade || (hasScore ? "review" : "unscored");
  const qualityLabel = QUALITY_GRADE_LABELS[qualityGrade] || "未评分";
  const faceComponent =
    quality?.score_basis === "style_only" ||
    quality?.components?.face == null
      ? "面部未测量"
      : `面部 ${formatScore(quality.components.face)}`;
  const componentText = [
    quality?.components?.identity == null
      ? "身份未测量"
      : `身份 ${formatScore(quality.components.identity)}`,
    `风格 ${formatScore(quality?.components?.style)}`,
    faceComponent,
  ].join(" · ");
  return `
    <article class="candidate-card ${selected ? "selected" : ""} ${finalized ? "is-finalized" : ""}" data-candidate-card="${escapeHtml(candidate.id)}">
      <button
        class="candidate-select"
        type="button"
        data-select-candidate="${escapeHtml(candidate.id)}"
        data-asset-key="${escapeHtml(stage.asset_key)}"
        aria-pressed="${selected}"
        aria-label="选择${escapeHtml(role.display_name)}${escapeHtml(stage.stage_label)}的${escapeHtml(candidate.source)}"
      >
        <span class="candidate-image-frame">
          <img class="candidate-image" src="${escapeHtml(candidate.thumb_url)}" alt="${escapeHtml(role.display_name)}${escapeHtml(stage.stage_label)}头图候选" loading="lazy" />
          <span class="candidate-source">${escapeHtml(candidate.source)}</span>
          <span class="candidate-score quality-${escapeHtml(qualityGrade)}" title="${escapeHtml(componentText)}">
            <strong>${hasScore ? formatScore(qualityScore) : "—"}</strong>
            <small>${hasScore ? `分 · ${escapeHtml(qualityLabel)}` : "未评分"}</small>
          </span>
          <span class="selection-mark" aria-hidden="true"></span>
        </span>
      </button>
      <span
        class="candidate-folder"
        role="button"
        tabindex="0"
        data-open-folder="${escapeHtml(candidate.id)}"
        aria-label="打开候选图所在文件夹"
        title="打开所在文件夹"
      ></span>
      <span
        class="candidate-zoom"
        role="button"
        tabindex="0"
        data-zoom-candidate="${escapeHtml(candidate.id)}"
        data-asset-key="${escapeHtml(stage.asset_key)}"
        aria-label="放大查看并对比参考图"
      ></span>
      <div class="candidate-info">
        <div class="candidate-info-top">
          <strong>${escapeHtml(candidate.source)}</strong>
          <span class="candidate-info-actions">
            ${finalized ? '<span class="badge finalized">已定稿</span>' : ""}
            <button
              class="candidate-delete"
              type="button"
              data-delete-candidate="${escapeHtml(candidate.id)}"
              data-asset-key="${escapeHtml(stage.asset_key)}"
              aria-label="删除${escapeHtml(role.display_name)}${escapeHtml(stage.stage_label)}的${escapeHtml(candidate.source)}"
              title="${escapeHtml(deletion.reason || "删除此候选并移入可恢复隔离区")}"
              ${deletion.deletable ? "" : "disabled"}
            >删除</button>
          </span>
        </div>
        <small>${candidate.width} × ${candidate.height} · ${formatBytes(candidate.bytes)}</small>
        <p class="candidate-components">${escapeHtml(componentText)}</p>
      </div>
    </article>
  `;
}

function formatBytes(value) {
  const bytes = Number(value || 0);
  if (bytes < 1024 * 1024) {
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatScore(value) {
  if (value == null || value === "") {
    return "—";
  }
  const number = Number(value);
  return Number.isFinite(number) ? Math.round(number) : "—";
}

function qualityMeta(candidate) {
  const quality = candidate.quality;
  if (!quality) {
    return `
      <dt>质量评分</dt><dd>尚未生成评分，请运行候选质量审计</dd>
    `;
  }
  const score = formatScore(quality.score);
  const grade = QUALITY_GRADE_LABELS[quality.grade] || quality.grade || "未分级";
  const identity = quality.components?.identity;
  const basis =
    quality.score_basis === "identity_style_face"
      ? "身份 45% + 风格 40% + 面部 15%"
      : quality.score_basis === "style_face"
        ? "无可靠参考脸：风格 60% + 面部 40%"
        : "仅有风格测量：风格 100%";
  const identityLine =
    quality.score_basis === "style_only"
      ? "身份与面部尚无预计算测量"
      : identity == null
      ? "无可靠参考脸，身份项不参与总分"
      : `身份 ${formatScore(identity)} / 100`;
  const faceLine =
    quality.score_basis === "style_only" || quality.components?.face == null
      ? "面部未测量"
      : `面部 ${formatScore(quality.components.face)}`;
  const failures = (quality.hard_failures ?? [])
    .map((reason) => QUALITY_REASON_LABELS[reason] || reason)
    .join("；");
  const warnings = (quality.warnings ?? [])
    .map((reason) => QUALITY_REASON_LABELS[reason] || reason)
    .join("；");
  const protection = quality.protected
    ? quality.disqualifying_failures?.length
      ? "受保护：定稿或正式资产，不参与自动淘汰"
      : "受保护：定稿或正式资产"
    : "";
  return `
    <dt>质量评分</dt><dd><span class="quality-pill quality-${escapeHtml(quality.protected && quality.disqualifying_failures?.length ? "protected" : quality.grade)}">${escapeHtml(score)} / 100 · ${escapeHtml(quality.protected && quality.disqualifying_failures?.length ? "定稿保留" : grade)}</span></dd>
    <dt>评分构成</dt><dd>${escapeHtml(identityLine)} · 风格 ${formatScore(quality.components?.style)} · ${escapeHtml(faceLine)}</dd>
    <dt>计分权重</dt><dd>${escapeHtml(basis)}</dd>
    <dt>硬门槛</dt><dd>${failures ? escapeHtml(failures) : "通过"}</dd>
    ${warnings ? `<dt>格式提示</dt><dd>${escapeHtml(warnings)}</dd>` : ""}
    ${quality.provisional ? "<dt>评分状态</dt><dd>页面实时临时评分，下一次质量审计会固化</dd>" : ""}
    ${protection ? `<dt>保护状态</dt><dd>${escapeHtml(protection)}</dd>` : ""}
  `;
}

function renderDock() {
  const selected = selectedDraftItems().length;
  const regen = state.assetKind === "head" ? state.regenSelection.size : 0;
  elements.dockSelected.textContent = String(selected);
  elements.dockRegen.textContent = String(regen);
  elements.dock.hidden = selected === 0 && regen === 0;
  elements.bulkFinalize.disabled = selected === 0;
  elements.bulkRegenerate.disabled = regen === 0;
  elements.clearRegen.disabled = regen === 0;
  elements.selectVisiblePending.disabled = state.assetKind !== "head";
}

function updateMobileFilterLabel() {
  const { start, end } = state.filters;
  elements.mobileFilterCount.textContent = `${start}–${end} 集`;
}

function setDraft(assetKey, candidateId) {
  state.drafts.set(assetKey, candidateId);
  saveDrafts();
  refreshStage(assetKey);
  renderDock();
  const context = stageContext(assetKey);
  if (context) {
    announce(
      `已选中「${context.role.display_name} · ${context.stage.stage_label}」候选，点“定稿此图”提交。`,
    );
  }
}

function refreshStage(assetKey) {
  const context = stageContext(assetKey);
  if (!context) {
    return;
  }
  const oldStage = elements.roleList.querySelector(
    `[data-asset-key="${cssEscape(assetKey)}"]`,
  );
  if (!oldStage) {
    return;
  }
  const template = document.createElement("template");
  template.innerHTML = renderStage(context.role, context.stage).trim();
  oldStage.replaceWith(template.content.firstElementChild);
}

function cssEscape(value) {
  if (window.CSS?.escape) {
    return CSS.escape(value);
  }
  return String(value).replace(/["\\]/g, "\\$&");
}

function applyEpisodeRange(start, end) {
  const min = state.data.episode_range.start;
  const max = state.data.episode_range.end;
  let nextStart = Math.min(max, Math.max(min, Number(start) || min));
  let nextEnd = Math.min(max, Math.max(min, Number(end) || max));
  if (nextStart > nextEnd) {
    [nextStart, nextEnd] = [nextEnd, nextStart];
  }
  state.filters.startEpisode = nextStart;
  state.filters.endEpisode = nextEnd;
  saveFilters();
  renderEpisodeRange();
  renderStatusCounts();
  renderRoles();
  updateMobileFilterLabel();
}

function resetFilters() {
  state.filters = {
    startEpisode: state.data.episode_range.start,
    endEpisode: state.data.episode_range.end,
    query: "",
    status: "all",
  };
  saveFilters();
  elements.search.value = "";
  elements.clearSearch.hidden = true;
  renderAll();
}

async function finalizeAsset(assetKey) {
  const context = stageContext(assetKey);
  const selected = context ? selectedCandidateFor(context.stage) : null;
  if (!selected) {
    announce("请先选择一张候选图。", "error");
    return;
  }
  await finalizeItems([
    { asset_key: assetKey, candidate_id: selected.id },
  ]);
}

async function finalizeItems(items) {
  if (!items.length) {
    return;
  }
  const kindLabel = currentKindMeta().label;
  const message =
    items.length === 1
      ? `确认将当前候选作为${kindLabel}定稿并归档？`
      : `确认批量定稿 ${items.length} 个${kindLabel}阶段？`;
  if (!window.confirm(message)) {
    return;
  }
  setButtonsBusy([elements.bulkFinalize], true);
  try {
    await api("/api/finalize", {
      method: "POST",
      body: JSON.stringify({ items }),
    });
    for (const item of items) {
      state.drafts.delete(item.asset_key);
    }
    saveDrafts();
    await loadData({ quiet: true });
    announce(
      `${items.length} 个${kindLabel}已完成定稿，并写入本轮定稿目录。`,
      "success",
    );
  } catch (error) {
    announce(`定稿失败：${error.message}`, "error");
  } finally {
    setButtonsBusy([elements.bulkFinalize], false);
  }
}

async function regenerate(assetKeys) {
  if (!assetKeys.length) {
    return;
  }
  const message =
    assetKeys.length === 1
      ? "确认按角色身份卡重新生成这张头图候选？"
      : `确认批量重新生成 ${assetKeys.length} 个头图阶段？这会按顺序调用图片生成服务。`;
  if (!window.confirm(message)) {
    return;
  }
  try {
    const job = await api("/api/regenerate", {
      method: "POST",
      body: JSON.stringify({ asset_keys: assetKeys }),
    });
    state.jobDismissed = false;
    renderJob(job);
    pollJob(job.id);
    announce("重新生成任务已提交，页面会自动刷新新候选。", "success");
  } catch (error) {
    announce(`提交生成任务失败：${error.message}`, "error");
  }
}

async function openMediaFolder(mediaId) {
  if (!mediaId) {
    return;
  }
  try {
    const result = await api("/api/open-folder", {
      method: "POST",
      body: JSON.stringify({ media_id: mediaId }),
    });
    announce(`已在资源管理器中定位：${result.filename}`, "success");
  } catch (error) {
    announce(`打开文件夹失败：${error.message}`, "error");
  }
}

async function deleteCandidate(
  assetKey,
  candidateId,
  { button = null } = {},
) {
  const context = stageContext(assetKey);
  const candidate = context?.stage.candidates.find(
    (item) => item.id === candidateId,
  );
  if (!context || !candidate) {
    announce("候选已不存在，正在刷新页面数据。", "error");
    await loadData({ quiet: true });
    return;
  }
  const deletion = candidateDeletionState(candidate);
  if (!deletion.deletable) {
    announce(deletion.reason, "error");
    return;
  }
  const label =
    `${context.role.display_name} · ${context.stage.stage_label} · ${candidate.source}`;
  const confirmed = window.confirm(
    `确认删除候选「${label}」？\n\n` +
      "文件会移入 review/head_review/rejected_candidates/user_deleted/，" +
      "并保留删除记录，需要时可以恢复。",
  );
  if (!confirmed) {
    return;
  }
  setButtonsBusy([button], true, "删除中…");
  try {
    const result = await api("/api/delete-candidate", {
      method: "POST",
      body: JSON.stringify({
        asset_key: assetKey,
        candidate_id: candidateId,
      }),
    });
    if (state.drafts.get(assetKey) === candidateId) {
      state.drafts.delete(assetKey);
      saveDrafts();
    }
    if (state.modal?.candidateId === candidateId) {
      closeModal();
    }
    await loadData({ quiet: true });
    announce(
      `候选已删除并移入可恢复隔离区：${result.trash_path}`,
      "success",
    );
  } catch (error) {
    announce(`删除候选失败：${error.message}`, "error");
  } finally {
    setButtonsBusy([button], false);
  }
}

function renderJob(job) {
  elements.jobTray.hidden = state.jobDismissed;
  elements.jobTray.classList.toggle("running", job.status === "running");
  elements.jobTray.classList.toggle(
    "complete",
    job.status === "succeeded",
  );
  elements.jobTray.classList.toggle(
    "failed",
    job.status === "failed" || job.status === "partial",
  );
  const statusText = {
    queued: "任务已进入队列",
    running: `正在生成 ${job.total} 张头图`,
    succeeded: `${job.completed} 张候选已生成`,
    partial: "部分候选生成失败",
    failed: "生成任务失败",
  };
  elements.jobTitle.textContent =
    job.status === "succeeded" ? "重新生成完成" : "正在重新生成头图";
  elements.jobSubtitle.textContent =
    job.error || statusText[job.status] || job.status;
  const progress =
    job.status === "succeeded"
      ? 100
      : job.total
        ? Math.max(12, Math.round((job.completed / job.total) * 100))
        : 12;
  elements.jobProgress.style.width = `${progress}%`;
}

async function pollJob(jobId) {
  clearTimeout(state.pollTimer);
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
    renderJob(job);
    if (["queued", "running"].includes(job.status)) {
      state.pollTimer = setTimeout(() => pollJob(jobId), 1800);
      return;
    }
    await loadData({ quiet: true });
    if (job.status === "succeeded") {
      announce("新候选图已回流，可以继续审阅。", "success");
    } else {
      announce(`生成任务结束：${job.error || job.status}`, "error");
    }
  } catch (error) {
    announce(`读取生成进度失败：${error.message}`, "error");
  }
}

function setButtonsBusy(buttons, busy, busyText = "提交中…") {
  for (const button of buttons) {
    if (!button) {
      continue;
    }
    button.disabled = busy;
    if (busy) {
      button.dataset.originalText = button.textContent;
      button.textContent = busyText;
    } else if (button.dataset.originalText) {
      button.textContent = button.dataset.originalText;
      delete button.dataset.originalText;
    }
  }
}

function openModal(assetKey, candidateId) {
  const context = stageContext(assetKey);
  const candidate = context?.stage.candidates.find(
    (item) => item.id === candidateId,
  );
  if (!context || !candidate) {
    return;
  }
  state.modal = { assetKey, candidateId };
  const { role, stage } = context;
  elements.modalCandidateImage.src = candidate.full_url;
  elements.modalCandidateImage.alt = `${role.display_name}${stage.stage_label}候选大图`;
  elements.modalTitle.textContent = candidate.source;
  elements.modalRole.textContent = `${role.display_name} · ${stage.stage_label} · ${stage.age || "年龄未记"}`;
  if (role.reference.kind === "image") {
    elements.modalReference.innerHTML = `
      <img src="${escapeHtml(role.reference.thumb_url)}" alt="${escapeHtml(role.display_name)}参考图" />
      <p>历史参考图 · ${escapeHtml(role.reference.status || "")}</p>
    `;
  } else {
    elements.modalReference.innerHTML = `
      <p>${escapeHtml(role.reference.reason || "无可靠历史参考图，使用项目身份卡。")}</p>
    `;
  }
  elements.modalMeta.innerHTML = `
    ${qualityMeta(candidate)}
    <dt>候选来源</dt><dd>${escapeHtml(candidate.source)}</dd>
    <dt>文件尺寸</dt><dd>${candidate.width} × ${candidate.height}</dd>
    <dt>文件大小</dt><dd>${formatBytes(candidate.bytes)}</dd>
    <dt>SHA-256</dt><dd>${escapeHtml(candidate.sha256)}</dd>
    <dt>出现剧集</dt><dd>${stage.appearances.join(" / ") || "未记录"}</dd>
  `;
  elements.modalDescription.textContent =
    role.description.review_zh ||
    role.description.portrait_description ||
    role.description.identity_dna ||
    "暂无造型说明。";
  elements.modalOpenFull.href = candidate.full_url;
  const deletion = candidateDeletionState(candidate);
  elements.modalDelete.disabled = !deletion.deletable;
  elements.modalDelete.title =
    deletion.reason || "删除此候选并移入可恢复隔离区";
  elements.modal.hidden = false;
  document.body.style.overflow = "hidden";
  document.querySelector(".modal-close").focus();
}

function closeModal() {
  state.modal = null;
  elements.modal.hidden = true;
  document.body.style.overflow = "";
}

function announce(message, type = "") {
  const toast = document.createElement("div");
  toast.className = `toast ${type}`.trim();
  toast.textContent = message;
  elements.toastStack.append(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateY(-6px)";
    setTimeout(() => toast.remove(), 220);
  }, 4200);
}

function switchAssetKind(kind) {
  const meta = state.data?.asset_kinds?.find((item) => item.id === kind);
  if (!meta || meta.stage_count === 0) {
    return;
  }
  if (state.assetKind === kind) {
    return;
  }
  state.assetKind = kind;
  saveFilters();
  renderAll();
  announce(`已切换到${meta.label}审阅。`);
}

function handleDocumentClick(event) {
  const assetKind = event.target.closest("[data-asset-kind]");
  if (assetKind) {
    switchAssetKind(assetKind.dataset.assetKind);
    return;
  }
  const rangePreset = event.target.closest("[data-range-start]");
  if (rangePreset) {
    applyEpisodeRange(
      rangePreset.dataset.rangeStart,
      rangePreset.dataset.rangeEnd,
    );
    return;
  }
  const select = event.target.closest("[data-select-candidate]");
  if (select) {
    setDraft(select.dataset.assetKey, select.dataset.selectCandidate);
    return;
  }
  const zoom = event.target.closest("[data-zoom-candidate]");
  if (zoom) {
    openModal(zoom.dataset.assetKey, zoom.dataset.zoomCandidate);
    return;
  }
  const folder = event.target.closest("[data-open-folder]");
  if (folder) {
    openMediaFolder(folder.dataset.openFolder).catch((error) =>
      announce(error.message, "error"),
    );
    return;
  }
  const deleteButton = event.target.closest("[data-delete-candidate]");
  if (deleteButton) {
    deleteCandidate(
      deleteButton.dataset.assetKey,
      deleteButton.dataset.deleteCandidate,
      { button: deleteButton },
    ).catch((error) => announce(error.message, "error"));
    return;
  }
  const finalize = event.target.closest("[data-finalize-stage]");
  if (finalize) {
    finalizeAsset(finalize.dataset.finalizeStage).catch((error) =>
      announce(error.message, "error"),
    );
    return;
  }
  const regenerateButton = event.target.closest("[data-regenerate-stage]");
  if (regenerateButton) {
    regenerate([regenerateButton.dataset.regenerateStage]).catch((error) =>
      announce(error.message, "error"),
    );
    return;
  }
  const status = event.target.closest("[data-status]");
  if (status) {
    state.filters.status = status.dataset.status;
    saveFilters();
    renderStatusCounts();
    renderRoles();
    return;
  }
  if (event.target.closest("[data-reset-inline]")) {
    resetFilters();
    return;
  }
  if (event.target.closest("[data-close-modal]")) {
    closeModal();
  }
}

function handleDocumentKeydown(event) {
  if (event.key === "/" && document.activeElement !== elements.search) {
    event.preventDefault();
    elements.search.focus();
  }
  if (event.key === "Escape") {
    if (!elements.modal.hidden) {
      closeModal();
    }
    elements.filterPanel.classList.remove("open");
    elements.mobileFilterToggle.setAttribute("aria-expanded", "false");
  }
  const zoom = event.target.closest?.("[data-zoom-candidate]");
  if (zoom && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    openModal(zoom.dataset.assetKey, zoom.dataset.zoomCandidate);
  }
  const folder = event.target.closest?.("[data-open-folder]");
  if (folder && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    openMediaFolder(folder.dataset.openFolder).catch((error) =>
      announce(error.message, "error"),
    );
  }
}

document.addEventListener("click", handleDocumentClick);
document.addEventListener("keydown", handleDocumentKeydown);
document.addEventListener(
  "error",
  (event) => {
    if (event.target instanceof HTMLImageElement) {
      event.target.closest(".candidate-image-frame")?.classList.add("image-error");
      event.target.style.opacity = "0.12";
    }
  },
  true,
);

elements.resetEpisodeRange.addEventListener("click", () => {
  applyEpisodeRange(
    state.data.episode_range.start,
    state.data.episode_range.end,
  );
});

elements.episodeStart.addEventListener("change", () => {
  applyEpisodeRange(elements.episodeStart.value, state.filters.endEpisode);
});

elements.episodeEnd.addEventListener("change", () => {
  applyEpisodeRange(state.filters.startEpisode, elements.episodeEnd.value);
});

function scheduleEpisodeRange() {
  clearTimeout(state.rangeTimer);
  state.rangeTimer = setTimeout(() => {
    applyEpisodeRange(
      elements.episodeStart.value,
      elements.episodeEnd.value,
    );
  }, 320);
}

elements.episodeStart.addEventListener("input", () => {
  scheduleEpisodeRange();
});

elements.episodeEnd.addEventListener("input", () => {
  scheduleEpisodeRange();
});

elements.search.addEventListener("input", () => {
  state.filters.query = elements.search.value;
  saveFilters();
  elements.clearSearch.hidden = !state.filters.query;
  renderStatusCounts();
  renderRoles();
});

elements.clearSearch.addEventListener("click", () => {
  elements.search.value = "";
  state.filters.query = "";
  saveFilters();
  elements.clearSearch.hidden = true;
  elements.search.focus();
  renderStatusCounts();
  renderRoles();
});

elements.resetFilters.addEventListener("click", resetFilters);

elements.roleList.addEventListener("change", (event) => {
  const checkbox = event.target.closest("[data-regen-check]");
  if (!checkbox) {
    return;
  }
  const assetKey = checkbox.dataset.regenCheck;
  if (checkbox.checked) {
    state.regenSelection.add(assetKey);
  } else {
    state.regenSelection.delete(assetKey);
  }
  renderDock();
});

elements.bulkFinalize.addEventListener("click", () => {
  finalizeItems(selectedDraftItems()).catch((error) =>
    announce(error.message, "error"),
  );
});

elements.bulkRegenerate.addEventListener("click", () => {
  regenerate([...state.regenSelection]).catch((error) =>
    announce(error.message, "error"),
  );
});

elements.clearDock.addEventListener("click", () => {
  state.drafts.clear();
  saveDrafts();
  state.regenSelection.clear();
  renderAll();
});

elements.clearRegen.addEventListener("click", () => {
  state.regenSelection.clear();
  renderAll();
});

elements.selectVisiblePending.addEventListener("click", () => {
  for (const role of currentFilteredRoles()) {
    for (const stage of role.stages) {
      if (stage.can_regenerate && !stage.finalization) {
        state.regenSelection.add(stage.asset_key);
      }
    }
  }
  renderAll();
  announce("已将当前筛选中的待定阶段全部勾选为待重新生成。");
});

elements.modalSelect.addEventListener("click", () => {
  if (!state.modal) {
    return;
  }
  setDraft(state.modal.assetKey, state.modal.candidateId);
  closeModal();
});

elements.modalDelete.addEventListener("click", () => {
  if (!state.modal) {
    return;
  }
  deleteCandidate(state.modal.assetKey, state.modal.candidateId, {
    button: elements.modalDelete,
  }).catch((error) => announce(error.message, "error"));
});

elements.modalOpenFolder.addEventListener("click", () => {
  if (!state.modal) {
    return;
  }
  openMediaFolder(state.modal.candidateId).catch((error) =>
    announce(error.message, "error"),
  );
});

elements.dismissJob.addEventListener("click", () => {
  state.jobDismissed = true;
  elements.jobTray.hidden = true;
});

elements.mobileFilterToggle.addEventListener("click", () => {
  const open = elements.filterPanel.classList.toggle("open");
  elements.mobileFilterToggle.setAttribute("aria-expanded", String(open));
});

window.addEventListener("storage", (event) => {
  if (event.key === DRAFT_KEY) {
    state.drafts = loadDrafts();
    renderAll();
  }
});

loadData();
