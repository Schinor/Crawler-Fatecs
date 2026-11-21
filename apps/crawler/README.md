# fatecorg-crawler

Coleta os documentos curriculares (PPC, matriz curricular e ementário) publicados nos sites das
Fatecs, guarda cada versão por SHA-256 e extrai o texto dos PDFs. A saída vai para `data/`
(`--sink jsonl`, padrão) ou para o Postgres + Garage (`--sink banco`, Fase 2).

## Comandos

```bash
uv run fatecorg-crawler unidades                  # unidades e cursos do seed
uv run fatecorg-crawler inventario --unidade X    # mostra o que acharia, sem baixar
uv run fatecorg-crawler run --unidade pompeia     # coleta uma unidade
uv run fatecorg-crawler run --todas               # todas as unidades ativas
uv run fatecorg-crawler run --todas --sink banco  # grava no Postgres + Garage (Fase 2)
uv run fatecorg-crawler importar                  # copia data/ para o banco e o Garage
uv run fatecorg-crawler indexar                   # texto das versões antigas para a busca (migration 0002)
uv run fatecorg-crawler reprocessar --data 2026-10-12   # parser sobre o HTML salvo, sem rede
uv run fatecorg-crawler atender                  # worker do "Coletar agora" do site (fica rodando)
uv run fatecorg-crawler atender --uma-vez        # atende o que houver na fila e sai
uv run fatecorg-crawler relatorio                 # cobertura por curso, a partir de coletas.jsonl
uv run fatecorg-crawler avisos                    # documentos que precisam de ação humana
uv run fatecorg-crawler notificar-falha --log X --codigo N   # usado pela coleta agendada
```

O `run` sai com código 2 quando nenhuma página foi lida (sem rede ou sites fora do ar).

## Como funciona

```text
seeds/unidades.yaml → sources/ (páginas de curso) → fetch.py (robots, 2 s por host, cache)
  → discover.py (pontua links e iframes) → download.py (formato, SHA-256)
  → sink.py (dedup por SHA) → arquivo + extract.py (texto) → data/ ou Postgres + Garage
```

| Módulo | Responsabilidade |
| --- | --- |
| `config.py` | Configuração (`CRAWLER_*` no `.env`) |
| `fetch.py` | HTTP educado: `robots.txt`, rate limit por host, 3 tentativas com backoff (rede, 429, 5xx), `ETag`/`Last-Modified`, HTML bruto + `.meta.json` salvos |
| `sources/` | Adaptadores: `google_sites` (Pompeia) e `generico` (WordPress do CPS e demais) |
| `discover.py` | Pontuação: termos de PPC, matriz e ementário somam; deliberação, horário, calendário etc. subtraem |
| `download.py` | Drive (com página de confirmação), assinatura do arquivo (`pdf`, `doc`, `docx`, `odt`, `zip`) |
| `extract.py` | Texto com PyMuPDF, normalizado; `precisa_ocr` se tiver menos de 500 caracteres |
| `sink.py` | `JsonlSink` (`data/`) e `RepoSink` (Postgres + Garage), com a mesma interface: versões, coletas, arquivos e avisos |
| `importar.py` | Copia a saída da Fase 1 para o banco; pode rodar de novo sem duplicar |
| `pipeline.py` | Orquestra tudo e registra uma `Coleta` por resultado |
| `agendamento.py` | Coleta agendada: detecta rodada sem nenhuma página lida e monta o e-mail de falha com os segredos trocados por `***` |
| `avisos.py` | Avisos abertos (`data/avisos.json`), ex.: PPC no Drive bloqueado pelo `robots.txt`; e-mail ao responsável quando um aviso aparece |

Status de cada coleta: `novo_ppc`, `sem_mudanca`, `sem_ppc`, `erro_http`, `erro_drive`, `nao_pdf`.

## Coleta agendada (C9)

A coleta roda uma vez por semana, domingo às 03h (`docs/decisoes.md`), na máquina de quem
agendar:

```bash
make agendar          # instala o timer do systemd do usuário (ou uma linha no cron)
make agendamento      # próxima execução e último log
make coleta-semanal   # roda a rodada agendada agora, à mão
make desagendar       # remove o agendamento
bash scripts/agendar.sh mostrar   # mostra o que seria instalado, sem mudar nada
```

- `scripts/coleta-semanal.sh` roda `fatecorg-crawler run --todas` com o sink do `.env`
  (`CRAWLER_SINK`) e grava o log em `data/logs/coleta-<data>.log`. Ele guarda os 12 logs mais
  recentes, ou três meses de rodadas;
