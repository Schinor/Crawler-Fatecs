# FatecOrg

Coleta automatizada, versionamento e consulta dos Projetos Pedagógicos de Cursos (PPCs)
das Fatecs do Polo Regional 08 do Centro Paula Souza. Unidades atendidas hoje: Pompeia e Marília.

Projeto Integrador de Sistemas Inteligentes III, Fatec Pompeia, 2026/2.
Grupo Web Scraper/2: Ígor Rueda, Leonardo Oliveira, João Serrano, Amabili Flôr e Marcio Mazega.

## Como funciona

O sistema tem duas portas de entrada e uma de saída:

- **Crawler agendado** (`apps/crawler`): lê os sites das Fatecs, encontra os PPCs (PDFs ou
  arquivos do Google Drive), baixa, calcula o SHA-256 e extrai o texto;
- **Upload manual** pela API (`apps/api`, FastAPI);
- **Front-end** Angular (`apps/web`) para busca, histórico e relatórios.

Crawler e API gravam pelo mesmo domínio Python (`packages/core`), que é o contrato de dados
do projeto.

```text
Fase 1:  crawler ──► JsonlSink (data/ppcs/ppcs.jsonl)
Fase 2:  crawler ──► RepoSink  (Postgres + Garage) ◄── API ◄── Angular
```

## Estrutura

| Pasta | Conteúdo | Responsável |
| --- | --- | --- |
| `apps/crawler` | Coleta dos sites, download e extração dos PPCs | Marcio |
| `apps/api` | API FastAPI | João |
| `apps/web` | Front-end Angular | Amabili |
| `packages/core` | Domínio compartilhado (entidades, repositórios, storage) | João + Marcio |
| `infra` | Docker Compose (Postgres + Garage S3 + Mailpit), migrations | Ígor |
| `docs` | Requisitos, ADRs, contrato de dados | Leonardo |
| `scripts` | Scripts auxiliares (ex.: `bootstrap_monorepo.sh`) | Todos |
| `data` | Saída local do crawler, **fora do Git** | — |

Os três pacotes Python formam um [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/):
um único `.venv` e um único `uv.lock`. Se uma entidade muda em `core`, os testes do crawler e da
API rodam no mesmo PR.

## Pré-requisitos

