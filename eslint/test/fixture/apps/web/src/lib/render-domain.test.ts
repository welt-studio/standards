// Caso: função do domínio com "render" no nome (renderização 3D) não é o `render` do Testing Library
// e passa no `render-result-naming-convention`.
import { expect, it } from "vitest";

function captureRenderLists(names: string[]): string[][] {
  return names.map((name) => [name]);
}

it("captura as listas", () => {
  const capturedLists = captureRenderLists(["a"]);
  expect(capturedLists).toHaveLength(1);
});
