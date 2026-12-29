// Teste do pacote: o `weltVitestConfig` carrega e devolve o padrão. Roda com `pnpm test` na raiz.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { syncBuiltinESMExports } from "node:module";
import os from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { weltVitestConfig } from "../index.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

// O piso do front é o mesmo do backend (decisão do PO, 2026-10-25), que mora no hook `pytest-base`
// em Python: sem import entre as linguagens, este teste confere que os dois batem.
const backendFloor = Number(
  /^COVERAGE_FLOOR = (\d+)$/m.exec(read("../../hooks/check_pytest.py"))[1],
);

test("o padrão fixa os campos que os projetos herdam", () => {
  const { test: config } = weltVitestConfig();
  assert.equal(config.environment, "jsdom");
  assert.equal(config.isolate, true);
  assert.equal(config.globals, false);
  assert.equal(config.testTimeout, 15_000);
  assert.equal(config.restoreMocks, true);
  assert.deepEqual(config.sequence, { shuffle: true });
  assert.equal(config.coverage.provider, "v8");
  assert.equal(backendFloor, 80);
  assert.deepEqual(config.coverage.thresholds, {
    lines: backendFloor,
    functions: backendFloor,
    branches: backendFloor,
    statements: backendFloor,
  });
});

test("de 2 a 3 processos, conforme os núcleos da máquina", (context) => {
  const cores = context.mock.method(os, "availableParallelism");
  syncBuiltinESMExports();
  context.after(() => {
    cores.mock.restore();
    syncBuiltinESMExports();
  });
  for (const [available, workers] of [
    [1, 2],
    [2, 2],
    [4, 3],
    [10, 3],
  ]) {
    cores.mock.mockImplementation(() => available);
    assert.equal(weltVitestConfig().test.maxWorkers, workers, `${available} núcleos`);
  }
});

test("os setups do padrão existem e rodam antes do setup do projeto", () => {
  const { test: config } = weltVitestConfig({ setupFiles: ["./src/testing/setup.ts"] });
  assert.equal(config.setupFiles.length, 3);
  assert.match(config.setupFiles[0], /setup-shared-environment\.mjs$/);
  assert.ok(existsSync(config.setupFiles[0]), config.setupFiles[0]);
  assert.ok(existsSync(config.setupFiles[1]), config.setupFiles[1]);
  assert.equal(config.setupFiles[2], "./src/testing/setup.ts");
});

test("o projeto desliga o isolamento pela opção", () => {
  assert.equal(weltVitestConfig({ isolate: false }).test.isolate, false);
});

// Cada arquivo confere que o ambiente chegou limpo e o suja sem devolver: no mesmo worker, o segundo
// só passa se o padrão devolver. Os dois testes conferem que a troca do `beforeAll` vale no arquivo
// inteiro, como com o isolamento.
const DIRTY_TEST = `
import { beforeAll, expect, it, vi } from "vitest";

const arrived = {
  fakeTimers: vi.isFakeTimers(),
  stubbedGlobal: "leakedGlobal" in globalThis,
  stubbedEnv: "LEAKED_ENV" in process.env,
  localStorage: localStorage.length,
  sessionStorage: sessionStorage.length,
  cookie: jsdom.cookieJar.toJSON().cookies.length,
  path: location.pathname,
  htmlClass: document.documentElement.className,
  bodyClass: document.body.className,
};

beforeAll(() => {
  vi.useFakeTimers();
  vi.stubGlobal("leakedGlobal", true);
  vi.stubEnv("LEAKED_ENV", "true");
  localStorage.setItem("leaked", "true");
  sessionStorage.setItem("leaked", "true");
  document.cookie = "leaked=true; path=/other";
  history.pushState(null, "", "/leaked");
  document.documentElement.className = "leaked";
  document.body.className = "leaked";
});

it("gets a clean environment", () => {
  expect(arrived).toEqual({
    fakeTimers: false,
    stubbedGlobal: false,
    stubbedEnv: false,
    localStorage: 0,
    sessionStorage: 0,
    cookie: 0,
    path: "/",
    htmlClass: "",
    bodyClass: "",
  });
});

it.each([1, 2])("keeps what beforeAll changed in test %i", () => {
  expect(vi.isFakeTimers()).toBe(true);
  expect(globalThis).toHaveProperty("leakedGlobal");
  expect(process.env).toHaveProperty("LEAKED_ENV");
});
`;

const PROJECT_CONFIG = `
import { weltVitestConfig } from "../../index.mjs";

export default weltVitestConfig({ isolate: false });
`;

test("sem isolamento, o que um arquivo de teste troca não chega ao seguinte", (context) => {
  // Dentro do pacote, para o `vitest` e o jsdom resolverem pelo `node_modules` dele.
  const project = mkdtempSync(fileURLToPath(new URL("tmp-project-", import.meta.url)));
  context.after(() => {
    rmSync(project, { recursive: true });
  });
  mkdirSync(join(project, "src"));
  writeFileSync(join(project, "vitest.config.mjs"), PROJECT_CONFIG);
  writeFileSync(join(project, "src/first.test.ts"), DIRTY_TEST);
  writeFileSync(join(project, "src/second.test.ts"), DIRTY_TEST);

  const vitest = fileURLToPath(new URL("../node_modules/vitest/vitest.mjs", import.meta.url));
  const { status, stdout, stderr } = spawnSync(
    process.execPath,
    [vitest, "run", "--maxWorkers=1"],
    {
      cwd: project,
      encoding: "utf8",
      env: { ...process.env, NO_COLOR: "1", FORCE_COLOR: undefined },
    },
  );
  assert.equal(status, 0, stdout + stderr);
  assert.match(stdout, /Tests\s+6 passed/);
});

// O `@vitest/coverage-v8` precisa da mesma versão do `vitest`: as duas faixas são uma decisão só.
test("o coverage-v8 aceita a mesma faixa do vitest", () => {
  const { peerDependencies } = JSON.parse(read("../package.json"));
  assert.equal(peerDependencies["@vitest/coverage-v8"], peerDependencies.vitest);
});
