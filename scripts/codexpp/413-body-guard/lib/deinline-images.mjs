import { createHash } from "node:crypto";
import {
  mkdirSync,
  renameSync,
  writeFileSync,
} from "node:fs";
import { join } from "node:path";

const IMAGE_OMITTED_PREFIX = "[image omitted]";
const MIME_EXTENSIONS = new Map([
  ["image/png", ".png"],
  ["image/jpeg", ".jpg"],
  ["image/jpg", ".jpg"],
  ["image/webp", ".webp"],
  ["image/gif", ".gif"],
  ["image/bmp", ".bmp"],
  ["image/tiff", ".tiff"],
]);

function parseInlineImage(value) {
  if (typeof value !== "string") return null;

  const dataUrl = /^data:(image\/[a-z0-9.+-]+);base64,(.+)$/is.exec(value);
  if (dataUrl) {
    return { mime: dataUrl[1].toLowerCase(), encoded: dataUrl[2] };
  }

  if (value.startsWith(IMAGE_OMITTED_PREFIX)) {
    const encoded = value.slice(IMAGE_OMITTED_PREFIX.length).trim();
    if (encoded) return { mime: "image/png", encoded };
  }

  return null;
}

function imageUrlOf(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  if (value.type !== "input_image" && value.type !== "image_url") return null;
  if (typeof value.image_url === "string") return value.image_url;
  if (typeof value.image_url?.url === "string") return value.image_url.url;
  return null;
}

function extensionForMime(mime) {
  return MIME_EXTENSIONS.get(mime) ?? ".bin";
}

function writeCachedImage(cacheDir, bytes, mime) {
  mkdirSync(cacheDir, { recursive: true });
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  const target = join(cacheDir, `${sha256}${extensionForMime(mime)}`);
  const temporary = `${target}.${process.pid}.${Date.now()}.tmp`;
  writeFileSync(temporary, bytes);
  renameSync(temporary, target);
  return { path: target, sha256 };
}

function replacementText({ path, sha256, mime, bytes }) {
  return [
    "[image de-inlined]",
    `path=${path}`,
    `mime=${mime}`,
    `sha256=${sha256}`,
    `bytes=${bytes}`,
    "Inspect this local file with file-aware tools when visual content is required.",
  ].join("\n");
}

export function deinlineResponseImages(body, { cacheDir } = {}) {
  if (!cacheDir) throw new Error("cacheDir is required");

  const state = { changed: false, imagesDeinlined: 0, errors: [] };

  function transform(value) {
    if (Array.isArray(value)) return value.map(transform);
    if (!value || typeof value !== "object") return value;

    const imageUrl = imageUrlOf(value);
    const parsed = parseInlineImage(imageUrl);
    if (parsed) {
      try {
        const bytes = Buffer.from(parsed.encoded, "base64");
        const cached = writeCachedImage(cacheDir, bytes, parsed.mime);
        state.changed = true;
        state.imagesDeinlined += 1;
        return {
          type: "input_text",
          text: replacementText({
            ...cached,
            mime: parsed.mime,
            bytes: bytes.length,
          }),
        };
      } catch (error) {
        state.errors.push(String(error?.message ?? error));
        return value;
      }
    }

    return Object.fromEntries(
      Object.entries(value).map(([key, child]) => [key, transform(child)]),
    );
  }

  const transformed = transform(structuredClone(body));
  return { ...state, body: transformed };
}
