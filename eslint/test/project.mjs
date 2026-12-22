// O fixture montado como num projeto que instala o pacote, para os testes do pacote:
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
import { fileURLToPath, pathToFileURL } from "node:url";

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
export const EXPECTED = {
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
export const GIT_IGNORED_FILE = join("apps", "web", "src", "local-[id]", "page.ts");

export const gitInit = (root) => execFileSync("git", ["init", "--quiet"], { cwd: root });

/** O caminho do arquivo de um resultado do ESLint, a partir de `root`. */
export const pathIn = (root, result) => result.filePath.slice(root.length + 1);

/**
 * Monta o projeto numa pasta temporária e põe o processo nela, com a config do fixture apontada para
 * o pacote montado. O `remove` devolve a pasta do processo e a variável de ambiente como estavam,
 * para nenhum outro teste do mesmo processo herdar o fixture.
 */
export function createProject() {
  const originalCwd = process.cwd();
  const originalConfig = process.env.WELT_ESLINT_CONFIG;
  const project = join(mkdtempSync(join(tmpdir(), "welt-eslint-")), "project");
  const installed = join(project, "..", "node_modules", "@welt-studio", "eslint-config");
  cpSync(FIXTURE, project, { recursive: true });
  gitInit(project);
  execFileSync("git", ["add", "--all"], { cwd: project });
  mkdirSync(join(project, GIT_IGNORED_FILE, ".."));
  writeFileSync(join(project, GIT_IGNORED_FILE), "export const page = 1;\n");
  process.env.WELT_ESLINT_CONFIG = installPackage(installed);
  // As libs dos casos do fixture (as `devDependencies` do pacote: TanStack, React), como num projeto
  // que as instala. As exceções casam pelo pacote que declara o tipo, e as regras de promise e de
  // atributo JSX dependem dos tipos de verdade: com stub, o caso passaria sem testar nada.
  linkDevDependencies(join(project, "..", "node_modules"));
  linkWorkspacePackages(project);
  process.chdir(project);
  const remove = () => {
    process.chdir(originalCwd);
    if (originalConfig === undefined) {
      delete process.env.WELT_ESLINT_CONFIG;
    } else {
      process.env.WELT_ESLINT_CONFIG = originalConfig;
    }
    rmSync(join(project, ".."), { recursive: true, force: true });
  };
  return { installed, project, remove };
}

/** As regras que cada arquivo reprova, dos resultados do ESLint; nenhum pode falhar no parse. */
export function failedRules(results, project) {
  const messages = results.flatMap((result) => result.messages);
  const fatal = messages.filter((message) => message.fatal).map((message) => message.message);
  assert.deepEqual(fatal, [], "nenhum arquivo do fixture pode falhar no parse");
  return Object.fromEntries(
    results
      .map((result) => [
        pathIn(project, result),
        [...new Set(result.messages.map((message) => message.ruleId))].sort(),
      ])
      .filter(([, rules]) => rules.length > 0),
  );
}
