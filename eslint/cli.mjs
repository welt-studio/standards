#!/usr/bin/env node
/**
 * `welt-eslint`: o ESLint do projeto, um processo por `tsconfig.json`, um depois do outro.
 *
 * O lint tipado abre um programa TypeScript por `tsconfig.json` e guarda todos até o processo
 * acabar. Num monorepo, um processo só soma a memória de todos os pacotes; um por pacote devolve a
 * de cada um antes do próximo, e o pico passa a ser o do maior pacote (issue #36).
 *
 *   welt-eslint [--opção[=valor]...] [--] [arquivo ou pasta...]
 *
 * Sem caminho, a pasta atual. O valor de uma opção vai com `=`: o que não começa com `-`, e tudo
 * depois do `--`, é caminho.
 */
import { spawnSync } from "node:child_process";
import { existsSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { constants } from "node:os";
import { dirname, join, relative } from "node:path";

import { escapeGlob } from "./files.mjs";
import { TSCONFIG, tsconfigFiles } from "./git.mjs";

// O limite de memória de cada processo, a única declaração: vale para todo projeto, na máquina e na
// CI. Projeto que estoura divide o pacote; o limite não sobe por projeto.
const HEAP_LIMIT_MB = 3072;
const BASE_OPTIONS = ["--max-warnings=0", "--no-warn-ignored"];
// O que supõe um processo só: o arquivo de saída, que o projeto seguinte sobrescreveria, e o formato
// que é um documento inteiro, que sairia repetido.
const SINGLE_RUN_OPTION =
  /^(?:-o|--output-file(?:=|$)|(?:-f=?|--format=)(?:html|json|json-with-metadata)$)/;
const USAGE_ERROR = 2;

const hasTsconfig = (dir) => existsSync(join(dir, TSCONFIG));

/** A pasta com o `tsconfig.json` mais próximo, de `dir` para cima; a atual (`.`) é o limite. */
function projectOf(dir) {
  if (dir === "." || dir.startsWith("..")) {
    return ".";
  }
  return hasTsconfig(dir) ? dir : projectOf(dirname(dir));
}

/** Os projetos TypeScript abaixo de `folder`, sem o da própria pasta. */
function projectsBelow(folder) {
  // Com os que ainda não têm `git add`: o lint tipado abre o programa deles do mesmo jeito.
  const files = tsconfigFiles(folder, { untracked: true });
  const projects = files.map((file) => join(folder, dirname(file)));
  return [...new Set(projects)].filter((dir) => dir !== folder && hasTsconfig(dir)).sort();
}

/**
 * `path` como texto literal num caminho dado ao ESLint, que troca toda `\` por `/`: o escape de
 * `escapeGlob` não serve, e o caractere especial vai numa classe (`[[]id]`).
 */
const literalPath = (path) => path.replace(/[*?[{(]/g, "[$&]");

/**
 * O glob dos arquivos de `project`, com a busca a partir de `folder`. Com a pasta do projeto direto,
 * a busca começaria nela, e o `ignores` da config de cima não valeria (um fixture que a raiz ignora
 * seria lintado pela config dele). O `@(...)` faz do primeiro nível um glob, e a busca começar antes.
 */
function projectGlob(folder, project) {
  const [first, ...rest] = relative(folder, project).split("/").map(literalPath);
  return [literalPath(folder), `@(${first})`, ...rest, "**"].join("/");
}

/** Os argumentos do ESLint para cada projeto TypeScript que `paths` alcança. */
function groupByProject(paths) {
  const groups = new Map();
  const add = (project, path, nested, options) => {
    const group = groups.get(project) ?? { options: new Set(), paths: [] };
    const ignores = nested.map((dir) => `--ignore-pattern=${escapeGlob(dir)}/**`);
    for (const option of [...options, ...ignores]) {
      group.options.add(option);
    }
    group.paths.push(path);
    groups.set(project, group);
  };
  for (const path of paths) {
    const isFolder = statSync(path).isDirectory();
    const projects = isFolder ? projectsBelow(path) : [];
    // Dividida, uma parte pode não ter arquivo para lintar (a pasta só com configs de ferramenta).
    const options = projects.length > 0 ? ["--no-error-on-unmatched-pattern"] : [];
    add(projectOf(isFolder ? path : dirname(path)), path, projects, options);
    for (const project of projects) {
      const nested = projects.filter((dir) => dir.startsWith(`${project}/`));
      add(project, projectGlob(path, project), nested, options);
    }
  }
  return groups;
}

/** O ESLint do projeto (peer deste pacote). */
function eslintBin() {
  const manifest = createRequire(import.meta.url).resolve("eslint/package.json");
  return join(dirname(manifest), "bin", "eslint.js");
}

/** Roda o ESLint num projeto e devolve o código de saída. */
function lint(bin, project, args) {
  const { error, signal, status } = spawnSync(
    process.execPath,
    [`--max-old-space-size=${HEAP_LIMIT_MB}`, bin, ...args],
    { stdio: "inherit" },
  );
  if (error) {
    throw error;
  }
  if (signal === null) {
    return status;
  }
  // O Node aborta (SIGABRT) quando passa do limite de memória.
  const reason =
    signal === "SIGABRT"
      ? `: over the ${HEAP_LIMIT_MB} MB heap limit; split it into smaller packages, each with its own tsconfig.json`
      : "";
  console.error(`welt-eslint: ESLint was killed by ${signal} in \`${project}\`${reason}`);
  return 128 + constants.signals[signal];
}

/** As opções e os caminhos da linha de comando. */
function parseArgs(argv) {
  const separator = argv.indexOf("--");
  const end = separator === -1 ? argv.length : separator;
  const head = argv.slice(0, end);
  const tail = argv.slice(end + 1);
  return {
    options: head.filter((arg) => arg.startsWith("-")),
    given: [...head.filter((arg) => !arg.startsWith("-")), ...tail],
  };
}

function usageError(message) {
  console.error(`welt-eslint: ${message}`);
  return USAGE_ERROR;
}

function main(argv) {
  const { given, options } = parseArgs(argv);
  const missing = given.filter((path) => !existsSync(path));
  if (missing.length > 0) {
    return usageError(
      `no such file or folder: ${missing.join(", ")} (an option takes its value as --option=value)`,
    );
  }
  const paths = given.length > 0 ? given.map((path) => relative("", path) || ".") : ["."];
  const groups = groupByProject(paths);
  const singleRun = options.filter((option) => SINGLE_RUN_OPTION.test(option));
  if (groups.size > 1 && singleRun.length > 0) {
    return usageError(
      `${singleRun.join(", ")} needs a single tsconfig.json, and these paths have ${groups.size}: run one package at a time`,
    );
  }
  const bin = eslintBin();
  let worst = 0;
  for (const [project, group] of groups) {
    const args = [...BASE_OPTIONS, ...options, ...group.options, "--", ...group.paths];
    const code = lint(bin, project, args);
    // Interrompido por quem chamou: não segue para o próximo.
    if (code === 128 + constants.signals.SIGINT) {
      return code;
    }
    worst = Math.max(worst, code);
  }
  return worst;
}

process.exitCode = main(process.argv.slice(2));
