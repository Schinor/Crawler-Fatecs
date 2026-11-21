from fatecorg_crawler.sources.base import parece_curso, slugificar
from fatecorg_crawler.sources.google_sites import paginas_do_menu


def test_menu_do_google_sites_deduplica_e_desembrulha():
    html = """
    <nav>
      <a href="/sistemas-inteligentes">Sistemas Inteligentes</a>
      <a href="https://www.google.com/url?q=https%3A%2F%2Fwww.fatecpompeia.edu.br%2Fbigdata&sa=D">
        Big Data no Agronegócio</a>
      <a href="/secretaria/ementa">Secretaria</a>
    </nav>
    <nav><a href="/sistemas-inteligentes">Sistemas Inteligentes</a></nav>
    """
    paginas = paginas_do_menu(html, "https://www.fatecpompeia.edu.br/")
    assert [p.url for p in paginas] == [
        "https://www.fatecpompeia.edu.br/sistemas-inteligentes",
        "https://www.fatecpompeia.edu.br/bigdata",
    ]


def test_slug_e_deteccao_de_curso():
    assert slugificar("CST em Gestão Comercial") == "cst-em-gestao-comercial"
    assert parece_curso("Tecnologia em Alimentos")
    assert not parece_curso("Biblioteca")


def _unidade(slug: str, cursos: list[tuple[str, str]], site: str):
    from fatecorg_core.domain import Unidade

    return Unidade.model_validate(
        {
            "slug": slug, "nome": slug, "cidade": slug, "site_url": site,
            "plataforma": "wordpress",
            "cursos": [{"slug": s, "nome": s, "url": u} for s, u in cursos],
        }
    )  # fmt: skip


MARILIA = "https://fatecmarilia.cps.sp.gov.br"
SEED_MARILIA_ANTIGO = [
    ("alimentos", f"{MARILIA}/tecnologia-em-alimentos/"),
    ("gestao-empresarial", f"{MARILIA}/gestao-empresarial/"),
    ("gestao-comercial", f"{MARILIA}/gestao-comercial/"),
]


def test_menu_de_cursos_aponta_curso_fora_do_seed(ler_fixture):
    """O caso real: DSM estava no menu "Cursos" de Marília, mas não no seed."""
    from fatecorg_crawler.sources.base import cursos_nao_cadastrados

    unidade = _unidade("marilia", SEED_MARILIA_ANTIGO, MARILIA)
    html = ler_fixture("marilia_gestao-comercial.html")
    achados = cursos_nao_cadastrados(html, f"{MARILIA}/gestao-comercial/", unidade)
    assert achados == {
        f"{MARILIA}/desenvolvimento-de-software-multiplataforma/":
            "Desenvolvimento de Software Multiplataforma"
    }  # fmt: skip
    # Laboratórios "de Alimentos" de outro menu não viram alarme falso


def test_com_o_seed_completo_nao_ha_aviso(ler_fixture):
    from fatecorg_crawler.pipeline import carregar_unidades
    from fatecorg_crawler.sources.base import cursos_nao_cadastrados

    marilia = next(u for u in carregar_unidades() if u.slug == "marilia")
    for fixture, pagina in [
        ("marilia_gestao-comercial.html", "gestao-comercial/"),
        ("marilia_alimentos.html", "tecnologia-em-alimentos/"),
    ]:
        assert cursos_nao_cadastrados(ler_fixture(fixture), f"{MARILIA}/{pagina}", marilia) == {}


def test_pompeia_sem_alarme_falso(ler_fixture):
    from fatecorg_crawler.pipeline import carregar_unidades
    from fatecorg_crawler.sources.base import cursos_nao_cadastrados

    pompeia = next(u for u in carregar_unidades() if u.slug == "pompeia")
    for fixture in ["pompeia_sistemas-inteligentes.html", "pompeia_map.html"]:
        html = ler_fixture(fixture)
        assert cursos_nao_cadastrados(html, "https://www.fatecpompeia.edu.br/", pompeia) == {}
