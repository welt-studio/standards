// Biblioteca do `node_modules` (criada pelo teste) que importa este arquivo de volta: passa, porque o
// `no-cycle` não analisa o `node_modules`.
import { libraryValue } from "library-loop";

export const usesLibrary = (): number => libraryValue;
