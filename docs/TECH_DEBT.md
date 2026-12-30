# Débitos Técnicos

## Segurança

### [ESLint] `minimatch` 10 vulnerável no pacote do ESLint (GHSA-g3hv-75wg-m249)

- [ ] **Severidade**: Média · `2026-11-16`
- **Arquivos**: `package.json`, `eslint/package.json`, `pnpm-workspace.yaml`, `pnpm-lock.yaml`
- **Descrição**: o `minimatch` < 11.0.1 tem negação de serviço por glob (alerta moderado no
  `main`). O risco é baixo: o atacante precisa controlar o padrão de glob, e no lint quem escreve os
  padrões somos nós. Cinco pacotes puxam o 10.2.6:
  - `eslint` 10.12.0: corrigido na 10.15.0 (2026-11-13);
  - `@eslint/config-array` 0.23.5: corrigido na 0.23.6 (2026-11-13);
  - `@typescript-eslint/typescript-estree` 8.72.0: corrigido na 8.73.0 (2026-11-16);
  - `eslint-plugin-import-x` 4.18.1 (na `eslint-v6.1.1`): aceita o 11 do override;
  - `eslint-plugin-jsx-a11y-x` 0.2.0: sem correção (a última versão é de maio e ainda pede
    `^10.2.5`).

  Decisão do PO (`2026-11-16`): esperar as versões completarem os 7 dias da política, sem exceção de
  idade. Substituída em `2026-11-18`: a política é "7 dias, exceto para segurança", e vale também
  para o `security-fix`. As versões corrigidas não precisam mais esperar o `2026-11-23`.

- **Sugestão**:
  1. subir `eslint` e `typescript-eslint`;
  2. o `eslint-plugin-jsx-a11y-x` não tem correção: o override do `minimatch` não é à mão. O
     `security-fix` do `welt-studio/renovate` já abre o PR com ele todo dia;
  3. publicar a `eslint-v6.1.1` e conferir que o `pnpm audit` da CI passou. Os alertas do
     Dependabot estão desligados: a verificação é a auditoria, não o GitHub.

### [pre-commit] Projetos sem o `gitleaks-history`: segredo com `--no-verify` chega à `main`

- [ ] **Severidade**: Alta · `2026-11-18`
- **Arquivos**: nos projetos, `.pre-commit-config.yaml` e o workflow da CI
- **Descrição**: o hook `gitleaks` varre só o stage (`gitleaks git --pre-commit --staged`,
  `pass_filenames: false`). Na CI e no `pre-push` o stage está vazio, então o
  `pre-commit run --all-files` passa sem varrer nada. Reproduzido em `2026-11-18`: um commit com um
  token falso feito com `--no-verify` passou no `--all-files`. O padrão ganhou o `gitleaks-history`
  (o mesmo `rev`, `entry: gitleaks git --redact --verbose --log-opts=HEAD`, `always_run: true`,
  `stages: [manual]`), que reprova esse commit. Achado pelo /code-review do shapeshifter-studio.

  Situação em `2026-11-18`:
  - **commitado**: comichub, welt-studio, flowbit, pg-studio e nebulai;
  - em todos, o hook está verde no histórico do `HEAD`. O
    comichub e o pg-studio ganharam um `.gitleaksignore` (decisão do PO): no comichub, 4 achados
    antigos (chave do certificado de dev `CN=localhost` e a licença do lightGallery); no pg-studio,
    653 `hashed_secret` do `.secrets.baseline` do detect-secrets;
  - **shapeshifter-studio**: aplicado no working tree, fora do stage, porque os dois arquivos estão
    em stage num commit grande de outra sessão (`_ci.yml` no lugar do `standards.yml`); histórico
    limpo. Ele dizia que o `pre-push` pegava o `--no-verify`, mas no push também não há stage.

- **Sugestão**: commitar o shapeshifter depois do commit em aberto lá. O que cada projeto
  recebeu, como no standards:
  1. copiar o bloco `gitleaks-history` do `.pre-commit-config.yaml` deste repo;
  2. no workflow, `fetch-depth: 0` no `actions/checkout` e o passo
     `uv run pre-commit run --hook-stage manual gitleaks-history`;
  3. rodar o hook localmente antes do PR. Se houver achado, segredo real é rotacionado; falso
     positivo vai para o `.gitleaksignore` pelo fingerprint;
  4. no shapeshifter, corrigir também a promessa sobre o `pre-push`.

## Produção / Infra

### [Release] Nada impede cortar tag `v*` à mão, fora do workflow `Release`

- [ ] **Severidade**: Média · `2026-12-02`
- **Arquivos**: `.github/workflows/release.yml`
- **Descrição**: o `Release` só cria a tag com a CI do commit verde, mas qualquer um com escrita no
  repo (inclusive o `gh` do agente, que age como o PO) ainda pode dar `git push` de uma tag `v*` em
  commit vermelho, que é como a `eslint-v6.1.1` saiu. O ruleset de tag não aceita o GitHub Actions
  como exceção ("must be part of the ruleset source or owner organization"), e o PO decidiu
  (`2026-12-02`) ficar sem ruleset por ora, no combinado. Custo: a garantia de "tag só com CI verde"
  depende de ninguém esquecer.
- **Sugestão**: chave de deploy só do `standards`, com escrita, guardada como segredo
  (`RELEASE_DEPLOY_KEY`); o `release.yml` faz o checkout e o push da tag com ela, e um ruleset de tag
  `v*` (criação, atualização e remoção) tem essa chave como única exceção.

