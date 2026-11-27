"""Regressões dos achados do pentest (docs/seguranca.md)."""

from datetime import UTC, datetime

from botocore.exceptions import EndpointConnectionError

from fatecorg_core.domain import Perfil


class CorpoNaoLido:
    """Corpo que falha se alguém tentar ler: prova que o 401 sai antes do upload."""

    def __iter__(self):
        raise AssertionError("o servidor leu o corpo antes de conferir o token")


def test_a1_upload_sem_token_e_recusado_antes_de_ler_o_corpo(cliente):
    resp = cliente.post(
        "/ppcs",
        content=CorpoNaoLido(),
        headers={"Content-Type": "multipart/form-data; boundary=x", "Content-Length": "300000000"},
    )
    assert resp.status_code == 401


def test_a1_content_length_acima_do_limite_e_recusado_antes_de_ler(cliente, auth):
    resp = cliente.post(
        "/ppcs",
        content=CorpoNaoLido(),
        headers={
            **auth,
            "Content-Type": "multipart/form-data; boundary=x",
            "Content-Length": str(60 * 1024 * 1024),
        },
    )
    assert resp.status_code == 413


def test_a2_deslocamento_gigante_e_recusado_na_validacao(cliente):
    assert cliente.get("/ppcs", params={"deslocamento": 10**21}).status_code == 422


def test_a3_storage_fora_do_ar_vira_503_sem_detalhes(cliente, storage, sha, monkeypatch):
    def falhar(chave):
        raise EndpointConnectionError(endpoint_url="http://garage-interno:3900")

    monkeypatch.setattr(storage, "existe", falhar)
    resp = cliente.get(f"/ppcs/pompeia/ads/{sha}/arquivo")
    assert resp.status_code == 503
    assert "garage-interno" not in resp.text


def test_a5_docs_podem_ser_desligados(fazer_cliente):
    cliente = fazer_cliente(docs=False)
    assert cliente.get("/docs").status_code == 404
    assert cliente.get("/openapi.json").status_code == 404


# --- Rodada 2 (27/11/2026) ---------------------------------------------------------------------

SENHA = "senha-de-teste-longa"  # a do conftest


def _entrar(cliente, email="admin@teste.invalid", senha=SENHA):
    resp = cliente.post("/auth/login", json={"email": email, "senha": senha})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}, resp.cookies[
        "fatecorg_refresh"
    ]


def _renovar(cliente, cookie):
    cliente.cookies.clear()
    return cliente.post("/auth/refresh", headers={"Cookie": f"fatecorg_refresh={cookie}"})


def test_b1_sub_e_id_fora_do_integer_nao_dao_500(cliente, criar_usuario):
    import jwt as pyjwt

    from fatecorg_api.auth import emitir_acesso

    settings = cliente.app.state.settings
    valido = pyjwt.decode(
        emitir_acesso(settings, criar_usuario(), datetime.now(UTC)),
        options={"verify_signature": False},
    )
    gigante = pyjwt.encode(valido | {"sub": "9" * 30}, settings.jwt_segredo, algorithm="HS256")
    assert (
        cliente.get("/usuarios", headers={"Authorization": f"Bearer {gigante}"}).status_code == 401
    )
    auth = _entrar(cliente)[0]
    assert (
        cliente.patch("/usuarios/2147483648", json={"nome": "Xy"}, headers=auth).status_code == 422
    )
    assert cliente.post("/usuarios/2147483648/senha", headers=auth).status_code == 422
    assert cliente.post("/cadastro/sugestoes/2147483648/ignorar", headers=auth).status_code == 422


def test_b2_o_commit_acontece_antes_da_resposta(cliente, criar_usuario, monkeypatch):
    """Antes, o 201 saía e só depois o commit: falha no commit chegava ao cliente como sucesso."""
    from contextlib import contextmanager

    from fastapi.testclient import TestClient

    from fatecorg_api import deps
    from fatecorg_core.db import sessao as sessao_de_verdade

    criar_usuario()
    auth = _entrar(cliente)[0]
    sem_excecao = TestClient(cliente.app, raise_server_exceptions=False)

    @contextmanager
    def commit_que_falha(engine):
        with sessao_de_verdade(engine) as s:
            yield s
            raise RuntimeError("banco caiu no commit")

    monkeypatch.setattr(deps, "sessao", commit_que_falha)
    resp = sem_excecao.post(
        "/usuarios",
        json={"email": "nova@teste.invalid", "nome": "Nova", "perfil": "consulta"},
        headers=auth,
    )
    assert resp.status_code == 500
    assert "senha_temporaria" not in resp.text


