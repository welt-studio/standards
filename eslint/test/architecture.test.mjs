// Teste do pacote: o `weltConfig` aplicado ao monorepo mínimo de `fixture/` reprova exatamente o que
// a arquitetura do front e os imports do padrão proíbem, e nada além. Cada arquivo do fixture é um
// caso; o comentário no topo dele diz o que ele testa. Roda com `pnpm test` nesta pasta.
//
// O fixture roda como num projeto que instala o pacote:
// - o pacote montado só com o que o `files` do `package.json` publica: arquivo esquecido na lista
//   quebra aqui, não nos projetos depois da tag;
// - copiado para uma pasta fora deste pacote: daqui de dentro, o resolver do TypeScript seria achado
//   pelo nome no `node_modules` do pacote, o que num projeto com pnpm não acontece;
// - num repositório git próprio: o resolver dos aliases lista os `tsconfig.json` versionados, e o que
//   o `.gitignore` do fixture ignora fica fora do lint;
// - com o processo na pasta dele, como o `eslint` da linha de comando roda na raiz do projeto: o
//   `eslint-import-resolver-typescript` 4.4.5 deixa de usar os `tsconfig` (e com eles os aliases)
//   quando o `cwd` do ESLint difere do diretório do processo.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import {
  cpSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";

import { ESLint } from "eslint";

const FIXTURE = fileURLToPath(new URL("fixture", import.meta.url));
const PACKAGE = fileURLToPath(new URL("..", import.meta.url));

/**
 * Monta em `target` o pacote como o projeto o recebe: o `package.json` e o que o `files` lista. As
 * dependências vêm do `node_modules` deste pacote, por link.
 */
function installPackage(target) {
  const manifest = JSON.parse(readFileSync(join(PACKAGE, "package.json"), "utf8"));
  mkdirSync(target, { recursive: true });
  for (const file of ["package.json", ...manifest.files]) {
    cpSync(join(PACKAGE, file), join(target, file), { recursive: true });
  }
  symlinkSync(join(PACKAGE, "node_modules"), join(target, "node_modules"), "dir");
  return pathToFileURL(join(target, manifest.exports["."].default)).href;
}

/** Liga em `target` cada `devDependency` deste pacote, do `node_modules` dele. */
function linkDevDependencies(target) {
  const manifest = JSON.parse(readFileSync(join(PACKAGE, "package.json"), "utf8"));
  for (const name of Object.keys(manifest.devDependencies)) {
    mkdirSync(join(target, name, ".."), { recursive: true });
    symlinkSync(join(PACKAGE, "node_modules", name), join(target, name), "dir");
  }
}

/**
 * Monta os `node_modules` dos pacotes do fixture, que não são versionados: cada pacote do monorepo
 * ligado pelo nome, como o pnpm faz, e uma biblioteca que importa de volta o arquivo que a usa. O
 * ciclo entre pacotes tem de reprovar; o que passa pela biblioteca, não: se o `no-cycle` voltar a
 * analisar o `node_modules` (issue #36), o caso
 * `packages/ui/src/imports-library.ts` reprova.
 */
function linkWorkspacePackages(root) {
  const packages = join(root, "packages");
  for (const [dependent, dependency] of [
    ["ui", "core"],
    ["core", "ui"],
  ]) {
    const scope = join(packages, dependent, "node_modules", "@fixture");
    mkdirSync(scope, { recursive: true });
    symlinkSync(join(packages, dependency), join(scope, dependency), "dir");
  }
  const library = join(packages, "ui", "node_modules", "library-loop");
  mkdirSync(library);
  writeFileSync(
    join(library, "package.json"),
    JSON.stringify({ name: "library-loop", version: "1.0.0", types: "index.d.ts" }),
  );
  writeFileSync(
    join(library, "index.d.ts"),
    'import { usesLibrary } from "../../src/imports-library";\nexport { usesLibrary };\nexport declare const libraryValue: number;\n',
  );
}

// Todas as regras do padrão, sem lista das "cobertas": uma regra que fica mais estrita numa versão
// nova de plugin reprova aqui, no fixture, e não nos projetos depois da tag (foi o `import-x/order`
// na `eslint-v6.1.1`). Por isso cada caso do fixture reprova só a regra dele, e o resto passa limpo.

