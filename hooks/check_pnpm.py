#!/usr/bin/env python3
"""Hook `pnpm-base`: confere no projeto a política de pnpm do padrão: scripts, confiança e catálogo.

Nenhuma dependência roda script de instalação e o projeto só se instala pelo pnpm, na versão do
projeto, com duas declarações (README, "pnpm: scripts de instalação das dependências"):
`strictDepBuilds: false` no `pnpm-workspace.yaml`, sem `allowBuilds`, e `devEngines.packageManager`
com o pnpm, a versão exata e `onFail: "download"` no `package.json`. O hook reprova, com o motivo,
quando uma delas falta ou quando volta o que elas substituem, inclusive o `packageManager`: seria a
segunda declaração da versão do pnpm.

O `trustPolicy: no-downgrade` faz o pnpm recusar a versão publicada com menos garantia de origem que
as anteriores do pacote. A exceção do projeto (`trustPolicyExclude`) é de uma versão exata: só o
nome desligaria a conferência do pacote para sempre.

O pacote que está no catálogo do `pnpm-workspace.yaml` tem a versão só lá: o `package.json` do
workspace que o declara com faixa própria fica para trás quando o catálogo sobe, e o pnpm instala
duas versões (duas cópias do React quebram os hooks). Vale para toda seção, inclusive a
`peerDependencies`: o pnpm a instala para o próprio pacote (`autoInstallPeers`, o padrão dele).

Com catálogo, o `pnpm-workspace.yaml` começa por uma chave, e não por comentário: ao atualizar o
catálogo, o Renovate regrava o arquivo sem os comentários de antes da primeira chave.

A tag da imagem `ghcr.io/pnpm/pnpm` nos Dockerfiles versionados é a cópia dessa versão: o hook
reprova a que divergir, a tag por variável e a imagem sem tag. Python stdlib, sem dependências.

Uso: `check_pnpm.py [pasta]`, com a pasta do `pnpm-workspace.yaml` (relativa à raiz) quando ele não
está na raiz, como em `frontend/`.
"""

import json
import re
import sys
from pathlib import Path

import dockerfiles
from parsed import Table, table
from sources import PACKAGE_JSON, PNPM_LOCKFILE, WORKSPACE
from yaml_lines import MAPPING, Entry, Line, children, meaningful_lines, strip_comment, top_level

HOOK = "pnpm-base"
PNPM_IMAGE = "ghcr.io/pnpm/pnpm"
# A versão exata: faixa deixaria o pnpm de cada máquina (e o da CI) escolher uma diferente.
EXACT_VERSION = re.compile(r"\d+\.\d+\.\d+")

# Chave de primeiro nível do YAML (coluna 0), com o valor e um comentário opcional: basta para as
# configurações, e a stdlib não tem YAML. O catálogo tem um nível a mais e é lido pelo `yaml_lines`.
TOP_LEVEL_KEY = re.compile(
    r"^(?P<quote>[\"']?)(?P<key>[A-Za-z][\w-]*)(?P=quote)\s*:(?P<value>[^#]*)"
)

# As chaves obrigatórias e o valor de cada uma, nas formas em que o YAML o aceita: o texto pode vir
# entre aspas, e o booleano não (seria texto).
REQUIRED_KEYS = {
    "strictDepBuilds": ("false",),
    "trustPolicy": ("no-downgrade", '"no-downgrade"', "'no-downgrade'"),
}
TRUST_EXCLUDE = "trustPolicyExclude"
# Uma entrada da lista: `- pacote@1.2.3`, com ou sem aspas e escopo.
EXACT_ENTRY = re.compile(rf"-\s+([\"']?)@?[^@\s\"']+@{EXACT_VERSION.pattern}(?:-[\w.-]+)?\1")

CATALOG_PROTOCOL = "catalog:"
DEPENDENCY_SECTIONS = (
    "dependencies",
    "devDependencies",
    "optionalDependencies",
    "peerDependencies",
)

