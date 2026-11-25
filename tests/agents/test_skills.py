import pytest

from src.agents.skills import SKILLS, available_skills, load_skill
from src.despiece.especs import CuerpoPlacard, EspecBajoMesada, EspecPlacard, ModuloBajo


def test_skill_bajo_mesada_permite_calcular_despiece():
    assert "calcular_despiece" in load_skill("bajo_mesada").allowed_tools


def test_skill_desconocida():
    with pytest.raises(KeyError):
        load_skill("../../secretos")


@pytest.mark.parametrize("clave", list(SKILLS))
def test_todas_cargan_y_tienen_contexto(clave):
    s = load_skill(clave)
    assert s.instructions and s.examples
    assert f"SKILL: {s.name}" in s.context()


def test_colores_solo_tools_de_catalogo_y_colores():
    assert set(load_skill("colores").allowed_tools) == {"buscar_catalogo", "sugerir_colores"}
    assert "reglas_color.yaml" in " ".join(load_skill("colores").resources)


@pytest.mark.parametrize("clave", ["bajo_mesada", "placard", "vanitory"])
def test_muebles_incluyen_metodo_y_opciones(clave):
    s = load_skill(clave)
    assert "metodo.yaml" in s.resources and "resources/opciones.md" in s.resources
    assert "sugerir_colores" in s.allowed_tools


def test_available_skills():
    assert {s["name"] for s in available_skills()} == set(SKILLS.values())


@pytest.mark.parametrize("clave", ["bajo_mesada", "vanitory"])
def test_ejemplos_bajo_mesada_son_espec_validas(clave):
    for ej in load_skill(clave).examples:
        EspecBajoMesada(**ej["espec"])


def test_ejemplos_placard_son_espec_validas():
    for ej in load_skill("placard").examples:
        e = EspecPlacard(**ej["espec"])
        assert all(isinstance(c, CuerpoPlacard) for c in e.cuerpos)
