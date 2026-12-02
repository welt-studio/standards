# Débitos Técnicos — Histórico

## Segurança

### [Renovate] Alertas do Dependabot e Renovate: repensar quem avisa e quem corrige

- [x] **Severidade**: Baixa · `2026-11-16`
- **Arquivos**: `renovate/default.json5` (`vulnerabilityAlerts`, `osvVulnerabilityAlerts`),
  configuração de segurança dos repos no GitHub
- **Descrição**: hoje são duas peças.
  - **Alertas do Dependabot**, ligados nos repos: detectam a falha (inclusive em dependência
    indireta) e o GitHub avisa no `git push`.
  - **Renovate**: abre os PRs. As atualizações do Dependabot estão desligadas: sem
    `dependabot.yml`, e `automated-security-fixes` desligado.

  O Renovate lê os alertas do GitHub pelo `vulnerabilityAlerts`, mas não abriu PR para o `minimatch`
  (débito do `minimatch` no `TECH_DEBT.md`): a correção é major numa dependência indireta, fora da faixa dos pacotes que a
  pedem. O OSV do Renovate confere só dependência direta. A falha ficou visível só pelo aviso do
  GitHub, e o PO quer repensar a divisão entre os dois (`2026-11-16`).

- **Sugestão**: levantar com o PO:
  - se os alertas do Dependabot ficam como a fonte de detecção;
  - como uma falha indireta sem PR do Renovate vira trabalho: por exemplo, a auditoria semanal
    (`pnpm audit`) também no standards, ou uma regra do Renovate para `overrides`;
  - se alguma peça sobra.
- **Resolvido**: `2026-11-18` — decisão do PO: uma ferramenta só. Os alertas do Dependabot foram
  desligados nos 8 repos (e o CodeQL também). A dependência direta fica com o OSV do Renovate,
  com merge automático da correção com a CI verde. A indireta do JavaScript fica com o
  `security-fix` do `welt-studio/renovate`, que roda o `pnpm audit --fix` todo dia, abre o PR e faz
  o merge com a CI verde, e também tira os overrides que sobraram.

## Arquitetura / Design

### [Renovate] Regras de regex que existem só por causa do comichub e do nebulai

- [x] **Severidade**: Baixa · `2026-10-28`
- **Arquivos**: `renovate/default.json5`
- **Descrição**: dois `customManagers` do preset, que vale para todos os projetos, carregam padrão
  que só um projeto usa. No de uv, o `managerFilePatterns` `"/(^|/)scripts/[^/]+\\.m?js$/"` e o
  `matchStrings` `UV_VERSION\s*=\s*"…"` existem só pela constante do instalador do nebulai, que
  repete a versão do uv em vez de ler o `[tool.uv] required-version`. No de pnpm, o `matchStrings`
  `ARG PNPM_VERSION=…` existe só pelo Dockerfile do comichub, que declara a versão num `ARG` em
  vez do `FROM ghcr.io/pnpm/pnpm:<versão>` direto dos outros. Enquanto isso, o preset varre
  `scripts/*.mjs` de todo projeto e aceita `ARG PNPM_VERSION` como forma válida. No
  `eslint/index.mjs` e no `eslint/i18n.mjs` não há regra exclusiva de projeto: as listas de
  atributos e chamadas do i18n são genéricas (o comentário do pg-studio no `commonIgnores` só conta
  o caso que motivou o `**/`).
- **Sugestão**: corrigir nos projetos (débitos já registrados no TECH_DEBT de cada um): o
  instalador do nebulai lê o `required-version`, e o Dockerfile do comichub usa o `FROM` direto.
  Feito isso, sai do preset o terceiro padrão de arquivo e o terceiro `matchStrings` do uv, e o
  segundo `matchStrings` do pnpm.
