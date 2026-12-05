# Identity, Stage, Expression, and Differentiation Policy

## Purpose

Character identity is a stable asset. Age, social role, costume, posture, and
expression are presentation states. They must not be treated as unrelated
people, and they must not be used as an excuse to redraw the face freely.

This policy applies to character heads, full-body figures, reference boards,
keyframes, and video QA.

## Core Model

Every character uses these separate concepts:

- `identity_id`: permanent character identifier.
- `identity_invariants`: facial geometry that must remain recognizable across
  every stage.
- `stage_id`: a materially different age or social-role phase.
- `stage_overrides`: age, hair, facial hair, body, costume, injuries, and other
  changes that are expected within that phase.
- `presentation`: expression, emotion, gesture, pose, lighting, and scene
  context.

An expression change alone is never a new stage asset. Anger, fear, exhaustion,
arrogance, imprisonment, or political downfall are expressed in the scene
prompt using the same approved identity head.

Examples:

- Qiu Luan before and after losing power uses one identity head. The fall is
  expressed through sweat, sleepless eyes, posture, and the scene.
- Yan Shifan in power and in disgrace uses one identity head. The fall changes
  grooming, clothing condition, posture, and expression, not facial identity.
- Young monk, rebel commander, emperor, and elderly emperor can be separate
  stages when age and social presentation materially change.

## Stage Lineage

Materially different stages must form a lineage rather than four unrelated
portraits.

1. Establish a master identity anchor.
2. Generate the nearest adjacent stage from the master and previous stage.
3. Preserve invariant geometry.
4. Apply age and status changes through `stage_overrides`.
5. Check both identity continuity and stage plausibility.

For Zhu Yuanzhang, a workable lineage is:

- `young_monk`: younger face, shaved head, coarse robe, lean build.
- `rebel_prime`: same eye spacing, brow ridge, nose, mouth, and ear shape;
  weathered skin, short beard, red turban or armor.
- `emperor_prime`: same underlying geometry; fuller face and imperial costume.
- `emperor_elder`: same geometry; deeper creases, grey beard, age-related
  changes.

Invariant traits should include face outline, interpupillary distance, eye
shape, brow ridge, nose bridge and length, mouth width, chin shape, and ear
shape. Age may change soft tissue, skin, hair, and body weight without changing
the underlying person.

## Reference-Based Heads

When a reliable portrait exists, generation must be a style conversion rather
than free invention:

- Preserve the source portrait's facial geometry.
- Change only rendering medium, palette, line treatment, background, and
  approved costume normalization.
- Require the target character to rank first against the set of historical
  references.
- Inspect the source portrait and generated head side by side.

Current reliable-reference identities for 609:

- Yan Song: `character_refs/yan_song_portrait.jpg`
- Zhang Cong: `character_refs/zhang_cong_portrait.jpg`
- Jiajing: `character_refs/jiajing_portrait.jpg`

Search-result images marked as unverified metadata do not automatically count
as reliable identity references.

## No-Reference Identity Cards

When no reliable portrait exists, each character requires a structured identity
card. A short prose description such as "square face, thick brows, beard" is
not sufficient because it collapses many characters into the same template.

Each card records:

- `identity_read`: a unique 28-plus-word character portrait that orders the
  dominant visual hook, structural features, body and posture, weathering,
  grooming, and costume silhouette into a recognizable person
- face silhouette and jaw
- forehead and cheekbones
- eyebrow shape and spacing
- eye size, spacing, eyelids, and gaze
- nose bridge, length, tip, and wings
- mouth width, lip volume, and corners
- chin and facial-hair pattern
- skin tone, age, and weathering
- build, neck, shoulders, and habitual posture
- costume silhouette and identity cues
- three nearest visual conflicts
- explicit features that those conflicting characters reserve for themselves

### No-Reference Basis Rules

The absence of a reliable portrait is not evidence of a historical face. Use
the following evidence order:

1. A verified individual portrait or statue.
2. A traceable historical text that explicitly describes the person's
   appearance.
3. Project inference from role function, stage age, occupation, climate,
   social status, costume, archetype, and documented visual conflicts.

Level 3 details must remain explicitly project-designed. Every card therefore
records:

- `basis.kind = project_inference`
- `basis.historical_claim = false`
- `basis.confidence = project_design_only`
- `basis.historical_appearance_evidence = none_verified`
- the source fields actually used
- the inference rules applied

The card audit rejects any `identity_read` that is shorter than 28 words,
generic on its own, exactly duplicated, or lexically over-concentrated with an
accepted card. Normalized-token Jaccard similarity must remain at or below
`0.42`; this is a language-diversity guard, not a visual identity score.

Required inference rules cover role-shaped build and posture, climate- and
service-shaped weathering, stage age and grooming, costume silhouette, visual
conflict avoidance, and exclusion of actor or film likeness.

Do not encode ethnicity, religion, disability, or moral character as facial
physiognomy. Ethnicity and religion may affect historically plausible clothing,
grooming, names, and context only when supported by the character record. Evil,
weakness, cunning, or honesty must be carried by gaze, tension, grooming, body
posture, and staging, not by racial caricature or disability symbolism.

The generated head must satisfy the positive card and avoid the negative
identity anchors.

The canonical card document is
`character_refs/_identity_cards.json`. Every card has an explicit
`basis.kind = project_inference` and `basis.historical_claim = false`; a
project-designed appearance must never be presented as a historical likeness.
The planning step rejects a card that is missing, incomplete, duplicated, or
has fewer than three distinct visual-conflict roles.

