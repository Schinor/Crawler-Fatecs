# Segurança: pentest e correções

Registro do pentest do FatecOrg, do que foi corrigido e do que ficou pendente. Atualize a cada
rodada: novas linhas nas tabelas, sem apagar as antigas.

## Rodada 1 (06/11/2026)

### Escopo e regras

- **Alvo:** API (`apps/api`), crawler (`apps/crawler`), domínio e storage (`packages/core`),
  dependências Python e do Angular (`apps/web`), configuração do repositório no GitHub.
- **Ambiente:** só local. Postgres, Garage e API **descartáveis**, em portas altas (55432,
  53900, 58000), com segredos aleatórios gerados na hora. Os dados são os da primeira coleta
  (`data/`), importados com `fatecorg-crawler importar`. Nada do `.env` ou do compose foi usado.
- **Não destrutivo:** nenhum site das Fatecs foi atacado. O comportamento do crawler foi testado
  com respostas simuladas (`httpx.MockTransport`).

### Ferramentas

| Ferramenta | Para quê |
| --- | --- |
| `pip-audit` | CVEs conhecidas nas dependências Python (`uv export`) |
| `npm audit` | CVEs nas dependências do Angular |
| `bandit` | Análise estática do código Python |
| `gitleaks` (pre-commit e CI) | Segredos no histórico |
| `scripts/pentest-local.sh` | Testes dinâmicos contra a API rodando (curl e Python) |
| Leitura de código | Autenticação, validação de entrada, redirects, limites de tamanho |

### Achados

Severidade: **Alta** (explorável sem credencial, impacto real), **Média** (exige condição
específica ou afeta disponibilidade), **Baixa** (endurecimento), **Info** (registro).

| ID | Severidade | Achado | Status |
| --- | --- | --- | --- |
| A-1 | **Alta** | `POST /ppcs` sem token: o servidor recebia o corpo inteiro (testado com 300 MB) antes de responder 401. Qualquer pessoa podia encher o disco temporário e gastar banda | ✅ Corrigido |
| A-2 | Média | `GET /ppcs?deslocamento=10^21` derrubava a consulta com erro 500 (`bigint out of range`) | ✅ Corrigido |
| A-3 | Média | Com o Garage fora do ar, o download ficava preso por mais de 60 s (timeouts padrão do boto3); muitas requisições assim esgotam os workers | ✅ Corrigido |
| A-4 | Média | Não há limite de requisições: 300 consultas seguidas, todas 200 | ⏳ Pendente (proxy) |
| A-5 | Baixa | `/docs` e `/openapi.json` públicos | ✅ Configurável (`API_DOCS=false`) |
| A-6 | Baixa | Cabeçalho `server: uvicorn` revela o servidor | ⏳ Pendente (deploy) |
| A-7 | Baixa | Upload com **um** token compartilhado: não dá para saber quem enviou nem revogar uma pessoa | ✅ Corrigido em 08/11 (login com perfis, ver abaixo) |
| A-8 | Info | O campo `titulo` do upload volta no JSON como veio. O Angular escapa por padrão; nunca usar `innerHTML` ou `bypassSecurityTrust*` com ele | 📌 Regra para o front; seguida nas telas de 07/11 e coberta por teste (`avisos-banner.spec.ts`) |
| C-1 | Média | O crawler seguia redirects sem conferir o destino: um site (ou link) podia levá-lo a `127.0.0.1`, à rede interna ou a `169.254.169.254` (metadados de nuvem), e a caminhos proibidos pelo `robots.txt` | ✅ Corrigido |
| C-2 | Média | Respostas eram lidas inteiras na memória, sem limite de tamanho | ✅ Corrigido |
| C-3 | Baixa | A URL do formulário de confirmação do Drive era seguida sem validar o domínio | ✅ Corrigido |
| D-1 | Média | `certifi` 2026.7.22 com 2 CVEs (usado em runtime pelo httpx e pelo boto3) | ✅ Atualizado |
| D-2 | Baixa | `filelock` e `virtualenv` com CVEs (só desenvolvimento, via pre-commit) | ✅ Atualizados |
| D-3 | Baixa | 8 vulnerabilidades no ferramental do Angular (Vite, Vitest, CLI, zod, undici). Nenhuma no bundle de produção | ✅ `npm audit`: 0 |
| E-1 | Info | `bandit`: SHA1 para nome de arquivo de cache (não é uso criptográfico) e um `assert` na CLI | ✅ Ajustados |
| G-1 | Média | GitHub: `main` e `develop` sem proteção de branch; Dependabot desligado | ⏳ Pendente (M3) |

