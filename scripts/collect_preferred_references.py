from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

try:
    from scripts.collect_character_references import (
        DEFAULT_BIBLES,
        IMAGE_MIME_EXTENSIONS,
        HttpClient,
        RoleSpec,
        api_url,
        candidate_download_urls,
        commons_image_candidates,
        inspect_image_payload,
        load_role_catalog,
        write_reference_bytes,
    )
except ModuleNotFoundError:
    from collect_character_references import (
        DEFAULT_BIBLES,
        IMAGE_MIME_EXTENSIONS,
        HttpClient,
        RoleSpec,
        api_url,
        candidate_download_urls,
        commons_image_candidates,
        inspect_image_payload,
        load_role_catalog,
        write_reference_bytes,
    )


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "character_refs" / "preferred_refs"
MANIFEST_PATH = OUTPUT_DIR / "_manifest.json"
ZHWIKI_API = "https://zh.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
EXPLICIT_PORTRAIT_TERMS = (
    "portrait",
    "painting",
    "statue",
    "bust",
    "画像",
    "肖像",
    "塑像",
    "雕像",
    "坐像",
    "立像",
    "铜像",
    "像轴",
)
HISTORICAL_TERMS = (
    "明",
    "元",
    "后金",
    "清",
    "女真",
    "建州",
    "朝鲜",
    "日本",
    "战国",
    "ming",
    "yuan",
    "qing",
    "jurchen",
    "korea",
    "japan",
)
QUERY_OVERRIDES: dict[str, tuple[str, ...]] = {
    "wang_zhi": ("王直", "汪直 (海盜)", "汪直（海盗）"),
    "wang_zhi_eunuch": ("汪直",),
    "jiajing": ("朱厚熜", "嘉靖帝"),
    "zhu_houcong": ("朱厚熜", "嘉靖帝"),
}


@dataclass(frozen=True)
class PageResult:
    requested: str
    page_title: str
    page: Mapping[str, Any]
    entity_id: str


def _batched(values: Sequence[str], size: int) -> Iterable[Sequence[str]]:
    for index in range(0, len(values), size):
        yield values[index : index + size]


def _role_query_names(role: RoleSpec) -> list[str]:
    values = list(QUERY_OVERRIDES.get(role.key, ()))
    values.extend((role.display_name, *role.aliases[:2]))
    return list(dict.fromkeys(value for value in values if value))


def _query_wikipedia_pages(
    client: HttpClient, query_names: Sequence[str]
) -> tuple[dict[str, PageResult], list[str]]:
    results: dict[str, PageResult] = {}
    errors: list[str] = []
    for batch in _batched(list(query_names), 45):
        try:
            value = client.get_json(
                api_url(
                    ZHWIKI_API,
                    {
                        "action": "query",
                        "titles": "|".join(batch),
                        "redirects": 1,
                        "prop": "pageimages|pageprops",
                        "piprop": "name|original",
                        "pilicense": "any",
                        "ppprop": "wikibase_item",
                        "format": "json",
                        "formatversion": 2,
                    },
                )
            )
        except Exception as error:
            errors.append(str(error))
            continue
        query = value.get("query") or {}
        mapping = {name: name for name in batch}
        for item in query.get("normalized") or []:
            mapping[str(item.get("from"))] = str(item.get("to") or item.get("from"))
        for item in query.get("redirects") or []:
            source = str(item.get("from") or "")
            target = str(item.get("to") or source)
            mapping = {
                requested: target if resolved == source else resolved
                for requested, resolved in mapping.items()
            }
        pages = {
            str(page.get("title") or ""): page
            for page in query.get("pages") or []
            if isinstance(page, dict)
        }
        for requested in batch:
            title = mapping.get(requested, requested)
            page = pages.get(title)
            if page is None or page.get("missing"):
                continue
            props = page.get("pageprops") or {}
            results[requested] = PageResult(
                requested=requested,
                page_title=title,
                page=page,
                entity_id=str(props.get("wikibase_item") or ""),
            )
    return results, errors


