# 609 Identity Figure Review V1

This package pairs each approved identity head with one generated full-body candidate.
It does not install canonical figures and it does not use face patches, warps, feathering, or cutout compositing.

## Review

- `figure_review_contact.jpg`: approved head plus selected full-body for all eight characters.
- `candidates/`: every generated candidate for each character.
- `selected/`: normalized selected full-body candidates.
- `figure_review.json`: automatic metrics and retained SFace ranking.

## Current Status

`review_required`.

All images are single-person, complete head-to-boots figures. Automatic SFace currently under-scores stylized small faces and frequently ranks a neighboring identity first. Human review must check the actual identity traits, especially the one blind eye on Yan Shifan and the sighted soft-jowled face on Qiu Luan.

No production asset is overwritten until this review is approved.
