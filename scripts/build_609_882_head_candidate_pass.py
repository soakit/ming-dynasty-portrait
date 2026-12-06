from __future__ import annotations

import argparse
import csv
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from scripts import identity_cards
except ImportError:
    import identity_cards  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
LIBRARY_ID = "609_882"
STYLE_HEAD = ROOT / "assets" / "style" / "609_style_board_no_face.png"
RELEASE_REPORT = ROOT / "character_refs" / "_release_manifest_report.json"
RELEASE_MANIFEST = ROOT / "character_refs" / "_release_manifest.json"
EXISTING_PLAN = ROOT / "productions" / "non_609_head_rebuild" / "planned" / "plan.json"
BIBLE = ROOT / "character_refs" / "_character_bible.json"
FORMAL_HEADS = ROOT / "assets" / "character_heads"
DEFAULT_OUTPUT = ROOT / "productions" / "609_882_head_candidates_20261206"
PRESENTATION_REUSE = {
    "chou_luan_decline": "chou_luan_prime",
    "shen_lian_exile": "shen_lian_prime",
    "yan_shifan_fall": "yan_shifan_prime",
}
WAVE_RANGES = {
    "609_620": (609, 620),
    "621_630": (621, 630),
    "631_700": (631, 700),
    "701_750": (701, 750),
    "751_810": (751, 810),
    "811_882": (811, 882),
}
WAVE_ORDER = tuple(WAVE_RANGES)
MAX_PROMPT_CHARS = 1600
MAX_NEGATIVE_PROMPT_CHARS = 800
MAX_COMBINED_PROMPT_CHARS = 1600
NEGATIVE_PROMPT_PREFIX = "\nNegative constraints (never render these): "
CANDIDATE_FIELDS = (
    "name",
    "base_name",
    "prompt",
    "size",
    "negative_prompt",
    "ref_image",
    "ref_images_json",
    "provider",
    "model",
    "role_id",
    "display_name",
    "first_episode",
    "stage_id",
    "reference_tier",
    "reference_mode",
    "reference_source",
    "conflict_roles",
)


class CandidatePassError(RuntimeError):
    pass


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise CandidatePassError(f"{label} cannot be decoded: {path}: {error}") from error
    if not isinstance(value, dict):
        raise CandidatePassError(f"{label} must be a JSON object: {path}")
    return value


def _base_name(base_name: str) -> str:
    return re.sub(r"_c\d+$", "", base_name)


def _absolute_reference(value: str) -> str:
    if not value:
        return ""
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    return str(path.resolve(strict=False))


def _normalize_references(row: Mapping[str, str]) -> dict[str, str]:
    result = dict(row)
    raw = result.get("ref_images_json", "").strip()
    references: list[str] = []
    if raw:
        try:
            values = json.loads(raw)
        except json.JSONDecodeError as error:
            raise CandidatePassError(
                f"invalid ref_images_json for {result.get('name', '<unknown>')}: {error}"
            ) from error
        if not isinstance(values, list) or not all(
            isinstance(value, str) for value in values
        ):
            raise CandidatePassError(
                f"ref_images_json must be a string list for "
                f"{result.get('name', '<unknown>')}"
            )
        references = [_absolute_reference(value) for value in values]
    elif result.get("ref_image"):
        references = [_absolute_reference(result["ref_image"])]
    result["ref_image"] = references[0] if references else ""
    result["ref_images_json"] = json.dumps(references, ensure_ascii=False)
    return result


def _compact_prompt(prompt: str, maximum: int = MAX_PROMPT_CHARS) -> str:
    normalized = " ".join(prompt.split())
    if len(normalized) <= maximum:
        return normalized
    marker = " ... "
    head_length = (maximum - len(marker)) // 2
    tail_length = maximum - len(marker) - head_length
    head = normalized[:head_length].rsplit(" ", 1)[0].rstrip(" .;:")
    tail = normalized[-tail_length:].split(" ", 1)[-1].lstrip(" .;:")
    return f"{head}{marker}{tail}"


