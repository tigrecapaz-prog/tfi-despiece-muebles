from pathlib import Path

import pytest

from src.catalogo.repositorio import CatalogoLocal


@pytest.fixture(scope="session")
def cat():
    return CatalogoLocal(Path("data/catalogo"))
