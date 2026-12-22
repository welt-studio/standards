import { execFileSync } from "node:child_process";

/**
 * O que o `git ls-files` lista a partir de `dir`, em caminhos relativos a `dir`; `null` fora de um
 * repositório git (ou sem o git instalado).
 */
export function gitFiles(dir, args) {
  let output;
  try {
    output = execFileSync("git", ["ls-files", "-z", ...args], {
      cwd: dir,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
      maxBuffer: 64 * 1024 * 1024,
    });
  } catch {
    return null;
  }
  return output.split("\0").filter(Boolean);
}

export const TSCONFIG = "tsconfig.json";

/**
 * Os `tsconfig.json` do git a partir de `dir`, na raiz dela e em qualquer nível, em caminhos relativos
 * a `dir`: só os versionados, ou com os ainda sem `git add` (`untracked`). Vazio fora de um repositório.
 */
export function tsconfigFiles(dir, { untracked = false } = {}) {
  const scope = untracked ? ["--cached", "--others", "--exclude-standard"] : [];
  return gitFiles(dir, [...scope, "--", TSCONFIG, `**/${TSCONFIG}`]) ?? [];
}
