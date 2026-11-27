from pathlib import Path

import yaml


def test_compose_publica_puertos_solo_en_localhost_y_guarda_trazas():
    compose = yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf-8"))
    for nombre, servicio in compose["services"].items():
        assert all(str(p).startswith("127.0.0.1:") for p in servicio.get("ports", [])), nombre
    assert "./traces:/app/traces" in compose["services"]["api"]["volumes"]
