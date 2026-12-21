import { readdir, readFile } from "node:fs/promises";
import { resolve, extname } from "node:path";
import { fileURLToPath } from "node:url";
import { parseDocument } from "yaml";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const ignoredDirectories = new Set([
  ".git",
  "node_modules",
  "dist",
  "build",
  "coverage",
]);
const yamlFiles = [];

async function findYamlFiles(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    if (entry.isDirectory() && ignoredDirectories.has(entry.name)) continue;

    const path = resolve(directory, entry.name);
    if (entry.isDirectory()) {
      await findYamlFiles(path);
    } else if (entry.isFile() && [".yaml", ".yml"].includes(extname(entry.name))) {
      yamlFiles.push(path);
    }
  }
}

await findYamlFiles(root);

let invalidFiles = 0;
for (const path of yamlFiles) {
  const document = parseDocument(await readFile(path, "utf8"), {
    prettyErrors: true,
    uniqueKeys: true,
  });
  if (document.errors.length) {
    invalidFiles += 1;
    for (const error of document.errors) {
      console.error(`${path}: ${error.message}`);
    }
  }
}

if (invalidFiles) {
  console.error(`YAML validation failed for ${invalidFiles} of ${yamlFiles.length} files.`);
  process.exitCode = 1;
} else {
  console.log(`Validated ${yamlFiles.length} YAML files.`);
}
