from src.despiece.modelos import Pieza


def test_corte_descuenta_2mm_por_lado_con_canto():
    p = Pieza(designacion="puerta", cantidad=2, largo_final=798, ancho_final=398, espesor=18,
              material="X", canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)
    assert (p.largo_corte(2), p.ancho_corte(2)) == (794, 394)


def test_lateral_con_canto_frontal_solo_descuenta_ancho():
    p = Pieza(designacion="lateral", cantidad=2, largo_final=800, ancho_final=600, espesor=18,
              material="X", canto_l1=True)
    assert (p.largo_corte(2), p.ancho_corte(2)) == (800, 598)


import pytest
from pydantic import ValidationError


@pytest.mark.parametrize("campo,valor", [("largo_final", 0), ("ancho_final", -3),
                                          ("espesor", 0), ("cantidad", 0)])
def test_pieza_no_admite_medidas_no_positivas(campo, valor):
    datos = dict(designacion="puerta", cantidad=1, largo_final=500, ancho_final=400, espesor=18,
                 material="X")
    datos[campo] = valor
    with pytest.raises(ValidationError, match="puerta"):
        Pieza(**datos)
