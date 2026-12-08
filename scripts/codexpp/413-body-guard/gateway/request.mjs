import {
  appendFileSync,
  mkdirSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

import { deinlineResponseImages } from "../lib/deinline-images.mjs";

function defaultPaths() {
  const dataRoot =
    process.env.APPDATA || process.env.LOCALAPPDATA || tmpdir();
  const extensionData = join(
    dataRoot,
    "Codex++",
    "extension-data",
    "413-body-guard",
  );
  return {
    cacheDir: join(extensionData, "images"),
    auditFile: join(extensionData, "audit.jsonl"),
  };
}

export function createGatewayRequestHandler({
  cacheDir,
  auditFile,
  now = () => new Date(),
} = {}) {
  const defaults = defaultPaths();
  const resolvedCacheDir = cacheDir ?? defaults.cacheDir;
  const resolvedAuditFile = auditFile ?? defaults.auditFile;

  return async function requestDeinlineImages(body, context = {}) {
    const bodyBytesBefore = Buffer.byteLength(JSON.stringify(body));
    const result = deinlineResponseImages(body, {
      cacheDir: resolvedCacheDir,
    });
    const bodyBytesAfter = Buffer.byteLength(JSON.stringify(result.body));
    const audit = {
      timestamp: now().toISOString(),
      path: String(context.path ?? ""),
      bodyBytesBefore,
      bodyBytesAfter,
      changed: result.changed,
      imagesDeinlined: result.imagesDeinlined,
      errors: result.errors,
    };

    try {
      mkdirSync(dirname(resolvedAuditFile), { recursive: true });
      appendFileSync(resolvedAuditFile, `${JSON.stringify(audit)}\n`, "utf8");
    } catch {
      // Auditing must never block a model request.
    }

    return result.changed ? result.body : null;
  };
}

export default createGatewayRequestHandler();
