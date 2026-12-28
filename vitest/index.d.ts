import type { ViteUserConfig } from "vitest/config";

export interface WeltVitestOptions {
  /** Setup do projeto, rodado depois do setup do padrão. */
  setupFiles?: string[];
  /**
   * `false` reaproveita o ambiente entre os arquivos de teste, em vez de montar um jsdom e recarregar
   * os módulos a cada um. Só para a suíte que passa assim. Sem a opção, `true`.
   */
  isolate?: boolean;
}

export function weltVitestConfig(options?: WeltVitestOptions): ViteUserConfig;
