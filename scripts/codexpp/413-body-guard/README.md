# 413 Image Body Guard

Codex++ gateway middleware that de-inlines base64 images before a request is
forwarded to the configured model provider.

## Behavior

- Scans OpenAI Responses request bodies for `input_image` and `image_url`
  content.
- Supports `data:image/...;base64,...` and Codex's
  `[image omitted]<base64>` representation.
- Decodes each image into a stable cache directory.
- Names files by SHA-256 so repeated images share one cached file.
- Replaces the inline image with an `input_text` item containing the absolute
  path, MIME type, SHA-256, and byte count.
- Leaves ordinary HTTP/HTTPS image URLs unchanged.
- Keeps the original inline item if decoding or caching fails, so image data is
  never silently removed.
- Appends metadata-only request records to `audit.jsonl`; image bytes and
  base64 data are never written to the audit.

The provider no longer receives large image payloads. Visual inspection remains
possible through Codex's local file tools and project metadata scripts.

## Paths

Default runtime data:

```text
%APPDATA%\Codex++\extension-data\413-body-guard\images
%APPDATA%\Codex++\extension-data\413-body-guard\audit.jsonl
```

## Install

From the project root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_codexpp_413_guard.ps1
```

Reload Codex++ user scripts or restart Codex++ after installation.

## Test

```powershell
node --test .\tests\test_codexpp_413_guard.mjs
```