def load_missing_head_keys(
    report_path: Path = RELEASE_REPORT,
    *,
    library_id: str = LIBRARY_ID,
) -> list[str]:
    report = _load_json(report_path, "release report")
    missing = report.get("missing")
    if not isinstance(missing, list):
        raise CandidatePassError("release report has no missing list")
    keys: set[str] = set()
    for value in missing:
        if not isinstance(value, str):
            raise CandidatePassError("release report missing entry must be a string")
        parts = value.split(":")
        if len(parts) != 4:
            raise CandidatePassError(f"invalid release key: {value}")
        asset_library, role_id, stage_id, kind = parts
        if asset_library != library_id or kind != "head":
            continue
        if not role_id or not stage_id:
            raise CandidatePassError(f"invalid release key: {value}")
        base = f"{role_id}_{stage_id}"
        if base in keys:
            raise CandidatePassError(f"duplicate missing head key: {base}")
        keys.add(base)
    return sorted(keys)


def load_existing_plan_rows(plan_path: Path = EXISTING_PLAN) -> dict[str, dict[str, str]]:
    document = _load_json(plan_path, "existing identity plan")
    batches = document.get("batches")
    if not isinstance(batches, list) or not batches:
        raise CandidatePassError("existing identity plan has no batches")
    rows: dict[str, dict[str, str]] = {}
    for batch_index, batch in enumerate(batches, start=1):
        if not isinstance(batch, Mapping):
            raise CandidatePassError(f"batch {batch_index} must be an object")
        manifest_value = batch.get("manifest")
        if not isinstance(manifest_value, str) or not manifest_value.strip():
            raise CandidatePassError(f"batch {batch_index} has no manifest")
        manifest = Path(manifest_value)
        if not manifest.is_absolute():
            manifest = ROOT / manifest
        try:
            with manifest.open(encoding="utf-8-sig", newline="") as handle:
                batch_rows = list(csv.DictReader(handle))
        except OSError as error:
            raise CandidatePassError(f"cannot read batch manifest: {manifest}") from error
        for raw in batch_rows:
            name = _base_name((raw.get("name") or raw.get("base_name") or "").strip())
            role_id = (raw.get("role_id") or "").strip()
            stage_id = (raw.get("stage_id") or "").strip()
            first_episode = (raw.get("first_episode") or "").strip()
            if not name or not role_id or not stage_id or not first_episode:
                raise CandidatePassError(f"incomplete plan row in {manifest}")
            if name != f"{role_id}_{stage_id}":
                raise CandidatePassError(f"plan row name mismatch: {name}")
            if name in rows:
                raise CandidatePassError(f"duplicate plan row: {name}")
            normalized = _normalize_references(
                {str(key): (value or "").strip() for key, value in raw.items()}
            )
            normalized["base_name"] = name
            normalized["name"] = name
            references = json.loads(normalized.get("ref_images_json", "[]"))
            repaired: list[str] = []
            for index, reference in enumerate(references):
                path = Path(reference)
                if path.is_file():
                    repaired.append(str(path.resolve()))
                    continue
                if index == 0 and normalized.get("reference_mode") != "description":
                    raise CandidatePassError(
                        f"identity reference is missing for {name}: {path}"
                    )
                repaired.append(str(STYLE_HEAD.resolve()))
            repaired = list(dict.fromkeys(repaired))
            if not repaired:
                raise CandidatePassError(f"no references remain for {name}")
            normalized["ref_image"] = repaired[0]
            normalized["ref_images_json"] = json.dumps(
                repaired,
                ensure_ascii=False,
            )
            rows[name] = normalized
    return rows


def _reuse_target_exists(
    target: str,
    material_rows: Mapping[str, Mapping[str, str]],
) -> bool:
    return target in material_rows or (FORMAL_HEADS / f"{target}.png").is_file()


def _wave_for_episode(first_episode: int) -> str:
    for wave, (start, end) in WAVE_RANGES.items():
        if start <= first_episode <= end:
            return wave
    raise CandidatePassError(f"first episode outside candidate waves: {first_episode}")