# O que a política substitui: lista de pacotes (cada `true` liberaria as versões futuras), e os
# desligamentos que pulam também os scripts do projeto sem avisar o que foi pulado.
FORBIDDEN_KEYS = {
    "allowBuilds": "sem `allowBuilds`: pacote fora dele nunca roda script",
    "onlyBuiltDependencies": "sem `onlyBuiltDependencies` (a lista antiga, removida no pnpm 11)",
    "dangerouslyAllowAllBuilds": "sem `dangerouslyAllowAllBuilds`: liberaria todo script",
    "ignoreScripts": "sem `ignoreScripts`: o `strictDepBuilds: false` já não roda nada e avisa",
    "trustPolicyIgnoreAfter": f"no `trustPolicyIgnoreAfter`: list the version in `{TRUST_EXCLUDE}`",
    "sharedWorkspaceLockfile": "no `sharedWorkspaceLockfile`: one lockfile lists every package",
    "trustLockfile": "no `trustLockfile`: it skips the `trustPolicy` check of the lockfile",
}


def top_level_keys(text: str) -> dict[str, str]:
    keys: dict[str, str] = {}
    for line in text.splitlines():
        match = TOP_LEVEL_KEY.match(line)
        if match:
            keys[match["key"]] = match["value"].strip()
    return keys


def trust_exclude_problems(text: str) -> list[str]:
    """As exceções do `trustPolicy` que não são de uma versão exata, ou sem o motivo num comentário
    (na linha de cima ou no fim da dela)."""
    problems: list[str] = []
    inside = explained = False
    for line in text.splitlines():
        content = line.strip()
        if match := TOP_LEVEL_KEY.match(line):
            inside = match["key"] == TRUST_EXCLUDE
            entry = match["value"].strip()
        else:
            entry = strip_comment(content)
        if inside and entry:
            if not EXACT_ENTRY.fullmatch(entry):
                problems.append(f"`{TRUST_EXCLUDE}`: one `- <package>@<x.y.z>` per line: {entry}")
            elif not explained and entry == content:
                problems.append(f"`{TRUST_EXCLUDE}`: the reason in a comment: {entry}")
        explained = content.startswith("#")
    return [f"{WORKSPACE}: {problem}" for problem in problems]


def workspace_problems(text: str) -> list[str]:
    keys = top_level_keys(text)
    return [
        *(
            f"{WORKSPACE}: `{key}: {values[0]}`"
            for key, values in REQUIRED_KEYS.items()
            if keys.get(key) not in values
        ),
        *(f"{WORKSPACE}: {reason}" for key, reason in FORBIDDEN_KEYS.items() if key in keys),
        *trust_exclude_problems(text),
    ]


def catalog_entries(lines: list[Line]) -> list[Entry]:
    """O `catalog` e o `catalogs` do `pnpm-workspace.yaml`."""
    return top_level(lines, "catalog") + top_level(lines, "catalogs")


def leading_comment_problems(workspace: Path) -> list[str]:
    """O comentário de antes da primeira chave, no arquivo com catálogo."""
    # `utf-8-sig`: a marca de ordem de bytes no começo esconderia o `#`.
    text = workspace.read_text(encoding="utf-8-sig")
    if not catalog_entries(meaningful_lines(text)):
        return []
    for raw in text.splitlines():
        content = strip_comment(raw)
        if MAPPING.match(content):
            break
        if content != raw.rstrip():
            return [f"{workspace}: move it below the first key: {raw[len(content) :].strip()}"]
    return []


def workspace_members(lockfile: str) -> list[str]:
    """As pastas dos pacotes do workspace, relativas à dele: as que o pnpm gravou no lockfile. O
    `packages:` tem padrões e exclusões que só o pnpm resolve, e um `package.json` de teste fora
    dele não segue o catálogo."""
    lines = meaningful_lines(lockfile)
    importers = top_level(lines, "importers")
    return sorted({member.key for entry in importers for member in children(lines, entry)})


