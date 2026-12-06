from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image, UnidentifiedImageError


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = 1
DEFAULT_LIBRARY_ID = "primary"
KINDS = ("head", "figure")
ALLOWED_KIND_ROOTS = {
    "head": Path("assets/character_heads"),
    "figure": Path("assets/character_figures_v1"),
}
APPROVED_REPORT_STATUSES = {"accepted", "approved", "approved_installed"}
SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
ASSET_FIELDS = (
    "role_id",
    "stage_id",
    "kind",
    "path",
    "sha256",
    "approval_report",
    "approval_report_sha256",
    "operator",
    "reason",
    "approved_at",
)


class ReleaseManifestError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ReleaseManifestError(f"{label} is missing: {path}") from error
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ReleaseManifestError(f"{label} cannot be decoded: {path}: {error}") from error
    if not isinstance(value, dict):
        raise ReleaseManifestError(f"{label} must be a JSON object: {path}")
    return value


def _required_string(
    value: Mapping[str, Any],
    field: str,
    *,
    context: str,
) -> str:
    item = value.get(field)
    if not isinstance(item, str) or not item.strip():
        raise ReleaseManifestError(f"{context} requires {field}")
    return item.strip()


def _required_sha256(
    value: Mapping[str, Any],
    field: str,
    *,
    context: str,
) -> str:
    item = _required_string(value, field, context=context)
    if SHA256_PATTERN.fullmatch(item) is None:
        raise ReleaseManifestError(f"{context} has invalid {field}")
    return item.lower()


def _valid_timestamp(value: str) -> bool:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _resolve_path(
    root: Path,
    value: str,
    *,
    label: str,
    allowed_root: Path | None = None,
) -> Path:
    relative = Path(value)
    if relative.is_absolute():
        raise ReleaseManifestError(f"{label} path must be relative: {value}")
    root = root.resolve(strict=False)
    resolved = (root / relative).resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ReleaseManifestError(f"{label} path escapes repository root: {value}") from error
    if allowed_root is not None:
        allowed = (root / allowed_root).resolve(strict=False)
        try:
            resolved.relative_to(allowed)
        except ValueError as error:
            raise ReleaseManifestError(
                f"{label} path is not under {allowed_root.as_posix()}: {value}"
            ) from error
    return resolved


def _portable_relative(root: Path, path: Path) -> str:
    try:
        return path.resolve(strict=False).relative_to(root.resolve(strict=False)).as_posix()
    except ValueError as error:
        raise ReleaseManifestError(f"path is outside repository root: {path}") from error


def _verify_image(path: Path, *, label: str) -> int:
    if not path.is_file():
        raise ReleaseManifestError(f"{label} is missing: {path}")
    try:
        with Image.open(path) as image:
            image.verify()
    except (OSError, UnidentifiedImageError, ValueError) as error:
        raise ReleaseManifestError(f"{label} cannot be decoded: {path}: {error}") from error
    size = path.stat().st_size
    if size <= 0:
        raise ReleaseManifestError(f"{label} is empty: {path}")
    return size


def _bible_assets(
    bible: Mapping[str, Any],
    *,
    library_id: str,
) -> set[tuple[str, str, str, str]]:
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise ReleaseManifestError("character bible has no roles object")
    expected: set[tuple[str, str, str]] = set()
    for role_id, role in roles.items():
        if not isinstance(role_id, str) or not role_id.strip():
            raise ReleaseManifestError("character bible has an invalid role_id")
        if not isinstance(role, Mapping):
            raise ReleaseManifestError(f"character bible role must be an object: {role_id}")
        stages = role.get("stages")
        if not isinstance(stages, Mapping) or not stages:
            raise ReleaseManifestError(f"character bible role has no stages: {role_id}")
        for stage_id in stages:
            if not isinstance(stage_id, str) or not stage_id.strip():
                raise ReleaseManifestError(
                    f"character bible role has an invalid stage_id: {role_id}"
                )
            for kind in KINDS:
                expected.add((library_id, role_id, stage_id, kind))
    return expected


