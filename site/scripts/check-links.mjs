// Fails the build if any internal link or image in the built site points to a page or file that doesn't exist.
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";

const DIST = resolve("dist");
const BASE = "/secure-agentic-supply-chain";
const files = (dir) => readdirSync(dir).flatMap((f) => (statSync(join(dir, f)).isDirectory() ? files(join(dir, f)) : [join(dir, f)]));

const broken = [];
for (const file of files(DIST).filter((f) => f.endsWith(".html"))) {
  for (const [, url] of readFileSync(file, "utf8").matchAll(/(?:href|src)="([^"#?]+)/g)) {
    if (!url.startsWith(`${BASE}/`)) continue;
    const path = join(DIST, decodeURI(url.slice(BASE.length)));
    if (!existsSync(path) && !existsSync(join(path, "index.html"))) broken.push(`${file.slice(DIST.length)} -> ${url}`);
  }
}
if (broken.length) {
  console.error(`${broken.length} broken internal links:\n${[...new Set(broken)].join("\n")}`);
  process.exit(1);
}
console.log("internal links: all resolve");
