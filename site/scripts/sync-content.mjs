// Generates the site's pages from the files the project already keeps, so nothing is written twice:
//   README.md sections  -> getting-started, architecture, security
//   docs/journal/mN/*   -> journal/mN-NN-slug   (ordered by milestone and step)
//   docs/adr/*          -> decisions/NNNN-slug
// Links are rewritten: .md files that became pages -> site routes; docs/img -> /img; anything else in the
// repository -> GitHub. Generated files are git-ignored: the source of truth stays in docs/ and README.md.
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, posix, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const SITE = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(SITE, "..");
const OUT = join(SITE, "src/content/docs");
const BASE = "/secure-agentic-supply-chain";
const GITHUB = "https://github.com/oseiasdfarias/secure-agentic-supply-chain";

/** repo-relative source path -> { out, route, title, order, body } */
const pages = new Map();

const rel = (p) => relative(ROOT, p).split("\\").join("/");

function titleAndBody(text) {
  const lines = text.split("\n");
  const i = lines.findIndex((l) => l.startsWith("# "));
  if (i < 0) return { title: "Untitled", body: text };
  return { title: lines[i].slice(2).trim(), body: lines.slice(i + 1).join("\n").replace(/^\s+/, "") };
}

function readmeSection(readme, heading) {
  const start = readme.indexOf(`\n## ${heading}\n`);
  if (start < 0) throw new Error(`README section not found: ${heading}`);
  const rest = readme.slice(start + heading.length + 5);
  const end = rest.search(/\n## /);
  return end < 0 ? rest : rest.slice(0, end);
}

// --- collect pages --------------------------------------------------------------------------------------
const readme = readFileSync(join(ROOT, "README.md"), "utf8");
for (const [slug, heading, title, order] of [
  ["getting-started", "Getting started", "Getting started", 2],
  ["architecture", "Architecture", "Architecture", 3],
  ["security", "Security by design", "Security by design", 4],
]) {
  pages.set(`README.md#${slug}`, {
    source: "README.md",
    out: `${slug}.md`,
    route: `/${slug}/`,
    title,
    order,
    body: readmeSection(readme, heading),
  });
}

const journal = join(ROOT, "docs/journal");
for (const milestone of readdirSync(journal).filter((d) => /^m\d+$/.test(d)).sort()) {
  for (const file of readdirSync(join(journal, milestone)).filter((f) => /^\d+-.*\.md$/.test(f)).sort()) {
    const src = join(journal, milestone, file);
    const slug = `${milestone}-${file.replace(/\.md$/, "")}`;
    const { title, body } = titleAndBody(readFileSync(src, "utf8"));
    const order = Number(milestone.slice(1)) * 100 + Number(file.split("-")[0]);
    pages.set(rel(src), { source: rel(src), out: `journal/${slug}.md`, route: `/journal/${slug}/`, title, order, body });
  }
}
pages.set("docs/journal/README.md", {
  source: "docs/journal/README.md",
  out: "journal/index.md",
  route: "/journal/",
  title: "Implementation journal",
  order: 0,
  body: titleAndBody(readFileSync(join(journal, "README.md"), "utf8")).body,
});

const adr = join(ROOT, "docs/adr");
for (const file of readdirSync(adr).filter((f) => /^\d{4}-.*\.md$/.test(f)).sort()) {
  const src = join(adr, file);
  const { title, body } = titleAndBody(readFileSync(src, "utf8"));
  const slug = file.replace(/\.md$/, "");
  pages.set(rel(src), { source: rel(src), out: `decisions/${slug}.md`, route: `/decisions/${slug}/`, title, order: Number(file.slice(0, 4)), body });
}

// --- link rewriting -------------------------------------------------------------------------------------
function rewriteTarget(target, fromSource) {
  if (/^(https?:|mailto:|#)/.test(target)) return target;
  const [path, anchor = ""] = target.split("#");
  const hash = anchor ? `#${anchor}` : "";
  const repoPath = posix.normalize(posix.join(posix.dirname(fromSource), path)).replace(/^\.\//, "");
  if (repoPath === "README.md") return `${BASE}/${hash}`;
  const page = pages.get(repoPath);
  if (page) return `${BASE}${page.route}${hash}`;
  if (repoPath.startsWith("docs/img/")) return `${BASE}/img/${repoPath.slice("docs/img/".length)}`;
  if (repoPath.startsWith("docs/brand/")) return `${GITHUB}/blob/develop/${repoPath}`;
  const full = join(ROOT, repoPath);
  const kind = existsSync(full) && statSync(full).isDirectory() ? "tree" : "blob";
  return `${GITHUB}/${kind}/develop/${repoPath}${hash}`;
}

const HTML_TAGS = "a|p|img|sub|sup|code|br|div|span|details|summary|picture|source|table|thead|tbody|tr|td|th|em|strong|kbd|b|i|ul|ol|li";
const STRAY_ANGLE = new RegExp(`<(?!/?(?:${HTML_TAGS})\\b|!--)`, "g");

function transformText(text, fromSource) {
  return text
    .replace(/(!?\[[^\]]*\]\()([^)\s]+)(\))/g, (_, a, t, b) => a + rewriteTarget(t, fromSource) + b)
    .replace(/\b(src|href|srcset)="([^"]+)"/g, (_, attr, t) => `${attr}="${rewriteTarget(t, fromSource)}"`)
    .replace(STRAY_ANGLE, "&lt;") // <PERSON_1>, <document …> in prose would otherwise be parsed as HTML
    .replace(/\{/g, "&#123;");
}

// fenced code blocks and inline code are left exactly as written
function transform(body, fromSource) {
  return body
    .split(/(```[\s\S]*?```)/g)
    .map((part, i) => (i % 2 ? part : part.split(/(`[^`\n]+`)/g).map((p, j) => (j % 2 ? p : transformText(p, fromSource))).join("")))
    .join("");
}

// --- write ----------------------------------------------------------------------------------------------
for (const dir of ["journal", "decisions"]) rmSync(join(OUT, dir), { recursive: true, force: true });
for (const page of pages.values()) {
  const file = join(OUT, page.out);
  mkdirSync(dirname(file), { recursive: true });
  const front = `---\ntitle: ${JSON.stringify(page.title)}\nsidebar:\n  order: ${page.order}\neditUrl: ${GITHUB}/edit/develop/${page.source}\n---\n\n`;
  writeFileSync(file, front + transform(page.body, page.source));
}

mkdirSync(join(SITE, "public/img"), { recursive: true });
for (const f of readdirSync(join(ROOT, "docs/img"))) copyFileSync(join(ROOT, "docs/img", f), join(SITE, "public/img", f));
mkdirSync(join(SITE, "src/assets"), { recursive: true });
for (const f of ["logo-light.svg", "logo-dark.svg"]) copyFileSync(join(ROOT, "docs/brand", f), join(SITE, "src/assets", f));
copyFileSync(join(ROOT, "docs/brand/mark.svg"), join(SITE, "public/favicon.svg"));

console.log(`synced ${pages.size} pages`);
