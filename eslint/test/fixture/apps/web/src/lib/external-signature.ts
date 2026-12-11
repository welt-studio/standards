// Caso: assinatura sem corpo com 6 parâmetros passa no `welt/max-params`: o tipo de função e o
// `declare function` só descrevem uma função implementada fora do TypeScript (a ABI de um WASM).
export interface WasmExports {
  build: (
    handle: number,
    mode: number,
    kind: number,
    pointer: number,
    length: number,
    flags: number,
  ) => number;
}

declare function pick(
  handle: number,
  x: number,
  y: number,
  width: number,
  height: number,
  flags: number,
): number;

export const picked = pick;