The positive prompt contains the complete face card. The negative prompt
contains the traits reserved by the nearest conflicting characters. This
separation keeps every field visible without silently truncating the final
conflict at the API prompt limit. The positive prompt also contains the card's
`identity_read` and a concise statement that the result is project-designed,
not a historical likeness. The prompt limit is 1600 characters; no-reference
generation still sends only the face-free style board as its image reference.

Audit the current description-mode tasks with:

```powershell
py -3 scripts\audit_identity_cards.py
```

The command writes `character_refs/_identity_cards_audit.json`. A non-zero exit
status blocks generation until every required card passes.

Description-mode generation must use
`assets/style/609_style_board_no_face.png` as its only image reference. The
board contains line treatment, flat-gouache paint, costume color and the dark
neutral background but no face. A face-bearing style exemplar must not be used
for no-reference identities because the image model can copy or average the
exemplar's facial identity even when the prompt says not to.

## Current 609 No-Reference Cards

### Yan Shifan

- Extremely broad, fleshy round face with a short thick neck.
- Heavy cheeks and an obese build.
- One clouded blind eye; the other eye narrow and cunning.
- Short thick brows, broad nose, cruel curling lips, sparse moustache.
- Must not become Qiu Luan's sighted, broad-jawed military face or Lu Bing's
  disciplined square face.

### Lu Bing

- Strong square face with a severe jaw.
- Heavy straight brows and deep-set watchful eyes.
- Broad nose, trimmed moustache, controlled military severity.
- Must not become Qiu Luan's soft-jowled, smug face or Zeng Xian's lean,
  wide-set-eyed face.

### Xia Yan

- Long dignified rectangular face with a strong brow ridge.
- Direct eyes, prominent nose, trim grey moustache and narrow grey beard.
- Rigid upright posture and senior civil-official bearing.
- Must not become Yan Song's hollow, extremely gaunt face or Zhang Cong's
  compact-chinned face.

### Zeng Xian

- Lean rectangular face with a clear frontier bearing.
- Straight stern brows, wide-set clear eyes, high nose bridge, tight mouth.
- Short black moustache and compact goatee, sun-weathered skin.
- Must not become Lu Bing's broad square face or Qiu Luan's soft heavy jowls.

### Qiu Luan

- Broad round-cornered face with soft, heavy, sagging jowls.
- Short broad forehead, small half-lidded smug eyes with slightly uneven
  eyelids, short thick slanting brows.
- Short broad flat nose, full pouty lips, thick black moustache, clean chin.
- Short powerful neck and arrogant military posture; not extremely obese.
- Both eyes are sighted.
- Must not copy Yan Shifan's blind eye and obesity, Lu Bing's chiseled severe
  jaw and deep-set watchful eyes, or Zeng Xian's lean long face.

## Relationship-Aware Similarity

Blood or other close relationships do not create an automatic similarity
exception.

A related pair may exceed the unrelated threshold only when the identity card
explicitly documents:

- the relationship
- shared facial traits
- mandatory differentiating traits
- visual evidence that each person is still individually identifiable

For example, Yan Song and Yan Shifan may share broad historical-period cues, but
their current designs must keep Yan Song long and gaunt and Yan Shifan broad,
obese, and one-eyed. Similarity without those checks is a failure, not an
exception.

## Review and Gate Order

1. Generate and review heads.
2. Human approves one identity head per character.
3. Generate a neutral upper-body identity anchor from the approved head.
4. Verify the anchor against the approved head with the head identity gate.
5. Generate full-body figures from the approved head and the verified
   same-person anchor.
6. Human reviews the corresponding figures.
7. Only then update canonical production assets and downstream scenes.

The second reference for a full-body figure must be the verified anchor of the
same person. Do not use another character's face as the second identity
reference.

Working defaults:

- single detectable face for a head
- same-person adjacent stage similarity `>= 0.60`
- same-person distant stage similarity `>= 0.50`
- unrelated character similarity `<= 0.55`
- upper-body identity anchor to approved head: target top-1, margin `>= 0.05`,
  similarity `>= 0.60`
- full-body figure to approved head: target top-1, margin `>= 0.05`,
  calibrated similarity `>= 0.50`
- related-character similarity requires the documented relationship check

The `0.60` value is a head-scale identity threshold. Applying it directly to a
small stylized face inside a full-body composition is invalid: in the current
108 approved head-to-figure pairs, the median is `0.618`, the lower quartile is
`0.540`, and `38%` are below `0.60`. The full-body floor therefore starts at
`0.50` and must be calibrated per model and framing.

Relative identity ranking, margin and trait conformity take precedence over one
global cosine score. A wrong top-1 result is a hard rejection. A low score with
the correct top-1 may enter human review only when the identity's documented
distinctive traits are visibly satisfied.

## Full-Body Identity Bootstrap

Generate full-body figures in this order:

1. Use the approved identity head as the sole reference.
2. Generate a head-through-waist anchor with the face unobscured.
3. Require the anchor to identify as the target with margin `>= 0.05` and
   similarity `>= 0.60`.
4. Use the approved head and the verified anchor as ordered references:
   `[image1]` identity head, `[image2]` same-person anchor.
5. Require the full-body face to identify as the target with margin `>= 0.05`
   and similarity `>= 0.50`.
6. Require the face to be unobscured and at least approximately one eighth of
   the full figure height.

Distinctive traits such as Yan Shifan's single blind eye, Qiu Luan's soft jowls
with both eyes sighted, and Lu Bing's severe square jaw remain mandatory human
checks. Their presence cannot be inferred from a single embedding score.

## Prohibited Technique

Do not cut, warp, feather, or paste a face patch from a head image onto a
full-body figure. Such composites have visible dark halos, incorrect
perspective, mismatched line work, and disconnected jaw/neck anatomy.

Identity must be achieved during generation using ordered reference images,
clear structural descriptions, and human review.