def _library_specs(
    root: Path,
    libraries_path: Path | None,
    default_bible: Path,
) -> dict[str, dict[str, Any]]:
    if libraries_path is None:
        return {
            DEFAULT_LIBRARY_ID: {
                "library_id": DEFAULT_LIBRARY_ID,
                "bible": default_bible.resolve(strict=False),
                "head_root": ALLOWED_KIND_ROOTS["head"],
                "figure_root": ALLOWED_KIND_ROOTS["figure"],
            }
        }
    document = _load_json_object(libraries_path, "release libraries")
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ReleaseManifestError(
            f"release libraries schema_version must be {SCHEMA_VERSION}"
        )
    entries = document.get("libraries")
    if not isinstance(entries, list) or not entries:
        raise ReleaseManifestError("release libraries has no libraries list")
    specs: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, Mapping):
            raise ReleaseManifestError(
                f"release libraries entry {index} must be an object"
            )
        context = f"release libraries entry {index}"
        library_id = _required_string(entry, "library_id", context=context)
        if library_id in specs:
            raise ReleaseManifestError(f"duplicate library_id: {library_id}")
        bible_value = _required_string(entry, "bible", context=context)
        bible_path = _resolve_path(root, bible_value, label="library bible")
        head_value = _required_string(entry, "head_root", context=context)
        figure_value = _required_string(entry, "figure_root", context=context)
        _resolve_path(root, head_value, label="library head root")
        _resolve_path(root, figure_value, label="library figure root")
        specs[library_id] = {
            "library_id": library_id,
            "bible": bible_path,
            "head_root": Path(head_value),
            "figure_root": Path(figure_value),
        }
    return specs


