/**
 * Configuração Vitest padrão da Welt Studio para os frontends.
 *
 * O padrão é um só para todos os projetos. O projeto só declara o que é dele (os aliases de import
 * e, se tiver, o setup próprio), por `mergeConfig`:
 *
 *   import { weltVitestConfig } from "@welt-studio/vitest-config";
 *   import { mergeConfig } from "vitest/config";
 *
 *   import viteConfig from "./vite.config";
 *
 *   export default mergeConfig(weltVitestConfig(), { resolve: viteConfig.resolve });
 *
 * O jsdom vem deste pacote. O `vitest` e o `@vitest/coverage-v8` o projeto declara, na mesma versão
 * (o Vitest avisa "Running mixed versions is not supported" quando diferem, e o `coverage-v8` exige a
 * versão exata do `vitest` como peer), assim como o que o teste importa (Testing Library, MSW),
 * porque o pnpm só deixa importar o que está no `package.json` (e o Knip cobra o mesmo); os
 * `peerDependencies` dizem as versões aceitas.
 */
import { availableParallelism } from "node:os";
import { fileURLToPath } from "node:url";

// Piso de cobertura, igual para todos (decisão do PO, 2026-10-25). O do backend é o mesmo número,
// no hook `pytest-base`.
const COVERAGE_FLOOR = 80;

// De 2 a 3 processos, medido num terço da suíte do comichub em 2026-12-28. O piso é a CI: o padrão do
// Vitest é um núcleo a menos, e no runner de 2 núcleos isso é um arquivo por vez (76 s, contra 45 s com
// dois). O teto é a máquina de quem desenvolve: com o padrão, 9 processos em 10 núcleos gastam 292 s de
// CPU, contra 191 s com três, e travam a suíte de outro projeto que rode ao lado.
const MIN_WORKERS = 2;
const MAX_WORKERS = 3;

// O prazo pega o teste travado, não o lento. Com os 5 s do Vitest, a máquina disputada estoura o prazo
// de teste bom, e o Vitest não interrompe o que estourou: sem isolamento, ele segue rodando e reprova os
// testes seguintes do mesmo processo.
const TEST_TIMEOUT_MS = 15_000;

const setupFile = fileURLToPath(new URL("./setup.mjs", import.meta.url));
const sharedEnvironmentSetupFile = fileURLToPath(
  new URL("./setup-shared-environment.mjs", import.meta.url),
);

/**
 * @param {object} [options]
 * @param {string[]} [options.setupFiles] setup do projeto, rodado depois do setup do padrão
 * @param {boolean} [options.isolate] `false` reaproveita o ambiente entre os arquivos de teste, em vez
 *   de montar um jsdom e recarregar os módulos a cada um. Só para a suíte que passa assim
 */
export function weltVitestConfig({ setupFiles = [], isolate = true } = {}) {
  return {
    test: {
      environment: "jsdom",
      isolate,
      maxWorkers: Math.min(Math.max(availableParallelism() - 1, MIN_WORKERS), MAX_WORKERS),
      testTimeout: TEST_TIMEOUT_MS,
      // `describe`/`it`/`expect` importados de "vitest": sem import, o `tsc` reprova.
      globals: false,
      // Desde o Node 25 há um `localStorage` do próprio Node, que sem `--localstorage-file` fica
      // `undefined` e cobre o do jsdom, que é o que os testes usam. Desligado nos workers.
      execArgv: ["--no-webstorage"],
      // Teste unitário fica ao lado do arquivo que testa, com uma forma só de nome. E2E é do
      // Playwright, fora daqui.
      include: ["src/**/*.test.{ts,tsx}"],
      setupFiles: [sharedEnvironmentSetupFile, setupFile, ...setupFiles],
      // Ordem aleatória: teste que depende de outro aparece.
      sequence: { shuffle: true },
      // Todo `vi.spyOn` volta ao original depois de cada teste: um mock esquecido não vaza para o
      // teste seguinte (que, na ordem aleatória, muda a cada rodada).
      restoreMocks: true,
      coverage: {
        provider: "v8",
        // Todo o código do app conta, inclusive o que nenhum teste importa.
        include: ["src/**/*.{ts,tsx}"],
        thresholds: {
          lines: COVERAGE_FLOOR,
          functions: COVERAGE_FLOOR,
          branches: COVERAGE_FLOOR,
          statements: COVERAGE_FLOOR,
        },
      },
    },
  };
}
