# Full-Body Gate Policy

## Finalized-Head Gate

Accept only a head from:

1. a release approval with matching SHA-256, or
2. a workspace finalization with matching SHA-256.

Formal release approval wins when both exist. Missing files, SHA mismatch,
wrong stage mapping or an unapproved candidate stops the run.

## Anchor Gate

For each bust candidate:

- exactly one dominant face;
- target identity ranks first;
- head-to-anchor similarity `>= 0.60`;
- top-1 margin `>= 0.05`;
- no competing face at least 35% of the largest face.

Select the highest accepted anchor per character. A character without an
accepted anchor cannot enter full-body generation.

## Figure Gate

For normalized `736x1312` PNG candidates:

- exactly one detectable face;
- target identity ranks first;
- head-to-figure similarity `>= 0.50`;
- top-1 margin `>= 0.05`;
- complete head-to-boots figure and both feet visible;
- face unobscured and approximately at least one eighth of total height;
- adult caricature around six-and-a-half to seven heads tall;
- flat ratio, edge density, palette and subject coverage pass
  `produce_609_style_figures.figure_metrics`;
- no scenery, text, modern clothing, chibi proportions or multiple people.

Select the highest identity score among candidates that pass both style and
identity gates. A high style score never overrides a wrong identity.

## Review Boundary

Write only under the dated candidate output. A selected candidate remains a
review artifact until a human finalizes it. Installation requires the release
approval and SHA-256 contract.