| Ferramenta | Versão |
| --- | --- |
| Git | recente |
| [uv](https://docs.astral.sh/uv/) | 0.5+ (instala o Python 3.12 sozinho) |
| Node.js | 24 LTS (apenas para `apps/web`) |
| Docker + Docker Compose | recente (apenas para `make infra-up`) |
| GitHub CLI (`gh`) | recente (opcional) |

No Windows, use o WSL2.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## Primeiros passos

```bash
git clone git@github.com:Schinor/Crawler-Fatecs.git
cd Crawler-Fatecs
make env                         # cria o .env com segredos aleatórios
make setup                       # uv sync --all-packages
uv run pre-commit install        # hook que bloqueia segredos antes do commit
make test                        # pytest
make lint                        # ruff check + ruff format --check
uv run fatecorg-crawler --help
uv run fatecorg-crawler unidades  # lista as Fatecs do seed
```

Comandos do `Makefile`:

| Comando | O que faz |
| --- | --- |
| `make setup` | Instala todas as dependências Python do workspace |
| `make lint` | Ruff (lint + formatação) |
| `make test` | Todos os testes Python |
| `make env` | Cria o `.env` local com segredos aleatórios (rode uma vez) |
| `make infra-up` / `make infra-down` | Sobe / derruba Postgres, Garage e Mailpit; o `infra-up` também cria a chave e o bucket `ppcs` |
| `make migrate` | Aplica as migrations no banco do `.env` (depois do `make infra-up`) |
| `make migration M="..."` | Gera uma migration a partir das tabelas de `packages/core/db` |
| `make usuario E=... N="..." P=admin_polo` | Cria o primeiro admin (`U=pompeia` para coordenador). A senha é pedida no terminal. As demais contas, pela tela "Usuários" |
| `make atender` | Worker dos pedidos de "Coletar agora" feitos pelo site (uma rodada de cada vez) |
| `make crawl U=pompeia` | Coleta uma unidade |
| `make agendar` / `make desagendar` | Agenda (ou remove) a coleta semanal nesta máquina: domingo às 03h |
| `make agendamento` | Próxima execução agendada e último log (`data/logs/`) |
| `make coleta-semanal` | Roda a rodada agendada agora |

## Rodar localmente

Na primeira vez (uma vez só por clone):

```bash
make env                             # cria o .env com segredos aleatórios
make setup                           # dependências Python
(cd apps/web && npm install)         # dependências do Angular
```

Se a porta 5432 já estiver em uso por outro projeto, troque no `.env` o `POSTGRES_PORTA` e a porta
da `DATABASE_URL` para o mesmo número (por exemplo, 5433).

Preparar o banco (o `importar` e o `make usuario` só precisam rodar uma vez):

```bash
make infra-up                        # Postgres, Garage e Mailpit
make migrate                         # tabelas
uv run fatecorg-crawler importar     # carrega as unidades e copia data/ para o banco
make usuario E=voce@exemplo.org N="Seu Nome" P=admin_polo   # pede a senha (12+ caracteres)
```

Sem uma pasta `data/` com coletas, carregue as unidades com `uv run fatecorg-crawler semear` e
colete com `uv run fatecorg-crawler run --todas --sink banco`. Unidades e cursos novos são
cadastrados na tela **Cadastro** (admin do polo); o `apps/crawler/seeds/unidades.yaml` só faz a
carga inicial.

Subir o sistema, cada comando em um terminal:

```bash
uv run uvicorn fatecorg_api.main:app --reload      # API
cd apps/web && npx ng serve                        # site
make atender                                       # opcional: atende o "Coletar agora" do site
```

O `make atender` é o worker do crawler: sem ele, um pedido de "Coletar agora" fica como
"Aguardando". Ele acessa os sites das Fatecs de verdade (com `robots.txt` e intervalo entre
requisições) e grava no Postgres e no Garage do `.env`.

| Endereço | O que é |
| --- | --- |
| http://localhost:4200 | O site. Use sempre este: o login depende do proxy `/api` do `ng serve` |
| http://localhost:8000/docs | Documentação interativa da API |
| http://localhost:8025 | Mailpit, caixa de e-mail falsa |

Roteiro de teste:

1. **Sem login:** Unidades, Buscar ("gestao de pessoas"), Documentos, histórico de um curso e
   "Comparar" nos cursos com mais de uma versão;
2. **Entrar** com a conta criada: aparecem "Enviar" e "Coletas";
3. **Coletas:** mostra os cursos com problema na última rodada;
4. **Enviar:** mande um PDF para um curso de Pompeia. O aviso do Drive daquele curso fecha;
5. **E-mail do envio (opcional):** no `.env`, coloque `NOTIFICACAO_SMTP_HOST=localhost`,
   `NOTIFICACAO_SMTP_PORTA=1025`, `NOTIFICACAO_SMTP_TLS=false`, `NOTIFICACAO_REMETENTE` e
   `NOTIFICACAO_DESTINATARIOS` com qualquer endereço, reinicie a API e confira na porta 8025.

Para parar: Ctrl+C nos dois terminais e `make infra-down`. Os dados continuam nos volumes do Docker.

Rotas e regras de segurança: `docs/seguranca.md` e `docs/contrato-dados.md`.

## Fluxo de trabalho

1. Toda tarefa vira uma issue com label de módulo (`mod:crawler`, `mod:api`...) e milestone da fase.
2. Branch a partir da `develop`: `feat/crawler-adaptador-google-sites`, `fix/...`, `docs/...`.
3. Commits em [Conventional Commits](https://www.conventionalcommits.org/pt-br/) com escopo:
   `feat(crawler): ...`, `fix(api): ...`, `docs: ...`, `chore(infra): ...`, `test(crawler): ...`.
4. PR com `Closes #<n>`, revisado por 1 pessoa (o `CODEOWNERS` sugere quem) e CI verde.
5. Merge com **squash**.
6. Uma tag por entrega do PI, como `v0.1.0-fase1`.

**Pronto** = PR revisado, CI verde e teste cobrindo o comportamento novo.

## Convenções

- Código e domínio em português sem acento (`unidade`, `ppc_versao`); termos técnicos
  consagrados em inglês (`fetch`, `sink`, `repository`).
- Python 3.12, Ruff (linha de 100), pytest, pyright.
- **Dados coletados nunca entram no Git**: `data/` está no `.gitignore`.
- Nunca edite o `uv.lock` à mão; em conflito, rode `uv lock` depois do rebase.

## Front-end (Angular)

Telas de unidades, histórico do curso, documentos, busca, comparação, login e upload manual,
com o banner de avisos.
Com a API rodando na porta 8000: `cd apps/web && npm install && npx ng serve`
(http://localhost:4200). Detalhes, contrato com a API e testes em `apps/web/README.md`.

## Documentação

- `docs/adr/`: decisões de arquitetura
- `docs/contrato-dados.md`: formato dos dados trocados entre crawler, API e banco
- `docs/decisoes.md`: decisões tomadas com a parceira e pendências em aberto
- `docs/processo.md`: **comece por aqui**. Estado atual, plano da próxima fase, registro do que
  foi feito e o que falta
- `docs/seguranca.md`: pentest, correções e pendências de segurança
- `docs/inventario-sites.md`: como cada Fatec publica seus PPCs

## Licença

MIT (veja `LICENSE`). A versão entregue no PI III é a tag `v1.0` da `main`.