**O que resistiu**, sem achado:

- **Autenticação do upload:** sem header, `Bearer` vazio, esquema `Basic` e token na query
  recebem 401. `bearer` minúsculo é aceito, como manda a RFC 6750.
- **Travessia de caminho:** `..%2F` em slug e SHA recebem 404 ou 422, por causa das regex.
- **SQL injection** na query: 422. Os repositórios usam o ORM com parâmetros.
- **PDF com 20 mil páginas** (2,4 MB): extraído em cerca de 1 s.
- **CORS:** só a origem configurada recebe `Access-Control-Allow-Origin`.
- **Cabeçalhos de download:** o nome do arquivo é montado com slug, enum e SHA já validados, então
  não há injeção.

### Correções

| ID | O que mudou | Onde | Teste |
| --- | --- | --- | --- |
| A-1 | Middleware confere o token e o `Content-Length` **antes** de ler o corpo; a dependência da rota continua como segunda barreira | `apps/api/.../main.py`, `deps.py` | `test_a1_*` (corpo que falha se for lido) |
| A-2 | `deslocamento` limitado a 100 000 | `rotas/ppcs.py` | `test_a2_*` |
| A-3 | S3 com `connect_timeout=5`, `read_timeout=10` e 2 tentativas; erro do storage vira 503 genérico, sem endereço interno | `packages/core/.../storage`, `main.py` | `test_a3_*` |
| A-5 | `API_DOCS=false` desliga `/docs`, `/redoc` e `/openapi.json` | `config.py` | `test_a5_*` |
| C-1 | Hook em **toda** requisição, inclusive redirects: bloqueia IP interno (literal ou por DNS) e confere o `robots.txt` do destino | `apps/crawler/.../fetch.py` | `test_c1_*` |
| C-2 | Leitura em blocos com limite `CRAWLER_MAX_MB_RESPOSTA` (padrão 100) | `fetch.py` | `test_c2_*` |
| C-3 | Formulário do Drive só para `drive.google.com`, `drive.usercontent.google.com` ou `docs.google.com` | `download.py` | `test_c3_*` |
| D-1..3 | `uv lock --upgrade-package ...`; `npm audit fix` e `npm update` (Angular 22.2.5, Vite 8.3.5) | `uv.lock`, `apps/web/package-lock.json` | `pip-audit` e `npm audit` sem achados; `ng build` ok |
| E-1 | `sha1(..., usedforsecurity=False)`; `assert` trocado por erro da CLI | `fetch.py`, `cli.py` | `bandit` sem achados |

Reteste no mesmo ambiente descartável, depois das correções:

- 300 MB sem token: **401 com 0 bytes recebidos**;
- `deslocamento` gigante: **422**;
- Garage pausado: **503 em segundos**, com a mensagem genérica.

### Pendências (para o deploy)

| ID | O que fazer | Responsável |
| --- | --- | --- |
| A-4 | Limite de requisições no proxy reverso (ex.: nginx `limit_req` por IP, mais rígido no `POST /ppcs`) | Ígor |
| A-5 | Em produção, `API_DOCS=false` ou `/docs` só pela rede interna | Ígor |
| A-6 | `uvicorn --no-server-header` e HTTPS no proxy (HSTS) | Ígor |
| A-8 | Revisar no PR do front que `titulo` e `mensagem` só são exibidos com interpolação (`{{ }}`) | Amabili |
| G-1 | Proteção de `main`/`develop` (PR obrigatório, CI verde) e Dependabot ligado | Marcio (com o `gh`) |

### Rotas novas depois da rodada 1 (07/11/2026)

Revisadas ao serem criadas; entram no escopo da próxima rodada do pentest.

