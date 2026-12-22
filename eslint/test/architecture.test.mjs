// Teste do pacote: o `weltConfig` aplicado ao monorepo mínimo de `fixture/` reprova exatamente o que
// a arquitetura do front e os imports do padrão proíbem, e nada além. Cada arquivo do fixture é um
// caso; o comentário no topo dele diz o que ele testa. Roda com `pnpm test` nesta pasta.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { after, before, test } from "node:test";

import { ESLint } from "eslint";

import { createProject, EXPECTED, failedRules, GIT_IGNORED_FILE, pathIn } from "./project.mjs";

let project;
let remove;

before(() => {
  ({ project, remove } = createProject());
});

after(() => remove());

test("o fixture reprova só o que a arquitetura e os imports proíbem", async () => {
  const results = await new ESLint().lintFiles(["apps", "packages"]);
  assert.deepEqual(failedRules(results, project), EXPECTED);
});

// O `main.tsx` só tem um por app: os casos que reprovam nele são textos lintados no lugar dele.
const MAIN = join("apps", "web", "src", "main.tsx");
const MAIN_CASES = [
  ['import "./theme.css";\nimport "./index.css";\n', ["no-restricted-imports"]],
  ['import "@/styles/theme.css";\nimport "./index.css";\n', ["no-restricted-imports"]],
  // O CSS de pacote entra por `@import` no `src/index.css`: no `main.tsx`, antes ou depois do
  // `./index.css`, reprova.
  ['import "@fontsource/inter/400.css";\nimport "./index.css";\n', ["no-restricted-imports"]],
  ['import "./index.css";\nimport "material-symbols/outlined.css";\n', ["no-restricted-imports"]],
  [
    'import raw from "./tema.css?inline";\nimport "./index.css";\nexport { raw };\n',
    ["no-restricted-imports"],
  ],
  [
    'import "./index.css";\nimport url from "@fontsource/inter/400.css?url";\nexport { url };\n',
    ["no-restricted-imports"],
  ],
  [
    'import "./index.css";\nexport const load = () => import("@fontsource/inter");\nexport const theme = () => import("./b.css");\n',
    ["no-restricted-syntax"],
  ],
  // Só o `./index.css` passa: outra grafia do mesmo arquivo, ou ele com query, reprova.
  ['import "./index.css?inline";\n', ["no-restricted-imports"]],
  ['import "@/index.css";\n', ["no-restricted-imports"]],
  ['import "../src/index.css";\n', ["no-restricted-imports"]],
  // Fica de fora o pacote sem a extensão: pelo nome, não dá para saber se ele é CSS.
  ['import "@fontsource/inter";\nimport "./index.css";\n', []],
  ['import "./index.css";\n', []],
];

// Os imports relativos são um grupo só (`parent`, `sibling` e `index`), em ordem alfabética
// estrita: `../` vem antes de `./`. A ordem certa é o próprio arquivo do fixture (o parser com
// tipos só aceita arquivo do `tsconfig`); a errada é o texto lintado no lugar dele.
const RELATIVE_ORDER = join("apps/web/src/features/budgets/components", "relative-order.ts");
const RELATIVE_ORDER_CASES = [
  [
    'import { budgetsPage } from "./budgets-page";\nimport { total } from "../utils/total";\n\nexport { budgetsPage, total };\n',
    ["import-x/order"],
  ],
];

/** Lint de cada caso como texto no lugar de `file`: nenhum erro de parse, e exatamente as regras esperadas. */
async function assertCases(file, cases) {
  const eslint = new ESLint();
  for (const [code, expected] of cases) {
    const [result] = await eslint.lintText(code, { filePath: join(project, file) });
    const fatal = result.messages.filter((message) => message.fatal);
    assert.deepEqual(fatal, [], code);
    const rules = [...new Set(result.messages.map((message) => message.ruleId))].sort();
    assert.deepEqual(rules, expected, code);
  }
}

test("o main.tsx só importa o ./index.css", () => assertCases(MAIN, MAIN_CASES));

test("os imports relativos vêm em ordem alfabética, ../ antes de ./", () =>
  assertCases(RELATIVE_ORDER, RELATIVE_ORDER_CASES));

// Um arquivo de cada grupo a que o padrão dá regras próprias. Não precisam existir.
const FILE_GROUPS = [
  "apps/web/src/lib/value.ts",
  "apps/web/src/lib/value.test.tsx",
  "apps/web/e2e/login.test.ts",
  "apps/web/vite.config.ts",
  "apps/web/scripts/build.mjs",
];

// O `import-x` separa os caches pelos `settings`: um grupo com `settings` próprio faria cada módulo
// ser analisado e guardado mais de uma vez (issue #36).
test("todo grupo de arquivos do app tem os mesmos settings", async () => {
  const eslint = new ESLint();
  const [first, ...others] = await Promise.all(
    FILE_GROUPS.map(async (file) => (await eslint.calculateConfigForFile(file)).settings),
  );
  for (const [index, settings] of others.entries()) {
    assert.deepEqual(settings, first, FILE_GROUPS[index + 1]);
  }
});

test("o que o git ignora fica fora do lint", async () => {
  // O caso só vale se o git de fato ignora o arquivo (o `check-ignore` sai com erro se não ignora).
  execFileSync("git", ["check-ignore", "--quiet", GIT_IGNORED_FILE], { cwd: project });
  const linted = (await new ESLint().lintFiles(["apps"])).map((result) => pathIn(project, result));
  assert.ok(linted.includes(join("apps", "web", "src", "App.tsx")), "o fixture foi lintado");
  assert.ok(!linted.includes(GIT_IGNORED_FILE), `${GIT_IGNORED_FILE} foi lintado`);
});