def _query_wikidata_entities(
    client: HttpClient, entity_ids: Sequence[str]
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    entities: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for batch in _batched(list(dict.fromkeys(entity_ids)), 45):
        try:
            value = client.get_json(
                api_url(
                    WIKIDATA_API,
                    {
                        "action": "wbgetentities",
                        "ids": "|".join(batch),
                        "props": "claims|labels|descriptions|sitelinks",
                        "languages": "zh|en",
                        "sitefilter": "zhwiki|enwiki",
                        "format": "json",
                    },
                )
            )
        except Exception as error:
            errors.append(str(error))
            continue
        for entity_id, entity in (value.get("entities") or {}).items():
            if isinstance(entity, dict):
                entities[str(entity_id)] = entity
    return entities, errors


def _claim_values(entity: Mapping[str, Any], property_id: str) -> list[Any]:
    claims = entity.get("claims") or {}
    values: list[Any] = []
    for claim in claims.get(property_id, []) if isinstance(claims, dict) else []:
        mainsnak = claim.get("mainsnak") if isinstance(claim, dict) else None
        datavalue = mainsnak.get("datavalue") if isinstance(mainsnak, dict) else None
        if isinstance(datavalue, dict) and "value" in datavalue:
            values.append(datavalue["value"])
    return values


def _entity_description(entity: Mapping[str, Any]) -> str:
    descriptions = entity.get("descriptions") or {}
    return " ".join(
        str(value.get("value") or "")
        for value in descriptions.values()
        if isinstance(value, dict)
    ).lower()


def _historical_entity(entity: Mapping[str, Any] | None) -> bool:
    if entity is None:
        return True
    description = _entity_description(entity)
    if not description:
        return True
    return any(term in description for term in HISTORICAL_TERMS)


def _record_manifest_path(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _download_candidate(
    *,
    role: RoleSpec,
    candidate: Any,
    client: HttpClient,
    output_dir: Path,
) -> dict[str, Any] | None:
    for image_url in candidate_download_urls(candidate):
        try:
            payload, content_type = client.get_bytes(
                image_url,
                referer=candidate.description_url,
                accept="image/avif,image/webp,image/png,image/jpeg,*/*;q=0.8",
            )
            mime, _, _ = inspect_image_payload(payload, content_type)
        except Exception:
            continue
        extension = IMAGE_MIME_EXTENSIONS.get(mime, ".jpg")
        destination = output_dir / f"{role.key}_reference{extension}"
        try:
            info = write_reference_bytes(
                destination, payload, content_type=content_type
            )
        except Exception:
            continue
        return {
            "key": role.key,
            "display_name": role.display_name,
            "aliases": list(role.aliases),
            "first_episode": role.first_episode,
            "stages": list(role.stages),
            "local_file": _record_manifest_path(destination),
            **candidate.as_manifest(),
            **info,
            "match_scope": "identity",
            "confidence": "A-wikimedia",
        }
    return None


def collect_preferred_references(
    *,
    bible_paths: Sequence[Path] = DEFAULT_BIBLES,
    output_dir: Path = OUTPUT_DIR,
    manifest_path: Path = MANIFEST_PATH,
    proxy: str | None = None,
    workers: int = 6,
    existing_only: bool = False,
    only: Sequence[str] = (),
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    roles = load_role_catalog(bible_paths)
    if only:
        allowed = set(only)
        roles = [role for role in roles if role.key in allowed]
    client = HttpClient(proxy=proxy, timeout=15, retries=3, min_interval=0.35)
    query_names = list(
        dict.fromkeys(name for role in roles for name in _role_query_names(role))
    )
    page_results, page_errors = _query_wikipedia_pages(client, query_names)
    entity_ids = [
        page.entity_id for page in page_results.values() if page.entity_id
    ]
    entities, wikidata_errors = _query_wikidata_entities(client, entity_ids)
    title_roles: dict[str, set[str]] = {}
    title_source_kind: dict[str, str] = {}
    for role in roles:
        pages = [
            page_results[name]
            for name in _role_query_names(role)
            if name in page_results
        ]
        if not pages:
            continue
        page = next(
            (
                item
                for item in pages
                if _historical_entity(entities.get(item.entity_id))
            ),
            pages[0],
        )
        pageimage = str(page.page.get("pageimage") or "")
        if pageimage:
            title = f"File:{pageimage}"
            title_roles.setdefault(title, set()).add(role.key)
            title_source_kind[title] = "zhwiki-page-image"
        entity = entities.get(page.entity_id)
        if entity:
            for filename in _claim_values(entity, "P18"):
                if isinstance(filename, str):
                    title = f"File:{filename}"
                    title_roles.setdefault(title, set()).add(role.key)
                    title_source_kind[title] = "wikidata-p18"
    candidates_by_key: dict[str, list[Any]] = {}
    all_titles = list(title_roles)
    for start in range(0, len(all_titles), 40):
        batch = all_titles[start : start + 40]
        pageimage_titles = [
            title
            for title in batch
            if title_source_kind.get(title) == "zhwiki-page-image"
        ]
        p18_titles = [
            title
            for title in batch
            if title_source_kind.get(title) == "wikidata-p18"
        ]
        for source_kind, titles in (
            ("zhwiki-page-image", pageimage_titles),
            ("wikidata-p18", p18_titles),
        ):
            if not titles:
                continue
            try:
                candidates = commons_image_candidates(
                    client, titles, source_kind=source_kind
                )
            except Exception as error:
                page_errors.append(str(error))
                continue
            for candidate in candidates:
                original_title = next(
                    (
                        title
                        for title in titles
                        if candidate.title == title
                        or candidate.title.endswith(title.removeprefix("File:"))
                    ),
                    "",
                )
                for key in title_roles.get(original_title, set()):
                    candidates_by_key.setdefault(key, []).append(candidate)
    results: list[dict[str, Any]] = []
    role_by_key = {role.key: role for role in roles}
    if existing_only:
        for key, candidates in candidates_by_key.items():
            local_files = sorted(output_dir.glob(f"{key}_reference.*"))
            if not local_files or not candidates:
                continue
            path = local_files[0]
            try:
                payload = path.read_bytes()
                mime, width, height = inspect_image_payload(payload)
            except Exception:
                continue
            candidate = candidates[0]
            role = role_by_key[key]
            results.append(
                {
                    "key": role.key,
                    "display_name": role.display_name,
                    "aliases": list(role.aliases),
                    "first_episode": role.first_episode,
                    "stages": list(role.stages),
                    "local_file": _record_manifest_path(path),
                    **candidate.as_manifest(),
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "mime": mime,
                    "width": width,
                    "height": height,
                    "match_scope": "identity",
                    "confidence": "A-wikimedia",
                }
            )
        results.sort(key=lambda item: (item["first_episode"], item["key"]))
        manifest = {
            "schema_version": 1,
            "source": "Wikidata P18 and zh.wikipedia page images via Wikimedia Commons",
            "roles": results,
            "errors": page_errors + wikidata_errors,
        }
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return {
            "roles_checked": len(roles),
            "preferred_references": len(results),
            "manifest": str(manifest_path),
            "errors": len(manifest["errors"]),
        }
    prior_results: list[dict[str, Any]] = []
    if manifest_path.is_file():
        try:
            prior = json.loads(manifest_path.read_text(encoding="utf-8"))
            prior_results = [
                record
                for record in prior.get("roles", [])
                if isinstance(record, dict) and record.get("key")
            ]
        except (OSError, json.JSONDecodeError):
            prior_results = []

    def run(key: str) -> dict[str, Any] | None:
        candidates = candidates_by_key.get(key, [])
        if not candidates:
            return None
        thread_client = HttpClient(
            proxy=proxy, timeout=10, retries=2, min_interval=0.1
        )
        for candidate in candidates[:2]:
            record = _download_candidate(
                role=role_by_key[key],
                candidate=candidate,
                client=thread_client,
                output_dir=output_dir,
            )
            if record:
                if any(
                    term in candidate.title.lower()
                    for term in EXPLICIT_PORTRAIT_TERMS
                ):
                    record["portrait_title_evidence"] = True
                return record
        return None

    if workers <= 1:
        for completed, key in enumerate(candidates_by_key, 1):
            try:
                record = run(key)
            except Exception as error:
                page_errors.append(f"{key}: {error}")
                record = None
            if record:
                results.append(record)
            if completed % 5 == 0 or completed == len(candidates_by_key):
                print(
                    f"[{completed}/{len(candidates_by_key)}] preferred references",
                    file=sys.stderr,
                    flush=True,
                )
    else:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=max(1, workers)
        ) as pool:
            futures = {pool.submit(run, key): key for key in candidates_by_key}
            completed = 0
            for future in concurrent.futures.as_completed(futures):
                key = futures[future]
                try:
                    record = future.result()
                except Exception as error:
                    page_errors.append(f"{key}: {error}")
                    record = None
                if record:
                    results.append(record)
                completed += 1
                if completed % 10 == 0 or completed == len(futures):
                    print(
                        f"[{completed}/{len(futures)}] preferred references",
                        file=sys.stderr,
                        flush=True,
                    )
    results.sort(key=lambda item: (item["first_episode"], item["key"]))
    merged_results = {
        str(record["key"]): record for record in prior_results
    }
    merged_results.update({str(record["key"]): record for record in results})
    results = sorted(
        merged_results.values(),
        key=lambda item: (item.get("first_episode", 10**9), item["key"]),
    )
    manifest = {
        "schema_version": 1,
        "source": "Wikidata P18 and zh.wikipedia page images via Wikimedia Commons",
        "roles": results,
        "errors": page_errors + wikidata_errors,
    }
    temporary = manifest_path.with_name(f".{manifest_path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, manifest_path)
    return {
        "roles_checked": len(roles),
        "preferred_references": len(results),
        "manifest": str(manifest_path),
        "errors": len(manifest["errors"]),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Collect preferred Wikimedia/Wikidata character portraits."
    )
    parser.add_argument("--bible", action="append", type=Path, dest="bibles")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--proxy", default=os.environ.get("MING_REFERENCE_PROXY", ""))
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--existing-only", action="store_true")
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args(argv)
    report = collect_preferred_references(
        bible_paths=tuple(args.bibles or DEFAULT_BIBLES),
        output_dir=args.output_dir.resolve(),
        manifest_path=args.manifest.resolve(),
        proxy=args.proxy or None,
        workers=args.workers,
        existing_only=args.existing_only,
        only=args.only,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
