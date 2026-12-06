# 编排项目人物内容迁移

Date: 2026-12-06

## Result

Character-related content was moved from `D:\workspace\tools\ming` into this
authoritative project.

- Data: 947 files
  - 792 unique files migrated
  - 126 exact duplicates moved to quarantine
  - 29 conflicting versions moved to quarantine without overwriting canonical files
- Character code/tests: 39 files
  - 17 unique files migrated
  - 8 exact duplicates moved to quarantine
  - 14 conflicting versions moved to quarantine
- Character documents: 9 files
  - 5 unique documents migrated
  - 4 conflicting versions moved to quarantine
- Post-test character identity intermediates: 26 files moved to the migration archive

Detailed machine-readable migration records remain under the ignored directory:

`generated/migration_from_tools/`

Conflict and duplicate quarantine:

`D:\workspace\ming-dynasty-portrait_quarantine\20261206_tools_character_migration`

## Consumer Integration

The choreography project keeps only consumer adapters:

- `scripts/portrait_assets.py` for external character-library path resolution
- `scripts/__init__.py` and `scripts/_character_library_bridge.py` for importing
  authoritative character modules
- animation-specific bridge scripts/tests that depend on video generation

All other character implementation remains in this project.

## Verification

- Character library tests: 304 passed
- Choreography project tests: 378 passed
- Character asset, reference, manifest, model, and character-only production
  directories are empty in `tools\ming`
