"""Cadastro de unidades e cursos pela tela (inversão de 22/11): o banco é a fonte do catálogo."""

import pytest

from fatecorg_core.db import sessao
from fatecorg_core.domain import Perfil
from fatecorg_core.repositories import SugestaoRepo


@pytest.fixture
def h(criar_usuario, cabecalho):
    return cabecalho(criar_usuario())


def test_so_o_admin_cadastra(cliente, criar_usuario, cabecalho):
    assert cliente.get("/cadastro").status_code == 401
    coord = cabecalho(criar_usuario(Perfil.COORDENADOR, "c@teste.invalid", unidade="pompeia"))
    assert cliente.get("/cadastro", headers=coord).status_code == 403
    assert cliente.post("/cadastro/unidades", json={}, headers=coord).status_code == 403


def test_unidade_nova_aparece_no_catalogo_publico(cliente, h):
    nova = {"slug": "garca", "nome": "Fatec Garça", "cidade": "Garça",
            "site_url": "https://fatecgarca.edu.br", "plataforma": "wordpress"}  # fmt: skip
    resp = cliente.post("/cadastro/unidades", json=nova, headers=h)
    assert resp.status_code == 201, resp.text
    assert resp.json()["cursos"] == []
    assert cliente.post("/cadastro/unidades", json=nova, headers=h).status_code == 409
    assert "garca" in {u["slug"] for u in cliente.get("/unidades").json()}
    assert (
        cliente.post("/cadastro/unidades", json={**nova, "slug": "Garça!"}, headers=h).status_code
        == 422
    )
    assert (
        cliente.post(
            "/cadastro/unidades",
            json={**nova, "slug": "x", "site_url": "javascript:alert(1)"},
            headers=h,
        ).status_code
        == 422
    )


def test_curso_novo_no_dominio_da_unidade(cliente, h):
    url = "/cadastro/unidades/pompeia/cursos"
    site = "https://fatecpompeia.edu.br"
    resp = cliente.post(url, json={"nome": "CST em Agronegócio", "url": f"{site}/agro"}, headers=h)
    assert resp.status_code == 201, resp.text
    assert resp.json()["slug"] == "cst-em-agronegocio"
    # Outro domínio: o cadastro não aponta o crawler para fora do site da unidade
    fora = cliente.post(url, json={"nome": "Outro", "url": "https://exemplo.invalid/x"}, headers=h)
    assert fora.status_code == 422
    repetida = cliente.post(url, json={"nome": "De novo", "url": f"{site}/agro/"}, headers=h)
    assert repetida.status_code == 409
    curso = {"nome": "Curso", "url": "https://x.br/y"}
    assert (
        cliente.post("/cadastro/unidades/medicina/cursos", json=curso, headers=h).status_code == 404
    )
    cursos = {c["slug"] for c in cliente.get("/unidades").json()[0]["cursos"]}
    assert "cst-em-agronegocio" in cursos


def test_desativar_curso_tira_do_publico_mas_nao_do_cadastro(cliente, h):
    url = "/cadastro/unidades/pompeia/cursos/big-data"
    assert cliente.patch(url, json={"ativo": False}, headers=h).json()["ativo"] is False
    publico = {c["slug"] for c in cliente.get("/unidades").json()[0]["cursos"]}
    assert "big-data" not in publico
    (pompeia,) = cliente.get("/cadastro", headers=h).json()
    assert {c["slug"]: c["ativo"] for c in pompeia["cursos"]}["big-data"] is False
    assert (
        cliente.patch(url, json={"nome": "Big Data no Agronegócio"}, headers=h).status_code == 200
    )
    assert (
        cliente.patch(url, json={"url": "https://outro.invalid/bd"}, headers=h).status_code == 422
    )
    assert (
        cliente.patch(
            "/cadastro/unidades/pompeia/cursos/nao-existe", json={"ativo": True}, headers=h
        ).status_code
        == 404
    )


def test_desativar_unidade(cliente, h):
    assert (
        cliente.patch("/cadastro/unidades/pompeia", json={"ativa": False}, headers=h).json()[
            "ativa"
        ]
        is False
    )
    assert cliente.get("/unidades").json() == []
    assert len(cliente.get("/cadastro", headers=h).json()) == 1


def test_sugestao_cadastrada_ou_ignorada_sai_da_lista(cliente, h, engine):
    from datetime import UTC, datetime

    with sessao(engine) as s:
        SugestaoRepo(s).registrar(
            "pompeia",
            {"https://fatecpompeia.edu.br/dsm": "Desenvolvimento de Software Multiplataforma",
             "https://fatecpompeia.edu.br/lab": "Laboratório de Alimentos"},
            datetime.now(UTC),
        )  # fmt: skip
    sugestoes = cliente.get("/cadastro/sugestoes", headers=h).json()
    assert len(sugestoes) == 2
    dsm = next(x for x in sugestoes if "dsm" in x["url"])
    lab = next(x for x in sugestoes if "lab" in x["url"])
    cliente.post("/cadastro/unidades/pompeia/cursos",
                 json={"nome": dsm["nome"], "url": dsm["url"]}, headers=h)  # fmt: skip
    assert cliente.post(f"/cadastro/sugestoes/{lab['id']}/ignorar", headers=h).status_code == 204
    assert cliente.get("/cadastro/sugestoes", headers=h).json() == []
    assert cliente.post("/cadastro/sugestoes/999/ignorar", headers=h).status_code == 404
