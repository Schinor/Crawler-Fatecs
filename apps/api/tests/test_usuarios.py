"""Cadastro de contas pela tela (W5): senha temporária, troca obrigatória e proteções do admin."""

import pytest

from fatecorg_core.domain import Perfil

SENHA = "senha-de-teste-longa"  # a do conftest


@pytest.fixture
def admin(criar_usuario, cabecalho):
    conta = criar_usuario()
    return conta, cabecalho(conta)


def entrar(cliente, email, senha):
    return cliente.post("/auth/login", json={"email": email, "senha": senha})


def bearer(resp) -> dict[str, str]:
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_so_o_admin_gerencia_contas(cliente, criar_usuario, cabecalho):
    assert cliente.get("/usuarios").status_code == 401
    coord = cabecalho(criar_usuario(Perfil.COORDENADOR, "c@teste.invalid", unidade="pompeia"))
    assert cliente.get("/usuarios", headers=coord).status_code == 403
    assert cliente.post("/usuarios", json={}, headers=coord).status_code == 403


def test_conta_nova_tem_senha_temporaria_que_precisa_ser_trocada(cliente, admin, fazer_pdf):
    _, h = admin
    resp = cliente.post(
        "/usuarios",
        json={"email": "Nova@Teste.invalid", "nome": "Coordenação", "perfil": "coordenador",
              "unidade": "pompeia"},
        headers=h,
    )  # fmt: skip
    assert resp.status_code == 201, resp.text
    assert resp.headers["cache-control"] == "no-store"
    corpo = resp.json()
    temporaria = corpo["senha_temporaria"]
    assert len(temporaria) >= 12
    assert corpo["usuario"]["email"] == "nova@teste.invalid"
    assert corpo["usuario"]["trocar_senha"] is True
    assert temporaria not in cliente.get("/usuarios", headers=h).text  # só aparece uma vez

    login = entrar(cliente, "nova@teste.invalid", temporaria)
    assert login.json()["usuario"]["trocar_senha"] is True
    upload = cliente.post(
        "/ppcs",
        data={"unidade": "pompeia", "curso": "big-data", "tipo_documento": "ppc"},
        files={"arquivo": ("ppc.pdf", fazer_pdf())},
        headers=bearer(login),
    )
    assert upload.status_code == 403
    assert "troque a senha" in upload.json()["detail"]

    troca = {"senha_atual": temporaria, "senha_nova": "minha-senha-definitiva"}
    assert cliente.post("/auth/senha", json=troca, headers=bearer(login)).status_code == 204
    novo = entrar(cliente, "nova@teste.invalid", "minha-senha-definitiva")
    assert novo.json()["usuario"]["trocar_senha"] is False
    assert entrar(cliente, "nova@teste.invalid", temporaria).status_code == 401


def test_troca_de_senha_confere_a_atual_e_conta_as_falhas(cliente, criar_usuario, cabecalho):
    conta = criar_usuario(Perfil.CONSULTA, "x@teste.invalid")
    h = cabecalho(conta)
    errada = {"senha_atual": "nao-e-essa", "senha_nova": "outra-senha-bem-longa"}
    for _ in range(5):
        assert cliente.post("/auth/senha", json=errada, headers=h).status_code == 400
    # Bloqueada: nem a senha certa troca agora
    certa = {"senha_atual": SENHA, "senha_nova": "outra-senha-bem-longa"}
    assert cliente.post("/auth/senha", json=certa, headers=h).status_code == 400
    curta = {"senha_atual": SENHA, "senha_nova": "curta"}
    assert cliente.post("/auth/senha", json=curta, headers=h).status_code == 422
    igual = {"senha_atual": SENHA, "senha_nova": SENHA}
    assert cliente.post("/auth/senha", json=igual, headers=h).status_code == 422


def test_redefinir_senha_desbloqueia_e_derruba_as_sessoes(cliente, admin, criar_usuario):
    _, h = admin
    conta = criar_usuario(Perfil.CONSULTA, "y@teste.invalid")
    entrar(cliente, "y@teste.invalid", SENHA)
    for _ in range(5):
        entrar(cliente, "y@teste.invalid", "errada")
    (y,) = [u for u in cliente.get("/usuarios", headers=h).json() if u["id"] == conta.id]
    assert y["bloqueado"] is True
    resp = cliente.post(f"/usuarios/{conta.id}/senha", headers=h)
    assert resp.status_code == 200
    assert resp.json()["usuario"]["bloqueado"] is False
    assert cliente.post("/auth/refresh").status_code in (204, 401)  # sessão antiga não volta
    assert entrar(cliente, "y@teste.invalid", resp.json()["senha_temporaria"]).status_code == 200
    assert cliente.post("/usuarios/9999/senha", headers=h).status_code == 404


def test_editar_perfil_unidade_e_desativar(cliente, admin, criar_usuario):
    _, h = admin
    conta = criar_usuario(Perfil.CONSULTA, "z@teste.invalid")
    url = f"/usuarios/{conta.id}"
    assert cliente.patch(url, json={"perfil": "coordenador"}, headers=h).status_code == 422
    resp = cliente.patch(url, json={"perfil": "coordenador", "unidade": "pompeia"}, headers=h)
    assert resp.json()["unidade_slug"] == "pompeia"
    assert cliente.patch(url, json={"unidade": None}, headers=h).status_code == 422
    assert cliente.patch(url, json={"unidade": "medicina"}, headers=h).status_code == 404
    assert cliente.patch(url, json={"nome": "Novo Nome"}, headers=h).json()["nome"] == "Novo Nome"
    assert cliente.patch(url, json={"ativo": False}, headers=h).json()["ativo"] is False
    assert entrar(cliente, "z@teste.invalid", SENHA).status_code == 401
    assert cliente.patch("/usuarios/9999", json={"nome": "Ninguém"}, headers=h).status_code == 404


def test_admin_nao_tira_o_proprio_acesso_e_sempre_sobra_um(
    cliente, admin, criar_usuario, cabecalho
):
    eu, h = admin
    assert cliente.patch(f"/usuarios/{eu.id}", json={"ativo": False}, headers=h).status_code == 409
    rebaixar = {"perfil": "consulta"}
    assert cliente.patch(f"/usuarios/{eu.id}", json=rebaixar, headers=h).status_code == 409
    outro = criar_usuario(Perfil.ADMIN_POLO, "outro@teste.invalid")
    assert cliente.patch(f"/usuarios/{outro.id}", json=rebaixar, headers=h).status_code == 200


def test_email_repetido_e_dados_invalidos(cliente, admin):
    _, h = admin
    nova = {"email": "admin@teste.invalid", "nome": "Repetido", "perfil": "consulta"}
    assert cliente.post("/usuarios", json=nova, headers=h).status_code == 409
    sem_unidade = {"email": "c2@teste.invalid", "nome": "Coord", "perfil": "coordenador"}
    assert cliente.post("/usuarios", json=sem_unidade, headers=h).status_code == 422
    ruim = {"email": "nao-e-email", "nome": "X", "perfil": "consulta"}
    assert cliente.post("/usuarios", json=ruim, headers=h).status_code == 422
    perfil = {"email": "p@teste.invalid", "nome": "Perfil", "perfil": "reitor"}
    assert cliente.post("/usuarios", json=perfil, headers=h).status_code == 422
