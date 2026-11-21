import io
import zipfile

import pymupdf
import pytest

PERFIL = "Perfil do egresso: o tecnólogo atua no desenvolvimento de sistemas inteligentes."
ANTES = [PERFIL, "Carga horária total: 2400 horas.", "Estágio supervisionado de 240 horas."]
DEPOIS = [PERFIL, "Carga horária total: 2800 horas.", "Estágio supervisionado de 240 horas."]


def pdf_paragrafos(paragrafos: list[str]) -> bytes:
    doc = pymupdf.open()
    pagina = doc.new_page()
    y = 72
    for p in paragrafos * 8:  # texto suficiente para não cair em "precisa de OCR"
        pagina.insert_textbox(pymupdf.Rect(72, y, 520, y + 40), p)  # type: ignore[attr-defined]
        y += 22
        if y > 780:
            pagina, y = doc.new_page(), 72
    return doc.tobytes()


@pytest.fixture
def duas_versoes(cliente, auth):
    shas = []
    for paragrafos in (ANTES, DEPOIS):
        resp = cliente.post(
            "/ppcs",
            data={"unidade": "pompeia", "curso": "big-data", "tipo_documento": "ppc"},
            files={"arquivo": ("ppc.pdf", pdf_paragrafos(paragrafos))},
            headers=auth,
        )
        assert resp.status_code == 201, resp.text
        shas.append(resp.json()["sha256"])
    return shas


def test_busca_acha_o_texto_do_upload_sem_acento(cliente, duas_versoes):
    resp = cliente.get("/busca", params={"q": "estagio supervisionado"})
    assert resp.status_code == 200
    resultados = resp.json()
    assert {r["versao"]["sha256"] for r in resultados} == set(duas_versoes)
    destaques = [t["texto"] for t in resultados[0]["trechos"] if t["destaque"]]
    assert "Estágio" in destaques


def test_busca_filtra_por_tipo_e_unidade(cliente, duas_versoes):
    assert cliente.get("/busca", params={"q": "estagio", "tipo": "matriz"}).json() == []
    assert cliente.get("/busca", params={"q": "estagio", "unidade": "marilia"}).json() == []
    assert len(cliente.get("/busca", params={"q": "2800 horas"}).json()) == 1


@pytest.mark.parametrize(
    "params",
    [{}, {"q": "a"}, {"q": "x" * 201}, {"q": "ok", "limite": 51}, {"q": "ok", "tipo": "x"}],
)
def test_busca_valida_a_consulta(cliente, params):
    assert cliente.get("/busca", params=params).status_code == 422


def test_comparar_mostra_a_palavra_que_mudou(cliente, duas_versoes):
    de, para = duas_versoes
    resp = cliente.get("/ppcs/pompeia/big-data/comparar", params={"de": de, "para": para})
    assert resp.status_code == 200, resp.text
    r = resp.json()
    assert (r["de"]["sha256"], r["para"]["sha256"]) == (de, para)
    trechos = [t for b in r["blocos"] if b["tipo"] == "alterado" for t in b["trechos"]]
    assert {"tipo": "removido", "texto": "2400"} in trechos
    assert {"tipo": "adicionado", "texto": "2800"} in trechos
    assert r["palavras_removidas"] == r["palavras_adicionadas"] == 8  # 1 palavra × 8 repetições
    assert 0.9 < r["semelhanca"] < 1


def test_comparar_versao_sem_texto_ou_de_outro_curso(cliente, auth, duas_versoes, sha):
    de, _ = duas_versoes
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("ementas.txt", "ementas")
    resp = cliente.post(
        "/ppcs",
        data={"unidade": "pompeia", "curso": "big-data", "tipo_documento": "ementario"},
        files={"arquivo": ("ementas.zip", buffer.getvalue())},
        headers=auth,
    )
    zip_sha = resp.json()["sha256"]
    url = "/ppcs/pompeia/big-data/comparar"
    resp = cliente.get(url, params={"de": de, "para": zip_sha})
    assert resp.status_code == 422
    assert "não tem texto extraído (zip)" in resp.json()["detail"]
    # SHA de outro curso (ads) não vale aqui
    assert cliente.get(url, params={"de": de, "para": sha}).status_code == 404
    assert cliente.get(url, params={"de": "xyz", "para": de}).status_code == 422


def test_a_rota_comparar_nao_e_confundida_com_um_sha(cliente):
    resp = cliente.get("/ppcs/pompeia/ads/comparar")
    assert resp.status_code == 422
    assert {e["loc"][-1] for e in resp.json()["detail"]} == {"de", "para"}


# --- Mockup: versões numeradas, filtros da busca e situação pública (21/11/2026) ---


