# Registro do processo

Catálogo do que foi feito na montagem do FatecOrg, por que foi feito e o que ficou pendente.
Complementa `decisoes.md` (decisões com a parceira) e `inventario-sites.md` (o que cada site
publica).

## Estado atual (21/11/2026)

Leia esta seção primeiro ao retomar o projeto. Para rodar o sistema, veja "Rodar localmente" no
`README.md`.

| Frente | Situação |
| --- | --- |
| Fase 0 (monorepo, CI, segurança) | Pronta |
| Fase 1 (crawler, saída em JSONL) | Pronta: C2 a C8 e C10 |
| Agendamento semanal (C9) | Scripts prontos (`make agendar`); falta escolher a máquina e conferir duas rodadas automáticas |
| Fase 2 (banco, storage, API) | Pronta: crawler no Postgres + Garage (`--sink banco`), consulta, download, busca, comparação, login, upload e e-mail de nova versão |
| Fase 3 (telas) | Em andamento: telas do mockup (Painel, Buscar PPCs, Detalhe do documento, Unidades e coletas), comparação, upload e login; acessibilidade (W6) e testes de ponta a ponta (W7) no CI |
| Segurança | Pentest das rodadas 1 (06/11) e 2 (27/11) corrigido, com teste de regressão para cada achado (`docs/seguranca.md`); pendências de deploy (limite de taxa, HTTPS, `/docs`) ficam para o Docker |
| Testes | 231 em Python (2 deles no Postgres, no CI; 2 de rede ficam fora), 81 no Angular e 14 de ponta a ponta |
| Versão | `v1.0` (27/11/2026): tag na `main`, versão entregue no PI III, com licença MIT |

### Backlog da API e do front-end

| ID | Tarefa | Situação |
| --- | --- | --- |
| A1 / W1 | Login, perfis, interceptor e guarda de rota | ✅ |
| A2 | Leitura de unidades, versões e arquivos | ✅ |
| A3 / W3 | Busca e histórico | ✅ |
| A4 | Upload de versão | ✅ Falta o envio de anexos |
| A5 / W4 | Comparação entre versões | ✅ Falta o visualizador de PDF |
| A6 | E-mail de nova versão | ✅ Preferências por usuário aguardam a parceira decidir quem recebe |
| A7 / W5 | Relatórios de oferta (JSON, CSV, PDF) e tela | ⛔ **Bloqueado:** faltam eixo, situação do curso e o significado de "período" |
| W2 | Tipos gerados do OpenAPI, conferidos no CI | ✅ |
| W5 | Admin › Coletas | ✅ |
| W5 | Admin › Cadastro de usuários | ✅ Tela "Usuários" com senha temporária (22/11) |
| W5 | Cadastro de unidades e cursos pela tela | ✅ Banco como fonte do catálogo, tela Cadastro e sugestões da coleta (22/11) |
| W6 | Auditoria de acessibilidade (axe, teclado, leitor de tela) | ✅ Falta conferir com um leitor de tela de verdade (NVDA ou VoiceOver) |
| W7 | Testes de ponta a ponta com Playwright no CI | ✅ |

### Branches

Em 08/11/2026, `main` e `develop` receberam todo o trabalho até o painel de coletas (`2499962`).
Toda branch nova sai da `develop`, como manda o README; a pilha de branches acabou.

Os PRs #1 a #9 foram mesclados em 08/11/2026, **sem a revisão de 1 pessoa** que o README pede. Só o
#1 apontava para a `develop`; os demais entraram na branch anterior da cadeia. O restante chegou à
`develop` e à `main` por um merge e um push diretos, com o CI verde. As branches
`feat/crawler-avisos-drive` a `feat/admin-coletas` ficaram só como histórico. Vale o grupo revisar
as telas e o login com calma.

No GitHub:

- Secret scanning e Push protection estão **ligados**;
- a `main` e a `develop` **não têm proteção de branch**;
- não há labels de módulo nem milestones.

A última coleta real é de 07/11/2026, feita pelo `scripts/coleta-semanal.sh` em 33 s: os mesmos
12 documentos de Marília (`sem_mudanca`) e os 2 avisos do Drive de Pompeia.

### Onde paramos e como continuar

Próxima implementação, nesta ordem (nada disso depende da parceira):

1. **Docker do sistema inteiro** (pedido do Marcio em 22/11, para depois do pentest): imagens da
   API (com `uv`, sem dependências de desenvolvimento, usuário sem privilégios e
   `--no-server-header`), do site (build do Angular servido por nginx, que também é o proxy
   reverso: `/api`, limite por IP mais rígido em `/auth/login` e no upload, HTTPS com HSTS e `/docs`
   fechado, fechando A-4, A-5 e A-6) e do crawler (worker do "Coletar agora" e coleta semanal
   agendada); um passo de migrations antes da API; um compose de produção separado do de
   desenvolvimento, com rede interna e só o nginx exposto; e o CI construindo as imagens. Banco e
   storage configuráveis pelo `.env`, para servir tanto à nuvem (D8) quanto a uma máquina da Fatec;
2. Visualizador de PDF (W4) e anexos (A4);
3. Orientações da banca do PI III (defesa na segunda, 30/11/2026), quando vierem.

Fora do código:

1. Levar à parceira: eixo tecnológico, situação do curso (ativo/extinto) e o que "período"
   significa. Nada disso existe nos dados hoje e é o que destrava o A7 (`docs/decisoes.md`);
2. Escolher a máquina da coleta, rodar `make agendar` e conferir duas rodadas (`make agendamento`).
   Isso fecha a C9;
3. Em cada banco existente: `make migrate` e `uv run fatecorg-crawler semear` (traz o DSM de
   Marília, que entrou no YAML em 21/11). Se o banco é anterior à migration 0002, rodar também
   `uv run fatecorg-crawler indexar`;
