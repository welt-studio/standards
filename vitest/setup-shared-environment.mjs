// Primeiro setup do padrão: cada arquivo de teste começa com o ambiente limpo, mesmo com o isolamento
// desligado (`isolate: false`), em que vários arquivos dividem o mesmo. O Vitest roda os setups de
// novo a cada arquivo, então o que o anterior trocou é devolvido aqui, antes do próximo carregar, até
// quando o anterior quebrou no meio. Dentro do arquivo nada muda: o que o topo dele, o `beforeAll` ou
// o setup do projeto trocam vale até o último teste. Com o isolamento ligado, não há o que devolver.
import { vi } from "vitest";

// A URL de partida fica no global, e não num módulo: o `vi.resetModules` recarregaria o módulo já com
// a URL que um teste deixou.
const INITIAL_URL = Symbol.for("@welt-studio/vitest-config/initial-url");

function removeAttributes(element) {
  for (const name of element.getAttributeNames()) {
    element.removeAttribute(name);
  }
}

vi.useRealTimers();
vi.unstubAllGlobals();
vi.unstubAllEnvs();

// Arquivo com `@vitest-environment node` não tem navegador.
if (typeof window !== "undefined") {
  globalThis[INITIAL_URL] ??= window.location.href;
  window.history.replaceState(null, "", globalThis[INITIAL_URL]);
  window.localStorage.clear();
  window.sessionStorage.clear();
  // A instância que o Vitest expõe: o `document.cookie` não alcança cookie de outro caminho.
  globalThis.jsdom.cookieJar.removeAllCookiesSync();
  removeAttributes(document.documentElement);
  removeAttributes(document.body);
}
