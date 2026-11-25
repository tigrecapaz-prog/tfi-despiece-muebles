"""Skills: manifiesto -> progressive disclosure -> recursos (port de agente_c13)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml

SKILLS_ROOT = Path(__file__).resolve().parents[1] / "skills"
SKILLS = {
    "bajo_mesada": "bajo-mesada",
    "placard": "placard",
    "vanitory": "vanitory",
    "colores": "combinacion-colores",
}


@dataclass(frozen=True)
class LoadedSkill:
    name: str
    version: str
    instructions: str
    resources: dict[str, str]
    examples: list
    allowed_tools: list[str]

    def context(self) -> str:
        parts = [f"SKILL: {self.name} v{self.version}", self.instructions]
        parts.extend(f"RECURSO ({n}):\n{b}" for n, b in self.resources.items())
        if self.examples:
            parts.append(
                "EJEMPLOS DE LA SKILL (datos orientativos, no herramientas):\n"
                + json.dumps(self.examples[:3], ensure_ascii=False)
            )
        return "\n\n".join(parts)


def _safe_path(folder: Path, name: str) -> Path:
    file = (folder / name).resolve()
    if not file.is_relative_to(folder.resolve()):
        raise ValueError("Ruta fuera de la carpeta de la skill")
    return file


def _manifest(folder: Path) -> dict:
    return yaml.safe_load((folder / "skill.yaml").read_text(encoding="utf-8"))


def available_skills() -> list[dict]:
    """Sólo lee manifiestos; no carga el texto de cada skill todavía."""
    return [
        {k: _manifest(SKILLS_ROOT / n)[k] for k in ("name", "version", "description", "allowed_tools")}
        for n in SKILLS.values()
    ]


def load_skill(clave: str) -> LoadedSkill:
    # La clave está en una allowlist fija (KeyError si no existe): nada del usuario toca el filesystem.
    folder = SKILLS_ROOT / SKILLS[clave]
    spec = _manifest(folder)
    resources = {n: _safe_path(folder, n).read_text(encoding="utf-8") for n in spec["resources"]}
    instructions = _safe_path(folder, spec["instructions_file"]).read_text(encoding="utf-8")
    examples = json.loads(_safe_path(folder, spec["examples_file"]).read_text(encoding="utf-8"))
    return LoadedSkill(spec["name"], spec["version"], instructions, resources, examples, spec["allowed_tools"])
