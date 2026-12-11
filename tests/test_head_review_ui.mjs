import assert from "node:assert/strict";
import { test } from "node:test";

import {
  candidateDeletionState,
  filterReviewRoles,
  normalizeReviewFilters,
  projectReviewDataForKind,
  qualityScoreValue,
  stageHasCandidate,
} from "../review/head_review/core.mjs";

const data = {
  roles: [
    {
      role_id: "xu_jie",
      display_name: "徐阶",
      first_episode: 611,
      description: "patient strategist with narrow hooded eyes",
      stages: [
        {
          asset_key: "609_882:xu_jie:young:head",
          stage_label: "青年",
          appearances: [611, 612],
          candidates: [{ id: "candidate-xu" }],
          finalization: null,
        },
      ],
    },
    {
      role_id: "hu_zongxian",
      display_name: "胡宗宪",
      first_episode: 620,
      description: "pragmatic strategist in dark blue",
      stages: [
        {
          asset_key: "609_882:hu_zongxian:prime:head",
          stage_label: "壮年",
          appearances: [620],
          candidates: [{ id: "candidate-hu" }],
          finalization: { candidate_id: "candidate-hu" },
        },
      ],
    },
  ],
};

test("does not render an unscored candidate as zero", () => {
  assert.equal(qualityScoreValue({ score: null }), null);
  assert.equal(qualityScoreValue({ score: undefined }), null);
  assert.equal(qualityScoreValue({ score: "not-a-number" }), null);
  assert.equal(qualityScoreValue({ score: 81.2 }), 81.2);
});

test("filters roles by episode intersection", () => {
  const roles = filterReviewRoles(data, {
    startEpisode: 620,
    endEpisode: 620,
    query: "",
    status: "all",
  });

  assert.deepEqual(roles.map((role) => role.role_id), ["hu_zongxian"]);
});

test("searches display names and descriptions", () => {
  const roles = filterReviewRoles(data, {
    startEpisode: 1,
    endEpisode: 882,
    query: "narrow hooded",
    status: "all",
  });

  assert.deepEqual(roles.map((role) => role.role_id), ["xu_jie"]);
});

test("filters finalized and pending stages without dropping the role", () => {
  const finalized = filterReviewRoles(data, {
    startEpisode: 1,
    endEpisode: 882,
    query: "",
    status: "finalized",
  });
  const pending = filterReviewRoles(data, {
    startEpisode: 1,
    endEpisode: 882,
    query: "",
    status: "pending",
  });

  assert.deepEqual(
    finalized.map((role) => role.stages.map((stage) => stage.asset_key)),
    [["609_882:hu_zongxian:prime:head"]],
  );
  assert.deepEqual(
    pending.map((role) => role.stages.map((stage) => stage.asset_key)),
    [["609_882:xu_jie:young:head"]],
  );
});

test("recognizes a candidate already chosen for a stage", () => {
  const stage = data.roles[0].stages[0];

  assert.equal(stageHasCandidate(stage, "candidate-xu"), true);
  assert.equal(stageHasCandidate(stage, "candidate-missing"), false);
});

test("respects server-side candidate deletion protection", () => {
  assert.deepEqual(candidateDeletionState({ deletable: true }), {
    deletable: true,
    reason: "",
  });
  assert.deepEqual(
    candidateDeletionState({
      deletable: false,
      delete_blocked_reason: "已定稿候选受保护",
    }),
    {
      deletable: false,
      reason: "已定稿候选受保护",
    },
  );
});

test("filters by first episode when a role predates manifest coverage", () => {
  const withEarlyRole = {
    roles: [
      ...data.roles,
      {
        role_id: "zhu_yuanzhang",
        display_name: "朱元璋",
        first_episode: 1,
        description: "early rebel commander",
        stages: [
          {
            asset_key: "1_608:zhu_yuanzhang:prime:head",
            stage_label: "义军",
            appearances: [1],
            candidates: [{ id: "candidate-zhu" }],
            finalization: null,
          },
        ],
      },
    ],
  };

  const roles = filterReviewRoles(withEarlyRole, {
    startEpisode: 1,
    endEpisode: 608,
    query: "",
    status: "all",
  });

  assert.deepEqual(roles.map((role) => role.role_id), ["zhu_yuanzhang"]);
});

test("excludes future roles merely mentioned before their first episode", () => {
  const withFutureRole = {
    roles: [
      ...data.roles,
      {
        role_id: "tang_shunzhi",
        display_name: "唐顺之",
        first_episode: 634,
        description: "future military scholar",
        stages: [
          {
            asset_key: "609_882:tang_shunzhi:prime:head",
            stage_label: "兵法大家",
            appearances: [617],
            candidates: [{ id: "candidate-tang" }],
            finalization: null,
          },
        ],
      },
    ],
  };

  const roles = filterReviewRoles(withFutureRole, {
    startEpisode: 610,
    endEpisode: 620,
    query: "唐顺之",
    status: "all",
  });

  assert.deepEqual(roles, []);
});

