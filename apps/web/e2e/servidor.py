"""API dos testes de ponta a ponta: SQLite e storage numa pasta temporária, com dados fixos.

Não usa o `.env` nem o Postgres/Garage do desenvolvimento: cada execução começa do zero.
O Playwright sobe este servidor sozinho (`playwright.config.ts`); para rodar à mão:
`uv run python e2e/servidor.py` (porta 8001).
"""

import hashlib
import os
import secrets
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
import uvicorn
from sqlalchemy import create_engine

from fatecorg_api.auth import gerar_hash
from fatecorg_api.config import ApiSettings
from fatecorg_api.main import create_app
from fatecorg_core.arquivos import chave_arquivo, chave_texto, extrair_texto
from fatecorg_core.db import Base, sessao
from fatecorg_core.domain import (
    Aviso,
    Coleta,
    Perfil,
    PPCEncontrado,
    StatusColeta,
    TipoAviso,
    TipoDocumento,
)
from fatecorg_core.notificacoes import NotificacaoSettings
from fatecorg_core.repositories import (
    AvisoRepo,
    CatalogoRepo,
    ColetaRepo,
    SugestaoRepo,
    UsuarioRepo,
    VersaoRepo,
)
from fatecorg_core.storage import LocalStorage
from fatecorg_crawler.pipeline import carregar_unidades

SENHA = os.environ.get("E2E_SENHA", "senha-dos-testes-e2e")  # só existe neste banco temporário
PORTA = int(os.environ.get("E2E_PORTA_API", "8001"))
SEMANA_1 = datetime(2026, 10, 4, 3, tzinfo=UTC)
SEMANA_2 = SEMANA_1 + timedelta(days=7)

EMENTA = (
    "Ementário do CST em Gestão Comercial.\n"
    "Disciplina: Gestão de Pessoas. Carga horária: {horas} horas.\n"
    "Estágio supervisionado obrigatório de {estagio} horas, com relatório final.\n"
    "Objetivo: formar profissionais para planejar e acompanhar a área comercial das empresas.\n"
)


def pdf(texto: str) -> bytes:
    """PDF com texto de verdade, longo o bastante para não ser tratado como imagem."""
    doc = pymupdf.open()
    pagina = doc.new_page()
    pagina.insert_textbox(pymupdf.Rect(50, 50, 550, 800), texto * 4, fontsize=9)  # type: ignore[attr-defined]
    return doc.tobytes()


def registrar(s, storage, unidade, curso, nome, tipo, url, texto, quando) -> None:
    conteudo = pdf(texto)
    sha = hashlib.sha256(conteudo).hexdigest()
    chave = chave_arquivo(unidade, curso, sha, "pdf")
    extraido = extrair_texto(conteudo)
    storage.guardar(chave, conteudo, "application/pdf")
    storage.guardar(chave_texto(chave), extraido.texto.encode(), "text/plain; charset=utf-8")
    ppc = PPCEncontrado.model_validate(
        {
            "unidade_slug": unidade, "curso_slug": curso, "curso_nome": nome,
            "tipo_documento": tipo, "pagina_url": f"https://exemplo.invalid/{curso}",
            "arquivo_url": url, "titulo_link": f"{tipo.value.capitalize()} {quando:%Y}",
            "sha256": sha, "caminho_local": chave, "caminho_texto": chave_texto(chave),
            "tamanho_bytes": len(conteudo), "paginas": extraido.paginas,
            "precisa_ocr": extraido.precisa_ocr, "coletado_em": quando,
        }
    )  # fmt: skip
    VersaoRepo(s).registrar(ppc, extraido.texto, notificar=False)


def montar():
    pasta = Path(tempfile.mkdtemp(prefix="fatecorg-e2e-"))
    engine = create_engine(f"sqlite:///{pasta / 'banco.db'}")
    Base.metadata.create_all(engine)
    storage = LocalStorage(pasta / "storage")
    gc = "CST em Gestão Comercial"
    with sessao(engine) as s:
        CatalogoRepo(s).sincronizar(carregar_unidades())
        url = "https://exemplo.invalid/ementario-gestao-comercial.pdf"
        registrar(s, storage, "marilia", "gestao-comercial", gc, TipoDocumento.EMENTARIO, url,
                  EMENTA.format(horas=80, estagio=240), SEMANA_1)  # fmt: skip
        registrar(s, storage, "marilia", "gestao-comercial", gc, TipoDocumento.EMENTARIO, url,
                  EMENTA.format(horas=120, estagio=300), SEMANA_2)  # fmt: skip
        matriz = "Matriz curricular do CST em Alimentos.\nTecnologia de alimentos.\n"
        registrar(s, storage, "marilia", "alimentos", "CST em Alimentos", TipoDocumento.MATRIZ,
                  "https://exemplo.invalid/matriz-alimentos.pdf", matriz, SEMANA_2)  # fmt: skip
        si = {"unidade_slug": "pompeia", "curso_slug": "sistemas-inteligentes",
              "curso_nome": "CST em Sistemas Inteligentes"}  # fmt: skip
        AvisoRepo(s).atualizar(
            [
                Aviso.model_validate(
                    si
                    | {
                        "tipo": TipoAviso.DRIVE_BLOQUEADO,
                        "pagina_url": "https://exemplo.invalid/sistemas-inteligentes",
                        "arquivo_url": "https://drive.google.com/file/d/1e2eExemploDeTesteAbc",
                        "titulo_link": "PPC Sistemas Inteligentes",
                        "mensagem": "O documento está no Google Drive e não pode ser baixado.",
                        "detectado_em": SEMANA_2,
                        "visto_em": SEMANA_2,
                    }
                )  # fmt: skip
            ],
            set(),
            SEMANA_2,
        )
        coletas = ColetaRepo(s)
        coletas.registrar(Coleta(**si, iniciada_em=SEMANA_2, status=StatusColeta.ERRO_DRIVE,
                                 detalhe={"erro": "bloqueado pelo robots.txt"}))  # fmt: skip
        coletas.registrar(Coleta(unidade_slug="marilia", curso_slug="gestao-comercial",
                                 curso_nome=gc, iniciada_em=SEMANA_2,
                                 status=StatusColeta.NOVO_PPC))  # fmt: skip
        # Um curso que o menu do site lista e não está cadastrado (como foi o DSM de Marília)
        SugestaoRepo(s).registrar(
            "marilia",
            {"https://fatecmarilia.cps.sp.gov.br/gestao-da-producao-industrial/":
             "Gestão da Produção Industrial"},
            SEMANA_2,
        )  # fmt: skip
        usuarios = UsuarioRepo(s)
        usuarios.criar("admin@e2e.invalid", "Admin E2E", gerar_hash(SENHA), Perfil.ADMIN_POLO)
        usuarios.criar("coord@e2e.invalid", "Coordenação E2E", gerar_hash(SENHA),
                       Perfil.COORDENADOR, "pompeia")  # fmt: skip
    return create_app(
        engine=engine,
        storage=storage,
        notificacao=NotificacaoSettings(_env_file=None),  # type: ignore[call-arg]
        settings=ApiSettings(_env_file=None, jwt_segredo=secrets.token_hex(32)),  # type: ignore[call-arg]
    )


if __name__ == "__main__":
    uvicorn.run(montar(), host="127.0.0.1", port=PORTA, log_level="warning")
