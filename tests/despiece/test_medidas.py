import pytest

from src.despiece.medidas import normalizar_medida


@pytest.mark.parametrize("entrada,esperado", [
    ("600", 600), (600, 600), ("600 mm", 600), ("60 cm", 600), ("60cm", 600),
    ("1,20 m", 1200), ("1.2m", 1200), ("899,5", 899.5)])
def test_normaliza_a_milimetros(entrada, esperado):
    assert normalizar_medida(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "abc", "-5", "0"])
def test_rechaza_medidas_invalidas(entrada):
    with pytest.raises(ValueError):
        normalizar_medida(entrada)
