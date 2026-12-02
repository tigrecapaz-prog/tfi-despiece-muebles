import pytest

from src.despiece.especs import CuerpoPlacard, EspecBajoMesada, EspecPlacard, ModuloBajo
from src.despiece.metodo import cargar_metodo
from src.despiece.modelos import DisenoInvalido
from src.despiece.bajo_mesada import generar_bajo_mesada
from src.despiece.placard import generar_placard
from src.despiece.validacion import validar


def _h(cat):
    return {c: cat.obtener_herraje(c) for c in ("KIT-CORR-GEN", "TEL-GEN", "BIS-35-SUP")}


def _bajo(modulos, alto=900, prof=600, ancho=None, **kw):
    ancho = ancho if ancho is not None else sum(m.ancho or 0 for m in modulos)
    return EspecBajoMesada(tipo="bajo_mesada", ancho_total=ancho, alto_total=alto, profundidad=prof,
                           material_cuerpo="BL", material_frentes="BL", modulos=modulos, **kw)


def _placard(**kw):
    base = dict(tipo="placard", ancho_total=1800, alto_total=2600, profundidad=600, puertas="corredizas",
                n_hojas=2, kit_corrediza="KIT-CORR-GEN", material_cuerpo="BL", material_frentes="BL")
    base.update(kw)
    return EspecPlacard(**base)


def _codigos(espec, cat, tipo="bajo_mesada", herrajes=None):
    return {p.codigo: p for p in validar(espec, cargar_metodo(tipo), _h(cat) if herrajes is None else herrajes)}


def _puertas(a, n=2):
    return ModuloBajo(ancho=a, frente="puertas", n_puertas=n)


def test_anchos_que_no_suman_dicen_la_diferencia():
    espec = _bajo([_puertas(900), _puertas(800)], ancho=1800)
    p = [x for x in validar(espec, cargar_metodo("bajo_mesada"), {}) if x.codigo == "anchos_no_suman"][0]
    assert p.severidad == "error" and "100 mm" in p.mensaje and "relleno" in p.mensaje


def test_diseno_valido_sin_problemas(cat):
    assert validar(_bajo([_puertas(800), _puertas(800)]), cargar_metodo("bajo_mesada"), _h(cat)) == []


def test_modulo_muy_ancho(cat):
    c = _codigos(_bajo([_puertas(950)]), cat)
    assert c["modulo_muy_ancho"].severidad == "error"


def test_frentes_exceden_alto(cat):
    mod = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[400, 400], corredera="TEL-GEN")
    assert _codigos(_bajo([mod], alto=800), cat)["frentes_exceden_alto"].severidad == "error"


def test_frentes_con_gola_coinciden_con_el_generador(cat):
    ok = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[298, 298, 198], corredera="TEL-GEN")
    espec = _bajo([ok], alto=900, tirador="gola_melamina")
    assert "frentes_exceden_alto" not in _codigos(espec, cat)
    generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), _h(cat))
    mal = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[300, 300, 200], corredera="TEL-GEN")
    assert "frentes_exceden_alto" in _codigos(_bajo([mal], alto=900, tirador="gola_melamina"), cat)


def test_corredera_no_entra(cat):
    mod = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[150], corredera="TEL-GEN")
    assert _codigos(_bajo([mod], prof=240), cat)["corredera_no_entra"].severidad == "error"


def test_herraje_faltante_corredera(cat):
    mod = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[150], corredera="TEL-GEN")
    assert "herraje_faltante" in _codigos(_bajo([mod]), cat, herrajes={})


def test_herraje_faltante_cajon_sin_corredera(cat):
    mod = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[150])
    assert "herraje_faltante" in _codigos(_bajo([mod]), cat)


def test_herraje_faltante_kit(cat):
    assert "herraje_faltante" in _codigos(_placard(kit_corrediza=None), cat, "placard")
    assert "herraje_faltante" in _codigos(_placard(kit_corrediza="NO-EXISTE"), cat, "placard")


def test_puertas_sin_cantidad_bajo(cat):
    assert _codigos(_bajo([_puertas(600, n=0)]), cat)["puertas_sin_cantidad"].severidad == "error"


def test_puertas_sin_cantidad_placard(cat):
    assert "puertas_sin_cantidad" in _codigos(_placard(n_hojas=0), cat, "placard")


