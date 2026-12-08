// Caso: em teste, o literal `javascript:` é dado de entrada e passa no `no-script-url`.
import { expect, it } from "vitest";

it("reconhece o destino javascript:", () => {
  expect("javascript:alert(1)").toMatch(/^javascript:/);
});
