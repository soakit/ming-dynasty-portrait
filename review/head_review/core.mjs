export function qualityScoreValue(quality) {
  const value = quality?.score;
  if (value == null || value === "") {
    return null;
  }
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

export function stageHasCandidate(stage, candidateId) {
  return Boolean(
    candidateId &&
      (stage?.candidates ?? []).some((candidate) => candidate.id === candidateId),
  );
}

export function candidateDeletionState(candidate) {
  if (candidate?.deletable === false) {
    return {
      deletable: false,
      reason:
        candidate.delete_blocked_reason ||
        "该候选受定稿或正式发布规则保护，不能删除。",
    };
  }
  return { deletable: true, reason: "" };
}

export function projectReviewDataForKind(data, kind) {
  const roles = [];
  for (const role of data?.roles ?? []) {
    const stages = [];
    for (const stage of role.stages ?? []) {
      const fallbackHead =
        kind === "head" && Array.isArray(stage.candidates)
          ? {
              asset_key: stage.asset_key,
              base_name: stage.base_name,
              kind: "head",
              candidates: stage.candidates,
              candidate_count: stage.candidate_count ?? stage.candidates.length,
              finalization: stage.finalization ?? null,
              presentation_reuse: stage.presentation_reuse,
            }
          : null;
      const asset = stage.assets?.[kind] ?? fallbackHead;
      if (!asset || !Array.isArray(asset.candidates) || asset.candidates.length === 0) {
        continue;
      }
      stages.push({
        ...stage,
        ...asset,
        first_episode: role.first_episode,
        library_id: role.library_id,
      });
    }
    if (stages.length > 0) {
      roles.push({ ...role, stages });
    }
  }
  return { ...data, roles };
}

export function normalizeReviewFilters(saved, data) {
  const source = saved && typeof saved === "object" ? saved : {};
  const min = Number(data?.episode_range?.start ?? 1);
  const max = Number(data?.episode_range?.end ?? 882);
  const clamp = (value, fallback) => {
    const number = Number(value);
    if (!Number.isFinite(number)) {
      return fallback;
    }
    return Math.min(max, Math.max(min, Math.trunc(number)));
  };
  let startEpisode = clamp(source.startEpisode, min);
  let endEpisode = clamp(source.endEpisode, max);
  if (startEpisode > endEpisode) {
    [startEpisode, endEpisode] = [endEpisode, startEpisode];
  }

  const kinds = (data?.asset_kinds ?? []).map((item) => item.id);
  const assetKind = kinds.includes(source.assetKind)
    ? source.assetKind
    : kinds.includes("head")
      ? "head"
      : kinds[0] ?? "head";
  const status = ["all", "pending", "finalized"].includes(source.status)
    ? source.status
    : "all";
  return {
    assetKind,
    startEpisode,
    endEpisode,
    query: typeof source.query === "string" ? source.query : "",
    status,
  };
}

function stageMatchesRangeAndQuery(stage, filters, role = {}) {
  const startEpisode = Number(filters.startEpisode ?? 1);
  const endEpisode = Number(filters.endEpisode ?? 882);
  const firstEpisode = Number(stage.first_episode ?? role.first_episode ?? 0);
  if (firstEpisode > endEpisode) {
    return false;
  }
  const firstInRange =
    firstEpisode >= startEpisode && firstEpisode <= endEpisode;
  const appearsInRange = (stage.appearances ?? []).some(
    (episode) => episode >= startEpisode && episode <= endEpisode,
  );
  if (!firstInRange && !appearsInRange) {
    return false;
  }

  return true;
}

function stageMatchesStatus(stage, status) {
  if (status === "pending") {
    return !stage.finalization;
  }
  if (status === "finalized") {
    return Boolean(stage.finalization);
  }
  return true;
}

function searchableText(role, stage) {
  const description = role.description ?? {};
  const descriptionText =
    typeof description === "string" ? [description] : Object.values(description);
  return [
    role.display_name,
    role.role_id,
    stage.stage_label,
    stage.stage_id,
    ...descriptionText,
  ]
    .filter(Boolean)
    .join(" ")
    .toLocaleLowerCase("zh-CN");
}

export function filterReviewRoles(data, filters = {}) {
  const query = String(filters.query ?? "").trim().toLocaleLowerCase("zh-CN");
  const rolesById = new Map();
  const roleOrder = [];
  for (const role of data?.roles ?? []) {
    const stages = (role.stages ?? []).filter((stage) => {
      if (!stageMatchesRangeAndQuery(stage, filters, role)) {
        return false;
      }
      return !query || searchableText(role, stage).includes(query);
    });
    if (stages.length > 0) {
      const matched = { ...role, stages };
      const current = rolesById.get(role.role_id);
      if (!current) {
        roleOrder.push(role.role_id);
        rolesById.set(role.role_id, matched);
        continue;
      }
      const ordered =
        libraryPriority(matched) >= libraryPriority(current)
          ? [matched, current]
          : [current, matched];
      const seenAssetKeys = new Set();
      const mergedStages = ordered
        .flatMap((role) => role.stages)
        .filter((stage) => {
          const key = stage.asset_key || `${stage.stage_id}:${stage.kind}`;
          if (seenAssetKeys.has(key)) {
            return false;
          }
          seenAssetKeys.add(key);
          return true;
        });
      rolesById.set(role.role_id, {
        ...ordered[0],
        stages: mergedStages,
      });
    }
  }
  return roleOrder
    .map((roleId) => {
      const role = rolesById.get(roleId);
      const stages = role.stages.filter((stage) =>
        stageMatchesStatus(stage, filters.status),
      );
      return stages.length > 0 ? { ...role, stages } : null;
    })
    .filter(Boolean);
}

function libraryPriority(role) {
  if (role.library_id === "609_882") {
    return 2;
  }
  if (role.library_id === "1_608") {
    return 1;
  }
  return 0;
}
