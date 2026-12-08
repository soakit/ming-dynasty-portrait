# 2026-12-07 Local Model Transport Incident

## Symptoms

- `unexpected status 413 Payload Too Large`
- Endpoint: `http://127.0.0.1:57321/v1/responses`
- Upstream: supplier gateway, model `deepseek-flash`, Chat Completions
- Later child-session failure:
  `The reasoning_content in the thinking mode must be passed back to the API`
  with HTTP 400

## Classification

Both failures are local-model transport failures:

- The 413 is nginx rejecting the local proxy request before project tools run.
- The 400 is an upstream reasoning-field protocol incompatibility.
- Neither failure originates in the image-generation API.

## Evidence

The metadata-only preflight audit reported:

- 20 of 20 recent sessions classified as `critical`.
- One contaminated session contained 16 inline images and about 22.5 MB of
  inline image payload.
- Local proxy 413 entries were present in the affected histories.
- The scanner emitted no image bytes, base64, data URLs, or message text.

Report:

`tmp/413-session-audit.json`

## Containment

- No screenshots, previews, base64 payloads, or data URLs were added to the
  contaminated main thread during this production run.
- Image generation used the project API and wrote output directly to disk.
- Review used filenames, dimensions, hashes, YuNet/SFace metrics, style metrics,
  and textual reports.
- The failing request was not replayed with the same oversized history.

## Recovery

- Continue work from workspace manifests, reports, and diffs.
- Start a clean thread for any task that requires visual image inspection.
- If a clean thread still returns 413 before any image is added, inspect or
  restart the local Codex++ helper/gateway rather than retrying the request.
- If `deepseek-flash` returns the reasoning-field HTTP 400, classify it as a
  provider protocol issue; switch the helper model or fix the helper protocol
  serializer before relying on child-session execution.