4. Antes do deploy, resolver as pendências de `docs/seguranca.md`.

### Plano da Fase 2: persistência

O objetivo é destravar a API (João) e o front-end (Amabili). Ordem sugerida, um PR por item:

1. ✅ **Modelos SQLAlchemy** em `packages/core/db/tabelas.py`: `unidade`, `curso`, `ppc_versao` (`campos` em
   JSONB, vazio por enquanto), `coleta` e `aviso`. A identidade de `ppc_versao` é
   `(unidade, curso, sha256)`, igual ao dedup da Fase 1.
2. ✅ **Alembic** com a primeira migration (`infra/migrations/versions/..._0001_...`). Testada num
   Postgres descartável: sobe, desce e não diverge das tabelas (`alembic check`). O CI agora tem
   um Postgres de serviço só para esse teste (`TEST_DATABASE_URL`).
3. ✅ **Repositórios** (`packages/core/repositories`) e **storage** (`packages/core/storage`).
   A chave no Garage é a mesma do `caminho_local`: `ppcs/<unidade>/<curso>/<sha256>.<formato>`.
   - `CatalogoRepo` espelha o seed (cria e atualiza, nunca apaga); `VersaoRepo`, `ColetaRepo` e
     `AvisoRepo` recebem e devolvem entidades de `domain`, não linhas do banco;
   - `AvisoRepo.atualizar` segue a mesma regra do `data/avisos.json`;
   - `S3Storage` (Garage, `S3_*` do `.env`) e `LocalStorage` (pasta, usada nos testes);
   - testes em SQLite e S3 simulado (moto). Validado também à mão num Postgres e num Garage
     descartáveis.
4. ✅ **`RepoSink`** no crawler (`sink.py`): metadados no Postgres, arquivos no Garage. Escolha
   por `--sink banco` ou `CRAWLER_SINK=banco` no `.env`; o padrão continua `jsonl`.
   - O `Sink` agora também guarda os arquivos (`guardar_arquivo`) e cuida dos avisos
     (`atualizar_avisos`, `avisos_abertos`). O pipeline não escreve mais direto em `data/`;
   - a extração de texto lê o PDF da memória, então nada vai para o disco com o `RepoSink`;
   - uma transação por operação: uma falha no meio da rodada não desfaz o que já foi gravado.
5. ✅ **Importação**: `fatecorg-crawler importar` copia `data/` para o banco e o Garage e pode
   rodar mais de uma vez (versões por SHA, coletas só as mais novas que as do banco, avisos
   abertos). Testado com os dados reais num Postgres e num Garage descartáveis: 12 versões,
   30 coletas e 21 arquivos (12 documentos + 9 textos); a 2ª rodada não duplicou nada.

   Para usar no seu ambiente: `make infra-up`, `make migrate`, `uv run fatecorg-crawler importar`
   e, daí em diante, `uv run fatecorg-crawler run --todas --sink banco`.
6. ✅ **API** (`apps/api`). Rotas na tabela abaixo; documentação interativa em `/docs`.
   - O upload manual é a saída para os PPCs do Drive de Pompeia: ao receber o documento, fecha
     os avisos abertos do curso para o mesmo tipo de documento;
   - testes com SQLite e storage local; validado também de ponta a ponta (Postgres + Garage
     descartáveis, dados reais importados, `uvicorn` e `curl`).

   | Rota | O que faz |
   | --- | --- |
   | `GET /unidades` | Unidades e cursos |
   | `GET /ppcs?unidade=&curso=&limite=&deslocamento=` | Versões, da mais recente para a mais antiga (até 200 por página) |
   | `GET /ppcs/{unidade}/{curso}/{sha256}` | Uma versão |
   | `GET /ppcs/{unidade}/{curso}/{sha256}/arquivo` e `/texto` | Download do documento e do texto extraído |
   | `GET /avisos?unidade=&curso=` | Avisos abertos (banner do front-end) |
   | `POST /ppcs` | Upload manual (multipart: `unidade`, `curso`, `tipo_documento`, `titulo`, `arquivo`). Desde 08/11, exige login (ver "Login com perfis") |

Depois disso: agendamento semanal (C9, ver abaixo) e o banner de avisos no Angular.

### Agendamento semanal (C9, 07/11/2026)

A frequência foi decidida com a parceira: domingo às 03h. O cron do GitHub Actions foi
descartado porque não guarda `data/` entre as execuções e não alcança o banco local. A coleta
roda numa máquina do grupo (ou da Fatec, no deploy):

- `scripts/agendar.sh` instala um **timer do systemd do usuário** (`Persistent=true`: uma rodada
  perdida com a máquina desligada acontece quando ela ligar) ou, sem systemd, uma linha no cron.
  `mostrar` exibe o que seria instalado sem mudar nada;
- `scripts/coleta-semanal.sh` faz uma rodada por vez (`flock`) e grava o log em `data/logs/`,
  guardando os 12 mais recentes;
- `run` agora sai com o **código 2** quando nenhuma página foi lida. Uma rodada sem rede não
  passa mais como sucesso;
- em qualquer falha, `fatecorg-crawler notificar-falha` manda por e-mail o fim do log. Antes do
  envio, os valores de variáveis com `SENHA`, `PASSWORD`, `SECRET`, `TOKEN`, `KEY` ou
  `DATABASE_URL` no nome, e senhas dentro de URLs, viram `***`;
- testes: 13 novos (`test_agendamento.py`), inclusive dos scripts de shell com um `uv` falso:
  trava, rotação, código de saída e notificação.

Falta, para a definição de pronto: escolher a máquina, rodar `make agendar` e conferir duas
rodadas automáticas no `coletas.jsonl` (ou na tabela `coleta`).

