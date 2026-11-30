import pytest
from pydantic import ValidationError

from src.agents.acciones import AccionAgente


def test_el_esquema_del_llm_pide_los_argumentos_como_texto_json():
    """Gemini aplanaba objetos anidados dentro de un `args` libre (módulos como lista de textos)."""
    props = AccionAgente.model_json_schema()["properties"]
    assert "args" not in props and props["args_json"]["type"] == "string"


def test_args_json_se_parsea_con_objetos_anidados():
    a = AccionAgente(accion="usar_tool", tool="validar_diseno",
                     args_json='{"espec": {"tipo": "bajo_mesada", "modulos": [{"frente": "puertas", "n_puertas": 2}]}}')
    assert a.args["espec"]["modulos"][0] == {"frente": "puertas", "n_puertas": 2}


def test_args_directo_sigue_funcionando_para_guiones():
    a = AccionAgente(accion="usar_tool", tool="seleccionar_mueble", args={"tipo": "placard"})
    assert a.args == {"tipo": "placard"}


@pytest.mark.parametrize("texto", ["{no es json", "[1, 2]"])
def test_args_json_invalido_falla_la_validacion(texto):
    with pytest.raises(ValidationError):
        AccionAgente(accion="usar_tool", tool="x", args_json=texto)


def test_args_json_vacio_da_args_vacio():
    assert AccionAgente(accion="preguntar", mensaje="hola", args_json="").args == {}