def test_generar_placard_sin_hojas_no_divide_por_cero(cat):
    with pytest.raises(DisenoInvalido) as ei:
        generar_placard(_placard(n_hojas=0), cargar_metodo("placard"), _h(cat))
    assert ei.value.problemas[0].codigo == "puertas_sin_cantidad"


def test_cuerpos_no_coinciden(cat):
    c = _codigos(_placard(cuerpos=[CuerpoPlacard()]), cat, "placard")
    assert c["cuerpos_no_coinciden"].severidad == "error"


def test_estante_largo(cat):
    c = _codigos(_placard(ancho_total=1800, cuerpos=[CuerpoPlacard()]), cat, "placard")
    # 1 cuerpo en 1800 no coincide, pero el estante largo se avisa igual
    assert c["estante_largo"].severidad == "advertencia"


def test_poco_profundo_para_colgar(cat):
    c = _codigos(_placard(profundidad=550, cuerpos=[CuerpoPlacard(barral=True), CuerpoPlacard()]), cat, "placard")
    assert c["poco_profundo_para_colgar"].severidad == "advertencia"
    c = _codigos(_placard(profundidad=600, cuerpos=[CuerpoPlacard(barral=True), CuerpoPlacard()]), cat, "placard")
    assert "poco_profundo_para_colgar" not in c


def test_puerta_batiente_ancha_placard(cat):
    c = _codigos(_placard(puertas="batientes", n_hojas=2, bisagra="BIS-35-SUP"), cat, "placard")
    assert c["puerta_batiente_ancha"].severidad == "advertencia"


def test_puerta_batiente_ancha_bajo(cat):
    c = _codigos(_bajo([_puertas(650, n=1)]), cat)
    assert c["puerta_batiente_ancha"].severidad == "advertencia"
    assert "puerta_batiente_ancha" not in _codigos(_bajo([_puertas(650, n=2)]), cat)


# --------------------------------------------------------------- medidas mínimas
def test_modulo_mas_angosto_que_sus_laterales(cat):
    c = _codigos(_bajo([_puertas(30, n=1), _puertas(570, n=1)]), cat)  # total normal: 600 mm
    assert c["medida_minima"].severidad == "error"


def test_alto_que_no_deja_puerta(cat):
    # Un alto total de 101 mm ya es una medida sospechosa (¿cm sin unidad?): se avisa eso primero.
    c = _codigos(_bajo([_puertas(600)], alto=101), cat)
    assert c["medida_sospechosa"].severidad == "error"


def test_frente_de_cajon_demasiado_bajo(cat):
    m = cargar_metodo("bajo_mesada")
    assert m.alto_min_caja_cajon_mm == 60
    minimo = m.alto_caja_menos_frente_mm + m.alto_min_caja_cajon_mm
    bajo = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[minimo - 1], corredera="TEL-GEN")
    assert _codigos(_bajo([bajo]), cat)["medida_minima"].severidad == "error"
    justo = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[minimo], corredera="TEL-GEN")
    assert "medida_minima" not in _codigos(_bajo([justo]), cat)


def test_frente_con_gola_descuenta_el_hueco_para_el_minimo(cat):
    m = cargar_metodo("bajo_mesada")
    alto = m.alto_caja_menos_frente_mm + m.alto_min_caja_cajon_mm + 10  # entra sin gola, no con gola
    mod = ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[alto, 300], corredera="TEL-GEN")
    assert "medida_minima" not in _codigos(_bajo([mod]), cat)
    assert "medida_minima" in _codigos(_bajo([mod], tirador="gola_melamina"), cat)


def test_cajon_sin_ancho_para_la_caja(cat):
    mod = ModuloBajo(ancho=120, frente="cajones", alturas_cajones=[200], corredera="TEL-GEN")
    assert _codigos(_bajo([mod, _puertas(480, n=1)]), cat)["medida_minima"].severidad == "error"


def test_placard_demasiado_angosto(cat):
    # 30 mm de ancho total: se avisa como medida sospechosa (¿30 cm?) antes que los mínimos.
    c = _codigos(_placard(ancho_total=30, puertas="batientes", n_hojas=1, bisagra="BIS-35-SUP"),
                 cat, "placard")
    assert c["medida_sospechosa"].severidad == "error"


