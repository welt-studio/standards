// Teste do `welt-eslint`: dividido em um processo por `tsconfig.json`, ele reprova o mesmo que um
// ESLint só no monorepo do fixture, inclusive o ciclo que atravessa os pacotes.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

import { createProject, EXPECTED, failedRules, gitInit, pathIn } from "./project.mjs";

const FORMATTER = fileURLToPath(new URL("json-lines.mjs", import.meta.url));

let bin;
let project;
let remove;

before(() => {
  let installed;
  ({ installed, project, remove } = createProject());
  const manifest = JSON.parse(readFileSync(join(installed, "package.json"), "utf8"));
  bin = join(installed, manifest.bin["welt-eslint"]);
});

after(() => remove());

/** O `welt-eslint` em `cwd`: a saída e os resultados de cada processo (uma linha de JSON cada). */
function run(args, cwd = project) {
  const { status, stderr, stdout } = spawnSync(
    process.execPath,
    [bin, `--format=${FORMATTER}`, ...args],
    {
      cwd,
      encoding: "utf8",
    },
  );
  const runs = stdout
    .split("\n")
    .filter((line) => line.startsWith("["))
    .map((line) => JSON.parse(line));
  return { runs, status, stderr };
}

const linted = (results) => results.map((result) => pathIn(project, result));

/** O que `EXPECTED` traz de `folder`. */
const expectedIn = (folder) =>
  Object.fromEntries(Object.entries(EXPECTED).filter(([file]) => file.startsWith(`${folder}/`)));

test("um processo por tsconfig reprova o mesmo que um ESLint só", () => {
  const { runs, status, stderr } = run([]);
  assert.equal(status, 1, stderr);
  assert.deepEqual(failedRules(runs.flat(), project), EXPECTED);
  // O que está fora dos pacotes, e cada um dos três pacotes; nenhum arquivo em dois processos.
  const folders = runs.map((results) => [
    ...new Set(
      linted(results).map((file) =>
        file.includes("/") ? file.split("/").slice(0, 2).join("/") : ".",
      ),
    ),
  ]);
  assert.deepEqual(
    folders.filter((names) => names.length > 0 && names[0] !== "."),
    [["apps/web"], ["packages/core"], ["packages/ui"]],
  );
  const files = linted(runs.flat());
  assert.equal(new Set(files).size, files.length);
});

test("a pasta e o arquivo dados são os únicos lintados", () => {
  const folder = run([join(project, "packages", "ui")]);
  assert.equal(folder.runs.length, 1);
  assert.deepEqual(failedRules(folder.runs.flat(), project), expectedIn("packages/ui"));

  const files = ["apps/web/src/lib/cycle-a.ts", "packages/ui/src/package-cycle.ts"];
  assert.deepEqual(run(files).runs.map(linted), [[files[0]], [files[1]]]);
});

test("rodado de dentro do pacote, linta o pacote", () => {
  const { runs } = run(["."], join(project, "packages", "core"));
  assert.deepEqual(failedRules(runs.flat(), project), expectedIn("packages/core"));
});

test("a opção chega a todos os processos", () => {
  const { runs, status, stderr } = run([
    "--ignore-pattern=apps/**",
    "--ignore-pattern=packages/**",
  ]);
  assert.equal(status, 0, stderr);
  assert.deepEqual(
    linted(runs.flat()).filter((file) => file.includes("/")),
    [],
  );
});

test("o valor de opção separado por espaço é recusado como caminho", () => {
  const { runs, status, stderr } = run([".", "--ignore-pattern", "apps/**"]);
  assert.equal(status, 2);
  assert.deepEqual(runs, []);
  assert.match(stderr, /no such file or folder: apps\/\*\* .*--option=value/);
});

test("depois do -- tudo é caminho, e a divisão continua", () => {
  const { runs, status, stderr } = run(["--ignore-pattern=apps/**", "--", "packages"]);
  assert.equal(status, 1, stderr);
  assert.deepEqual(failedRules(runs.flat(), project), expectedIn("packages"));
});

test("o relatório único é recusado com mais de um projeto", () => {
  for (const option of ["--output-file=out.txt", "-oout.txt", "--format=json", "-fjson"]) {
    const { runs, status, stderr } = run([option]);
    assert.equal(status, 2, option);
    assert.deepEqual(runs, []);
    assert.match(stderr, /needs a single tsconfig\.json, and these paths have \d+/);
  }
  const root = plainProject("single", {
    "eslint.config.mjs": "export default [];\n",
    "file.js": "export const x = 1;\n",
  });
  const single = run(["--output-file=out.txt", "file.js"], root);
  assert.equal(single.status, 0, single.stderr);
  const report = JSON.parse(readFileSync(join(root, "out.txt"), "utf8"));
  assert.deepEqual(
    report.map((result) => pathIn(root, result)),
    ["file.js"],
  );
});

/** Um projeto sem o padrão, dentro do fixture: só o que `files` traz. */
function plainProject(name, files) {
  const root = join(project, "..", name);
  for (const [file, content] of Object.entries(files)) {
    mkdirSync(join(root, file, ".."), { recursive: true });
    writeFileSync(join(root, file), content);
  }
  gitInit(root);
  return root;
}

test("o projeto que a config de cima ignora continua fora", () => {
  const root = plainProject("ignored", {
    "eslint.config.mjs": 'export default [{ ignores: ["packages/fixture/**"] }];\n',
    "packages/fixture/eslint.config.mjs": "export default [];\n",
    "packages/fixture/tsconfig.json": "{}",
    "packages/fixture/bad.js": "export const x = 1;\n",
    "packages/[app]/tsconfig.json": "{}",
    "packages/[app]/good.js": "export const x = 1;\n",
  });
  const { runs, status, stderr } = run([], root);
  assert.equal(status, 0, stderr);
  assert.deepEqual(
    runs.flat().map((result) => pathIn(root, result)),
    ["eslint.config.mjs", "packages/[app]/good.js"],
  );
});

test("o projeto que aborta é nomeado, e os outros rodam", () => {
  const root = plainProject("abort", {
    "eslint.config.mjs": "export default [];\n",
    "a/eslint.config.mjs": "process.abort();\n",
    "a/tsconfig.json": "{}",
    "b/tsconfig.json": "{}",
    "b/file.js": "export const x = 1;\n",
  });
  const { runs, status, stderr } = run(["a", "b"], root);
  assert.equal(status, 134);
  assert.match(stderr, /killed by SIGABRT in `a`: over the \d+ MB heap limit/);
  assert.equal(runs.flat().length, 1);
});
