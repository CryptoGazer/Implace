// Compiles the Implace design tokens (docs/design/implace/tokens.json) into CSS:
// custom properties for every token and one class per text style (.heading, .body, .quote …).
// Run after the design system changes: `node scripts/implace-tokens.mjs`.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const source = resolve(here, "../../../docs/design/implace/tokens.json");
const target = resolve(here, "../src/app/implace-tokens.css");
const tokens = JSON.parse(readFileSync(source, "utf8"));

const colors = Object.fromEntries(
  tokens.color.tokens.map((t) => [t.name, typeof t.value === "string" ? t.value : t.value.light]),
);
// Canvas components read colours with getComputedStyle: resolve aliases ("{glass-2}") to values.
const resolveColor = (value, seen = new Set()) => {
  const alias = /^\{(.+)\}$/.exec(value);
  if (!alias || seen.has(alias[1])) return value;
  return resolveColor(colors[alias[1]], new Set([...seen, alias[1]]));
};

const lines = ["/* Implace — generated from docs/design/implace/tokens.json by scripts/implace-tokens.mjs */", ":root {"];
for (const [name, value] of Object.entries(colors)) lines.push(`  --${name}: ${resolveColor(value)};`);
for (const family of ["spacing", "radius", "opacity", "blur", "layout"]) {
  for (const t of tokens[family]?.tokens ?? []) lines.push(`  --${t.name}: ${t.value};`);
}
for (const [name, stack] of Object.entries(tokens.type.families)) lines.push(`  --font-${name}: ${stack};`);
lines.push("}", "");

const NUMBERS = new Set(["year-center", "clock-month", "day"]);
for (const group of tokens.type.groups) {
  for (const s of group.styles) {
    const family = s.family ?? group.family;
    const rules = [
      `font-family: var(--font-${family})`,
      `font-size: ${s.fontSize}`,
      `line-height: ${s.lineHeight}`,
      `font-weight: ${s.fontWeight}`,
    ];
    if (s.letterSpacing) rules.push(`letter-spacing: ${s.letterSpacing}`);
    if (s.fontStyle) rules.push(`font-style: ${s.fontStyle}`);
    if (NUMBERS.has(s.name)) rules.push("font-variant-numeric: tabular-nums");
    lines.push(`.${s.name} { ${rules.join("; ")}; }`);
  }
}
writeFileSync(target, lines.join("\n") + "\n");
console.log(`wrote ${target}`);
