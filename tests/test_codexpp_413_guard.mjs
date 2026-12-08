import assert from "node:assert/strict";
import {
  mkdtempSync,
  readFileSync,
  readdirSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { deinlineResponseImages } from "../scripts/codexpp/413-body-guard/lib/deinline-images.mjs";
import { createGatewayRequestHandler } from "../scripts/codexpp/413-body-guard/gateway/request.mjs";

function temporaryDirectory() {
  return mkdtempSync(join(tmpdir(), "codexpp-413-guard-"));
}

test("de-inlines a data URL image without mutating the original request", () => {
  const cacheDir = temporaryDirectory();
  const bytes = Buffer.from("guard-image-bytes");
  const body = {
    input: [
      {
        type: "message",
        role: "user",
        content: [
          { type: "input_text", text: "Inspect this image." },
          {
            type: "input_image",
            image_url: `data:image/png;base64,${bytes.toString("base64")}`,
          },
        ],
      },
    ],
  };
  const original = structuredClone(body);

  try {
    const result = deinlineResponseImages(body, { cacheDir });
    const replacement = result.body.input[0].content[1];

    assert.equal(result.changed, true);
    assert.equal(result.imagesDeinlined, 1);
    assert.deepEqual(body, original);
    assert.equal(replacement.type, "input_text");
    assert.match(replacement.text, /\[image de-inlined\]/);
    assert.match(replacement.text, /sha256=[a-f0-9]{64}/);

    const pathMatch = replacement.text.match(/path=([^\n]+)/);
    assert.ok(pathMatch, "replacement should include the cached image path");
    assert.deepEqual(readFileSync(pathMatch[1]), bytes);
  } finally {
    rmSync(cacheDir, { recursive: true, force: true });
  }
});

test("deduplicates repeated inline images by content hash", () => {
  const cacheDir = temporaryDirectory();
  const bytes = Buffer.from("duplicate-image-bytes");
  const dataUrl = `[image omitted]${bytes.toString("base64")}`;
  const body = {
    input: [
      {
        type: "message",
        role: "user",
        content: [
          { type: "input_image", image_url: dataUrl },
          { type: "input_image", image_url: dataUrl },
        ],
      },
    ],
  };

  try {
    const result = deinlineResponseImages(body, { cacheDir });
    const firstPath = result.body.input[0].content[0].text.match(/path=([^\n]+)/)[1];
    const secondPath = result.body.input[0].content[1].text.match(/path=([^\n]+)/)[1];

    assert.equal(result.imagesDeinlined, 2);
    assert.equal(firstPath, secondPath);
    assert.deepEqual(readdirSync(cacheDir), [firstPath.split(/[\\/]/).at(-1)]);
  } finally {
    rmSync(cacheDir, { recursive: true, force: true });
  }
});

test("keeps the original image when the cache cannot be written", () => {
  const root = temporaryDirectory();
  const cacheDir = join(root, "not-a-directory");
  writeFileSync(cacheDir, "occupied");
  const body = {
    input: [
      {
        type: "message",
        role: "user",
        content: [
          {
            type: "input_image",
            image_url: `[image omitted]${Buffer.from("kept-image").toString("base64")}`,
          },
        ],
      },
    ],
  };

  try {
    const result = deinlineResponseImages(body, { cacheDir });

    assert.equal(result.changed, false);
    assert.equal(result.imagesDeinlined, 0);
    assert.equal(result.errors.length, 1);
    assert.deepEqual(result.body, body);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("leaves remote image URLs inline", () => {
  const cacheDir = temporaryDirectory();
  const body = {
    input: [
      {
        type: "message",
        role: "user",
        content: [
          {
            type: "input_image",
            image_url: "https://example.com/reference.png",
          },
        ],
      },
    ],
  };

  try {
    const result = deinlineResponseImages(body, { cacheDir });

    assert.equal(result.changed, false);
    assert.equal(result.imagesDeinlined, 0);
    assert.deepEqual(result.body, body);
  } finally {
    rmSync(cacheDir, { recursive: true, force: true });
  }
});

test("preserves the MIME type when caching a standard data URL", () => {
  const cacheDir = temporaryDirectory();
  const bytes = Buffer.from("jpeg-image");
  const body = {
    input: [
      {
        type: "input_image",
        image_url: `data:image/jpeg;base64,${bytes.toString("base64")}`,
      },
    ],
  };

  try {
    const result = deinlineResponseImages(body, { cacheDir });
    const replacement = result.body.input[0];

    assert.equal(result.imagesDeinlined, 1);
    assert.match(replacement.text, /mime=image\/jpeg/);
    assert.match(replacement.text, /path=([^\n]+\.jpg)/);
  } finally {
    rmSync(cacheDir, { recursive: true, force: true });
  }
});

test("gateway handler returns the rewritten body and records metadata only", async () => {
  const root = temporaryDirectory();
  const cacheDir = join(root, "images");
  const auditFile = join(root, "audit.jsonl");
  const handler = createGatewayRequestHandler({
    cacheDir,
    auditFile,
    now: () => new Date("2026-12-08T05:00:00.000Z"),
  });
  const imageBytes = Buffer.alloc(4096, 7);
  const body = {
    input: [
      {
        type: "message",
        role: "user",
        content: [
          {
            type: "input_image",
            image_url: `[image omitted]${imageBytes.toString("base64")}`,
          },
        ],
      },
    ],
  };

  try {
    const rewritten = await handler(body, { path: "/responses" });
    const audit = JSON.parse(readFileSync(auditFile, "utf8").trim());

    assert.ok(rewritten);
    assert.equal(rewritten.input[0].content[0].type, "input_text");
    assert.equal(audit.timestamp, "2026-12-08T05:00:00.000Z");
    assert.equal(audit.path, "/responses");
    assert.equal(audit.imagesDeinlined, 1);
    assert.equal(audit.changed, true);
    assert.ok(audit.bodyBytesAfter < audit.bodyBytesBefore);
    assert.doesNotMatch(readFileSync(auditFile, "utf8"), /data:image|base64/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
