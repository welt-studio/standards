"""As fontes de cada lockfile (`hooks/sources.py`): o que é aprovado, o que é preso por hash ou
commit e os estilos do `pnpm-lock.yaml`. `uv run pytest` na raiz deste repo."""

from pathlib import Path

import pytest

import run_audit
from sources import approved_sources, registry_problems, source_problems

COMMIT = "04914c20d261ef0e01cdcff20d0e831a6536d565"
STANDARDS = "https://codeload.github.com/welt-studio/standards/tar.gz"
PNPM = """\
lockfileVersion: '9.0'

packages:

  '{name}':
    {resolution}
    engines: {{node: '>=18'}}
"""
NODE = """\
packages:

  node@runtime:26.15.0:
    resolution:
      type: variations
      variants:
        - resolution:
            archive: tarball
            bin:
              node: bin/node
            integrity: sha256-LU4G=
            type: binary
            url: https://nodejs.org/download/release/v26.15.0/node.tar.gz
          targets:
            - cpu: arm64
        - resolution:
            archive: tarball
            integrity: sha256-beYi=
            type: binary
            url: https://{host}/download/release/v26.15.0/node.tar.gz
          targets:
            - cpu: x64
"""


def problems(folder: Path, tool: str, text: str, *accepted: str) -> list[str]:
    lock = folder / run_audit.LOCKFILES[tool]
    lock.write_text(text, encoding="utf-8")
    allowed = [*approved_sources()[tool], *accepted]
    found = source_problems(lock, run_audit.SOURCES[tool], allowed)
    return [problem.removeprefix(f"{lock}: ") for problem in found]


def test_every_lockfile_has_approved_sources() -> None:
    assert approved_sources().keys() == run_audit.LOCKFILES.keys() == run_audit.SOURCES.keys()


@pytest.mark.parametrize(
    ("resolution", "expected"),
    [
        ("resolution: {integrity: sha512-a==}", []),
        # O estilo que o Prettier escreve.
        ("resolution:\n      {\n        integrity: sha512-a==,\n      }", []),
        ("resolution: {directory: ../ui, type: directory}", []),
        ("resolution: {integrity: sha512-a==, tarball: file:vendor/a.tgz}", []),
        (f"resolution: {{gitHosted: true, tarball: {STANDARDS}/{COMMIT}}}", []),
        (
            f"resolution: {{gitHosted: true, tarball: {STANDARDS}/main}}",
            [f"a@1.0.0: no hash or commit: {STANDARDS}/main"],
        ),
        (
            "resolution: {integrity: sha512-a==, tarball: https://npm.example.com/a.tgz}",
            ["a@1.0.0: source not approved: https://npm.example.com/a.tgz"],
        ),
        (
            "resolution:\n      {\n        tarball: 'https://npm.example.com/a.tgz',\n      }",
            ["a@1.0.0: source not approved: https://npm.example.com/a.tgz"],
        ),
        (
            f"resolution: {{commit: {COMMIT}, repo: git@github.com:evil/a.git, type: git}}",
            ["a@1.0.0: source not approved: git@github.com:evil/a.git"],
        ),
        ("resolution: {surprise: yes}", ["a@1.0.0: source not recognized"]),
        # Formas que o pnpm não escreve: reprovam, ou são lidas, mas não passam caladas.
        ("resolution: *shared", ["a@1.0.0: source not recognized"]),
        (r'resolution: {integrity: h, "\x74arball": x}', ["a@1.0.0: source not recognized"]),
        ("engines: {node: '>=18'}", ["a@1.0.0: source not recognized"]),
        (
            'resolution: {integrity: h, "tarball": "https://npm.example.com/a.tgz"}',
            ["a@1.0.0: source not approved: https://npm.example.com/a.tgz"],
        ),
    ],
)
def test_pnpm_resolutions(tmp_path: Path, resolution: str, expected: list[str]) -> None:
    text = PNPM.format(name="a@1.0.0", resolution=resolution)
    assert problems(tmp_path, run_audit.PNPM, text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "packages:\n  a@1.0.0: {resolution: {tarball: https://npm.example.com/a.tgz}}\n",
        "packages: {a@1.0.0: {resolution: {tarball: https://npm.example.com/a.tgz}}}\n",
        "packages:\n    a@1.0.0:\n        resolution: {surprise: yes}\n",
    ],
)
def test_an_unknown_layout_does_not_pass(tmp_path: Path, text: str) -> None:
    found = problems(tmp_path, run_audit.PNPM, text)
    assert [problem.rsplit(": ", 1)[1] for problem in found] == ["source not recognized"]


