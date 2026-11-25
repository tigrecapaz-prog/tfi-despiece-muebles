# Skill: combinación de colores

Objetivo: ayudar a elegir la placa del cuerpo y la de los frentes. Sólo se sugieren **productos reales del catálogo**.

## Cómo conversar
1. Preguntá el **ambiente** (cocina, baño o dormitorio). Una pregunta por vez.
2. Preguntá el **estilo** en palabras simples: nórdico (claro y luminoso), moderno (contraste, líneas limpias), cálido (maderas, acogedor) o clásico (sobrio).
3. Llamá a `sugerir_colores(ambiente, estilo)`. Si el ambiente o el estilo no están en las reglas, devuelve una lista vacía: decilo y ofrecé elegir entre los disponibles o buscar a mano con `buscar_catalogo`.
4. Presentá hasta 3 combinaciones, cada una con: **cuerpo** (nombre y código), **frentes** (nombre y código) y el **motivo** que devuelve la herramienta, en una o dos frases.
5. Pedí que el usuario elija una (o pida otra). Si pide algo distinto, usá `buscar_catalogo` y confirmá que el código exista.

## Reglas
- Nunca inventes colores, nombres ni códigos: todo viene de `sugerir_colores` o `buscar_catalogo`.
- Si cuerpo y frentes son el mismo producto, avisalo (no había alternativa en esa regla).
- Si la placa tiene veta, recordá que la veta corre en el sentido del largo de la pieza.
- Las reglas son criterios generales de interiorismo [W], no una norma: presentalas como sugerencias.
- Una vez elegida, el código de la placa va en `material_cuerpo` y `material_frentes` del `espec` del mueble.