- só uma rodada por vez (`flock`): se a anterior ainda estiver rodando, a nova sai sem fazer nada;
- se a rodada falhar (código diferente de 0), o fim do log vai por e-mail ao responsável
  (`NOTIFICACAO_*` no `.env`), com senhas, tokens e chaves trocados por `***`;
- com o **systemd**, o timer é `Persistent=true`: se a máquina estiver desligada no domingo, a
  coleta roda quando ela ligar. Para rodar sem sessão aberta: `loginctl enable-linger $USER`;
- no **WSL**, a coleta só roda com o WSL ligado. Nesse caso o `Persistent=true` faz a rodada
  atrasada acontecer na próxima vez que ele abrir;
- sem systemd, o script usa o cron, que **não** recupera rodadas perdidas.

O GitHub Actions não serve para isso: ele não guarda `data/` entre as execuções e não alcança o
banco local.

## Pedidos do site ("Coletar agora")

O admin do polo pede uma coleta em Unidades e coletas. A API só grava o pedido na tabela
`execucao` (situação `pendente`) e nunca acessa os sites; quem coleta é este worker:

- `fatecorg-crawler atender` consulta a fila a cada 10 s (`--intervalo`) e roda **uma rodada de
  cada vez**: se houver outra em andamento (inclusive a agendada), o pedido espera;
- dois workers juntos não pegam o mesmo pedido (`FOR UPDATE SKIP LOCKED`);
- uma rodada em andamento há mais de duas horas é dada como interrompida e libera a fila;
- um pedido que falha fica registrado como `falha` e o worker segue;
- toda rodada com `--sink banco` entra no mesmo registro: `run` grava a origem `terminal` (ou
  `agendada`, quando vem do `scripts/coleta-semanal.sh`), e o worker grava `site`.

No deploy, rode o worker como serviço na mesma máquina do agendamento semanal.

## De onde vem o catálogo

Desde 22/11/2026 o **banco é a fonte** das unidades e dos cursos: o admin do polo cadastra na tela
"Cadastro" do site, e o crawler (`run --sink banco` e o worker `atender`) lê dali só as unidades e os
cursos **ativos**. A coleta nunca reescreve um curso existente, então o que foi editado na tela fica.

O `seeds/unidades.yaml` virou **carga inicial**:

- `fatecorg-crawler semear` copia para o banco o que falta (não mexe no que já existe;
  `--sobrescrever` volta nomes e páginas ao YAML);
- `fatecorg-crawler importar` semeia antes de importar;
- sem banco (`--sink jsonl`, o modo da Fase 1), o crawler continua lendo o YAML.

**Cursos encontrados e não cadastrados:** ao ler uma página de curso, o crawler confere o menu de
cursos do site (a lista em que a maioria dos links são cursos cadastrados). O que estiver lá e não
no cadastro vira **sugestão** na tela Cadastro, com os botões Cadastrar e Ignorar. Foi assim que
o DSM de Marília deixaria de ficar de fora.

## Como adicionar uma unidade

1. Abra o site e anote onde ficam as páginas de curso e os documentos.
2. No site do FatecOrg, como admin do polo: **Cadastro › Nova unidade** (identificador curto, nome,
   cidade, site e plataforma). Os cursos podem ser cadastrados ali (a página precisa estar no
   domínio do site da unidade) ou vir das sugestões depois da primeira coleta.
3. Se os arquivos ficam em outro domínio (como o Azure Blob do CPS), inclua-o em
   `dominios_arquivos` (`config.py`; ou `CRAWLER_DOMINIOS_ARQUIVOS` no `.env`, em JSON). Fica fora da tela de propósito:
   uma conta comprometida não consegue apontar o crawler para qualquer site.
4. Peça "Coletar agora" da unidade em Unidades e coletas e confira o resultado.
5. Para os testes, salve o HTML de uma página em `tests/fixtures/<unidade>_<curso>.html` **sem
   `<script>`** e escreva um teste de snapshot. Registre a unidade em `docs/inventario-sites.md`.
6. Para um ambiente novo nascer com ela, acrescente-a também em `seeds/unidades.yaml`.

## Como criar um adaptador

Só se o inventário mostrar que o `generico` não serve. Crie `sources/<plataforma>.py` com uma
classe que tenha `plataforma` e `paginas_de_curso(unidade, fetcher) -> list[PaginaCurso]`, e
registre-a em `sources/__init__.py`. Documente no próprio arquivo qual exceção do site ele trata.

## Testes

```bash
uv run pytest apps/crawler          # unitários, snapshots e HTTP simulado (rodam no CI)
uv run pytest -m rede               # acessa os sites de verdade (só local)
```

## Regras de etiqueta

O crawler respeita o `robots.txt` e **nunca o contorna**, espera 2 s entre requisições ao mesmo
host, identifica-se no User-Agent e roda uma vez por semana, de madrugada.