@pytest.mark.parametrize(
    ("name", "text", "hosts"),
    [
        (".npmrc", "registry=https://registry.npmjs.org/\nhoist=true\n", []),
        (".npmrc", "# registry=https://npm.example.com\n", []),
        (
            ".npmrc",
            "//npm.example.com/:_authToken=${TOKEN}\n@acme:registry = https://npm.example.com/\n",
            ["npm.example.com"],
        ),
        (".npmrc", "registry=${REGISTRY}\n", ["${REGISTRY}"]),
        ("pnpm-workspace.yaml", "# do registry: nada\nminimumReleaseAge: 10080\n", []),
        ("pnpm-workspace.yaml", "registry: https://registry.npmjs.org # o padrão\n", []),
        ("pnpm-workspace.yaml", "registry: 'https://npm.example.com'\n", ["npm.example.com"]),
        (
            "pnpm-workspace.yaml",
            "registries:\n  '@acme': https://npm.example.com/\nhoist: true\n",
            ["npm.example.com"],
        ),
        (
            "pnpm-workspace.yaml",
            "namedRegistries: { acme: 'https://npm.example.com/' }\n",
            ["npm.example.com"],
        ),
    ],
)
def test_registries(tmp_path: Path, name: str, text: str, hosts: list[str]) -> None:
    config = tmp_path / name
    config.write_text(text, encoding="utf-8")
    found = registry_problems([config], approved_sources()[run_audit.PNPM])
    assert found == [f"{config}: registry not approved: {host}" for host in hosts]


def test_pnpm_reads_each_node_binary(tmp_path: Path) -> None:
    approved = NODE.format(host="unofficial-builds.nodejs.org")
    assert problems(tmp_path, run_audit.PNPM, approved) == []
    url = "https://node.example.com/download/release/v26.15.0/node.tar.gz"
    assert problems(tmp_path, run_audit.PNPM, NODE.format(host="node.example.com")) == [
        f"node@runtime:26.15.0: source not approved: {url}"
    ]


@pytest.mark.parametrize(
    "url",
    [
        "https://codeload.github.com/welt-studio-evil/a/tar.gz",
        "https://codeload.github.com/welt-studio/../evil/a/tar.gz",
        "https://codeload.github.com/welt-studio/%2E%2E/evil/a/tar.gz",
        "https://codeload.github.com@evil.example.com/welt-studio/a",
        "http://codeload.github.com/welt-studio/a",
    ],
)
def test_a_lookalike_url_is_not_approved(tmp_path: Path, url: str) -> None:
    text = PNPM.format(name="a@1.0.0", resolution=f"resolution: {{integrity: h, tarball: {url}}}")
    assert problems(tmp_path, run_audit.PNPM, text) == [f"a@1.0.0: source not approved: {url}"]


def uv_package(source: str, wheel: str = "") -> str:
    return f'[[package]]\nname = "a"\nsource = {{ {source} }}\n{wheel}'


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (uv_package('virtual = "."'), []),
        (uv_package('path = "vendor/a.whl"'), []),
        (
            uv_package(
                'registry = "https://pypi.org/simple"',
                'wheels = [{ url = "https://files.pythonhosted.org/a.whl", hash = "sha256:a" }]',
            ),
            [],
        ),
        (
            uv_package(
                'registry = "https://pypi.org/simple"',
                'wheels = [{ url = "https://files.pythonhosted.org/a.whl" }]',
            ),
            ["a: no hash or commit: https://files.pythonhosted.org/a.whl"],
        ),
        (
            uv_package(
                'registry = "https://pypi.org/simple"',
                'sdist = { url = "https://evil.example.com/a.tar.gz", hash = "sha256:a" }',
            ),
            ["a: source not approved: https://evil.example.com/a.tar.gz"],
        ),
        (
            uv_package('registry = "https://pypi.org.example.com/simple"'),
            ["a: source not approved: https://pypi.org.example.com/simple"],
        ),
        (
            uv_package('url = "https://evil.example.com/a.whl"'),
            ["a: source not approved: https://evil.example.com/a.whl"],
        ),
    ],
)
def test_uv_sources(tmp_path: Path, text: str, expected: list[str]) -> None:
    assert problems(tmp_path, run_audit.PIP, text) == expected


def test_the_files_of_one_package_are_one_problem(tmp_path: Path) -> None:
    wheels = ", ".join(
        f'{{ url = "https://evil.example.com/{n}.whl", hash = "sha256:a" }}' for n in range(3)
    )
    text = uv_package('registry = "https://pypi.org/simple"', f"wheels = [{wheels}]")
    assert problems(tmp_path, run_audit.PIP, text) == [
        "a: source not approved: https://evil.example.com/0.whl"
    ]


def test_an_accepted_git_source_still_needs_the_commit(tmp_path: Path) -> None:
    stubs = "https://github.com/typeddjango/djangorestframework-stubs"
    pinned = uv_package(f'git = "{stubs}?rev={COMMIT}#{COMMIT}"')
    assert problems(tmp_path, run_audit.PIP, pinned, stubs) == []
    branch = uv_package(f'git = "{stubs}?branch=main"')
    assert problems(tmp_path, run_audit.PIP, branch, stubs) == [
        f"a: no hash or commit: {stubs}?branch=main"
    ]


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ("", []),
        (
            'source = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "a"',
            [],
        ),
        (
            'source = "registry+https://github.com/rust-lang/crates.io-index"',
            ["a: no hash or commit: https://github.com/rust-lang/crates.io-index"],
        ),
        (
            'source = "sparse+https://crates.example.com/index/"\nchecksum = "a"',
            ["a: source not approved: https://crates.example.com/index/"],
        ),
    ],
)
def test_cargo_sources(tmp_path: Path, fields: str, expected: list[str]) -> None:
    text = f'version = 4\n\n[[package]]\nname = "a"\n{fields}\n'
    assert problems(tmp_path, run_audit.CARGO, text) == expected