| Rota | Cuidado tomado |
| --- | --- |
| `GET /busca` | `q` de 2 a 200 caracteres e no máximo 50 resultados; a consulta vai como parâmetro para o `websearch_to_tsquery`, sem SQL montado à mão. Os trechos voltam como dados (`texto`, `destaque`), nunca HTML (A-8) |
| `GET /ppcs/{u}/{c}/comparar` | Comparar custa CPU: textos acima de 60 mil palavras são recusados (o maior real tem 20 mil) e o resultado fica em cache (o texto de uma versão nunca muda). Só compara versões do mesmo curso |
| `GET /unidades/situacao` | Público por decisão de 21/11/2026: só situação e data, sem mensagem de erro, URL ou registro de execução. Montado a partir das coletas, sem consulta montada à mão |
| `GET /busca` (filtros de 21/11) | `curso` validado por regex, `desde` como data, `ordem` por lista fechada, `deslocamento` até 1000 |
| `POST /coletas/execucoes` | Só `admin_polo`, conferido no banco. Aceita só o slug de uma unidade cadastrada (nunca uma URL): a API apenas grava o pedido e não acessa site nenhum. Um pedido ativo por escopo (checagem + índice único parcial) evita enfileirar rodadas em série. Quem pediu fica registrado e não aparece na rota pública |
| `/cadastro` (22/11) | Só `admin_polo`. Endereços só `http`/`https` de até 500 caracteres; a página de um curso precisa estar no mesmo domínio do site da unidade, para o cadastro não apontar o crawler para outros sites. O site de uma unidade nova pode ser qualquer endereço público: o crawler continua bloqueando a rede interna e respeitando o `robots.txt`. A lista de domínios de onde se baixa arquivos fica no `.env`, fora da tela |
| `/usuarios` (22/11) | Só `admin_polo`, conferido no banco. Senha temporária de 16 caracteres aleatórios (`secrets`), devolvida uma vez com `no-store` e nunca guardada em claro; enquanto não for trocada, a API recusa envio e administração. Ninguém tira o próprio acesso de admin; sempre sobra um admin ativo. Desativar e redefinir encerram as sessões |
| `POST /auth/senha` (22/11) | Exige o token; a senha atual errada conta como falha de login e bloqueia na quinta; conta bloqueada não troca, nem com a senha certa |
| `GET /coletas` | Só `admin_polo`, conferido no banco a cada requisição. O erro gravado pelo crawler é exibido por interpolação (A-8) |

O limite de requisições do proxy (A-4) vale também para elas e é o que impede abuso em volume.

### Login (08/11/2026, fecha o A-7)

Substitui o token compartilhado (`API_TOKEN_UPLOAD` saiu). Entra no escopo da próxima rodada.

| Tema | Decisão |
| --- | --- |
| Senha | Argon2id (`argon2-cffi`), de 12 a 128 caracteres. Não existe cadastro pela API: contas só pelo `fatecorg-api`, e a senha nunca é argumento de linha de comando |
| Força bruta | 5 senhas erradas seguidas bloqueiam a conta por 15 min. A resposta e o tempo são os mesmos para e-mail inexistente, senha errada e conta bloqueada. O limite por IP continua sendo o do proxy (A-4), que deve ser mais rígido em `/auth/login` |
| Token de acesso | JWT HS256 de 15 min, só na memória do navegador. O algoritmo é fixo na leitura (`alg=none` recusado). `API_JWT_SEGREDO` com menos de 32 caracteres impede a API de subir |
| Refresh | Opaco, em cookie `HttpOnly`, `Secure`, `SameSite=Strict`, só em `/api/auth`. O banco guarda só o SHA-256 |
| Rotação | Cada uso troca o refresh. Reapresentar um já trocado encerra **todas** as sessões da conta. Exceção: 10 s de carência, para duas abas renovando juntas; nela sai só um token de acesso |
| A-1 | O middleware confere assinatura e perfil **antes** do corpo: sem login válido, ou com perfil `consulta`, nem 1 byte do upload é lido |
| Revogação | Conta desativada perde o acesso na hora: a rota confere o banco. `redefinir-senha` encerra as sessões |
| Autoria | `ppc_versao.enviado_por_id` registra quem enviou. Dado pessoal: não sai na API pública |

CSRF: não há cookie de autenticação nas rotas de dados (o `Authorization` é posto pelo JS), e o
cookie de refresh é `SameSite=Strict`.

## Rodada 2 (27/11/2026)

### Escopo

