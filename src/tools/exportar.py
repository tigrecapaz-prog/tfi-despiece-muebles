"""Exportación: planilla de corte y herrajes (CSV para Excel es-AR), resumen y plano SVG.

CSV con separador ';' y decimales con coma; UTF-8 (el BOM lo agrega la API al servirlo).
"""
from xml.sax.saxutils import escape

from src.despiece.modelos import ItemHerraje, Pieza
from src.optimizador.guillotina import PlacaUsada, ResultadoCorte

CABECERA_PLANILLA = (
    "No.;Designación;Cantidad;Largo final;Ancho final;Largo corte;Ancho corte;"
    "Espesor;Material;Canto L1;Canto L2;Canto A1;Canto A2;Veta"
)
CABECERA_HERRAJES = "Código;Descripción;Cantidad;Unidad"


def _num(v: float) -> str:
    v = float(v)
    if v == int(v):
        return str(int(v))
    return f"{v:g}".replace(".", ",")


def _si(b: bool) -> str:
    return "sí" if b else ""


def exportar_planilla_csv(piezas: list[Pieza], descuento_canto_mm: float) -> str:
    filas = [CABECERA_PLANILLA]
    for i, p in enumerate(piezas, 1):
        filas.append(";".join([
            str(i), p.designacion, str(p.cantidad),
            _num(p.largo_final), _num(p.ancho_final),
            _num(p.largo_corte(descuento_canto_mm)), _num(p.ancho_corte(descuento_canto_mm)),
            _num(p.espesor), p.material,
            _si(p.canto_l1), _si(p.canto_l2), _si(p.canto_a1), _si(p.canto_a2), _si(p.veta),
        ]))
    return "\n".join(filas) + "\n"


def exportar_herrajes_csv(items: list[ItemHerraje]) -> str:
    filas = [CABECERA_HERRAJES]
    for it in items:
        filas.append(f"{it.codigo};{it.descripcion};{_num(it.cantidad)};{it.unidad}")
    return "\n".join(filas) + "\n"


def resumen_materiales(piezas: list[Pieza], resultado: ResultadoCorte) -> dict:
    mm = 0.0
    for p in piezas:
        mm += p.cantidad * (
            p.largo_final * (int(p.canto_l1) + int(p.canto_l2))
            + p.ancho_final * (int(p.canto_a1) + int(p.canto_a2))
        )
    return {
        "placas_por_material": dict(resultado.placas_por_material),
        "metros_canto": round(mm / 1000, 2),
    }


def plano_svg(placa: PlacaUsada) -> str:
    titulo = escape(f"Placa {placa.numero} · {placa.material}")
    f = max(placa.largo, placa.ancho) / 60  # tamaño de fuente proporcional a la placa
    partes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_num(placa.largo)} {_num(placa.ancho)}">',
        f"<title>{titulo}</title>",
        f'<rect x="0" y="0" width="{_num(placa.largo)}" height="{_num(placa.ancho)}" '
        'fill="#f5f5f5" stroke="#333" stroke-width="2"/>',
    ]
    for u in placa.ubicaciones:
        partes.append(
            f'<rect x="{_num(u.x)}" y="{_num(u.y)}" width="{_num(u.largo)}" height="{_num(u.ancho)}" '
            'fill="#e8d3b0" stroke="#555" stroke-width="2"/>'
        )
        cx, cy = u.x + u.largo / 2, u.y + u.ancho / 2
        partes.append(
            f'<text x="{_num(cx)}" y="{_num(cy)}" font-size="{_num(round(f))}" text-anchor="middle">'
            f"{escape(u.designacion)}</text>"
        )
        partes.append(
            f'<text x="{_num(cx)}" y="{_num(cy + f * 1.2)}" font-size="{_num(round(f))}" text-anchor="middle">'
            f"{_num(u.largo)} × {_num(u.ancho)}</text>"
        )
    partes.append("</svg>")
    return "\n".join(partes) + "\n"