- **Resolvido**: `2026-11-08` — o comichub passou a usar o `FROM ghcr.io/pnpm/pnpm:<versão>`
  direto, e o nebulai não tem mais o `UV_VERSION` no instalador. Saíram do preset o padrão
  `scripts/*.mjs` e os `matchStrings` do `UV_VERSION` e do `ARG PNPM_VERSION`.

### [uv] Versão do uv declarada duas vezes nos projetos (imagem Docker e `required-version`)

- [x] **Severidade**: Baixa · `2026-11-07`
- **Arquivos**: nos projetos, o Dockerfile (`ghcr.io/astral-sh/uv:<versão>`) e o `pyproject.toml`
  (`[tool.uv] required-version`)
- **Descrição**: o `COPY --from=` e o `FROM` não leem o `pyproject.toml`, então a versão do uv
  aparece nos dois lugares. O Renovate sobe os dois no mesmo PR (o regex do preset e o
  `group:allNonMajor`), mas nada reprova a divergência que alguém escrever à mão. Esta é a segunda
  metade do item 3 do comichub, que ficou fora do `python-base` e sem decisão.
- **Sugestão**: decisão do PO entre (a) uma checagem no `python-base` ou num hook próprio que
  compare a tag da imagem com o `required-version` e (b) aceitar as duas declarações, já que o
  Renovate as sobe juntas.
- **Resolvido**: `2026-11-08` — opção (a), decisão do PO: o `python-base` (`python-v1.1.0`) reprova a
  tag da imagem do uv que divergir do `required-version`, e o `pnpm-base` (`pnpm-v1.1.0`) faz o
  mesmo com a tag da imagem do pnpm contra o `packageManager`, que antes só o comichub conferia (no
  `frontend.yml`).

### [Pyright] Hook `pyright-django` para os stubs do Django

- [x] **Severidade**: Baixa · `2026-10-27`
- **Descrição**: proposta de pôr no standards um hook opt-in com a configuração de Pyright para
  projeto Django (stubs `django-types`/`djangorestframework-stubs`), depois da comparação
  Pyright × Pyrefly × mypy, em que o padrão ficou no Pyright.
- **Sugestão**: hook `pyright-django` no `.pre-commit-hooks.yaml`, usado só por projeto Django.
- **Resolvido**: `2026-10-30` — Descartado (decisão do PO): o comichub, único projeto Django,
  resolveu os stubs no próprio projeto, e um hook que só um projeto usa vai contra o padrão único.
  Volta a valer se um segundo projeto Django entrar.

## DX (Developer Experience)

### [ESLint] O teste do pacote só confere as regras da lista `COVERED_RULES`

- [x] **Severidade**: Média · `2026-12-02`
- **Arquivos**: `eslint/test/architecture.test.mjs`
- **Descrição**: os dois testes do fixture filtram as mensagens pela lista `COVERED_RULES`. Uma regra
  fora dela que fica mais estrita numa versão nova de plugin passa verde aqui e só quebra nos projetos
  depois da tag. Foi o `import-x/order` na `eslint-v6.1.1` (`2026-12-01`): o check de padrão ficou
  vermelho em 3 projetos, e o próprio fixture já tinha um arquivo fora de ordem que o filtro escondia.
- **Sugestão**: tirar a lista e conferir todas as regras em todo o fixture: o `EXPECTED` passa a listar
  toda mensagem de cada arquivo, e o resto do fixture tem de passar limpo no padrão inteiro. Custa uma
  limpeza única do fixture.
- **Resolvido**: `2026-12-02` — A lista saiu: o fixture e os casos de texto conferem todas as regras.
  A limpeza foi o `vitest` nas `devDependencies` do pacote (os testes do fixture o viam como `any` e
  reprovavam nas `no-unsafe-*`), a declaração do `*.css?inline` no `vite-env.d.ts` e o
  `void-value.ts` sem o `return` inútil. Conferido com uma variável sem uso: reprova no
  `no-unused-vars`, que não estava na lista.
