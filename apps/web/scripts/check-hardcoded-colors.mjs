import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";
import { join, relative } from "node:path";
import process from "node:process";
import console from "node:console";

const root = fileURLToPath(new URL("../src/", import.meta.url));
const color = /#[\da-f]{3,8}\b|\b(?:rgb|rgba|hsl|hsla|oklch|lab|lch)\s*\(|(?:color|background|border(?:-color)?)\s*:\s*(?:white|black)\b/gi;
// The theme and the mascot illustration are the only places that may name colours.
const COLOUR_FILES = new Set(["styles.css", join("components", "Mascot.tsx")]);
const failures = [];
function scan(directory) {
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) scan(path);
    else if (/\.(?:css|tsx|ts)$/.test(entry.name) && !COLOUR_FILES.has(relative(root, path))) {
      const source = readFileSync(path, "utf8");
      for (const match of source.matchAll(color)) failures.push(`${relative(root, path)}:${source.slice(0, match.index).split("\n").length}`);
    }
  }
}
scan(root);
if (failures.length) {
  console.error(`Màu cứng ngoài styles.css và Mascot.tsx: ${failures.join(", ")}`);
  process.exitCode = 1;
} else console.log("Không tìm thấy màu cứng ngoài styles.css và Mascot.tsx.");