def _approval_entries(document: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ReleaseManifestError(
            f"release approvals schema_version must be {SCHEMA_VERSION}"
        )
    entries = document.get("approvals")
    if not isinstance(entries, list):
        raise ReleaseManifestError("release approvals has no approvals list")
    for entry in entries:
        if not isinstance(entry, Mapping):
            raise ReleaseManifestError("release approvals contains a non-object entry")
    return entries


def _approval_report_status(
    report: Mapping[str, Any],
    *,
    context: str,
) -> None:
    status = report.get("status")
    if status not in APPROVED_REPORT_STATUSES:
        raise ReleaseManifestError(
            f"{context} approval report status must be one of "
            f"{sorted(APPROVED_REPORT_STATUSES)}: got {status!r}"
        )
    human = report.get("human_approval")
    if human is not None:
        if not isinstance(human, Mapping) or human.get("approved") is not True:
            raise ReleaseManifestError(
                f"{context} approval report does not record human approval"
            )


def build_release_manifest(
    root: Path,
    libraries_path: Path | None,
    default_bible_path: Path,
    approvals_path: Path,
    output_path: Path,
    report_path: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    root = root.resolve(strict=True)
    libraries = _library_specs(root, libraries_path, default_bible_path)
    expected: set[tuple[str, str, str, str]] = set()
    library_records: list[dict[str, Any]] = []
    for library_id, spec in libraries.items():
        bible = _load_json_object(spec["bible"], f"character bible {library_id}")
        expected.update(_bible_assets(bible, library_id=library_id))
        library_records.append(
            {
                "library_id": library_id,
                "bible": _portable_relative(root, spec["bible"]),
                "bible_sha256": _sha256(spec["bible"]),
                "head_root": spec["head_root"].as_posix(),
                "figure_root": spec["figure_root"].as_posix(),
            }
        )
    approvals = _approval_entries(
        _load_json_object(approvals_path, "release approvals")
    )

    approved: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for index, raw in enumerate(approvals, start=1):
        context = f"release approval {index}"
        for field in ASSET_FIELDS:
            if field not in raw:
                raise ReleaseManifestError(f"{context} has no {field}")
        library_id = str(raw.get("library_id") or DEFAULT_LIBRARY_ID).strip()
        if library_id not in libraries:
            raise ReleaseManifestError(
                f"{context} refers to unknown library: {library_id}"
            )
        role_id = _required_string(raw, "role_id", context=context)
        stage_id = _required_string(raw, "stage_id", context=context)
        kind = _required_string(raw, "kind", context=context)
        if kind not in KINDS:
            raise ReleaseManifestError(f"{context} has invalid kind: {kind}")
        key = (library_id, role_id, stage_id, kind)
        if key not in expected:
            raise ReleaseManifestError(
                f"{context} refers to unknown bible asset: "
                f"{library_id}:{role_id}:{stage_id}:{kind}"
            )
        if key in approved:
            raise ReleaseManifestError(
                f"duplicate release approval for "
                f"{library_id}:{role_id}:{stage_id}:{kind}"
            )

        asset_value = _required_string(raw, "path", context=context)
        library = libraries[library_id]
        allowed_root = (
            library["head_root"] if kind == "head" else library["figure_root"]
        )
        asset_path = _resolve_path(
            root,
            asset_value,
            label=f"{context} asset",
            allowed_root=allowed_root,
        )
        expected_hash = _required_sha256(raw, "sha256", context=context)
        actual_hash = _sha256(asset_path)
        if actual_hash != expected_hash:
            raise ReleaseManifestError(
                f"{context} asset SHA-256 mismatch: "
                f"expected {expected_hash}, got {actual_hash}"
            )
        asset_size = _verify_image(asset_path, label=f"{context} asset")

        report_value = _required_string(raw, "approval_report", context=context)
        approval_report_path = _resolve_path(
            root,
            report_value,
            label=f"{context} approval report",
        )
        expected_report_hash = _required_sha256(
            raw,
            "approval_report_sha256",
            context=context,
        )
        actual_report_hash = _sha256(approval_report_path)
        if actual_report_hash != expected_report_hash:
            raise ReleaseManifestError(
                f"{context} approval report SHA-256 mismatch: "
                f"expected {expected_report_hash}, got {actual_report_hash}"
            )
        approval_report = _load_json_object(
            approval_report_path,
            f"{context} approval report",
        )
        _approval_report_status(approval_report, context=context)

        operator = _required_string(raw, "operator", context=context)
        reason = _required_string(raw, "reason", context=context)
        approved_at = _required_string(raw, "approved_at", context=context)
        if not _valid_timestamp(approved_at):
            raise ReleaseManifestError(
                f"{context} approved_at must include a timezone"
            )
        if asset_path.stat().st_size != asset_size:
            raise ReleaseManifestError(f"{context} asset changed during validation")

        approved[key] = {
            "library_id": library_id,
            "role_id": role_id,
            "stage_id": stage_id,
            "kind": kind,
            "path": _portable_relative(root, asset_path),
            "sha256": actual_hash,
            "bytes": asset_size,
            "approval_report": _portable_relative(root, approval_report_path),
            "approval_report_sha256": actual_report_hash,
            "operator": operator,
            "reason": reason,
            "approved_at": approved_at,
        }

    missing = sorted(
        f"{library_id}:{role_id}:{stage_id}:{kind}"
        for library_id, role_id, stage_id, kind in expected - set(approved)
    )
    ready = not missing
    generated_at = datetime.now().astimezone().isoformat()
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "library": "ming-dynasty-portrait",
        "generated_at": generated_at,
        "libraries": sorted(
            library_records,
            key=lambda item: item["library_id"],
        ),
        "ready_for_release": ready,
        "assets": [approved[key] for key in sorted(approved)],
    }
    report = {
        "schema_version": SCHEMA_VERSION,
        "status": "accepted" if ready else "blocked",
        "ready_for_release": ready,
        "expected_count": len(expected),
        "approved_count": len(approved),
        "missing_count": len(missing),
        "missing": missing,
        "manifest": _portable_relative(root, output_path),
    }
    _write_json_atomic(output_path, manifest)
    _write_json_atomic(report_path, report)
    return manifest, report


def _asset_identity(asset: Mapping[str, Any], *, context: str) -> tuple[str, str, str]:
    role_id = _required_string(asset, "role_id", context=context)
    stage_id = _required_string(asset, "stage_id", context=context)
    kind = _required_string(asset, "kind", context=context)
    if kind not in KINDS:
        raise ReleaseManifestError(f"{context} has invalid kind: {kind}")
    return role_id, stage_id, kind


def validate_release_manifest(
    root: Path,
    libraries_path: Path | None,
    default_bible_path: Path,
    manifest_path: Path,
    *,
    require_ready: bool = False,
) -> dict[str, Any]:
    root = root.resolve(strict=True)
    libraries = _library_specs(root, libraries_path, default_bible_path)
    expected: set[tuple[str, str, str, str]] = set()
    for library_id, spec in libraries.items():
        bible = _load_json_object(spec["bible"], f"character bible {library_id}")
        expected.update(_bible_assets(bible, library_id=library_id))
    manifest = _load_json_object(manifest_path, "release manifest")
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ReleaseManifestError(
            f"release manifest schema_version must be {SCHEMA_VERSION}"
        )
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        raise ReleaseManifestError("release manifest has no assets list")

    approved: dict[tuple[str, str, str, str], Mapping[str, Any]] = {}
    for index, raw in enumerate(assets, start=1):
        if not isinstance(raw, Mapping):
            raise ReleaseManifestError(
                f"release manifest asset {index} must be an object"
            )
        context = f"release manifest asset {index}"
        library_id = _required_string(raw, "library_id", context=context)
        if library_id not in libraries:
            raise ReleaseManifestError(
                f"{context} refers to unknown library: {library_id}"
            )
        role_id, stage_id, kind = _asset_identity(raw, context=context)
        key = (library_id, role_id, stage_id, kind)
        if key not in expected:
            raise ReleaseManifestError(
                f"{context} refers to unknown bible asset: "
                f"{library_id}:{role_id}:{stage_id}:{kind}"
            )
        if key in approved:
            raise ReleaseManifestError(
                f"release manifest has duplicate asset: "
                f"{library_id}:{role_id}:{stage_id}:{kind}"
            )
        value = _required_string(raw, "path", context=context)
        library = libraries[library_id]
        allowed_root = (
            library["head_root"] if kind == "head" else library["figure_root"]
        )
        path = _resolve_path(
            root,
            value,
            label=context,
            allowed_root=allowed_root,
        )
        expected_hash = _required_sha256(raw, "sha256", context=context)
        if not path.is_file():
            raise ReleaseManifestError(f"{context} is missing: {path}")
        actual_hash = _sha256(path)
        if actual_hash != expected_hash:
            raise ReleaseManifestError(
                f"{context} manifest SHA-256 mismatch: "
                f"expected {expected_hash}, got {actual_hash}"
            )
        _verify_image(path, label=context)
        approved[key] = raw

    missing = sorted(
        f"{library_id}:{role_id}:{stage_id}:{kind}"
        for library_id, role_id, stage_id, kind in expected - set(approved)
    )
    ready = not missing
    if manifest.get("ready_for_release") is not ready:
        raise ReleaseManifestError(
            "release manifest ready_for_release flag is stale "
            f"(declared {manifest.get('ready_for_release')!r}, expected {ready!r})"
        )
    if require_ready and not ready:
        raise ReleaseManifestError(
            "release is not ready: " + ", ".join(missing[:10])
        )
    return {
        "ready_for_release": ready,
        "approved_count": len(approved),
        "missing": missing,
    }


def load_selection_requirements(
    path: Path,
) -> list[tuple[str, str, str, str]]:
    document = _load_json_object(path, "selection requirements")
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ReleaseManifestError(
            f"selection requirements schema_version must be {SCHEMA_VERSION}"
        )
    entries = document.get("assets")
    if not isinstance(entries, list) or not entries:
        raise ReleaseManifestError(
            "selection requirements must contain a non-empty assets list"
        )
    keys: list[tuple[str, str, str, str]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for index, raw in enumerate(entries, start=1):
        if not isinstance(raw, Mapping):
            raise ReleaseManifestError(
                f"selection requirement {index} must be an object"
            )
        context = f"selection requirement {index}"
        library_id = _required_string(raw, "library_id", context=context)
        role_id = _required_string(raw, "role_id", context=context)
        stage_id = _required_string(raw, "stage_id", context=context)
        kind = _required_string(raw, "kind", context=context)
        if kind not in KINDS:
            raise ReleaseManifestError(
                f"selection requirement {index} has invalid kind: {kind}"
            )
        key = (library_id, role_id, stage_id, kind)
        if key in seen:
            raise ReleaseManifestError(
                "duplicate selection requirement: " + ":".join(key)
            )
        seen.add(key)
        keys.append(key)
    return keys


def validate_release_selection(
    root: Path,
    libraries_path: Path | None,
    manifest_path: Path,
    requirements_path: Path,
) -> dict[str, Any]:
    root = root.resolve(strict=True)
    default_bible_path = root / "character_refs" / "_character_bible.json"
    summary = validate_release_manifest(
        root,
        libraries_path,
        default_bible_path,
        manifest_path,
    )
    manifest = _load_json_object(manifest_path, "release manifest")
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        raise ReleaseManifestError("release manifest has no assets list")
    available = {
        (
            _required_string(raw, "library_id", context=f"release asset {index}"),
            *_asset_identity(raw, context=f"release asset {index}"),
        )
        for index, raw in enumerate(assets, start=1)
        if isinstance(raw, Mapping)
    }
    requested = load_selection_requirements(requirements_path)
    missing = sorted(
        ":".join(key) for key in requested if key not in available
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "accepted" if not missing else "rejected",
        "global_ready": bool(summary["ready_for_release"]),
        "requested_count": len(requested),
        "missing": missing,
        "manifest": _portable_relative(root, manifest_path),
        "requirements": _portable_relative(root, requirements_path),
    }


def _write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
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


def _path_argument(root: Path, value: str | None, default: str) -> Path:
    path = Path(value) if value else root / default
    return path if path.is_absolute() else root / path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build and validate the portable canonical character release manifest."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    build = subparsers.add_parser("build", help="Build the manifest from approvals")
    build.add_argument("--root", type=Path, default=ROOT)
    build.add_argument("--libraries")
    build.add_argument("--bible")
    build.add_argument("--approvals")
    build.add_argument("--output")
    build.add_argument("--report")
    build.add_argument("--require-ready", action="store_true")

    validate = subparsers.add_parser("validate", help="Validate a release manifest")
    validate.add_argument("--root", type=Path, default=ROOT)
    validate.add_argument("--libraries")
    validate.add_argument("--bible")
    validate.add_argument("--manifest")
    validate.add_argument("--require-ready", action="store_true")

    selection = subparsers.add_parser(
        "validate-selection",
        help="Validate an exact subset of release asset keys",
    )
    selection.add_argument("--root", type=Path, default=ROOT)
    selection.add_argument("--libraries")
    selection.add_argument("--manifest")
    selection.add_argument("--requirements", type=Path, required=True)
    selection.add_argument("--report", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = args.root.resolve(strict=False)
    try:
        if args.command == "build":
            bible = _path_argument(
                root,
                args.bible,
                "character_refs/_character_bible.json",
            )
            libraries = (
                _path_argument(root, args.libraries, "") if args.libraries else None
            )
            approvals = _path_argument(
                root,
                args.approvals,
                "character_refs/_release_approvals.json",
            )
            output = _path_argument(
                root,
                args.output,
                "character_refs/_release_manifest.json",
            )
            report = _path_argument(
                root,
                args.report,
                "character_refs/_release_manifest_report.json",
            )
            manifest, summary = build_release_manifest(
                root,
                libraries,
                bible,
                approvals,
                output,
                report,
            )
            print(
                f"built {len(manifest['assets'])} approved assets; "
                f"ready_for_release={str(summary['ready_for_release']).lower()}"
            )
            if args.require_ready and not summary["ready_for_release"]:
                raise ReleaseManifestError(
                    "release is not ready: "
                    + ", ".join(summary["missing"][:10])
                )
        elif args.command == "validate":
            bible = _path_argument(
                root,
                args.bible,
                "character_refs/_character_bible.json",
            )
            libraries = (
                _path_argument(root, args.libraries, "") if args.libraries else None
            )
            manifest = _path_argument(
                root,
                args.manifest,
                "character_refs/_release_manifest.json",
            )
            summary = validate_release_manifest(
                root,
                libraries,
                bible,
                manifest,
                require_ready=args.require_ready,
            )
            print(
                f"validated {summary['approved_count']} approved assets; "
                f"ready_for_release={str(summary['ready_for_release']).lower()}"
            )
        else:
            libraries = (
                _path_argument(root, args.libraries, "") if args.libraries else None
            )
            manifest = _path_argument(
                root,
                args.manifest,
                "character_refs/_release_manifest.json",
            )
            requirements = _path_argument(
                root,
                str(args.requirements),
                "",
            )
            summary = validate_release_selection(
                root,
                libraries,
                manifest,
                requirements,
            )
            if args.report:
                report = _path_argument(root, str(args.report), "")
                _write_json_atomic(report, summary)
            print(json.dumps(summary, ensure_ascii=False))
            return 0 if summary["status"] == "accepted" else 2
    except (ReleaseManifestError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
