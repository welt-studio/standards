/**
 * Tamanho e complexidade do padrão, e as regras próprias dele (plugin `welt`). Regra própria só existe
 * quando a do ESLint ou de um plugin cobra algo que o padrão não quer cobrar, e nenhuma opção dela
 * resolve.
 */
import { builtinRules } from "eslint/use-at-your-own-risk";

const coreMaxParams = builtinRules.get("max-params");

// O que tem corpo: é aí que o número de parâmetros é escolha de desenho de quem escreve.
const FUNCTIONS_WITH_BODY = [
  "FunctionDeclaration",
  "FunctionExpression",
  "ArrowFunctionExpression",
];

/**
 * O `max-params` do ESLint, só em função com corpo. O do core (ESLint 10) também conta tipo de
 * função (`(a: number, ...) => void`) e `declare function`: assinaturas que só descrevem uma função
 * implementada fora do TypeScript, como as exportadas por um WASM, cuja ABI só passa escalares. Ali
 * a aridade vem do outro lado, e um objeto de opções não atravessa a fronteira. A implementação de
 * uma sobrecarga tem corpo e continua conferida. O `@typescript-eslint/max-params` não serve: ele
 * também conta as duas assinaturas, e nenhuma opção dele as tira.
 */
const maxParams = {
  meta: coreMaxParams.meta,
  create(context) {
    const listeners = coreMaxParams.create(context);
    // Um ESLint que deixe de conferir um desses nós desligaria a regra calado: reprova alto.
    return Object.fromEntries(
      FUNCTIONS_WITH_BODY.map((node) => {
        if (typeof listeners[node] !== "function") {
          throw new TypeError(`max-params of this ESLint no longer checks ${node}`);
        }
        return [node, listeners[node]];
      }),
    );
  },
};

export const weltPlugin = {
  meta: { name: "welt" },
  rules: { "max-params": maxParams },
};

// Tamanho e complexidade. Valores medidos nos projetos: abaixo deles a regra vira ruído.
export const complexityRules = {
  complexity: ["error", { max: 12 }],
  "max-lines-per-function": ["error", { max: 80, skipBlankLines: true, skipComments: true }],
  "welt/max-params": ["error", 5],
  "max-depth": ["error", 4],
  "max-nested-callbacks": ["error", 3],
  "max-statements": ["error", 30],
  "max-lines": ["error", { max: 400, skipBlankLines: true, skipComments: true }],
};