### Telas do Angular (07/11/2026)

Primeira versão do front-end sobre a API que já existe (detalhes em `apps/web/README.md`):

- **Telas:** unidades (com o selo "precisa de ação"), histórico do curso, documentos com filtro
  e upload manual. O banner de avisos leva ao formulário de envio já preenchido;
- **Contrato (W2):** `scripts/exportar-openapi.py` grava `apps/web/openapi.json` e
  `npm run api:tipos` gera os tipos TypeScript. O CI confere os dois, então uma mudança na API
  sem regenerar quebra o build;
- **Sem CORS:** o `ng serve` repassa `/api` para o uvicorn (`proxy.conf.json`); em produção, o
  proxy reverso faz o mesmo;
- **Versões:** o histórico agrupa por documento (mesmo link de origem). As matrizes A31, B31 e
  C31 de Marília são documentos diferentes, não versões umas das outras;
- **Sem Angular Material por ora:** HTML semântico e CSS próprio (81 KB transferidos na carga
  inicial). A troca continua aberta para a Amabili;
- **Testes:** 17 no Vitest (componentes com `HttpTestingController`, inclusive o A-8). O CI
  agora roda `ng test` e `prettier --check`, além do `ng build`;
- **Validação de ponta a ponta:** API descartável (SQLite + storage local, dados reais
  importados), `ng serve` e Chrome headless em 1280 e 375 px. Nenhuma tela passa de 375 px,
  nenhum erro no console. O upload pelo banner funcionou: token errado recusado, documento
  recebido e aviso do curso fechado.

Fica para depois: relatórios e a auditoria com axe e leitor de tela (W6). A busca, a comparação
e o login vieram logo depois (ver abaixo).

### Busca no conteúdo e comparação entre versões (07/11/2026)

- **Busca (A3):** `GET /busca?q=` procura no título e no texto extraído, com a sintaxe de busca
  na web (`"frase"`, `-palavra`, `or`). No Postgres, usa um índice GIN com a configuração
  `fatecorg_pt` (`portuguese` + `unaccent`): "estagio" acha "estágio", e "estagios" também.
  Os trechos destacados vêm do `ts_headline`, mas a API os devolve como dados, não HTML;
- **Texto no banco:** coluna `ppc_versao.texto` (migration 0002). O `RepoSink` e o upload gravam
  o texto ao registrar a versão; `fatecorg-crawler indexar` preenche as versões antigas;
- **SQLite:** os testes rodam a mesma busca em Python (`fatecorg_core.busca`), sem índice;
- **Comparação (A5):** `GET /ppcs/{u}/{c}/comparar?de=&para=`. A unidade é a linha lógica (as
  quebras que o PDF fez no meio da frase são desfeitas). Pouca mudança aparece palavra por
  palavra; trecho reescrito aparece inteiro, antes e depois. Comparar por parágrafo foi testado
  e descartado: num ementário, um "parágrafo" do PDF é quase uma página;