### [Renovate] `rustsec/audit-check` fora do Renovate, preso num commit do `main`

- [ ] **Severidade**: Média · `2026-10-28`
- **Arquivos**: `renovate/default.json5`
- **Descrição**: a última release do `rustsec/audit-check` é a v2.0.0 (2024), que roda em Node 20,
  e o GitHub está tirando o Node 20 dos runners. A migração para Node 24 (rustsec/audit-check#48)
  entrou no `main` em 2026-03-20, mas ainda não saiu em tag (conferido em 2026-10-28). Os projetos
  usam a action fixada no commit do `main`, e a regra `enabled: false` do preset impede o Renovate
  de propô-la: correção de segurança da própria action, ou release nova, não chega a ninguém
  sozinha.
- **Sugestão**: quando sair release com Node 24, tirar a regra do preset; o Renovate passa a
  fixar a action pelo SHA da tag, como as outras (`helpers:pinGitHubActionDigests`). Até lá,
  conferir a cada rodada semanal se a release saiu.

### [Cargo] `field-offset` 0.3.8 entrou antes dos 7 dias da política (exceção do PO)

- [ ] **Severidade**: Média · `2026-12-28`
- **Arquivos**: no nebul-ai, `packages/desktop/src-tauri/Cargo.lock`
- **Descrição**: o autor do `field-offset` retirou do crates.io todas as versões até a 0.3.7, e o
  `cargo audit --deny yanked` reprova a que estava no lockfile (0.3.6). A única válida é a 0.3.8, de
  `2026-12-27`, que corrige um uso de memória já liberada em código seguro. Ele é indireto (vem do
  `gtk`, pelo Tauri), então não há troca. O PO decidiu (`2026-12-28`) subir já, em vez de deixar o
  projeto parado até `2027-01-03`. O código da mudança foi lido antes. Custo: a versão tem um dia, e a
  regra dos 7 dias existe para não pegar versão nova com defeito ou comprometida.
- **Sugestão**: a partir de `2027-01-03`, conferir se a 0.3.8 continua válida e sem aviso no RustSec, e
  mover esta entrada para o histórico. Se sair outra por defeito, subir pela política normal.

### [Renovate] A idade mínima de 7 dias não alcança o que o `Cargo.lock` puxa junto

- [ ] **Severidade**: Média · `2026-12-25`
- **Arquivos**: `renovate/default.json5` (`minimumReleaseAge`), `hooks/run_audit.py`
- **Descrição**: no JavaScript e no Python, o pnpm (`minimumReleaseAge`) e o uv (`exclude-newer`)
  recusam versão nova demais também nas dependências indiretas. No Rust não há equivalente: o
  Renovate espera os 7 dias da dependência que sobe, e o cargo escolhe a versão mais nova de tudo o
  que ela arrasta. Medido em `2026-12-25`, com a data de cada versão no crates.io: o PR #25 do
  hyleumworks-studio trazia o `glam` 0.34.4 (4 dias) e o `wasm-bindgen` 0.2.131 com a família dele
  (1 dia), e a subida do `wgpu` 31 no ylem, o `pastey` 0.2.4 (do mesmo dia). Nos dois casos a
  correção foi à mão, com `cargo update --precise`. Vale para o PR agrupado e para o lockfile de
  segunda, que têm merge automático.
- **Sugestão**: primeiro conferir se o cargo já tem uma opção estável para isso. Se não, uma trava no
  hook `audit`: cada par crate e versão que entrou no `Cargo.lock` em relação à `main` com menos de 7
  dias no crates.io reprova, com a mesma exceção com validade das outras auditorias. É regra nova:
  espera o fim do congelamento (`2027-01-11`) ou a decisão do PO.

### [Renovate] A atualização semanal do lockfile pula versão maior de faixa sem teto

- [ ] **Severidade**: Média · `2026-12-30`
- **Arquivos**: `renovate/default.json5` (`lockFileMaintenance`), o `pyproject.toml` dos projetos
- **Descrição**: versão maior pede revisão, mas a dependência Python declarada só com piso
  (`stripe>=15.3.0`) sobe para a maior nova dentro do PR semanal do lockfile, que tem merge
  automático com a CI verde. Medido em `2026-12-30`, no PR #142 do shapeshifter-studio: Stripe 15 para
  17, Sentry 2 para 3 (que tirou o `send_default_pii`, a trava de dado pessoal) e `cryptography` 50
  para 51. Ali o Pyright reprovou; sem mudança de tipo, entraria sozinho.
- **Sugestão**: teto de versão maior nas dependências diretas dos projetos (`>=15.3,<16`), para a maior
  sair no PR próprio dela, e uma trava no hook `python-base` que cobre o teto. A trava é regra nova:
  espera o fim do congelamento (`2027-01-11`) ou a decisão do PO.

### [Vitest] `jsdom` preso antes da 31.3

- [ ] **Severidade**: Baixa · `2026-12-26`
- **Arquivos**: `vitest/package.json`, `renovate/default.json5`
- **Descrição**: com o `jsdom` 31.3.0, o Vitest 5.1.2 não lê `Blob` ("Vitest cannot read the bytes of a
  jsdom Blob"), e o preflight da v15 reprovou o pg-studio e o welt-studio. A correção
  (vitest-dev/vitest#12353) entrou em `2026-12-21`, ainda sem versão estável.
- **Sugestão**: quando sair o Vitest com a correção, subir para ela o mínimo do `vitest` e do
  `@vitest/coverage-v8` nos `peerDependencies` do pacote, tirar a regra do `jsdom` do preset e deixar o
  Renovate subi-lo.

### [Renovate] O Rust não se propõe nos projetos

- [ ] **Severidade**: Média · `2026-12-26`
- **Arquivos**: `renovate/default.json5`
- **Descrição**: desde a versão mínima do Rust (v15), cada projeto escolhe a sua no `channel`, mas o
  Renovate não a propõe. O preset vale nos projetos já no merge, sem tag, e até a v14 o `rust-base`
  desfaz outra versão: o PR ficaria vermelho.
- **Sugestão**: com os quatro projetos com Rust na v15 (hyleumworks-studio, nebul-ai,
  shapeshifter-studio e ylem), manter a regra só no standards (a mínima é do PO) e pôr nos projetos
  um grupo próprio, com a imagem `rust:` do Dockerfile junto.

### [Renovate] Merge automático sem a CI cobrir imagem Docker e docker-compose (risco aceito)

- [ ] **Severidade**: Média · `2026-11-18`
- **Arquivos**: `renovate/default.json5` (o `automerge`); nos projetos,
  os workflows de CI
- **Descrição**: o PO religou o merge automático de patch, minor e lockfile (`2026-11-18`) sabendo
  que o motivo que o desligou em `2026-10-23` continua em parte: a CI de alguns projetos não monta a
  imagem Docker em PR, Dockerfile de produção e docker-compose não disparam teste, e no nebulai o
  PR roda só Ruff nos arquivos alterados, Knip e audit. Custo: um patch ou minor que só quebra o
  build da imagem (o uv e o pnpm das imagens, pelos gerenciadores por regex, ou uma dependência que
  muda o que o Dockerfile copia) entra na `main` com a CI verde e quebra o deploy seguinte. Desde
  `2026-12-30` vale também para major (decisão do PO: tudo com merge automático).
- **Sugestão**: na otimização geral da CI (combinada com o PO), cada projeto passa a montar a
  imagem e validar o docker-compose em PR que mexe neles (o pg-studio já monta desde
  `2026-11-16`), e o nebulai roda o padrão inteiro no PR. Enquanto isso não acontece, o deploy
  quebrado aparece no próprio deploy, e o PR que o causou está no histórico do Renovate.

## Arquitetura / Design

### [Python] Migração para o `python-base`: falta o shapeshifter-studio e os docs de 3 projetos

- [ ] **Severidade**: Média · `2026-11-07`
- **Arquivos**: shapeshifter-studio (`.pre-commit-config.yaml`, `.python-version`, Dockerfiles,
  `pyproject.toml`, `uv.lock`, workflows e docs); `CLAUDE.md` do flowbit, do pg-studio e do nebulai,
  e o `AGENTS.md` do nebulai
- **Descrição**: a versão do Python mora só no `python/.python-version` deste repo (decisão do PO,
  `2026-11-07`), copiada pelo hook `python-base`. Conferido no `HEAD` em `2026-11-18`: comichub,
  welt-studio, flowbit, pg-studio e nebulai têm a migração commitada, com o `.python-version` do
  pacote versionado e o `python-base` em `python-v1.1.0` e o `pnpm-base` em `pnpm-v1.1.0`. O
  comichub já não tem o passo "Dockerfiles agree with packageManager". Falta:
  - **shapeshifter-studio**: a migração inteira está no working tree, sem commit (o último commit é
    de `2026-10-19`), junto com o trabalho de outra sessão. O `HEAD` não versiona o
    `backend/.python-version`, e os Dockerfiles novos dependem dele;
  - **docs**: o `CLAUDE.md` do pg-studio e o `AGENTS.md` do nebulai ainda põem o Python entre as
    versões do próprio projeto, que o Renovate atualiza. O `CLAUDE.md` do flowbit e o do nebulai
    apontam o `.python-version` do pacote como o lugar da versão, sem dizer que ele é cópia do
    standards.

  O gerenciador regex do `uvx` no preset fica: os 5 projetos rodam `uvx pip-audit@<versão>` no
  `security-audit.yml`. A imagem da API do pg-studio, que instala pelo `requirements.txt`, é débito
  do projeto.

- **Sugestão**:
  1. shapeshifter-studio: commitar a migração **com** o `backend/.python-version` (sem ele, o build
     do deploy quebra e o `python-base` reprova na CI), depois do commit em aberto lá;
  2. corrigir os docs listados: o Python vem do standards, pelo `python-base`, e o Renovate não o
     propõe nos projetos.

### [ESLint] shapeshifter-studio ainda no CSS da v4 (migração para a `eslint-v6.1.0`)

- [ ] **Severidade**: Média · `2026-11-16`
- **Arquivos**: shapeshifter-studio, `frontend/package.json`, `frontend/src/main.tsx` e
  `frontend/src/index.css`
- **Descrição**: na v5 (decisão do PO, `2026-11-16`), todo CSS de pacote entra por `@import` no
  `src/index.css`, e o `main.tsx` importa só o `./index.css`. O que a v4 aceitava reprova. A v6.1.0
  tem as mesmas regras da v5, sem o lint de CSS da v6.0.0. Conferido no `HEAD` em `2026-11-18`:
  comichub, welt-studio, flowbit, pg-studio e nebulai estão na `eslint-v6.1.0`, commitada. O
  shapeshifter-studio tem a subida só no working tree, sem commit.
- **Sugestão**: commitar a subida do shapeshifter-studio depois do commit em aberto lá, com o CSS
  de pacote fora do `main.tsx`, entrando por `@import` no `index.css` (com `layer(base)` no que
  define classe).

### [jscpd] shapeshifter-studio ainda com o relatório semântico (migração para a `jscpd-v2.0.0`)

- [ ] **Severidade**: Baixa · `2026-11-17`
- **Arquivos**: shapeshifter-studio, `.pre-commit-config.yaml` (`rev` do `jscpd-base`),
  `.jscpd-semantic.json`, `frontend/package.json` (script `duplication:semantic`) e
  `backend/tests/test_jscpd_config.py`
- **Descrição**: decisão do PO (`2026-11-17`): sai o relatório semântico do jscpd, que rodava um
  modelo de embeddings sobre o código. A `jscpd-v2.0.0` deixa de gerar o `.jscpd-semantic.json`, mas
  não apaga a cópia que já está no projeto. Conferido no `HEAD` em `2026-11-18`: comichub,
  welt-studio, flowbit, pg-studio e nebulai estão na `jscpd-v2.0.0`, sem a cópia e sem o script. No
  shapeshifter-studio, o `HEAD` ainda tem os três, e a subida está só no working tree.
- **Sugestão**: no commit da subida do shapeshifter-studio, apagar o `.jscpd-semantic.json`, tirar o
  script `duplication:semantic` e tirar do teste a comparação com o `.jscpd-semantic.json`.

### [CSS] CSS de pacote sem `layer()` sem trava mecânica (risco aceito)

- [ ] **Severidade**: Baixa · `2026-11-16`
- **Arquivos**: `README.md` (seção "CSS só pelo `src/index.css`")
- **Descrição**: o CSS de pacote que define classe entra por `@import` no `src/index.css` com
  `layer(base)`. A regra está só escrita: se o `layer()` faltar, as classes do pacote vencem as
  utilities do Tailwind (`text-*`, `hidden`) sem aviso. Foi o defeito do `material-symbols` no
  ComicHub, o único caso nos 6 projetos.

  Decisão do PO (`2026-11-16`): **risco aceito**, sem trava, porque o custo passa do valor.
  - **Tentativa no fonte (v6.0.0):** `css/use-layers` do `@eslint/css`. Não serve:
    - o leitor do Tailwind (`tailwind-csstree` 0.4.2) quebra em `@apply px-3.5`, em
      `left-1/2`, em `bg-white/[0.02]` e no `@keyframes` dentro de `@theme`;
    - pacotes feitos de diretivas do Tailwind (`tw-animate-css`, `shadcn/tailwind.css`,
      `@welt/ui/globals.css`) não aceitam `layer()`, porque o Tailwind proíbe `@utility`,
      `@custom-variant`, `@source` e `@plugin` dentro de camada.

    O Stylelint e o Biome (`useLayeredStyles`) conferem o fonte e têm o mesmo limite.

  - **Caminho que funciona, provado nos 6 projetos (11 `index.css` compilados):** conferir o CSS
    gerado pelo build. O resultado é CSS padrão, e um leitor comum acha regra de estilo fora de
    `@layer`.
    - Pega o pacote sem `layer()`.
    - O `tw-animate-css` sai dentro de `@layer utilities`, sem exceção.
    - Custo: um plugin do Vite publicado pelo standards, mais a migração do nosso CSS (`:root`,
      `body`, `.dark`) para camada nos 5 projetos que o têm fora, o que não corrige defeito
      nenhum.

- **Sugestão**: retomar se o defeito voltar a acontecer. A versão estreita seria o plugin pelo CSS
  compilado reprovando só a regra que veio de `node_modules`, pelo mapa de origem, sem exigir que o
  nosso CSS mude.

### [pre-commit] Só o jscpd é hook obrigatório: os outros padrões dependem de o projeto declarar

- [ ] **Severidade**: Média · `2026-12-08`
- **Arquivos**: `hooks/check_standards.py` (`REQUIRED_HOOKS`)
- **Descrição**: a v9.0.0 tornou obrigatórios `standards-version`, `jscpd-base` e `jscpd`: o
  `standards-version` (e a CI, na versão do workflow) reprova o projeto sem eles. Os outros hooks do
  padrão (`ruff-base`, `pyright-base`, `ruff`, `pyright`, `pytest-base`, `python-base`, `deptry`
  com Python; `prettier-base`, `pnpm-base`, `eslint-version` com Node; `rust-base` com Rust;
  `large-files`, `merge-conflict`) continuam só no README: um projeto que não os declara passa no
  commit e no `ci` sem acusar nada. Ficou fora da trava do jscpd por escopo (decisão do PO,
  `2026-12-08`).
- **Sugestão**: obrigatório por stack, na mesma lista única: o hook detecta a stack pelos arquivos
  versionados (`pyproject.toml`/`uv.lock`, `pnpm-workspace.yaml`/`package.json`, `Cargo.toml`) e
  exige os hooks dela, com a regra "sem opção" e "nada fora da entrada" que o jscpd já tem. Hook
  com pasta em `args` (`ruff-base`, `rust-base`) pede a chave permitida por hook, não mais nenhuma.
  Conferir nos projetos reais antes (alguns `args` e `pass_filenames` variam por projeto, como o
  `pyright` com fila do strict). Versão major.

### [Rust] O `cargo fmt` e o `cargo clippy` são hooks locais, com id e forma diferentes em cada projeto

- [ ] **Severidade**: Média · `2026-12-11`
- **Arquivos**: `.pre-commit-hooks.yaml`, `hooks/check_standards.py` (`REQUIRED_HOOKS`), o
  `.pre-commit-config.yaml` do shapeshifter-studio, hyleum, ylem e nebulai
- **Descrição**: achado na subida da v10.2.1. O README pede o `cargo fmt` e o `cargo clippy` em
  hooks do pre-commit, e o `standards.yml` (v10.2.0) instala o compilador para rodá-los na CI, mas o
  standards não publica esses hooks: cada projeto escreve o seu `repo: local`. O id muda (`rust-fmt`
  e `rust-clippy` no shapeshifter e no nebulai, `rustfmt` e `clippy` no ylem), o comando e os flags
  também, e nada reprova o projeto com `Cargo.toml` que não os declara: a trava, quando existe, é um
  teste de cada projeto (nebulai, ylem e hyleum têm; o shapeshifter não). O `skip:` do clippy que
  liga biblioteca do sistema (nebulai e ylem) é decisão do PO de `2026-12-11` e continua permitido.
- **Sugestão**: publicar `rust-fmt` e `rust-clippy` no `.pre-commit-hooks.yaml`, com o comando e os
  flags declarados uma vez (a pasta do crate em `args`, como o `rust-base`), e o `check_standards.py`
  exigir os dois em projeto com `Cargo.toml` versionado, na mesma lista do item "Só o jscpd é hook
  obrigatório". O `skip:` do `rust-clippy` segue a única variação. Os testes de cada projeto que
  repetem o comando saem. Versão minor ou major, conforme a trava; muda de fato só os 4 projetos com
  Rust.

### [CI] Hooks obrigatórios conferidos pela forma da config, e não rodados de uma config fixa

- [ ] **Severidade**: Média · `2026-12-08`
- **Arquivos**: `hooks/check_standards.py`, `.github/workflows/standards.yml`, `.pre-commit-hooks.yaml`
- **Descrição**: a v9.0.0 garante os hooks obrigatórios (`standards-version`, `jscpd-base`,
  `jscpd`) conferindo o `.pre-commit-config.yaml` do projeto, um arquivo que o projeto edita. Por
  isso cada jeito de desligar um hook vira uma trava a mais: `always_run` no `jscpd` (contra
  `files:`/`exclude:` global), "sem opção" (contra `entry`/`exclude`/`stages`/`args`), `default_stages`
  com `pre-commit`, item sem `id` legível. Um jeito novo de desligar (outra chave do topo, outra
  forma de YAML) passa até alguém escrever a trava dele. Achado no `/simplify` da trava do jscpd.
- **Sugestão**: na CI, rodar os hooks obrigatórios a partir de uma config fixa do próprio
  standards, baixada na versão do workflow (ex.: `pre-commit run --config
.standards/required-hooks.yaml --all-files`), independente da config do projeto. As travas de
  forma ficam só como aviso no commit local, onde basta conferir que o id está na entrada.
  Mudança de desenho: decisão do PO.

### [Rust] O `rust-toolchain` sem `.toml` passa por cima da versão mínima

- [ ] **Severidade**: Baixa · `2026-12-26`
- **Arquivos**: `hooks/check_rust.py`
- **Descrição**: achado do `/code-review` da versão mínima. O rustup lê o arquivo antigo
  `rust-toolchain` no lugar do `rust-toolchain.toml` da mesma pasta, e o hook só olha o segundo: com o
  antigo em `stable`, o hook passa e o clippy roda com outra versão. Nenhum projeto tem esse arquivo
  hoje.
- **Sugestão**: reprovar o `rust-toolchain` sem extensão na pasta do crate.

### [Rust] A imagem `rust:` do Dockerfile não é comparada com o `rust-toolchain.toml`

- [ ] **Severidade**: Baixa · `2026-12-26`
- **Arquivos**: `hooks/check_rust.py`
- **Descrição**: achado do `/code-review` da versão mínima. O hook pode escrever a mínima no
  `rust-toolchain.toml` e deixar o Dockerfile na versão anterior. O shapeshifter-studio, o único com
  a imagem `rust:`, tem um teste próprio (`backend/tests/test_rust_version.py`); outro projeto com
  ela não teria trava.
- **Sugestão**: o hook conferir a tag da imagem `rust:` com o `channel`, como o `python-base` faz com
  a do Python, e o teste do shapeshifter-studio sair.

### [Hooks] Duas leituras do `.pre-commit-config.yaml`, cada hook com a sua

- [ ] **Severidade**: Baixa · `2026-12-08`
- **Arquivos**: `hooks/check_standards.py` (`meaningful_lines`, `block`, `items`),
  `hooks/check_python.py` (`declares_python`)
- **Descrição**: os dois hooks leem o mesmo arquivo linha a linha, com regras próprias de
  comentário, linha em branco e indentação (stdlib, sem YAML). Uma correção numa leitura (a de `#`
  dentro de aspas ou a da lista na coluna da chave, feitas no `check_standards.py`) não chega à
  outra. Achado no `/simplify` da trava do jscpd.
- **Sugestão**: levar `Line`, `strip_comment`, `meaningful_lines`, `block` e `items` para um
  módulo comum (ex.: `hooks/precommit_config.py`) e fazer o `declares_python` usá-lo, com os testes
  de leitura no módulo novo.

### [Audit] O registro do npm é lido da config do projeto, porque o lockfile do pnpm nem sempre o diz

- [ ] **Severidade**: Baixa · `2026-12-23`
- **Arquivos**: `hooks/sources.py` (`registry_problems`)
- **Descrição**: o pnpm omite do lockfile a URL do pacote que está no endereço padrão do registro
  configurado. O hook `audit` cobre a omissão conferindo o `.npmrc` e o `pnpm-workspace.yaml`
  versionados; registro trocado fora do repo (config do usuário, variável de ambiente, `.pnpmfile.cjs`)
  não aparece.
- **Sugestão**: medir o `lockfileIncludeTarballUrl` do pnpm, que gravaria a URL de todo pacote. Se
  servir, exigir no `pnpm-base`, refazer os lockfiles dos projetos e apagar a leitura da config.

### [pnpm] O `minimumReleaseAgeExclude` aceita entrada sem versão exata

- [ ] **Severidade**: Baixa · `2026-12-23`
- **Arquivos**: `hooks/check_pnpm.py` (`trust_exclude_problems`)
- **Descrição**: achado do `/simplify` do `trustPolicy`. O `pnpm-base` exige versão exata e motivo no
  `trustPolicyExclude`, e nada confere a lista irmã: o nome só do pacote no `minimumReleaseAgeExclude`
  tira os 7 dias de espera de toda versão futura dele.
- **Sugestão**: conferir a versão exata nas duas listas com a mesma função. O motivo não serve para
  esta, porque o `security-fix` escreve entradas nela sem comentário. Medir antes quais projetos
  reprovariam.

### [Hooks] Dois leitores do `pnpm-lock.yaml` e dois do `uv.lock`

- [ ] **Severidade**: Baixa · `2026-12-23`
- **Arquivos**: `hooks/sources.py` (`pnpm_packages`, `uv_sources`), `hooks/check_eslint.py`
  (`installed_versions`), `hooks/run_audit.py` (`not_on_pypi`)
- **Descrição**: achado do `/simplify` da checagem de fontes. Cada par lê a mesma parte do lockfile
  para um fim diferente; uma mudança de formato pede conserto em dois lugares.
- **Sugestão**: um leitor por lockfile, num módulo só, que os dois hooks usam.

### [ESLint] `no-unsafe-class-instance-assignment` desligada no padrão inteiro (risco aceito)

- [ ] **Severidade**: Média · `2026-12-08`
- **Arquivos**: `eslint/index.mjs` (`typescriptRules`)
- **Descrição**: a regra vem do `strictTypeChecked` e reprova a subclasse cuja base é montada por
  mixin: a base vira uma interseção, e a regra não a percorre. No shapeshifter-studio caíam 8 casos
  legítimos de `StandardMaterial` do Babylon, sem saída no código além de cast ou `eslint-disable`.
  O upstream fechou o caso como "not planned" (typescript-eslint#13214), e a regra não tem opção de
  exceção. Decisão do PO (`2026-12-08`): desligar no padrão. Na medição do mesmo dia, nos 7 projetos
  ela não tinha nenhum acerto verdadeiro. O custo é perder em todos os projetos a detecção de objeto
  ou cast que se passa por instância de classe.
- **Sugestão**: a cada subida do `typescript-eslint`, conferir a #13214 e o changelog da regra.
  Religar quando ela percorrer a base por interseção ou ganhar opção de exceção. O caso
  `eslint/test/fixture/apps/web/src/lib/mixin-base.ts` prova a correção: com a regra religada, ele
  tem de passar.

### [ESLint] Rotas por arquivo só escritas no README: o router manual passa no lint

- [ ] **Severidade**: Média · `2026-12-10`
- **Arquivos**: `eslint/architecture.mjs`, `README.md` (estrutura do app Vite)
- **Descrição**: o README define as rotas como as rotas por arquivo do TanStack Router
  (`createFileRoute`, `routeTree.gen.ts` gerado pelo `@tanstack/router-plugin`), mas a arquitetura
  do ESLint só confere a pasta `routes/` (`boundaries`) e o tamanho dos arquivos dela
  (`welt/thin-routes`). Um router manual (`createRoute`/`createRootRoute` em `app/router.tsx`)
  passa zerado: o shapeshifter-studio ficou assim até `2026-12-10`, com um `CLAUDE.md` que
  contradizia o padrão, e só uma leitura do README pegou.
- **Sugestão**: no `architecture.mjs`, para `framework: "vite"`, reprovar `createRoute` e
  `createRootRoute` em `src/` (`no-restricted-imports` dos dois nomes de
  `@tanstack/react-router`), deixando `createFileRoute` e `createRootRouteWithContext`. Fixture de
  teste com um router manual que reprova. Conferir antes nos projetos (testes que montam um router
  de uma rota, como o `render-screen.tsx` do flowbit, usam `createRoute`: a regra vale fora dos
  testes, ou o helper ganha exceção nomeada).

## Performance

### [CI] O passo dos hooks obrigatórios baixa um Python inteiro em projeto sem pacote Python

- [ ] **Severidade**: Baixa · `2026-12-08`
- **Arquivos**: `.github/workflows/standards.yml`, `.github/workflows/standards-preflight.yml` (no `welt-studio/renovate`)
- **Descrição**: o passo roda `uv run --no-project --python "$(cat .standards/python/.python-version)"`. Em projeto sem `python-package` (os Rust, por exemplo), o setup-uv não instalou esse Python, e o uv baixa um CPython inteiro em cada rodada, para um script só de stdlib que roda em menos de um segundo. Custa segundos de CI por job, em todo projeto sem pacote Python e em cada projeto do preflight. Achado do `/simplify` da trava do jscpd.
- **Sugestão**: conferir se o `check_standards.py` (e o que ele importa) roda no `python3` do runner e, se rodar, usar ele, com um teste que trave a sintaxe mínima; senão, ligar o cache do setup-uv para os Pythons que o uv gerencia.

### [ESLint] Cada chamada do `weltConfig` cria um resolver de imports, e o `import-x` separa o cache por ele

- [ ] **Severidade**: Média · `2026-12-21`
- **Arquivos**: `eslint/index.mjs` (`sharedSettings`, `gitIgnored`, `typescriptProjects`)
- **Descrição**: achado no `/simplify` da issue #36. A chave dos caches do `import-x` inclui os
  `settings`, e duas instâncias do `createTypeScriptImportResolver` com as mesmas opções dão chaves
  diferentes (conferido com um script). Num monorepo com uma chamada por workspace e a mesma raiz (o
  welt-studio), o módulo importado de dois workspaces é analisado e guardado uma vez para cada um, e
  o git é consultado de novo a cada chamada. O custo em memória não foi medido.
- **Sugestão**: guardar o resolver e as duas consultas ao git por `tsconfigRootDir`. O resto dos
  `settings` também varia por chamada (`react`, `framework`), então medir antes, no welt-studio, se
  igualar só o resolver basta.

## DX (Developer Experience)

### [ESLint] Commit feito em worktree lê os `tsconfig.json` do lugar errado

- [ ] **Severidade**: Alta · `2026-12-28`
- **Arquivos**: `eslint/git.mjs` (`gitFiles`)
- **Descrição**: num commit feito em worktree (`git worktree add`), o git exporta `GIT_DIR` aos hooks,
  e o `git ls-files` chamado de uma subpasta passa a listar os caminhos como se ela fosse a raiz. Onde
  o `eslint.config` mora numa subpasta (nebul-ai: `packages/nebulai-ui`), o `tsconfigFiles` devolve
  caminhos que não existem, os imports por alias (`@/`) ficam sem resolver, e o `import-x/order` com
  `--fix` reescreve a ordem errada. O commit só passa com os imports na ordem errada, e a CI, que não
  roda em worktree, o reprova. Reproduzido no nebul-ai em `2026-12-28`: o mesmo arquivo passa sem
  `GIT_DIR` e reprova com ele. Definir `GIT_WORK_TREE` no comando não resolve: o git o troca por `.`.
  Custo: uma rodada de CI perdida, e o commit precisou sair de um clone comum.
- **Sugestão**: tirar do ambiente do `git ls-files` as variáveis que o `git rev-parse --local-env-vars`
  lista (o `GIT_DIR` entre elas), para o git achar o repositório pela pasta. Provar com um teste que
  chama o `tsconfigFiles` de uma subpasta de worktree com `GIT_DIR` definido, e conferir se os hooks
  em Python que chamam o git de uma subpasta têm o mesmo defeito.

### [pre-commit] Os hooks `eslint` e `prettier` são declarados à mão em cada projeto, e o standards confere a cópia

- [ ] **Severidade**: Baixa · `2026-12-10`
- **Arquivos**: `hooks/check_standards.py` (`serial_problems`, `prettier_problems`), o
  `.pre-commit-config.yaml` de cada projeto com frontend
- **Descrição**: achado no `/simplify` da v10.1.0. Desde a v10.1.0 o `standards-version` reprova o
  hook local `eslint` sem `require_serial: true`. É uma chave conferida de um hook que cada projeto
  escreve à mão (`entry`, `files`, `types_or` variam), então a próxima regra dele (outra chave, outro
  limite) pede mais uma conferência. Em `2026-12-21` a formatação saiu do ESLint e o hook local
  `prettier` virou obrigatório pelo mesmo caminho: o `standards-version` confere o comando, as chaves
  recusadas e se o `files`/`exclude` cobre o JS/TS que o ESLint recebe. É refazer a leitura do
  pre-commit para provar que a cópia não foi afrouxada, e cada jeito novo de afrouxar pede mais um
  caso.
- **Sugestão**: publicar os dois hooks no `.pre-commit-hooks.yaml` do standards, com o comando e o
  `require_serial: true` declarados uma vez, e o projeto só declarar o `id` (com a pasta do frontend,
  se não for a raiz, como o `eslint-version`). O `exclude` do `prettier` passa para o
  `.prettierignore` (hoje só o comichub tem um, `apps/api/openapi/`). Aí a conferência sai. Custo:
  mudar o modelo de hook local dos 6 projetos com frontend.

### [Knip] O `ignoreBinaries: ["uvx"]` é escrito à mão em cada projeto

- [ ] **Severidade**: Média · `2026-12-09`
- **Arquivos**: `knip.json` do nebulai, welt-studio, pg-studio e comichub, e `frontend/knip.json` do
  shapeshifter-studio
- **Descrição**: os scripts de relatório do jscpd (`dead-code`, `complexity`) rodam com
  `uvx jscpd@<versão>`, a forma que o padrão impõe (a regex do `uvx` no Renovate). O Knip acusa o
  `uvx` como binário não listado, e cada projeto o aceita com a própria linha
  `"ignoreBinaries": ["uvx"]` no `knip.json`. O mesmo valor fica em cinco lugares, e o projeto novo
  só descobre que precisa dele quando o Knip reprova. Quem introduz o `uvx` é o padrão, então quem o
  aceita também deveria ser o padrão.
- **Sugestão**: publicar `@welt-studio/knip-config` (pasta `knip/`, mesma versão dos outros pacotes,
  `tests/test_package_versions.py`) com o `ignoreBinaries` e o que for comum. Cada projeto passaria a
  estender esse pacote, conferindo antes como o Knip 6 faz isso (um `knip.ts` que importa o pacote?).
  Depois, subir os projetos e apagar a linha local.

### [jscpd] O hook repete o mapa de linguagem para extensão do jscpd

- [ ] **Severidade**: Baixa · `2026-12-09`
- **Arquivos**: `hooks/run_jscpd.py` (`FORMAT_EXTENSIONS`), `jscpd/base.json` (`format`)
- **Descrição**: achado no `/simplify` da v9.1.0. Para conferir o marcador `jscpd:ignore-start` só
  nos arquivos que o jscpd lê, o hook guarda quais extensões cada linguagem do `format` cobre. Esse
  conhecimento é do jscpd, e fica escrito em dois lugares. O `test_every_base_format_has_extensions`
  reprova a linguagem nova na base sem extensões no hook, mas não pega a extensão errada ou a que o
  jscpd passar a ler numa versão nova: aí o marcador num arquivo que o jscpd lê deixaria de ser
  conferido.
- **Sugestão**: conferir se o jscpd 5 aceita `formatsExts` na config. Se aceitar, o mapa vai para o
  `jscpd/base.json`, que o jscpd e o hook leem, e o `FORMAT_EXTENSIONS` sai. Se não, pedir ao jscpd
  a lista dos arquivos que ele leria (um modo de listagem) em vez de reconstruí-la.

### [ESLint] Resolver do TypeScript ignora os `tsconfig` quando o `cwd` do ESLint difere do processo

- [ ] **Severidade**: Média · `2026-10-28`
- **Arquivos**: `eslint/package.json`, `eslint/test/architecture.test.mjs`
- **Descrição**: o `eslint-import-resolver-typescript` 4.4.5 (a última versão publicada) deixa de
  usar os `tsconfig.json` (e com eles os aliases `@/…`) quando o `cwd` do ESLint é diferente do
  diretório do processo. É o que acontece na extensão ESLint do VS Code quando a pasta aberta não é
  a do `eslint.config.mjs` (num monorepo, por exemplo): os imports por alias não resolvem, e as
  regras de arquitetura (`boundaries/dependencies`) e o `import-x/no-cycle` ficam caladas no
  editor. Na linha de comando, no pre-commit e na CI (que rodam na raiz do projeto) o padrão vale
  inteiro. O teste do pacote roda com o processo na pasta do fixture por isso.
- **Sugestão**: correção upstream no `eslint-import-resolver-typescript`. A issue não foi aberta
  (decisão do PO, `2026-10-30`: só o editor é afetado; commit, CI e o Claude Code rodam da raiz e
  não são); fica o registro aqui. Quando o Renovate subir o pacote, conferir se a correção entrou e,
  se sim, rodar o teste com o processo fora da pasta do fixture. Reproduzido e corrigido numa cópia
  do 4.4.5 em `2026-10-30`. Causa, no
  `createTypeScriptImportResolver` (`src/index.ts` do `master`, L210–221): na troca de `cwd`, o
  `if (options.project)` cria um `ResolverFactory` sem `tsconfig` — o contrário da criação, que deixa
  o resolver indefinido quando há `project` —, e o `resolve()` pula a escolha do `tsconfig` por
  arquivo.

### [pre-commit] Hooks com os nomes antigos de linguagem (`system`, `script`)

- [ ] **Severidade**: Baixa · `2026-10-30`
- **Arquivos**: `.pre-commit-hooks.yaml`, `.pre-commit-config.yaml` (e o de cada projeto)
- **Descrição**: o pre-commit 4.4.0 criou `language: unsupported` e `unsupported_script` como
  nomes novos de `system` e `script`, e diz que os antigos "vão ser descontinuados". No 4.7.0 eles
  funcionam sem aviso. Trocar agora mexe nos hooks do standards e dos 6 projetos sem ganho
  (decisão do PO, `2026-10-30`: esperar).
- **Sugestão**: quando o pre-commit passar a avisar (ou o Renovate subir uma versão que avise),
  trocar os nomes no standards numa tag nova de cada hook e nos `.pre-commit-config.yaml` dos
  projetos, na mesma rodada.

### [Hooks] Mensagens de erro dos hooks Python em português

- [ ] **Severidade**: Baixa · `2026-11-05` (atualizado `2026-12-08`)
- **Arquivos**: todos os `hooks/*.py` que escrevem no stderr/stdout (`check_*.py`, `dockerfiles.py`,
  `sync_base.py`, `pyproject.py`, `repo.py`, `jsonc.py`, `workflows.py`, `run_python_tool.py`)
- **Descrição**: o que os hooks escrevem no stderr/stdout (`não existe`, `não é JSON válido`, `é
regra, e regra vem da base`, `restaurado a partir do padrão`…) está em português, e a regra é
  mensagem de erro e log em inglês (comentário e docstring podem ficar em português). Achado no
  review do `check_pyright.py` (decisão do PO, `2026-11-05`: registrar e traduzir tudo junto).
  Desde a trava do jscpd (v9.0.0), o `check_standards.py` já está misturado: as mensagens dos
  hooks obrigatórios saem em inglês, e as da versão única, em português, na mesma saída (decisão do
  PO, `2026-12-08`: mensagem nova já sai em inglês, e a mistura fica até a tradução). Traduzir
  muda o que os projetos veem no terminal e as asserções dos testes que conferem as mensagens.
- **Sugestão**: traduzir as mensagens de todos os hooks numa mudança só, junto com os testes, e
  publicar numa versão nova do standards (versão única `vX.Y.Z`; texto de mensagem não muda o que
  reprova, então é patch).
