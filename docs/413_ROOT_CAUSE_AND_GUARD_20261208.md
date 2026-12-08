# 2026-12-08 HTTP 413 Root Cause And Guard

## Symptom

Codex Desktop repeatedly failed with:

```text
unexpected status 413 Payload Too Large
```

The visible request URL was:

```text
http://127.0.0.1:57321/v1/responses
```

## Evidence

- Codex++ version: `2.9.0`
- Active model: `deepseek-flash`
- Active relay: `供应商`
- Upstream base URL: `https://coding.77ircloud.com`
- Upstream protocol: Chat Completions
- Local `helperMaxRequestBodyMib`: `128`
- Failed session:
  `01a25123-03eb-7531-9442-b256371bc265`
- Session size: about `28 MB`
- Inline images in the failed session: `14`
- Recorded request status: five consecutive upstream `413` failures in the
  same turn
- Upstream error body identifies `nginx/1.22.1`

The request reached the local Codex++ helper and was rewritten from Responses
to Chat Completions. It was then rejected by the supplier's nginx before the
provider model ran.

This is not a project image-generation failure, and raising
`helperMaxRequestBodyMib` cannot solve it because the local limit is already
larger than the payload.

## Root Cause

The Responses request history contained inline base64 image data. Replaying
the same conversation resent those image bytes on every model turn. The
serialized upstream request exceeded the supplier gateway's nginx request-body
limit, so every retry of the same context failed in roughly half a second.

Token-based automatic compaction does not reliably prevent this. The failed
context was estimated far below the configured 1,048,576-token model window,
while the image bytes alone exceeded the HTTP body limit.

## Fix

The installed Codex++ gateway extension is:

```text
scripts/codexpp/413-body-guard
```

It runs before the request is forwarded upstream and:

1. Finds inline images in OpenAI Responses content.
2. Decodes base64 data without logging or printing it.
3. Stores each image once under:
   `%APPDATA%\Codex++\extension-data\413-body-guard\images`
4. Names files by SHA-256.
5. Replaces the inline item with an `input_text` reference containing:
   - absolute local path
   - MIME type
   - SHA-256
   - byte count
6. Leaves HTTP/HTTPS image URLs unchanged.
7. Preserves the original item if decoding or disk writing fails.
8. Appends metadata-only records to:
   `%APPDATA%\Codex++\extension-data\413-body-guard\audit.jsonl`

Images are de-inlined, not removed. Codex can access them afterward through
local file and image tools.

## Install

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_codexpp_413_guard.ps1
```

Reload Codex++ user scripts or restart Codex++ after installation.

## Verify

```powershell
node --test .\tests\test_codexpp_413_guard.mjs
```

After a model request, inspect only metadata:

```powershell
Get-Content "$env:APPDATA\Codex++\extension-data\413-body-guard\audit.jsonl" -Tail 5
```

Expected fields include `bodyBytesBefore`, `bodyBytesAfter`,
`imagesDeinlined`, `changed`, and `errors`. Audit records contain no image
bytes or base64 text.

## Recover A Previously Contaminated Thread

The extension cannot repair model history that has already been submitted to a
provider. If the same thread still fails before the extension is active:

1. Stop retrying.
2. Continue from manifests, reports, assets, and state files in the workspace.
3. Start a clean thread when visual review is required.
4. Use `prevent-codex-413` metadata-only checks instead of adding screenshots.