def own_range_problems(path: Path, names: set[str]) -> list[str]:
    """As dependências do catálogo que o `package.json` declara com faixa própria."""
    try:
        package = table(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as error:
        return [f"{path}: not valid JSON: {error}"]
    return [
        f'{path}: `{section}`: "{name}": "{CATALOG_PROTOCOL}", not "{spec}"'
        for section in DEPENDENCY_SECTIONS
        for name, spec in table(package.get(section)).items()
        if name in names and not str(spec).startswith(CATALOG_PROTOCOL)
    ]


def catalog_problems(folder: Path) -> list[str]:
    """As dependências do catálogo com faixa própria, em todo `package.json` do workspace."""
    workspace = folder / WORKSPACE
    lines = meaningful_lines(workspace.read_text(encoding="utf-8"))
    roots = catalog_entries(lines)
    named = [entry for entry in roots if entry.key != "catalog"]
    catalogs = [entry for entry in roots if entry.key == "catalog"]
    catalogs += [catalog for entry in named for catalog in children(lines, entry)]
    # Escrito numa linha só, o catálogo passaria sem ser lido.
    inline = [entry for entry in (*named, *catalogs) if entry.value not in {"", "{}"}]
    if inline:
        return [
            f"{workspace}: `{entry.key}`: one catalog package per line, not `{entry.value}`"
            for entry in inline
        ]
    names = {package.key for catalog in catalogs for package in children(lines, catalog)}
    if not names:
        return []
    lockfile = folder / PNPM_LOCKFILE
    if not lockfile.is_file():
        return [f"{lockfile}: missing, so the workspace packages are unknown"]
    members = workspace_members(lockfile.read_text(encoding="utf-8"))
    paths = [folder / member / PACKAGE_JSON for member in members]
    # Pacote já apagado da pasta e ainda no lockfile: quem acusa é o `--frozen-lockfile`.
    return [item for path in paths if path.is_file() for item in own_range_problems(path, names)]


def pnpm_version(package: Table) -> str | None:
    """A versão do pnpm do projeto: a do `devEngines.packageManager`, quando é exata."""
    version = table(table(package.get("devEngines")).get("packageManager")).get("version")
    return version if isinstance(version, str) and EXACT_VERSION.fullmatch(version) else None


def package_problems(package: Table) -> list[str]:
    manager = table(table(package.get("devEngines")).get("packageManager"))
    problems: list[str] = []
    if not (
        manager.get("name") == "pnpm"
        and manager.get("onFail") == "download"
        and pnpm_version(package) is not None
    ):
        expected = '{ "name": "pnpm", "version": "<x.y.z>", "onFail": "download" }'
        problems.append(
            f"package.json: `devEngines.packageManager` = {expected} (o pnpm baixa essa versão, "
            "e o npm recusa o projeto)"
        )
    if "packageManager" in package:
        problems.append(
            "package.json: sem `packageManager`: a versão do pnpm fica só no "
            "`devEngines.packageManager`"
        )
    return problems


def image_problems(paths: list[str], package: Table, package_path: Path) -> list[str]:
    """A tag da imagem do pnpm contra a versão do projeto, quando a imagem é usada."""
    if not any(PNPM_IMAGE in line for path in paths for _, line in dockerfiles.lines(path)):
        return []
    version = pnpm_version(package)
    if version is None:
        # O `package_problems` já acusa a versão que falta; sem ela, não há com o que comparar.
        return []
    source = f"`devEngines.packageManager` de {package_path}"
    return dockerfiles.tag_problems(paths, PNPM_IMAGE, version, source)


def report(header: str, problems: list[str]) -> None:
    if problems:
        sys.stderr.write(f"{HOOK}: {header}:\n")
        sys.stderr.writelines(f"  - {item}\n" for item in problems)


def main(args: list[str]) -> int:
    if len(args) > 1:
        sys.stderr.write("uso: check_pnpm.py [pasta]\n")
        return 2
    folder = Path(*args)
    workspace = folder / WORKSPACE
    package = folder / PACKAGE_JSON
    missing = [str(path) for path in (workspace, package) if not path.is_file()]
    if missing:
        sys.stderr.write(f"{HOOK}: não existe: {', '.join(missing)}\n")
        return 1
    try:
        manifest = table(json.loads(package.read_text(encoding="utf-8")))
    except json.JSONDecodeError as error:
        sys.stderr.write(f"{HOOK}: {package} não é JSON válido: {error}\n")
        return 1
    found = workspace_problems(workspace.read_text(encoding="utf-8")) + package_problems(manifest)
    report("fora do padrão de instalação da Welt Studio", [f"falta {item}" for item in found])
    catalog = catalog_problems(folder)
    report("the version of a catalog package lives only in the catalog", catalog)
    comments = leading_comment_problems(workspace)
    report(
        "Renovate deletes the comments above the first key when it updates the catalog", comments
    )
    paths = dockerfiles.dockerfile_paths(HOOK)
    images = [] if paths is None else image_problems(paths, manifest, package)
    report("imagem do pnpm fora da versão do projeto", images)
    return 1 if found or catalog or comments or images or paths is None else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