As rotas criadas depois da rodada 1, todas listadas acima como "entram na próxima rodada":
login e sessão, troca de senha, `/usuarios`, `/cadastro`, `/busca`, `/comparar`, `/coletas` e a
fila do "Coletar agora". Mesmo ambiente descartável da rodada 1 (agora em
`scripts/pentest-ambiente.sh`), com os dados reais da coleta e contas de teste com senha
aleatória. Nenhum site das Fatecs foi acessado.

Sondagens em `scripts/pentest_rodada2.py`: JWT forjado (outro segredo, sem `tipo`, `tipo=refresh`,
vencido, HS512, `sub` inexistente e gigante), tempo de resposta do login, rotação e reuso do
refresh, troca de senha com duas sessões abertas, cada rota de admin sem login e com perfil de
coordenador, campos a mais no JSON (mass assignment), ids fora do `integer`, endereços perigosos
no cadastro (`javascript:`, `file:`, `data:`, userinfo, subdomínio falso, outra porta), sintaxe
estranha no `websearch_to_tsquery`, 60 buscas em paralelo, comparação do maior documento, 20
pedidos de coleta simultâneos e corpos de 50 MB sem login, com e sem `Content-Length`.

### Achados

| ID | Severidade | Achado | Status |
| --- | --- | --- | --- |
| B-1 | Baixa | `sub` do JWT ou id na URL (`/usuarios/{id}`, sugestões) acima de 2³¹ derrubava a consulta com 500 (`integer out of range`). O `sub` exige o segredo; o id na URL exige login de admin | ✅ Corrigido |
| B-2 | Média | O commit da sessão do banco acontecia **depois** de a resposta sair: quem recebia "conta criada" e entrava logo em seguida levava 401 (visto no pentest), e uma falha no commit chegava ao cliente como sucesso, com a senha temporária de uma conta que não existia. Valia para todas as rotas de escrita do admin | ✅ Corrigido |
| B-3 | Média | Trocar a senha não derrubava as outras sessões: quem tivesse roubado uma continuava dentro (o refresh seguia renovando por 7 dias). Os tokens de acesso já emitidos também continuavam valendo até vencer (15 min), inclusive depois de o admin redefinir a senha | ✅ Corrigido |
| B-4 | Baixa | A página de um curso podia estar em outra **porta** do site da unidade (`https://site:8443/`): o cadastro conferia só o host | ✅ Corrigido |
| B-5 | Baixa | 20 pedidos de "Coletar agora" ao mesmo tempo: 4 respostas 500 (o índice único barrava, mas o erro não era tratado). "Todas" e uma unidade pedidas no mesmo instante podiam passar as duas | ✅ Corrigido |
| B-6 | **Alta** | O A-1 nas rotas JSON: sem login, a API lia na memória um corpo de 50 MB (ou maior) em `/auth/login` e nas rotas de admin antes de recusar; com envio em partes (chunked) não havia `Content-Length` para conferir. Algumas requisições assim em paralelo esgotam a memória do servidor | ✅ Corrigido |
| D-4 | Baixa | `opentelemetry-api` 1.45.1 (via FastAPI) e `soupsieve` 3.0.3 (via BeautifulSoup) com CVE | ✅ Atualizados (1.45.2 e 4.1.3) |
| B-7 | Info | Quem sabe o e-mail de uma conta consegue bloqueá-la por 15 min com 5 senhas erradas, e repetir. É o preço do bloqueio por conta; o limite por IP do proxy (A-4) reduz o abuso, e o admin desbloqueia pela tela ou pelo terminal | 📌 Aceito |
| B-8 | Info | Uma unidade pode ser cadastrada com site em `127.0.0.1` ou na rede interna. Só o admin cadastra, e o crawler recusa esses endereços ao visitar (C-1) | 📌 Aceito |

**O que resistiu**, sem achado:

- **JWT:** outro segredo, sem `tipo`, `tipo=refresh`, vencido, HS512 e conta inexistente: 401.
- **Tempo do login:** e-mail inexistente, senha errada e conta bloqueada respondem no mesmo tempo
  (60 a 90 ms, dentro da variação), sem revelar quais e-mails existem.
- **Refresh:** reapresentar um já girado, depois da carência, derruba também o novo; depois do
  logout, 401. Cookie com `HttpOnly`, `SameSite=Strict` e caminho `/api/auth`.
