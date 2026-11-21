# Decisões e pendências com a parceira

Registro das respostas às pendências do plano. Cada decisão tem data, para sabermos o que mudou
desde então.

## Decididas

| Data | Tema | Decisão | Impacto |
| --- | --- | --- | --- |
| 12/10/2026 | Nome do sistema | **FatecOrg** | Pacotes `fatecorg-*`, CLI `fatecorg-crawler` |
| 12/10/2026 | Unidades iniciais | **Fatec Pompeia** e **Fatec Marília**. As demais Fatecs do Polo 08 entram depois | `apps/crawler/seeds/unidades.yaml`; inventário em `inventario-sites.md` |
| 12/10/2026 | Frequência de coleta | **1 vez por semana**, de madrugada (sugestão: domingo às 03h, `0 3 * * 0`) | Tarefa C9 (agendamento) |
| 12/10/2026 | Campos do PPC | Por enquanto o PPC é guardado **inteiro** (arquivo + texto extraído), sem extrair campos | Os campos específicos ainda serão definidos (ver abaixo) |
| 12/10/2026 | Object storage | **Garage** (S3 compatível, auto-hospedável) no lugar do MinIO | `infra/docker-compose.yml`, `make infra-up` |
| 12/10/2026 | Responsável pelo crawler | **Marcio** é o contato no User-Agent do crawler | E-mail só no `.env` local |
| 14/10/2026 | PPCs no Google Drive bloqueados pelo `robots.txt` | **Por enquanto:** o crawler não contorna; abre um **aviso** (`drive_bloqueado`), **notifica** o responsável por e-mail na primeira vez que ele aparece e, na Fase 2, o aviso aparece no **front-end**. Se **outras Fatecs** tiverem o mesmo problema, mapeamos uma solução definitiva | `avisos.py`, `data/avisos.json`, `fatecorg-crawler avisos`; e-mail via `NOTIFICACAO_SMTP_*` no `.env` |
| 12/10/2026 | Notificações | Por enquanto só o responsável pelo projeto (Marcio) recebe | O e-mail fica em `NOTIFICACAO_DESTINATARIOS` no `.env` local, nunca no repositório |
| 21/11/2026 | Mockup visual do grupo | Adotado como referência das telas (identidade do Centro Paula Souza). O **nome continua FatecOrg**, não "BD PPCs" como no mockup | `apps/web`, `docs/processo.md` |
| 21/11/2026 | Situação das coletas | **Pública, sem detalhes**: qualquer pessoa vê unidade, data e situação (ok, atenção, falha). Mensagens de erro e o registro por curso continuam só para o admin do polo | `GET /unidades/situacao`; `GET /coletas` segue restrito |
| 21/11/2026 | Botões "Coletar agora" | Ficam **para depois das telas**, só para o admin do polo | Precisam de execução em segundo plano e registro por execução |
| 22/11/2026 | Catálogo de unidades e cursos | **O banco passa a ser a fonte**, editado na tela Cadastro (admin do polo); o crawler lê dele. O seed YAML vira carga inicial (`fatecorg-crawler semear`) e continua valendo no modo JSONL. Os domínios de onde se pode baixar ficam no `.env`, fora da tela | `CatalogoRepo`, `/cadastro`, `apps/crawler/README.md` |
| 21/11/2026 | Navegação | "Entrar" no topo, ao lado da acessibilidade; "Enviar documento" no menu só para quem pode; a lista "Documentos" virou a busca sem termo | `apps/web` |

## Em aberto

- [ ] **Definir os campos específicos do PPC** que importam para os relatórios: por exemplo, carga
  horária, eixo tecnológico, disciplinas, perfil do egresso e data de aprovação. Até lá, a coluna
  `campos` (JSONB) da tabela `ppc_versao` fica vazia e a extração estruturada (Fase 4) não começa.
  Responsável: grupo + parceira.
- [ ] **Lista oficial das Fatecs do Polo 08** para completar o seed (hoje: Pompeia e Marília).
- [x] **Marília não publica o PPC completo**, só matrizes curriculares e ementários. Adotado
  provisoriamente: o crawler coleta esses documentos com `tipo_documento` (`ppc`, `matriz`,
  `ementario`). Confirmar com a parceira se isso atende ou se pedimos o PPC à unidade.
- [ ] **PPCs de Pompeia estão no Google Drive, e o `robots.txt` do Drive proíbe o download direto
  (`/uc`).** O crawler respeita e registra `erro_drive`. Opções: (a) pedir à Fatec Pompeia que
  publique o PDF também no próprio site; (b) carregar esses PPCs pelo upload manual da API
  (Fase 2); (c) o grupo e a orientação decidirem, por escrito, uma exceção para links que a
  própria instituição publica. Até decidir, nada é contornado.
  **Decidido em 14/10/2026 (provisório):** aviso + notificação + exibição no front-end (ver tabela
  acima). Gatilho para reabrir: o comando `avisos` ou o e-mail apontar `drive_bloqueado` em **mais
  de uma unidade**; aí escolhemos entre (a), (b) e (c) para todas de uma vez.
- [ ] **OCR (C11)**: 3 matrizes de Marília são imagem (`precisa_ocr`).
- [ ] **Pompeia, curso MAP**: a página do curso não tem o PPC; só o ementário aparece em
  `/secretaria/ementa`.
