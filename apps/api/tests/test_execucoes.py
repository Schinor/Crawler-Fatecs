"""Pedido de "Coletar agora": só o admin do polo, sem repetição, e o reflexo no painel público."""

from fatecorg_core.db import sessao
from fatecorg_core.domain import Perfil
from fatecorg_core.repositories import ExecucaoRepo


def test_so_o_admin_pede_e_ve_o_registro(cliente, criar_usuario, cabecalho):
    assert cliente.post("/coletas/execucoes", json={}).status_code == 401
    coordenador = cabecalho(criar_usuario(Perfil.COORDENADOR, "c@teste.invalid", unidade="pompeia"))
    assert cliente.post("/coletas/execucoes", json={}, headers=coordenador).status_code == 403
    assert cliente.get("/coletas/execucoes", headers=coordenador).status_code == 403


def test_pedido_registra_quem_pediu_e_aparece_como_aguardando(cliente, criar_usuario, cabecalho):
    admin = cabecalho(criar_usuario())
    resp = cliente.post("/coletas/execucoes", json={"unidade": "pompeia"}, headers=admin)
    assert resp.status_code == 202, resp.text
    pedido = resp.json()
    assert pedido["situacao"] == "pendente"
    assert pedido["origem"] == "site"
    assert pedido["pedida_por"] == "Pessoa"
    (pompeia,) = cliente.get("/unidades/situacao").json()  # público
    assert pompeia["coleta_atual"] == "pendente"
    assert "Pessoa" not in cliente.get("/unidades/situacao").text
    (registro,) = cliente.get("/coletas/execucoes", headers=admin).json()
    assert registro["id"] == pedido["id"]


def test_pedido_repetido_da_409_e_unidade_desconhecida_404(cliente, criar_usuario, cabecalho):
    admin = cabecalho(criar_usuario())
    assert cliente.post("/coletas/execucoes", json={}, headers=admin).status_code == 202
    assert cliente.post("/coletas/execucoes", json={}, headers=admin).status_code == 409
    assert (
        cliente.post("/coletas/execucoes", json={"unidade": "pompeia"}, headers=admin).status_code
        == 409
    )
    resp = cliente.post("/coletas/execucoes", json={"unidade": "medicina"}, headers=admin)
    assert resp.status_code in (404, 409)  # todas já está ativa, então nem chega a procurar
    assert (
        cliente.post("/coletas/execucoes", json={"unidade": "../etc"}, headers=admin).status_code
        == 422
    )


def test_unidade_desconhecida_404(cliente, criar_usuario, cabecalho):
    admin = cabecalho(criar_usuario())
    resp = cliente.post("/coletas/execucoes", json={"unidade": "medicina"}, headers=admin)
    assert resp.status_code == 404


def test_coleta_em_andamento_no_painel(cliente, engine):
    from datetime import UTC, datetime

    from fatecorg_core.domain import OrigemExecucao

    with sessao(engine) as s:
        ExecucaoRepo(s).iniciar(OrigemExecucao.AGENDADA, None, datetime.now(UTC))
    (pompeia,) = cliente.get("/unidades/situacao").json()
    assert pompeia["coleta_atual"] == "em_andamento"