- **Perfis:** as 10 rotas de admin respondem 401 sem login e 403 para coordenador; rebaixar ou
  desativar uma conta tira o acesso na hora, sem esperar o token vencer.
- **Mass assignment:** `trocar_senha`, `ativo`, `senha_hash` e `id` enviados na criação de conta
  são ignorados.
- **Cadastro:** `javascript:`, `file:`, `ftp:`, `data:`, endereço com mais de 500 caracteres,
  userinfo (`site@evil`), subdomínio falso e host na query: 422. Slugs com `..`, maiúscula,
  acento e tamanho demais: 422.
- **Busca:** aspas sem par, `!!!!`, `:*`, `& | <->`, `'; drop table` e barras invertidas: 200,
  sem erro (o `websearch_to_tsquery` não falha com entrada inválida). 60 buscas, 20 em paralelo:
  a pior em 0,7 s.
- **Comparação:** versões de cursos diferentes: 404. O maior documento: 0,05 s.
- **Situação pública** (`/unidades/situacao`): não mostra quem pediu a coleta.
- **CORS:** outra origem não recebe `Access-Control-Allow-Origin`; `DELETE` não é permitido.

### Correções

| ID | O que mudou | Onde | Teste |
| --- | --- | --- | --- |
| B-1 | Ids da URL limitados a 2³¹−1 (422); `sub` fora da faixa é token inválido (401) | `schemas.py` (`Id`), `auth.py` | `test_b1_*` |
| B-2 | A sessão do banco é dependência com `scope="function"`: o commit (ou o erro dele) acontece antes da resposta | `deps.py` | `test_b2_*` |
| B-3 | A troca de senha encerra as outras sessões (fica a do navegador que trocou) e grava `usuario.sessoes_desde`: token emitido antes disso recebe 401, e o front renova sozinho. Vale também para a senha redefinida pelo admin e pelo terminal. O token ganhou o campo `emitido`, com microssegundos, porque o `iat` é em segundos | `auth.py`, `deps.py`, `rotas/auth.py`, `repositories/usuarios.py`, migration 0008 | `test_b3_*` |
| B-4 | Host e porta precisam bater; 80 e 443 contam como a mesma | `repositories/__init__.py` (`_endereco`) | `test_b4_*` |
| B-5 | Trava do Postgres (`pg_advisory_xact_lock`) enfileira os pedidos; o índice único continua como segunda barreira e vira 409 | `repositories/execucoes.py` | `test_b5_*` |
| B-6 | Middleware ASGI por fora de todos: 64 KB para as rotas JSON e o limite do upload em `POST /ppcs`. Recusa pelo `Content-Length` e, sem ele, conta os bytes que chegam e responde 413 na hora | `limites.py`, `main.py` | `test_b6_*` |
| D-4 | `uv lock --upgrade-package opentelemetry-api --upgrade-package soupsieve` | `uv.lock` | `pip-audit` sem achados |

Reteste no mesmo ambiente, depois das correções: nenhuma divergência no
`scripts/pentest-rodada-2.sh`. 50 MB sem login em qualquer rota JSON: **413 em 0,04 s**, com ou
sem `Content-Length`; 20 pedidos simultâneos: **um 202 e dezenove 409**; a sessão "roubada" cai
na troca de senha. `bandit` e `npm audit` sem achados; os 14 testes de ponta a ponta continuam
passando.

As pendências de deploy da rodada 1 (A-4, A-5, A-6) continuam: entram no Docker com o nginx.

## Como repetir

```bash
bash scripts/pentest-local.sh        # rodada 1; precisa do Docker e de data/ com a primeira coleta
bash scripts/pentest-rodada-2.sh     # rodada 2 (mesmo ambiente descartável)
uvx pip-audit -r <(uv export --all-packages --no-hashes --no-emit-workspace --frozen -q)
uvx bandit -q -r apps/api/src apps/crawler/src packages/core/src
(cd apps/web && npm audit)
```

Os scripts sobem o ambiente com `scripts/pentest-ambiente.sh`: portas altas e containers
próprios (`fatecorg-pg-teste`, `fatecorg-garage-teste`), removidos no fim. Os testes de regressão de cada achado estão em
`apps/api/tests/test_seguranca.py` e `apps/crawler/tests/test_seguranca.py` e rodam no CI.