def test_b3_trocar_a_senha_derruba_as_outras_sessoes_e_tokens(cliente, criar_usuario):
    criar_usuario()
    token_a, cookie_a = _entrar(cliente)
    token_b, cookie_b = _entrar(cliente)  # a sessão "roubada"
    cliente.cookies.clear()
    resp = cliente.post(
        "/auth/senha",
        json={"senha_atual": SENHA, "senha_nova": SENHA + "-nova"},
        headers=token_a | {"Cookie": f"fatecorg_refresh={cookie_a}"},
    )
    assert resp.status_code == 204, resp.text
    assert _renovar(cliente, cookie_b).status_code == 401
    assert cliente.get("/usuarios", headers=token_b).status_code == 401
    assert cliente.get("/usuarios", headers=token_a).status_code == 401  # o front renova sozinho
    renovada = _renovar(cliente, cookie_a)
    assert renovada.status_code == 200  # a sessão de quem trocou continua
    novo = {"Authorization": f"Bearer {renovada.json()['access_token']}"}
    assert cliente.get("/usuarios", headers=novo).status_code == 200


def test_b3_senha_redefinida_pelo_admin_invalida_o_token_antigo(cliente, criar_usuario, cabecalho):
    criar_usuario()
    criar_usuario(Perfil.COORDENADOR, "c@teste.invalid", unidade="pompeia")
    token_coord = _entrar(cliente, "c@teste.invalid")[0]
    admin = _entrar(cliente)[0]
    alvo = next(
        u for u in cliente.get("/usuarios", headers=admin).json() if u["email"] == "c@teste.invalid"
    )
    assert cliente.post(f"/usuarios/{alvo['id']}/senha", headers=admin).status_code == 200
    assert (
        cliente.post(
            "/auth/senha", json={"senha_atual": "x", "senha_nova": "y" * 12}, headers=token_coord
        ).status_code
        == 401
    )


def test_b4_pagina_do_curso_em_outra_porta_e_recusada(cliente, criar_usuario):
    criar_usuario()
    auth = _entrar(cliente)[0]
    url = "/cadastro/unidades/pompeia/cursos"
    for fora in [
        "https://fatecpompeia.edu.br:8443/curso-novo",
        "https://fatecpompeia.edu.br@evil.invalid/curso-novo",
        "https://fatecpompeia.edu.br.evil.invalid/curso-novo",
    ]:
        assert (
            cliente.post(url, json={"nome": "Curso Novo", "url": fora}, headers=auth).status_code
            == 422
        )
    # http e https, nas portas padrão, contam como o mesmo site
    ok = cliente.post(
        url, json={"nome": "Curso Novo", "url": "http://fatecpompeia.edu.br:80/novo"}, headers=auth
    )
    assert ok.status_code == 201, ok.text


def test_b5_pedido_que_esbarra_no_indice_unico_vira_409(engine, monkeypatch):
    from fatecorg_core.db import sessao
    from fatecorg_core.repositories import ColetaJaPedida, ExecucaoRepo

    with sessao(engine) as s:
        ExecucaoRepo(s).pedir("pompeia", None, datetime.now(UTC))
    # Simula a corrida: o segundo pedido não viu o primeiro na checagem
    monkeypatch.setattr(ExecucaoRepo, "_ha_ativa", lambda self, unidade_id: False)
    with sessao(engine) as s:
        try:
            ExecucaoRepo(s).pedir("pompeia", None, datetime.now(UTC))
        except ColetaJaPedida:
            pass
        else:
            raise AssertionError("o índice único deveria ter barrado o segundo pedido")


def test_b6_corpo_json_grande_e_recusado_sem_ser_lido(cliente):
    resp = cliente.post(
        "/auth/login",
        content=CorpoNaoLido(),
        headers={"Content-Type": "application/json", "Content-Length": str(50 * 1024 * 1024)},
    )
    assert resp.status_code == 413


def test_b6_corpo_em_partes_sem_content_length_tambem_tem_limite(cliente):
    # O TestClient junta as partes antes de chamar a API; o servidor de verdade (uvicorn) entrega
    # aos poucos, e o pentest-rodada-2.sh confere lá que a resposta sai antes do fim do envio
    def em_partes():
        yield b'{"email":"'
        for _ in range(1000):  # 64 MB
            yield b"a" * 65_536
        yield b'"}'

    resp = cliente.post(
        "/auth/login", content=em_partes(), headers={"Content-Type": "application/json"}
    )
    assert resp.status_code == 413


def test_b6_login_normal_continua_funcionando(cliente, criar_usuario):
    criar_usuario()
    _entrar(cliente)