test("merges duplicate role libraries into one card without dropping candidates", () => {
  const duplicated = {
    roles: [
      {
        role_id: "xia_yan",
        display_name: "夏言",
        library_id: "1_608",
        library_label: "1–608",
        first_episode: 548,
        appearances: [548],
        stages: [
          {
            asset_key: "1_608:xia_yan:prime:head",
            stage_label: "首辅",
            appearances: [548],
            candidates: [{ id: "legacy-candidate" }],
            finalization: null,
          },
        ],
      },
      {
        role_id: "xia_yan",
        display_name: "夏言",
        library_id: "609_882",
        library_label: "609–882",
        first_episode: 609,
        appearances: [609, 611],
        stages: [
          {
            asset_key: "609_882:xia_yan:elder:head",
            stage_label: "老年",
            appearances: [609, 611],
            candidates: [{ id: "canonical-candidate" }],
            finalization: { candidate_id: "canonical-candidate" },
          },
        ],
      },
    ],
  };

  const all = filterReviewRoles(duplicated, {
    startEpisode: 1,
    endEpisode: 882,
    query: "夏言",
    status: "all",
  });
  const early = filterReviewRoles(duplicated, {
    startEpisode: 1,
    endEpisode: 608,
    query: "夏言",
    status: "all",
  });

  assert.equal(all.length, 1);
  assert.equal(all[0].library_id, "609_882");
  assert.deepEqual(
    all[0].stages.flatMap((stage) =>
      stage.candidates.map((candidate) => candidate.id),
    ),
    ["canonical-candidate", "legacy-candidate"],
  );
  assert.equal(early.length, 1);
  assert.equal(early[0].library_id, "1_608");
});

test("keeps cross-library stages visible when the canonical stage is finalized", () => {
  const duplicated = {
    roles: [
      {
        role_id: "xia_yan",
        display_name: "夏言",
        library_id: "1_608",
        first_episode: 548,
        appearances: [548, 611],
        stages: [
          {
            asset_key: "1_608:xia_yan:prime:head",
            stage_label: "首辅",
            appearances: [611],
            candidates: [{ id: "legacy-candidate" }],
            finalization: null,
          },
        ],
      },
      {
        role_id: "xia_yan",
        display_name: "夏言",
        library_id: "609_882",
        first_episode: 609,
        appearances: [609, 611],
        stages: [
          {
            asset_key: "609_882:xia_yan:elder:head",
            stage_label: "老年",
            appearances: [611],
            candidates: [{ id: "canonical-candidate" }],
            finalization: { candidate_id: "canonical-candidate" },
          },
        ],
      },
    ],
  };

  const pending = filterReviewRoles(duplicated, {
    startEpisode: 610,
    endEpisode: 620,
    query: "",
    status: "pending",
  });
  const finalized = filterReviewRoles(duplicated, {
    startEpisode: 610,
    endEpisode: 620,
    query: "",
    status: "finalized",
  });

  assert.equal(pending.length, 1);
  assert.equal(pending[0].stages[0].candidates[0].id, "legacy-candidate");
  assert.equal(finalized.length, 1);
  assert.equal(finalized[0].library_id, "609_882");
});

test("projects only stages that have the selected asset kind", () => {
  const mixed = {
    roles: [
      {
        role_id: "xu_jie",
        display_name: "徐阶",
        stages: [
          {
            stage_id: "young",
            stage_label: "青年",
            appearances: [611],
            assets: {
              head: {
                asset_key: "609_882:xu_jie:young:head",
                kind: "head",
                candidates: [{ id: "head-xu" }],
                candidate_count: 1,
                finalization: null,
              },
              figure: {
                asset_key: "609_882:xu_jie:young:figure",
                kind: "figure",
                candidates: [{ id: "figure-xu" }],
                candidate_count: 1,
                finalization: null,
              },
            },
          },
          {
            stage_id: "elder",
            stage_label: "老年",
            appearances: [611],
            assets: {
              head: {
                asset_key: "609_882:xu_jie:elder:head",
                kind: "head",
                candidates: [{ id: "head-elder" }],
                candidate_count: 1,
                finalization: null,
              },
            },
          },
        ],
      },
    ],
  };

  const projected = projectReviewDataForKind(mixed, "figure");

  assert.equal(projected.roles.length, 1);
  assert.equal(projected.roles[0].stages.length, 1);
  assert.equal(
    projected.roles[0].stages[0].asset_key,
    "609_882:xu_jie:young:figure",
  );
  assert.equal(projected.roles[0].stages[0].kind, "figure");
});

test("restores valid saved filters and clamps the episode range", () => {
  const filterData = {
    episode_range: { start: 1, end: 882 },
    asset_kinds: [{ id: "head" }, { id: "figure" }],
  };

  const restored = normalizeReviewFilters(
    {
      assetKind: "figure",
      startEpisode: 0,
      endEpisode: 900,
      query: "  徐阶  ",
      status: "finalized",
    },
    filterData,
  );

  assert.deepEqual(restored, {
    assetKind: "figure",
    startEpisode: 1,
    endEpisode: 882,
    query: "  徐阶  ",
    status: "finalized",
  });
});

test("falls back to safe defaults for unavailable kind and unknown status", () => {
  const restored = normalizeReviewFilters(
    {
      assetKind: "removed_kind",
      startEpisode: 900,
      endEpisode: 1,
      query: 42,
      status: "unknown",
    },
    {
      episode_range: { start: 1, end: 882 },
      asset_kinds: [{ id: "head" }, { id: "figure" }],
    },
  );

  assert.deepEqual(restored, {
    assetKind: "head",
    startEpisode: 1,
    endEpisode: 882,
    query: "",
    status: "all",
  });
});