def test_placard_cajon_demasiado_bajo(cat):
    c = _codigos(_placard(ancho_total=900, cuerpos=[CuerpoPlacard(alturas_cajones=[50], corredera="TEL-GEN")]),
                 cat, "placard")
    assert c["medida_minima"].severidad == "error"


def test_bisagra_indicada_que_no_esta_en_el_catalogo(cat):
    mod = ModuloBajo(ancho=600, frente="puertas", n_puertas=1, bisagra="BIS-X")
    assert "herraje_faltante" in _codigos(_bajo([mod]), cat)


def test_modulos_sin_ancho_se_completan_al_validar(cat):
    espec = _bajo([ModuloBajo(frente="puertas", n_puertas=1, bisagra="BIS-35-SUP"),
                   ModuloBajo(frente="puertas", n_puertas=1, bisagra="BIS-35-SUP")], ancho=1000)
    assert validar(espec, cargar_metodo("bajo_mesada"), _h(cat)) == []
    assert [m.ancho for m in espec.modulos] == [500, 500]


def test_gola_aluminio_avisa_que_no_se_modela(cat):
    c = _codigos(_bajo([_puertas(800)], tirador="gola_aluminio"), cat)
    a = c["gola_aluminio_sin_modelar"]
    assert a.severidad == "advertencia"
    assert a.mensaje == ("Con gola de aluminio verificá la altura de frentes y el cajeado con la "
                         "ficha del perfil; el despiece no los descuenta.")
    assert "gola_aluminio_sin_modelar" not in _codigos(_bajo([_puertas(800)], tirador="gola_melamina"), cat)


# --- medidas generales imposibles y reparto de cajones (hallados en la corrida con Gemini real)

def _vanitory(**kw):
    base = dict(tipo="vanitory", ancho_total=1200, alto_total=810, profundidad=570,
                material_cuerpo="BL", material_frentes="BL",
                modulos=[ModuloBajo(ancho=1200, frente="cajones", alturas_cajones=[400], corredera="TEL-GEN")])
    base.update(kw)
    return EspecBajoMesada(**base)


def test_medida_general_sin_unidad_se_detecta_antes_que_la_corredera(cat):
    """'57 de fondo' copiado como "57" son 57 mm: debe pedir la unidad, no culpar a la corredera."""
    ps = validar(_vanitory(profundidad="57"), cargar_metodo("vanitory"),
                 {"TEL-GEN": cat.obtener_herraje("TEL-GEN")})
    assert [p.codigo for p in ps] == ["medida_sospechosa"]
    assert "57 cm" in ps[0].mensaje and "fondo" in ps[0].mensaje


def test_placard_con_alto_sospechoso():
    esp = EspecPlacard(tipo="placard", ancho_total=1800, alto_total="26", profundidad=600,
                       puertas="batientes", n_hojas=2, material_cuerpo="BL", material_frentes="BL")
    ps = validar(esp, cargar_metodo("placard"), {})
    assert ps and ps[0].codigo == "medida_sospechosa" and "alto" in ps[0].mensaje


def test_n_cajones_sin_alturas_reparte_en_partes_iguales():
    """El LLM no calcula alturas: manda n_cajones y la tool reparte el alto útil."""
    esp = _vanitory(tipo="bajo_mesada", ancho_total=600, alto_total=900, profundidad=600,
                modulos=[ModuloBajo(ancho=600, frente="cajones", n_cajones=3, corredera="TEL-GEN")])
    ps = validar(esp, cargar_metodo("bajo_mesada"), {})
    assert not [p for p in ps if p.severidad == "error" and p.codigo != "herraje_faltante"]
    alturas = esp.modulos[0].alturas_cajones
    assert alturas == [264, 264, 264]                  # (900 − 100 zócalo − 3·2 luz) / 3, al mm
    assert sum(alturas) + 2 * 3 <= 800


def test_cajones_sin_cantidad_ni_alturas_es_error():
    esp = _vanitory(modulos=[ModuloBajo(ancho=1200, frente="cajones", corredera="TEL-GEN")])
    ps = validar(esp, cargar_metodo("vanitory"), {})
    assert "cajones_sin_cantidad" in [p.codigo for p in ps]
