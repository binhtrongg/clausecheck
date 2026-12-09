import { readFileSync } from "node:fs";
import { URL } from "node:url";
import console from "node:console";
import process from "node:process";

const css = readFileSync(new URL("../src/design-tokens.css", import.meta.url), "utf8");
const pairs = ["background", "card", "popover", "primary", "secondary", "muted", "accent", "destructive", "citation", "step-running", "step-done", "success", "warning", "user-bubble", "assistant-surface"];
const parse = (block) => Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]));
const light = parse(css.match(/:root\s*\{([^}]*)\}/s)[1]);
const dark = { ...light, ...parse(css.match(/\.dark\s*\{([^}]*)\}/s)[1]) };
function luminance(hex) {
  const channels = hex.match(/[0-9a-f]{2}/gi).map((c) => parseInt(c, 16) / 255).map((c) => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}
function ratio(a, b) {
  const values = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (values[0] + 0.05) / (values[1] + 0.05);
}
let failed = false;
console.log("| Token | Sáng | Tối |\n| --- | ---: | ---: |");
for (const name of pairs) {
  const fg = name === "background" ? "foreground" : `${name}-foreground`;
  const values = [light, dark].map((theme) => ratio(theme[name], theme[fg]));
  if (values.some((value) => value < 4.5)) failed = true;
  console.log(`| ${name} | ${values[0].toFixed(2)}:1 | ${values[1].toFixed(2)}:1 |`);
}
for (const name of ["border-strong", "input", "ring", "mascot-accent"]) {
  const values = [light, dark].map((theme) => ratio(theme[name], theme.background));
  if (values.some((value) => value < 3)) failed = true;
  console.log(`| ${name} / background (UI) | ${values[0].toFixed(2)}:1 | ${values[1].toFixed(2)}:1 |`);
}
for (const [name, surface] of [["border-strong", "card"], ["input", "card"], ["primary", "step-running"]]) {
  const values = [light, dark].map((theme) => ratio(theme[name], theme[surface]));
  if (values.some((value) => value < 3)) failed = true;
  console.log(`| ${name} / ${surface} (UI) | ${values[0].toFixed(2)}:1 | ${values[1].toFixed(2)}:1 |`);
}
if (failed) process.exitCode = 1;
