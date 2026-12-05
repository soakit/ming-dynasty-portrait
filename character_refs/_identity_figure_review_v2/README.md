# 609 Identity Figure Review V2

This package uses the approved head -> verified upper-body anchor -> full-body workflow.

## Gate

- Upper-body anchor: target top-1, margin >= 0.05, similarity >= 0.60.
- Full body: target top-1, margin >= 0.05, calibrated similarity >= 0.50.
- Full body must contain one person, complete head-to-boots framing, and no face patch or compositing.

All eight anchors and all eight selected full-body figures pass these automatic gates.

## Review

- `figure_review_contact.jpg`: head, anchor, and selected full body.
- `candidates/`: all generated full-body candidates for each character.
- `selected/`: normalized selected full-body figures.
- `anchors/`: verified upper-body identity anchors.
- `figure_review.json`: calibration, thresholds, rankings, margins, and assets.

Canonical production assets are not modified until human approval.