def build_candidate_plan(
    *,
    release_report_path: Path = RELEASE_REPORT,
    existing_plan_path: Path = EXISTING_PLAN,
    release_manifest_path: Path = RELEASE_MANIFEST,
    bible_path: Path = BIBLE,
    presentation_reuse: Mapping[str, str] = PRESENTATION_REUSE,
) -> dict[str, Any]:
    expected = set(load_missing_head_keys(release_report_path))
    all_rows = load_existing_plan_rows(existing_plan_path)
    reuse = dict(presentation_reuse)
    material_expected = expected - set(reuse)
    material_rows = {
        base: row
        for base, row in all_rows.items()
        if base in material_expected
    }
    covered = set(material_rows) | set(reuse)
    missing = sorted(expected - covered)
    extra = sorted(covered - expected)
    if missing or extra:
        raise CandidatePassError(
            f"candidate coverage mismatch; missing={missing}; extra={extra}"
        )
    unexpected_rows = sorted(set(all_rows) - material_expected)
    if unexpected_rows:
        raise CandidatePassError(
            f"existing plan contains extra material rows: {unexpected_rows}"
        )
    bible = _load_json(bible_path, "character bible")
    bible_roles = bible.get("roles")
    if not isinstance(bible_roles, Mapping):
        raise CandidatePassError("character bible has no roles object")
    for base, row in material_rows.items():
        if row.get("reference_mode") != "description":
            continue
        role_id = row["role_id"]
        role = bible_roles.get(role_id)
        if not isinstance(role, Mapping):
            raise CandidatePassError(f"character bible has no role: {role_id}")
        if isinstance(role.get("identity_card"), Mapping):
            try:
                row["prompt"] = identity_cards.build_description_prompt(
                    display_name=row.get("display_name", role_id),
                    role_id=role_id,
                    role=role,
                    stage_id=row["stage_id"],
                )
                row["negative_prompt"] = (
                    identity_cards.build_description_negative_prompt(role)
                )
            except ValueError as error:
                raise CandidatePassError(
                    f"cannot rebuild description prompt for {base}: {error}"
                ) from error
        else:
            row["prompt"] = _compact_prompt(row.get("prompt", ""))
        row["prompt"] = _compact_prompt(row.get("prompt", ""))
    for base, row in material_rows.items():
        negative = row.get("negative_prompt", "")
        available = (
            MAX_COMBINED_PROMPT_CHARS
            - len(NEGATIVE_PROMPT_PREFIX)
            - len(negative)
        )
        row["prompt"] = _compact_prompt(row.get("prompt", ""), maximum=available)
        if len(row.get("prompt", "")) > MAX_PROMPT_CHARS:
            raise CandidatePassError(f"prompt exceeds {MAX_PROMPT_CHARS}: {base}")
        if len(negative) > MAX_NEGATIVE_PROMPT_CHARS:
            raise CandidatePassError(
                f"negative prompt exceeds {MAX_NEGATIVE_PROMPT_CHARS}: {base}"
            )
        combined = (
            row["prompt"].rstrip()
            + NEGATIVE_PROMPT_PREFIX
            + negative
        )
        if len(combined) > MAX_COMBINED_PROMPT_CHARS:
            raise CandidatePassError(
                f"combined prompt exceeds {MAX_COMBINED_PROMPT_CHARS}: {base}"
            )
    for source, target in reuse.items():
        if source not in expected:
            raise CandidatePassError(f"presentation source is not missing: {source}")
        if not _reuse_target_exists(target, material_rows):
            raise CandidatePassError(
                f"presentation reuse target is unavailable: {source} -> {target}"
            )
    for base in ("ma_lin_prime", "shao_daxia_prime"):
        row = material_rows.get(base)
        if row is None:
            raise CandidatePassError(f"required no-reference row is missing: {base}")
        if row.get("reference_mode") != "description":
            raise CandidatePassError(f"{base} must use description mode")
        try:
            references = json.loads(row.get("ref_images_json", "[]"))
        except json.JSONDecodeError as error:
            raise CandidatePassError(f"invalid references for {base}") from error
        if references != [str(STYLE_HEAD.resolve())]:
            raise CandidatePassError(
                f"{base} must use only the face-free 609 style board"
            )

    waves: dict[str, list[str]] = {wave: [] for wave in WAVE_ORDER}
    for base in sorted(material_rows):
        row = material_rows[base]
        wave = _wave_for_episode(int(row["first_episode"]))
        waves[wave].append(base)

    release_manifest = _load_json(release_manifest_path, "release manifest")
    assets = release_manifest.get("assets")
    if not isinstance(assets, list):
        raise CandidatePassError("release manifest has no assets list")
    approved_selection = [
        {
            "library_id": str(asset["library_id"]),
            "role_id": str(asset["role_id"]),
            "stage_id": str(asset["stage_id"]),
            "kind": str(asset["kind"]),
        }
        for asset in assets
        if isinstance(asset, Mapping)
    ]
    if not approved_selection:
        raise CandidatePassError("release manifest has no approved assets")

    generation_bases = sorted(material_rows)
    inventory = {
        base: {
            "role_id": material_rows[base]["role_id"],
            "stage_id": material_rows[base]["stage_id"],
            "first_episode": int(material_rows[base]["first_episode"]),
            "reference_mode": material_rows[base].get("reference_mode", ""),
            "candidate_path": f"candidates/{base}.png",
            "status": "planned",
        }
        for base in generation_bases
    }
    return {
        "schema_version": 1,
        "library_id": LIBRARY_ID,
        "release_report": str(release_report_path),
        "existing_plan": str(existing_plan_path),
        "release_manifest": str(release_manifest_path),
        "coverage": {
            "missing_count": len(expected),
            "material_identity_count": len(material_expected),
            "presentation_state_count": len(reuse),
            "missing": missing,
            "extra": extra,
        },
        "presentation_reuse": reuse,
        "rows": material_rows,
        "generation_bases": generation_bases,
        "waves": waves,
        "inventory": inventory,
        "approved_selection": approved_selection,
    }


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _write_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def _write_csv(
    path: Path,
    rows: Sequence[Mapping[str, str]],
    *,
    fields: Sequence[str] = CANDIDATE_FIELDS,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(
            descriptor,
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=list(fields),
                extrasaction="ignore",
            )
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_candidate_plan(plan: Mapping[str, Any], output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = plan["rows"]
    generation_bases = list(plan["generation_bases"])
    ordered_rows = [rows[base] for base in generation_bases]
    _write_csv(output_dir / "manifests" / "heads.csv", ordered_rows)
    wave_rows: list[dict[str, str]] = []
    for wave in WAVE_ORDER:
        bases = list(plan["waves"][wave])
        _write_csv(
            output_dir / "manifests" / f"wave_{wave}.csv",
            [rows[base] for base in bases],
        )
        wave_rows.extend(
            {
                "wave": wave,
                "base_name": base,
                "role_id": rows[base]["role_id"],
                "stage_id": rows[base]["stage_id"],
                "first_episode": rows[base]["first_episode"],
            }
            for base in bases
        )
    _write_csv(
        output_dir / "manifests" / "waves.csv",
        wave_rows,
        fields=("wave", "base_name", "role_id", "stage_id", "first_episode"),
    )
    _write_json(output_dir / "plan.json", plan)
    _write_json(output_dir / "reports" / "coverage.json", plan["coverage"])
    _write_json(
        output_dir / "reports" / "candidate_inventory.json",
        {
            "schema_version": 1,
            "library_id": LIBRARY_ID,
            "material": plan["inventory"],
            "presentation_reuse": plan["presentation_reuse"],
        },
    )
    _write_json(
        output_dir / "reports" / "approved_selection_example.json",
        {
            "schema_version": 1,
            "assets": plan["approved_selection"],
        },
    )
    _atomic_text(
        output_dir / "README.md",
        "# 609-882 Head Candidate Pass\n\n"
        "This directory contains candidate-only identity-head planning for the\n"
        "609-882 character library. No asset here is approved or consumable by\n"
        "downstream animation. Presentation states reuse prime identities and do\n"
        "not receive separate images. Full-body generation awaits head review.\n",
    )
    return {
        "output_dir": str(output_dir.resolve()),
        "release_keys": plan["coverage"]["missing_count"],
        "material_identities": plan["coverage"]["material_identity_count"],
        "presentation_states": plan["coverage"]["presentation_state_count"],
        "waves": len(WAVE_ORDER),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Plan the candidate-only 609-882 identity head pass."
    )
    parser.add_argument("command", choices=("plan",))
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    plan = build_candidate_plan()
    summary = write_candidate_plan(plan, args.output_dir)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
