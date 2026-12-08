// Caso: o retorno do `render` com nome fora da convenção continua reprovando no
// `render-result-naming-convention`.
import { expect, it } from "vitest";

function render(): { container: string } {
  return { container: "div" };
}

it("renderiza", () => {
  const result = render();
  expect(result.container).toBe("div");
});