// O que cada arquivo do fixture deve reprovar; arquivo fora daqui não reprova regra nenhuma.
const EXPECTED = {
  "apps/web/src/App.tsx": ["boundaries/no-unknown-files"],
  "apps/web/src/helpers/value.ts": ["boundaries/no-unknown-files"],
  "apps/web/src/features/goals/components/goals-page.ts": ["boundaries/dependencies"],
  "apps/web/src/lib/reaches-feature.ts": ["boundaries/dependencies"],
  "apps/web/src/lib/arrow-callback.ts": ["prefer-arrow-callback"],
  "apps/web/src/lib/cycle-a.ts": ["import-x/no-cycle"],
  "apps/web/src/lib/cycle-b.ts": ["import-x/no-cycle"],
  "packages/core/src/index.ts": ["import-x/no-cycle"],
  "packages/ui/src/package-cycle.ts": ["import-x/no-cycle"],
  "apps/web/src/routes/fat.ts": ["max-lines"],
  "apps/web/src/lib/import-css.ts": ["no-restricted-imports"],
  "apps/web/src/lib/import-css-dynamic.ts": ["no-restricted-syntax"],
  "apps/web/src/lib/import-css-query.ts": ["no-restricted-imports"],
  "apps/web/src/lib/throw-response.ts": ["@typescript-eslint/only-throw-error"],
  "apps/web/src/routes/goal.tsx": ["react-refresh/only-export-components"],
  "apps/web/src/lib/async-foreach.ts": ["@typescript-eslint/no-misused-promises"],
  "apps/web/src/lib/floating-fetch.ts": ["@typescript-eslint/no-floating-promises"],
  "apps/web/src/lib/void-value.ts": ["@typescript-eslint/no-confusing-void-expression"],
  "apps/web/src/lib/unbound.test.ts": ["vitest/unbound-method"],
  "apps/web/src/lib/no-expect.test.ts": ["vitest/expect-expect"],
  "apps/web/src/lib/script-url.ts": ["no-script-url"],
  "apps/web/src/lib/many-params.ts": ["welt/max-params"],
  "apps/web/src/lib/render-naming.test.ts": ["testing-library/render-result-naming-convention"],
};

// Arquivo que o `.gitignore` do fixture ignora, criado depois do `git add` (versionado aqui, ele
// seria ignorado também pelo git deste repo). Fora da estrutura de `src/` e com `[id]` no nome: se o
// `gitIgnored` falhar, ou deixar o nome virar glob, ele aparece reprovando o `no-unknown-files`.
const GIT_IGNORED_FILE = join("apps", "web", "src", "local-[id]", "page.ts");

let project;
// O teste muda a pasta do processo e a variável de ambiente: o `after` devolve as duas como estavam,
// para nenhum outro teste do mesmo processo herdar o fixture.
const originalCwd = process.cwd();
const originalConfig = process.env.WELT_ESLINT_CONFIG;

before(() => {
  project = join(mkdtempSync(join(tmpdir(), "welt-eslint-")), "project");
  cpSync(FIXTURE, project, { recursive: true });
  execFileSync("git", ["init", "--quiet"], { cwd: project });
  execFileSync("git", ["add", "--all"], { cwd: project });
  mkdirSync(join(project, GIT_IGNORED_FILE, ".."));
  writeFileSync(join(project, GIT_IGNORED_FILE), "export const page = 1;\n");
  process.env.WELT_ESLINT_CONFIG = installPackage(
    join(project, "..", "node_modules", "@welt-studio", "eslint-config"),
  );
  // As libs dos casos do fixture (as `devDependencies` do pacote: TanStack, React), como num projeto
  // que as instala. As exceções casam pelo pacote que declara o tipo, e as regras de promise e de
  // atributo JSX dependem dos tipos de verdade: com stub, o caso passaria sem testar nada.
  linkDevDependencies(join(project, "..", "node_modules"));
  linkWorkspacePackages(project);
  process.chdir(project);
});

after(() => {
  process.chdir(originalCwd);
  if (originalConfig === undefined) {
    delete process.env.WELT_ESLINT_CONFIG;
  } else {
    process.env.WELT_ESLINT_CONFIG = originalConfig;
  }
  rmSync(join(project, ".."), { recursive: true, force: true });
});

test("o fixture reprova só o que a arquitetura e os imports proíbem", async () => {
  const results = await new ESLint().lintFiles(["apps", "packages"]);

  const fatal = results.flatMap((result) =>
    result.messages.filter((message) => message.fatal).map((message) => message.message),
  );
  assert.deepEqual(fatal, [], "nenhum arquivo do fixture pode falhar no parse");

  const found = Object.fromEntries(
    results
      .map((result) => [
        result.filePath.slice(project.length + 1),
        [...new Set(result.messages.map((message) => message.ruleId))].sort(),
      ])
      .filter(([, rules]) => rules.length > 0),
  );
  assert.deepEqual(found, EXPECTED);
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
  const linted = (await new ESLint().lintFiles(["apps"])).map((result) =>
    result.filePath.slice(project.length + 1),
  );
  assert.ok(linted.includes(join("apps", "web", "src", "App.tsx")), "o fixture foi lintado");
  assert.ok(!linted.includes(GIT_IGNORED_FILE), `${GIT_IGNORED_FILE} foi lintado`);
});
