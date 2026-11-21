"""Fila de "Coletar agora" e registro das rodadas."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError

from fatecorg_core.db import Base, ExecucaoDB, sessao
from fatecorg_core.domain import Coleta, OrigemExecucao, SituacaoExecucao, StatusColeta, Unidade
from fatecorg_core.repositories import CatalogoRepo, ColetaJaPedida, ExecucaoRepo

AGORA = datetime(2026, 11, 21, 15, tzinfo=UTC)


def unidade(slug: str) -> Unidade:
    return Unidade.model_validate(
        {"slug": slug, "nome": slug, "cidade": slug, "site_url": f"https://{slug}.br",
         "plataforma": "generico", "cursos": [{"slug": "ads", "nome": "ADS",
                                               "url": f"https://{slug}.br/ads"}]}
    )  # fmt: skip


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessao(engine) as s:
        CatalogoRepo(s).sincronizar([unidade("pompeia"), unidade("marilia")])
    return engine


def coleta(status, curso="ads", unidade_slug="pompeia") -> Coleta:
    return Coleta(unidade_slug=unidade_slug, curso_slug=curso, curso_nome=curso,
                  iniciada_em=AGORA, status=status)  # fmt: skip


def test_pedido_de_unidade_bloqueia_repetido_mas_nao_outra_unidade(engine):
    with sessao(engine) as s:
        repo = ExecucaoRepo(s)
        repo.pedir("pompeia", None, AGORA)
        with pytest.raises(ColetaJaPedida):
            repo.pedir("pompeia", None, AGORA)
        repo.pedir("marilia", None, AGORA)


def test_pedido_de_todas_exige_nada_ativo_e_cobre_qualquer_unidade(engine):
    with sessao(engine) as s:
        repo = ExecucaoRepo(s)
        repo.pedir("pompeia", None, AGORA)
        with pytest.raises(ColetaJaPedida):
            repo.pedir(None, None, AGORA)
    with sessao(engine) as s:
        s.query(ExecucaoDB).delete()
        repo = ExecucaoRepo(s)
        repo.pedir(None, None, AGORA)
        with pytest.raises(ColetaJaPedida):
            repo.pedir("marilia", None, AGORA)


def test_unidade_desconhecida(engine):
    with sessao(engine) as s, pytest.raises(LookupError):
        ExecucaoRepo(s).pedir("medicina", None, AGORA)


def test_indice_impede_dois_pendentes_do_mesmo_escopo_mesmo_sem_a_checagem(engine):
    with sessao(engine) as s:
        for _ in range(2):
            s.add(ExecucaoDB(origem=OrigemExecucao.SITE, unidade_id=None, pedida_em=AGORA,
                             situacao=SituacaoExecucao.PENDENTE, cursos_lidos=0,
                             versoes_novas=0, falhas=0))  # fmt: skip
        with pytest.raises(IntegrityError):
            s.flush()


def test_worker_pega_uma_de_cada_vez_na_ordem(engine):
    with sessao(engine) as s:
        repo = ExecucaoRepo(s)
        primeira = repo.pedir("pompeia", None, AGORA)
        repo.pedir("marilia", None, AGORA + timedelta(seconds=1))
    with sessao(engine) as s:
        pega = ExecucaoRepo(s).pegar_proxima(AGORA)
        assert pega is not None and pega.id == primeira.id
        assert pega.situacao is SituacaoExecucao.EM_ANDAMENTO
    with sessao(engine) as s:  # a primeira ainda está em andamento: a segunda espera
        assert ExecucaoRepo(s).pegar_proxima(AGORA) is None
    with sessao(engine) as s:
        ExecucaoRepo(s).terminar(primeira.id, AGORA, [coleta(StatusColeta.NOVO_PPC)])
    with sessao(engine) as s:
        segunda = ExecucaoRepo(s).pegar_proxima(AGORA)
        assert segunda is not None and segunda.unidade_slug == "marilia"


def test_terminar_resume_a_rodada(engine):
    with sessao(engine) as s:
        repo = ExecucaoRepo(s)
        ok = repo.iniciar(OrigemExecucao.AGENDADA, None, AGORA)
        repo.terminar(ok, AGORA + timedelta(seconds=30), [
            coleta(StatusColeta.NOVO_PPC), coleta(StatusColeta.SEM_MUDANCA),
            coleta(StatusColeta.SEM_PPC, curso="map"), coleta(StatusColeta.ERRO_HTTP, curso="bd"),
        ])  # fmt: skip
        sem_rede = repo.iniciar(OrigemExecucao.TERMINAL, "marilia", AGORA)
        repo.terminar(sem_rede, AGORA, [coleta(StatusColeta.ERRO_HTTP, unidade_slug="marilia")])
        quebrou = repo.iniciar(OrigemExecucao.TERMINAL, "pompeia", AGORA)
        repo.terminar(quebrou, AGORA, [], erro="ConnectError")
    with sessao(engine) as s:
        por_id = {e.id: e for e in ExecucaoRepo(s).listar()}
    e = por_id[ok]
    assert (e.situacao, e.cursos_lidos, e.versoes_novas, e.falhas) == (
        SituacaoExecucao.CONCLUIDA,
        2,
        1,
        1,
    )
    assert e.terminada_em == AGORA + timedelta(seconds=30)
    assert por_id[sem_rede].situacao is SituacaoExecucao.FALHA
    assert por_id[sem_rede].mensagem == "nenhuma página respondeu"
    assert por_id[quebrou].mensagem == "ConnectError"


def test_rodada_presa_ha_mais_de_duas_horas_nao_trava_a_fila(engine):
    with sessao(engine) as s:
        repo = ExecucaoRepo(s)
        presa = repo.iniciar(OrigemExecucao.AGENDADA, None, AGORA - timedelta(hours=3))
        recente = repo.iniciar(OrigemExecucao.TERMINAL, "marilia", AGORA - timedelta(minutes=5))
        repo.pedir("pompeia", None, AGORA)  # a presa (de todas) já não conta como ativa
    with sessao(engine) as s:
        por_id = {e.id: e for e in ExecucaoRepo(s).listar()}
        assert por_id[presa].situacao is SituacaoExecucao.FALHA
        assert "interrompida" in (por_id[presa].mensagem or "")
        assert por_id[recente].situacao is SituacaoExecucao.EM_ANDAMENTO
        # A recente ainda está rodando: o pedido espera
        assert ExecucaoRepo(s).pegar_proxima(AGORA) is None
