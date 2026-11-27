import json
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


# --------------------------------------------------------------- B: el LLM copia, no calcula
from pathlib import Path

from src.agents.grafo import PROMPT_BASE
from src.catalogo.repositorio import CatalogoLocal
from src.tools.catalogo_mcp import CatalogoLocalAsync
from src.tools.registro import crear_registro

MUEBLES = ["bajo_mesada", "placard", "vanitory"]


def test_prompt_pide_copiar_medidas_sin_calcular():
    assert "tal como" in PROMPT_BASE and "con su unidad" in PROMPT_BASE
    assert "Todas las medidas van en milímetros" not in PROMPT_BASE
    assert "anchos" in PROMPT_BASE


@pytest.mark.parametrize("clave", MUEBLES)
def test_instrucciones_piden_copiar_medidas(clave):
    texto = load_skill(clave).instructions
    assert "tal como" in texto


@pytest.mark.parametrize("clave", MUEBLES)
async def test_ejemplos_son_factibles_para_las_tools(clave):
    reg = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    for ej in load_skill(clave).examples:
        r = await reg.execute("validar_diseno", {"espec": ej["espec"]}, ["validar_diseno"])
        assert r.ok and not [p for p in r.datos if p["severidad"] == "error"], (ej, r)


def test_ejemplos_de_modulos_no_traen_anchos_calculados():
    for clave in ("bajo_mesada", "vanitory"):
        for ej in load_skill(clave).examples:
            mods = ej["espec"]["modulos"]
            if len(mods) > 1:
                assert all("ancho" not in m for m in mods), ej
    textos = [json.dumps(ej, ensure_ascii=False) for c in MUEBLES for ej in load_skill(c).examples]
    assert any('"1,2 m"' in t or '"1,80 m"' in t for t in textos)


def test_skills_no_dicen_que_la_gola_de_aluminio_cambia_los_frentes():
    texto = load_skill("bajo_mesada").instructions
    assert "Cambia la altura de los frentes" not in texto
    assert "ficha del perfil" in texto


# --------------------------------------------------------------- F: método con fuentes, skills
import yaml

from src.despiece.metodo import Metodo

_REQUERIDAS = {
    "bajo-mesada": {"gola_hueco_mm", "gola_tira_horizontal_mm", "alto_caja_menos_frente_mm",
                    "alto_min_caja_cajon_mm", "ancho_min_caja_cajon_mm"},
    "vanitory": {"gola_hueco_mm", "gola_tira_horizontal_mm", "alto_caja_menos_frente_mm",
                 "alto_min_caja_cajon_mm", "ancho_min_caja_cajon_mm"},
    "placard": {"holgura_frente_interior_mm", "alto_caja_menos_frente_mm",
                "alto_min_caja_cajon_mm", "ancho_min_caja_cajon_mm"},
}


@pytest.mark.parametrize("carpeta", list(_REQUERIDAS))
def test_metodo_yaml_cita_fuente_de_cada_regla(carpeta):
    datos = yaml.safe_load((Path("src/skills") / carpeta / "metodo.yaml").read_text(encoding="utf-8"))
    fuentes = datos.pop("fuentes")
    assert _REQUERIDAS[carpeta] <= set(datos)
    assert set(datos) <= set(fuentes) and all(fuentes[k] for k in datos)
    assert set(datos) <= set(Metodo.model_fields)
    assert all(datos[k] == Metodo.model_fields[k].default for k in _REQUERIDAS[carpeta])


@pytest.mark.parametrize("clave", MUEBLES)
def test_skills_sin_pasos_redundantes(clave):
    texto = load_skill(clave).instructions
    assert "listar_herrajes(espec)" not in texto  # calcular_despiece ya devuelve los herrajes
    assert "cargá la skill de colores" not in texto  # el runtime ya la incluye
    assert "sugerir_colores" in texto