- **Telas:** `/busca` e `/unidades/:u/cursos/:c/comparar`, com link no histórico do curso;
- **Validação com dados reais** num Postgres descartável: busca em cerca de 130 ms ("gestao de
  pessoas" acha os 4 ementários de gestão, com "Gestão" e "Pessoas" destacados) e uso do índice
  confirmado com `EXPLAIN`. Os ementários C75 e M75 de Gestão Comercial têm só 31 linhas em
  comum: o M75 foi reescrito, e a tela mostra 22 trechos lado a lado em 0,2 s;
- **Testes:** 140 em Python (2 deles no Postgres, no CI) e 26 no Angular;
- o `alembic check` ignora o índice de expressão (`infra/migrations/env.py`), que o autogenerate
  não sabe comparar.

### Login com perfis (A1/W1, 08/11/2026)

Consulta e download continuam públicos; o login é para quem envia documentos. Detalhes de
segurança em `seguranca.md`.

- **Perfis:** `coordenador` envia só para a própria unidade; `admin_polo`, para qualquer uma;
  `consulta` entra, mas não envia;
- **Rotas:** `POST /auth/login`, `/auth/refresh` (204 para visitante) e `/auth/logout`. `POST /ppcs`
  agora exige login, e o token compartilhado `API_TOKEN_UPLOAD` foi removido (A-7);
- **Contas:** só pela linha de comando (`make usuario`, `uv run fatecorg-api redefinir-senha`). O
  cadastro pela tela entra com o Admin (W5);
- **Banco:** migration 0003 (`usuario`, `sessao_login`, `ppc_versao.enviado_por_id`);
- **Front:** `core/auth.ts` guarda o token só na memória e restaura a sessão pelo cookie ao
  recarregar; o interceptor renova e repete quando o token vence; `/enviar` tem guarda de rota e
  devolve à página de origem depois do login, com o formulário do banner preenchido;
- **Validação de ponta a ponta:** Postgres descartável (migrations subindo, descendo e
  `alembic check`), `ng serve` e Chrome headless em 1280 e 375 px: login, senha errada, cookie
  `HttpOnly`/`Secure`/`Strict` pelo proxy, upload com autor gravado, sessão mantida ao recarregar,
  logout. Nenhuma tela passa de 375 px e o único erro no console é o 401 da senha errada;
- **Testes:** 166 em Python e 44 no Angular.

### E-mail de nova versão (A6, 08/11/2026)

- **Regra:** o texto extraído decide. Se a versão nova tem o mesmo texto da anterior do mesmo
  documento (mesmo link), só o arquivo mudou: nada de e-mail, e o histórico mostra o selo "mudou só
  o arquivo". Sem texto (zip, imagem) não dá para afirmar, então avisa. Upload não tem link e conta
  sempre como documento próprio, igual ao histórico da tela;
- **Fila no banco:** `VersaoRepo.registrar` grava a linha em `notificacao` na mesma transação da
  versão, então crawler e upload seguem a mesma regra. A importação da Fase 1 não enfileira;
- **Envio:** um e-mail com todas as pendentes (até 100), ao fim da rodada do crawler (`--sink banco`)
  e depois da resposta do upload. Se o SMTP falhar, fica pendente e o erro é anotado (só o tipo).
  Duas execuções juntas não repetem o aviso (`SKIP LOCKED`);
- **Destinatários:** `NOTIFICACAO_DESTINATARIOS`, conforme `decisoes.md`. Preferências por usuário
  ficam para quando a parceira decidir quem recebe. Sem SMTP configurado as versões ficam pendentes e
  saem no primeiro envio depois de configurado;
- **Mailpit** no compose: caixa falsa em `http://localhost:8025`. No `.env`:
  `NOTIFICACAO_SMTP_HOST=localhost`, `NOTIFICACAO_SMTP_PORTA=1025`, `NOTIFICACAO_SMTP_TLS=false`;
- **Validação:** Postgres e Mailpit descartáveis: primeira versão e upload chegam à caixa, PDF com o
  mesmo texto não gera e-mail, 4 envios simultâneos saem uma vez, SMTP fora do ar guarda a pendência
  e o envio seguinte a entrega;
- **Testes:** 181 em Python e 44 no Angular.

### Admin › Coletas (parte do W5, 08/11/2026)

- `GET /coletas?unidade=&status=`, só para `admin_polo`: todos os resultados da rodada mais recente
  de cada curso. A falha na home da unidade só aparece enquanto for mais nova que as coletas dos
  cursos;
- tela `/admin/coletas`, uma linha por curso, com os resultados somados, o erro e o filtro "só com
  problema";
- só o `--sink banco` grava na tabela `coleta`: com o padrão `jsonl`, o painel fica vazio;
- **Validação com as 45 coletas reais** num Postgres descartável, no Chrome a 1280 e 375 px: 3 de 6
  cursos com problema (os 2 do Drive de Pompeia e o MAP sem documento), coordenador recusado, sem
  erros no console;
- **Testes:** 186 em Python (2 deles no Postgres) e 51 no Angular.

Do W5, faltam os relatórios (dependem da parceira) e o cadastro de unidades, cursos e usuários.

### Acessibilidade (W6, 21/11/2026)

**Auditoria:** axe-core 4.10 (WCAG 2.0, 2.1 e 2.2 nível AA, mais boas práticas) no Chrome, com os
dados reais num Postgres descartável. Foram 13 estados de tela (com e sem login, erros de
formulário, busca vazia e sem resultado, banner de avisos), em 1280 e 375 px, nos temas claro e
escuro. Também foram testados o reflow em 320 px, a ordem de foco e o indicador visível pelo
teclado.

**O axe não acusou nenhuma violação**, nem antes das correções. Os problemas vieram dos testes de
teclado e da revisão dos templates, que o axe não cobre:

| Problema | Correção |
| --- | --- |
| Ao trocar de página pelo menu, o foco ficava no link e a rolagem não voltava ao topo: o leitor de tela não percebia a página nova | O foco vai para o `h1` da página nova (`core/foco.ts`) e a rolagem volta ao topo. Mudar só filtros na URL não mexe no foco |
| Contagem da busca e "comparação pronta" num elemento recriado a cada vez: região viva assim costuma não ser lida | Região viva única no `app.html`, alimentada pelo serviço `Anuncio` (busca, comparação, filtro de coletas) |
| `<ins>` e `<del>` da comparação não são anunciados pela maioria dos leitores de tela | Texto oculto "[adicionado: …]" e "[removido: …]" |
| Bloco reescrito com `aria-label` num `div` sem papel: o leitor de tela ouvia só "Texto removido", sem o texto | `role="group"`, que nomeia o bloco sem esconder o conteúdo |
| Depois do envio, a confirmação aparecia longe do foco | O foco vai para "Documento recebido"; "Enviar outro" o devolve ao campo de arquivo |
| Links repetidos ("enviar o arquivo", "Baixar documento") indistinguíveis na lista de links do leitor de tela | Texto oculto com o curso ou a versão; links que abrem nova aba avisam "(abre em nova aba)" |

Depois das correções, o axe continua sem violações e o foco vai para o título ("Buscar nos
documentos") ao trocar de página. A busca anuncia "5 documentos encontrados" sem tirar o foco do
campo.

**O que não foi feito:** teste com um leitor de tela de verdade (NVDA no Windows, VoiceOver no
celular), que fica para a Amabili ou outro membro. A auditoria automática entra no CI com o W7.

### Mockup visual (21/11/2026)

O grupo publicou o mockup das telas (canvas "BD PPCs — Crawler das Fatecs", no claude.ai): identidade
do Centro Paula Souza (vermelho `#B20000`, Open Sans), barra de acessibilidade (A+, A−, alto
contraste) e quatro telas: **Painel**, **Buscar PPCs**, **Detalhe do PPC** e **Unidades e coletas**.

O que o mockup pede e a API ainda não tem:

| Item do mockup | Situação |
| --- | --- |
| Painel com indicadores e "mudanças recentes" | Dá para montar com as rotas atuais, menos "Removido do site" (o crawler não registra remoção) e "próxima coleta" (a API não conhece o agendamento) |
| Status das coletas na página pública | Hoje `/coletas` é só do admin do polo |
| Busca com filtro de curso, "só a versão vigente", "coletado desde", ordenação e paginação | A API filtra só por unidade e tipo |
| Versões numeradas (versão 1, 2, 3) e "vigente/substituída" | Calculável no front a partir do histórico |
| "Coletar agora" e "Coletar todas agora" | Feito em 21/11 (seção "Coletar agora e registro de execuções") |
| Coleta "em andamento" e registro por execução (páginas visitadas, duração) | Feito em 21/11 (tabela `execucao`) |
| Nome "BD PPCs" no cabeçalho | O nome decidido em 12/10/2026 é **FatecOrg** (`decisoes.md`) |
| Login, envio e lista de documentos | Não aparecem no mockup; as telas atuais continuam |

**Decidido e feito em 21/11/2026** (decisões em `decisoes.md`):

- Identidade e as quatro telas implementadas, com o nome **FatecOrg**. A fonte Open Sans é servida
  pelo próprio site (`@fontsource/open-sans`), sem chamar o Google Fonts;
- API: `numero_versao` e `vigente` em cada versão; busca com filtro de curso, data, só vigentes,
  ordenação e paginação; `GET /unidades/situacao` público, sem detalhes de erro;
- "Documentos" virou a busca sem termo; o registro detalhado das coletas foi para "Unidades e
  coletas", só para o admin; "Entrar" no topo e "Enviar documento" no menu;
- Barra de acessibilidade: A+ e A− (escala de 87,5% a 150%) e alto contraste, salvos no navegador.
  Os testes de ponta a ponta passam o axe também no alto contraste e com a fonte ampliada;
- Ajustes ao mockup por acessibilidade: o nome dos botões A+ e A− começa pelo texto visível
  (WCAG 2.5.3) e o foco no menu vermelho é branco;
- Corrigido um defeito antigo: com `<base href="/">`, o "Pular para o conteúdo" de uma página
  interna voltava à página inicial;
- Fora por enquanto: "Removido do site" (o crawler não registra remoção), "próxima coleta" (a API
  não conhece o agendamento) e "Coletar agora" (próxima etapa);
- Validado num Postgres com os dados reais (busca, filtros, numeração e situação) e no Chrome a
  1280 e 375 px, no tema claro e no alto contraste.

### Catálogo no banco e cadastro de unidades e cursos (W5, 22/11/2026)

Decisão do Marcio em 22/11: inverter a fonte do catálogo (`decisoes.md`).

- **Antes:** o `unidades.yaml` era a fonte, e cada coleta com o banco recopiava o YAML por cima.
  Uma edição feita numa tela seria desfeita no domingo seguinte;
- **Agora:** o banco é a fonte. O crawler e o worker leem dele só as unidades e os cursos ativos, e a
  coleta nunca reescreve um curso existente (só cria os que descobrir). O YAML virou carga inicial:
  `fatecorg-crawler semear` cria o que falta sem tocar no resto, e a importação semeia antes;
- **Tela Cadastro** (admin do polo, no menu): unidades (nome, cidade, site, plataforma, ativa) e
  cursos (nome, página, ativo). Desativar tira da coleta e do site público; nada é apagado;
- **Sugestões:** os cursos que o menu do site lista e não estão cadastrados (detecção de 21/11)
  agora ficam gravados (`curso_sugerido`) e aparecem na tela com Cadastrar (abre o formulário já
  preenchido) e Ignorar;
- **Segurança:** a página de um curso precisa estar no domínio do site da unidade; os domínios de
  onde se baixa arquivos continuam no `.env`;
- **Validação:** Postgres descartável (migration 0007 sobe, desce e não diverge; edição feita na
  tela sobrevive a um novo `semear`; curso inativo sai da coleta) e o fluxo de ponta a ponta:
  sugestão da coleta → cadastrar → curso na lista pública.

### Cadastro de usuários (W5, 22/11/2026)

- **Tela "Usuários"** (só admin do polo, no menu): lista as contas com perfil, unidade e situação
  (ativa, desativada, bloqueada, senha temporária); cria, edita nome, perfil e unidade, desativa,
  reativa e redefine a senha;
- **Senha temporária:** a API gera 16 caracteres aleatórios ao criar ou redefinir, devolve só nessa
  resposta (`Cache-Control: no-store`) e a tela mostra uma vez, com botão de copiar e o lembrete de
  entregar pessoalmente. Até a pessoa trocá-la (`/conta/senha`), a API recusa envio e
  administração, e a tela leva direto à troca depois do login;
- **Troca de senha** pela própria pessoa (link no nome, no topo): senha atual errada conta como
  tentativa de login (5 seguidas bloqueiam por 15 min);
- **Proteções:** ninguém desativa nem rebaixa a própria conta, e o sistema nunca fica sem um admin
  do polo ativo; desativar ou redefinir encerra as sessões da conta;
- **`make usuario`** continua para o primeiro admin, antes de existir alguém para usar a tela;
- **Defeito achado pelos testes de ponta a ponta:** o interceptor não mandava o token para nenhuma
  rota `/auth/`, então a troca de senha voltava "sessão expirada". Agora só login, refresh e logout
  ficam sem token;
- **Unidades e cursos:** a inversão foi decidida e feita no mesmo dia (seção "Catálogo no
  banco");
- Migration 0006 (`usuario.trocar_senha`).

### Coletar agora e registro de execuções (21/11/2026)

- **Fila no banco:** o botão "Coletar agora" (uma unidade) ou "Coletar todas agora" grava um pedido
  em `execucao` (migration 0005); a API não acessa os sites. O worker
  `fatecorg-crawler atender` (`make atender`) atende a fila, uma rodada de cada vez;
- **Registro:** toda rodada com o banco entra no registro (agendada, terminal ou site), com início,
  fim, cursos lidos, versões novas e páginas sem resposta. Em Unidades e coletas, o admin vê o
  "Registro de execuções" com filtro (todas, só falhas, com versões novas);
- **Na tela:** enquanto há coleta pedida ou rodando, a unidade mostra "Aguardando" ou "Em
  andamento" (também para visitantes, sem dizer quem pediu) e a página se atualiza a cada 5 s;
- **Proteções:** só o admin do polo; um pedido ativo por escopo (409 para o repetido); rodada presa
  há mais de duas horas é liberada; um pedido que falha não derruba o worker;
- **Validação:** Postgres descartável (índice parcial, dois workers juntos pegando um pedido só,
  migration sobe, desce e não diverge) e o worker de ponta a ponta com o site simulado;
- **Falta:** rodar o worker como serviço na máquina da coleta, junto do agendamento (C9).

### Testes de ponta a ponta (W7, 21/11/2026)

- **Playwright 1.64** com `@axe-core/playwright`, em `apps/web/e2e/`. Cada execução sobe do zero
  a API de teste (`e2e/servidor.py`: SQLite, storage em pasta temporária e dados fixos, sem
  `.env`) na porta 8001 e o `ng serve` na 4300, sem brigar com o ambiente de desenvolvimento;
- **Fluxos:** busca sem acento → histórico → comparação; aviso do Drive → login → envio → aviso
  fechado → Coletas → sair; coordenador sem acesso a Coletas; senha errada; teclado (pular para o
  conteúdo, foco no título ao trocar de página);
- **Acessibilidade a cada PR:** cada tela visitada passa pelo axe com as regras da auditoria do W6;
  as telas públicas também rodam em 375 px, conferindo que nada exige rolagem horizontal;
- **CI:** job `e2e`. Se falhar, o relatório e os traces ficam como artefato por 7 dias;
- **Local:** `cd apps/web && npx playwright install chromium && npm run e2e`, ou, com o Chrome
  já instalado, `PW_CANAL=chrome npm run e2e`. 9 testes em cerca de 30 s.

### Decisões do banco (06/11/2026)

- Enums guardados como **texto com CHECK**, não como tipo nativo do Postgres: incluir um valor
  novo (ex.: outro `TipoAviso`) é só mudar o CHECK na migration.
- `ppc_versao.origem` distingue `crawler` de `upload` (o upload manual da API).
- `aviso` guarda o histórico: um aviso resolvido ganha `resolvido_em` e continua no banco. Um
  índice único parcial garante só um aviso **aberto** por documento.
- `coleta.curso_id` é nulo quando a falha foi na home da unidade (na Fase 1, `curso_slug = "-"`).
- **Segurança da API:**
  - o upload exigia token, comparado em tempo constante (substituído pelo login em 08/11/2026). Sem `API_TOKEN_UPLOAD` no `.env`, o
    upload fica desligado (503);
  - limite de tamanho (`API_MAX_UPLOAD_MB`, padrão 50) e formato validado pela assinatura do
    arquivo, não pela extensão;
  - slugs e SHA validados por regex (bloqueia `../`);
  - CORS só para `API_CORS_ORIGENS`;
  - cabeçalhos `nosniff` e `no-referrer`;
  - a resposta não expõe as chaves do storage.
  Consulta e download são públicos, porque os documentos já são públicos nos sites das Fatecs.
- Detecção de formato e extração de texto foram para `packages/core/arquivos.py`, para que o
  crawler e o upload gravem igual.
- Repositórios não abrem transação: quem chama usa `with sessao(engine) as s:` e decide o commit.
- Os testes das tabelas rodam em SQLite (rápidos); o das migrations precisa de Postgres
  (`@pytest.mark.postgres`) e é pulado sem `TEST_DATABASE_URL`.

## Linha do tempo (12/10 a 14/10/2026)

| # | Branch | O que foi feito |
| --- | --- | --- |
| 1 | `develop` | Esqueleto do monorepo gerado pelo `scripts/bootstrap_monorepo.sh` (Fase 0, tarefa M1) |
| 2 | `develop` | CODEOWNERS só com `@Schinor` e `@leonardoricci-tsi` |
| 3 | `develop` | Projeto Angular em `apps/web` (M4); `ng build` ok |
| 4 | `develop` | Proteção contra vazamento de segredos (ver abaixo) |
| 5 | `chore/fatecorg-e-decisoes` | Sistema renomeado para **FatecOrg**; decisões da parceira; inventário de Pompeia e Marília |
| 6 | `chore/infra-garage` | **Garage** como object storage S3 no lugar do MinIO (M5) |
| 7 | `feat/crawler-pipeline` | Crawler da Fase 1 completo (C2 a C8, C10) |
| 8 | `feat/crawler-avisos-drive` | Avisos de documento bloqueado no Drive, com notificação por e-mail (14/10/2026) |
| 9 | `feat/core-persistencia` | Fase 2: tabelas, Alembic, repositórios, storage S3, `RepoSink`, importação e API (06/11/2026) |
| 10 | `fix/seguranca-pentest` | Pentest local, 11 correções com teste de regressão e dependências sem CVE (06/11/2026) |
| 11 | `feat/crawler-agendamento` | Coleta semanal agendada (C9): timer do systemd ou cron, log, trava e e-mail de falha (07/11/2026) |
| 12 | `feat/web-telas` | Telas do Angular (unidades, histórico, documentos, upload, banner de avisos) e contrato OpenAPI no CI (07/11/2026) |
| 13 | `feat/busca-comparacao` | Busca full-text em português sem acento (A3) e comparação entre versões (A5), com as telas (07/11/2026) |
| 14 | `feat/auth-login` | Login com perfis, refresh rotativo e upload autenticado com registro do autor (A1/W1, A-7) (08/11/2026) |
| 15 | `feat/notificacao-email` | E-mail de nova versão com fila no banco, selo "mudou só o arquivo" e Mailpit no compose (A6) (08/11/2026) |
| 16 | `feat/admin-coletas` | Painel de saúde do crawler para o admin do polo (W5, parte) (08/11/2026) |
| 17 | `feat/acessibilidade` | Auditoria com axe e teclado; foco ao trocar de página, região viva e diff acessível (W6) (21/11/2026) |
| 18 | `feat/e2e-playwright` | Testes de ponta a ponta com Playwright e axe no CI (W7) (21/11/2026) |
| 19 | `feat/telas-mockup` | Telas do mockup: Painel, Buscar PPCs, Detalhe do documento e Unidades e coletas; barra de acessibilidade (21/11/2026) |
| 20 | `feat/coletar-agora` | "Coletar agora" pelo site, worker do crawler e registro de execuções (21/11/2026) |
| 21 | `fix/marilia-dsm-e-favicon` | DSM de Marília no seed, aviso de curso fora do seed e ícone próprio na aba (21/11/2026) |
| 22 | `feat/cadastro-usuarios` | Cadastro de usuários pela tela com senha temporária e troca de senha (W5) (22/11/2026) |
| 23 | `feat/catalogo-no-banco` | Catálogo no banco: cadastro de unidades e cursos pela tela e sugestões da coleta (W5) (22/11/2026) |
| 24 | `sec/pentest-rodada-2` | Rodada 2 do pentest: 6 achados corrigidos (B-1 a B-6) e 2 dependências atualizadas (27/11/2026) |
| 25 | `main` | Itens 18 a 24 na `develop` e na `main`, licença MIT e tag `v1.0` (27/11/2026) |

As branches 5 a 7 estavam empilhadas e já estão todas na `main` (e a `develop` foi atualizada
para a `main` em 14/10/2026). Daqui em diante, cada branch de tarefa sai da `develop`.

## Fase 0: monorepo

### O que o `bootstrap_monorepo.sh` faz

É um script que só **cria arquivos**: não instala nada e não acessa a rede.

1. **Proteção:** `set -euo pipefail` e recusa se a pasta de destino já existir.
2. **Pastas:** `apps/{crawler,api,web}`, `packages/core`, `infra`, `docs`, `data`, `.github`.
3. **Raiz:** `pyproject.toml` com o **uv workspace** (core, crawler, api), Ruff, pytest e pyright,
   mais `.gitignore`, `.editorconfig`, `.env.example`, `Makefile` e `.python-version` (3.12).
   Cada arquivo é escrito com heredoc `<<'EOF'`; as aspas impedem o bash de expandir `$variáveis`.
4. **GitHub:** CI (job `python` com Ruff e pytest; job `web` com `ng build`), CODEOWNERS e
   templates de PR e issue.
5. **`packages/core`:** as entidades Pydantic, que são o contrato de dados.
6. **`apps/crawler`:** `drive.py`, `discover.py` e `cli.py` com código real; os outros módulos
   eram stubs; seed com Pompeia; testes da heurística.
7. **`apps/api`:** FastAPI mínima com `/health`.
8. **`apps/web`, `infra`, `docs`:** README do Angular, Docker Compose, ADR 0001 e contrato de dados.

### Ajustes feitos depois do bootstrap

| Problema | Correção |
| --- | --- |
| O job `web` do CI usava `hashFiles` no `if` do job, o que o GitHub Actions não aceita | `if` removido (o Angular já existe) |
| `data/` com `!data/.gitkeep` não versionava a pasta | Padrão trocado para `data/*` |
| Faltava o marcador `rede` do pytest | Testes com `-m rede` ficam fora do CI |
| O Ruff atual formata blocos de código dentro de `.md` e quebrava o `make lint` por causa dos documentos de planejamento | Os documentos `0*_*.md` ficam fora do Git (`.gitignore`) |
| O CI só rodava na `main` | Roda também na `develop` |

## Segurança: nada sensível no repositório

| Camada | Como funciona |
| --- | --- |
| `.gitignore` | Bloqueia `.env*` (só o `.env.example` passa), chaves (`.pem`, `.key`, `id_rsa*`, `id_ed25519*`), credenciais (`credentials*.json`, `service-account*.json`, `client_secret*.json`), `.npmrc`, `.pypirc`, `.netrc`, `.pgpass`, bancos e dumps locais, logs e `data/` |
| Hook de pre-commit | **gitleaks** (senhas, tokens, chaves), detector de chave privada, bloqueio de arquivos acima de 1 MB e Ruff. Instale uma vez por clone: `uv run pre-commit install` |
| CI | Job `segredos` roda o gitleaks sobre **todo o histórico** em cada PR e push |
| `.env` | Gerado por `make env` com segredos aleatórios e permissão 600. E-mails (contato do crawler, notificações) ficam só nele |
| Fixtures de teste | HTML real **sem `<script>`/`<style>`**: o gitleaks achou uma chave de API do Google embutida nos scripts do Google Sites. Também removemos o parâmetro `ouid` (ID de conta Google) |
| Meta das coletas | Os cabeçalhos salvos em `data/raw/*.meta.json` não incluem `Set-Cookie` |
| Commits | Só na autoria do Marcio, sem linhas de coautoria |

Ainda falta fazer no GitHub: em Settings → Code security, ligar **Secret scanning** e **Push
protection**.

## Decisões

Estão em `decisoes.md`. Em resumo:

- nome do sistema: FatecOrg;
- unidades iniciais: Pompeia e Marília;
- coleta semanal, de madrugada;
- PPC guardado inteiro (os campos específicos ainda serão definidos);
- Marcio recebe as notificações e é o contato do crawler;
- object storage: Garage.

## Infra local (Garage + Postgres)

```bash
make env        # uma vez: cria o .env com segredos aleatórios
make infra-up   # sobe Postgres 16 e Garage v2.4.1 e cria a chave e o bucket "ppcs"
make infra-down
```

- `infra/garage/garage.toml` não tem segredos. `rpc_secret` e `admin_token` vêm das variáveis
  `GARAGE_RPC_SECRET` e `GARAGE_ADMIN_TOKEN` do `.env`.
- O `docker compose` **falha** se faltar algum segredo no `.env`, em vez de usar um valor padrão
  inseguro.
- As portas ficam só em `127.0.0.1`: Postgres na 5432 (ou em `POSTGRES_PORTA`), S3 na 3900 e admin do Garage na 3903.
- `scripts/garage-init.sh` faz o layout de um nó, importa a chave S3 do `.env` e cria o bucket.
  Pode rodar quantas vezes quiser.
- Validado com put/get/delete via boto3 no bucket `ppcs`.

## Fase 1: crawler

O que cada módulo faz está em `apps/crawler/README.md`. Em resumo:

```text
seed → páginas de curso → fetch (robots, 2 s, cache) → discover (pontuação)
     → download (formato, SHA-256) → dedup → data/ppcs/... + texto → ppcs.jsonl / coletas.jsonl
```

### O que os sites mostraram

- **Pompeia (Google Sites):**
  - o PPC fica num iframe do Drive com a URL em `data-src` e o nome no `aria-label`, por isso a
    heurística original não achava nada;
  - o HTML estático basta, sem Playwright (resposta do spike C2);
  - o curso de MAP não publica o PPC.
- **Marília (WordPress do CPS):**
  - não há PPC, só matrizes e ementários (alguns em `.zip`) num Azure Blob do CPS;
  - o crawler passou a classificar `tipo_documento`: `ppc`, `matriz` ou `ementario`.
- **`robots.txt` do Google Drive:**
  - **proíbe o download direto (`/uc`)**;
  - o crawler respeita a regra e registra `erro_drive`;
  - **os PPCs de Pompeia ainda não são baixados**. As opções estão em `decisoes.md`.

### Primeira rodada real

| Rodada | Resultado |
| --- | --- |
| 1ª (`run --todas`, 33 s) | 12 documentos novos de Marília; 2 PPCs de Pompeia bloqueados pelo `robots.txt`; MAP sem PPC |
| 2ª, logo em seguida | 12 `sem_mudanca`: nada duplicado (definição de pronto da C6) |

O `relatorio` mostrou cobertura de 3/6 cursos.

### Avisos do Drive (14/10/2026)

Decisão em `decisoes.md`. Ao fim de cada `run`, o crawler transforma as coletas `erro_drive`
causadas pelo `robots.txt` em avisos `drive_bloqueado`:

- `data/avisos.json` guarda os avisos **abertos** (um por unidade, curso e arquivo), com
  `detectado_em` (primeira rodada) e `visto_em` (última);
- um aviso **novo** é notificado uma vez: no terminal e, se `NOTIFICACAO_SMTP_HOST` e
  `NOTIFICACAO_DESTINATARIOS` estiverem no `.env`, por e-mail. Nas semanas seguintes ele continua
  aberto, mas não gera e-mail de novo;
- o aviso fecha quando a página do curso é lida e o bloqueio some. Erro de rede não fecha;
- `fatecorg-crawler avisos` lista os abertos por unidade e alerta quando há mais de uma unidade
  com o problema (gatilho para mapear a solução);
- Fase 2: o `RepoSink` grava os avisos numa tabela, a API expõe `GET /avisos` e o Angular mostra
  um banner na página da unidade/curso. O formato está em `contrato-dados.md`.

Com os dados reais, os avisos abertos são os 2 PPCs de Pompeia (Sistemas Inteligentes e Big Data
no Agronegócio).

### Testes

- **55 testes no CI** (49 da Fase 1 e 6 dos avisos):
  - unitários;
  - snapshots com o HTML real de 4 páginas;
  - HTTP simulado: 200, 304, 429 com retry, 5xx, robots, confirmação do Drive, formatos;
  - pipeline de ponta a ponta com dedup.
- **2 testes marcados `rede`**, que acessam os sites de verdade e só rodam localmente.
- Lint, formatação e pyright sem erros.

## Pendências

| Pendência | Responsável |
| --- | --- |
| Revisar o código dos PRs #1 a #9, mesclados sem revisão em 08/11; decidir se entra o Angular Material | Grupo, Amabili |
| Testar as telas com NVDA (Windows) e VoiceOver (celular) | Amabili |
| Configurar o SMTP no `.env` para os e-mails chegarem de verdade (no desenvolvimento, Mailpit) | Marcio |
| Definir com a parceira eixo, situação do curso e período: destrava os relatórios (A7/W5) | Grupo + parceira |
| Definir os campos específicos do PPC (abrir issue) | Grupo + parceira |
| Definir quem recebe as notificações além do responsável | Grupo + parceira |
| Lista oficial das demais Fatecs do Polo 08 | Parceira |
| Solução definitiva para o Drive, se outra Fatec tiver o mesmo bloqueio | Grupo + orientação |
| Agendamento semanal (C9): escolher a máquina, rodar `make agendar` e conferir 2 rodadas automáticas | Marcio + Ígor |
| Rodar o worker (`fatecorg-crawler atender`) como serviço na máquina da coleta, para o "Coletar agora" funcionar | Marcio + Ígor |
| OCR das matrizes em imagem (C11, opcional) | Marcio |
| Pendências de deploy do pentest (limite de taxa, HTTPS, `/docs`) | Ígor + Marcio (ver `docs/seguranca.md`) |
| Proteção da `main`/`develop`, labels e milestones (M3). Secret scanning e Push protection já estão ligados | Ígor / Marcio (com o `gh`) |