def _versao_marilia(engine, storage, n: int, texto: str, url: str = "https://m.br/ementa.pdf"):
    from datetime import UTC, datetime, timedelta

    from fatecorg_core.db import sessao
    from fatecorg_core.domain import PPCEncontrado, Unidade
    from fatecorg_core.repositories import CatalogoRepo, VersaoRepo

    sha = f"{n:02d}" * 32
    chave = f"ppcs/marilia/gestao/{sha}.pdf"
    storage.guardar(chave, b"%PDF-1.7", "application/pdf")
    with sessao(engine) as s:
        CatalogoRepo(s).sincronizar(
            [
                Unidade.model_validate(
                    {
                        "slug": "marilia",
                        "nome": "Fatec Marília",
                        "cidade": "Marília",
                        "site_url": "https://m.br",
                        "plataforma": "wordpress",
                        "cursos": [{"slug": "gestao", "nome": "Gestão", "url": "https://m.br/g"}],
                    }
                )  # fmt: skip
            ]
        )
        VersaoRepo(s).registrar(
            PPCEncontrado.model_validate(
                {
                    "unidade_slug": "marilia",
                    "curso_slug": "gestao",
                    "curso_nome": "Gestão",
                    "tipo_documento": "ementario",
                    "pagina_url": "https://m.br/g",
                    "arquivo_url": url,
                    "titulo_link": f"Ementário {n}",
                    "sha256": sha,
                    "caminho_local": chave,
                    "tamanho_bytes": 8,
                    "coletado_em": datetime(2026, 10, 1, tzinfo=UTC) + timedelta(days=7 * n),
                }
            ),  # fmt: skip
            texto,
            notificar=False,
        )


def test_versoes_numeradas_por_documento(cliente, engine, storage):
    _versao_marilia(engine, storage, 1, "estagio de 80 horas")
    _versao_marilia(engine, storage, 2, "estagio de 120 horas")
    _versao_marilia(engine, storage, 3, "outro documento", url="https://m.br/matriz.pdf")
    versoes = cliente.get("/ppcs", params={"unidade": "marilia"}).json()
    resumo = [(v["titulo"], v["numero_versao"], v["vigente"]) for v in versoes]
    assert resumo == [
        ("Ementário 3", 1, True),
        ("Ementário 2", 2, True),
        ("Ementário 1", 1, False),
    ]


def test_busca_filtra_curso_vigentes_e_data_e_pagina(cliente, engine, storage):
    _versao_marilia(engine, storage, 1, "estagio supervisionado de 80 horas")
    _versao_marilia(engine, storage, 2, "estagio supervisionado de 120 horas")
    busca = lambda **p: cliente.get("/busca", params={"q": "estagio", **p}).json()  # noqa: E731
    assert len(busca(curso="gestao")) == 2
    assert busca(curso="ads") == []
    (vigente,) = busca(vigentes="true")
    assert vigente["versao"]["titulo"] == "Ementário 2" and vigente["versao"]["vigente"] is True
    assert [r["versao"]["titulo"] for r in busca(desde="2026-10-15")] == ["Ementário 2"]
    assert [r["versao"]["titulo"] for r in busca(ordem="recentes")] == [
        "Ementário 2",
        "Ementário 1",
    ]
    assert len(busca(limite=1)) == 1
    assert (
        busca(limite=1, deslocamento=1)[0]["versao"]["titulo"]
        != busca(limite=1)[0]["versao"]["titulo"]
    )
    assert cliente.get("/busca", params={"q": "estagio", "ordem": "x"}).status_code == 422
    assert cliente.get("/busca", params={"q": "estagio", "desde": "ontem"}).status_code == 422


def test_situacao_publica_sem_detalhes(cliente, engine):
    from datetime import UTC, datetime

    from fatecorg_core.db import sessao
    from fatecorg_core.domain import Coleta, StatusColeta
    from fatecorg_core.repositories import ColetaRepo

    quando = datetime(2026, 11, 15, 3, tzinfo=UTC)
    with sessao(engine) as s:
        for curso, status in [
            ("ads", StatusColeta.SEM_MUDANCA),
            ("big-data", StatusColeta.ERRO_DRIVE),
        ]:
            ColetaRepo(s).registrar(
                Coleta(
                    unidade_slug="pompeia", curso_slug=curso, curso_nome=curso,
                    iniciada_em=quando, status=status,
                    detalhe={"erro": "bloqueado pelo robots.txt", "arquivo_url": "https://x"},
                )
            )  # fmt: skip
    (pompeia,) = cliente.get("/unidades/situacao").json()  # sem login
    assert pompeia["situacao"] == "atencao"
    assert pompeia["ultima_coleta"].startswith("2026-11-15")
    assert {c["curso"]: c["situacao"] for c in pompeia["cursos"]} == {
        "ads": "ok",
        "big-data": "atencao",
    }
    texto = cliente.get("/unidades/situacao").text
    assert "robots" not in texto and "https://x" not in texto


def test_situacao_de_unidade_sem_coletas(cliente):
    (pompeia,) = cliente.get("/unidades/situacao").json()
    assert pompeia["situacao"] == "sem_coleta" and pompeia["ultima_coleta"] is None
