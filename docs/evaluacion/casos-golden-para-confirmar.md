# Casos golden para confirmar

> **Estado: confirmados por el autor el 30/11/2026** (incluido G04 con el divisor de 2382 mm). En `evals/dataset/casos_despiece.json` figuran con `"estado": "confirmado"`.

Estos 6 casos se reconstruyeron a partir de tus listados de OpenCutList (`data/referencias/`) y se calcularon **a mano** con las reglas confirmadas: descuento de **2 mm por cada lado con canto** al cortar, fondo trasero **5,5 mm clavado**, fondo de cajon **5,5 mm ranurado** (ranura 5 mm, entra 4 mm por lado), luz de frentes **2 mm**, zocalo **100 mm**, placa de **18 mm**. Las diferencias con tus planillas originales son esperadas; el objetivo es que confirmes que las nuevas reglas son las que queres.

Cada caso esta en `evals/dataset/casos_despiece.json` con `"estado": "confirmado"` y `"derivado_del_motor": false` (el esperado se derivo a mano de las reglas, no del generador). Se verifico despues que el motor reproduce las 6 tablas. Las medidas son **finales** (largo x ancho); entre parentesis, las medidas de **corte** (con el descuento de 2 mm por canto). Cantos: `L1/L2` corren a lo largo del largo, `A1/A2` a lo largo del ancho (convencion OpenCutList).

**Que necesito de vos:** leer cada seccion y decirme `ok` o que numero cambiar. Cuando confirmes, los casos pasan a `confirmado`.

## G01_cocina_bajo_800_puertas

**Fuente:** data/referencias/cocina listado.csv: modulo de 800 con 2 puertas (laterales, puerta 2, refuerzos, fondo 5)

**Entrada reconstruida:** Mueble bajo de cocina de **800 mm de ancho, 900 de alto y 600 de profundidad**. Un solo modulo con **2 puertas** y **1 estante**. Placa de 18 mm, fondo trasero de 5,5 mm clavado, zocalo de 100 mm, bisagras de cazoleta superpuestas.

| Pieza | Cant. | Largo x Ancho final | Corte | Espesor | Cantos |
|---|---|---|---|---|---|
| lateral | 2 | 800 x 600 | 800 x 598 | 18 | L1 |
| piso | 1 | 764 x 600 | 764 x 598 | 18 | L1 |
| travesaño superior | 2 | 764 x 80 | 764 x 80 | 18 | - |
| travesaño frontal | 1 | 764 x 40 | 764 x 40 | 18 | - |
| fondo | 1 | 800 x 800 | 800 x 800 | 5.5 | - |
| puerta | 2 | 798 x 398 | 794 x 394 | 18 | L1 L2 A1 A2 |
| estante | 1 | 762 x 580 | 762 x 578 | 18 | L1 |
| zócalo | 1 | 800 x 100 | 800 x 100 | 18 | - |

**Diferencias con tu planilla original:**

- Los laterales (800 x 600), la puerta (798 x 398) y los refuerzos (764 x 80 y 764 x 40) coinciden con tu listado.
- Tu listado tiene el piso con medidas finales 764 x 600 igual; lo que cambia es que ahora la **medida de corte** descuenta 2 mm por lado con canto (la puerta se corta 794 x 394; en tu planilla figuraba 795 x 395).
- El fondo trasero es una placa de **5,5 mm clavada de 800 x 800** (tu listado no trae un fondo trasero aparte).
- El **travesano frontal** de 40 mm es 1 por modulo; en tu listado habia 2 'refuerzo frente'.
- Estante: 762 x 580 (2 mm de holgura de ancho y 20 mm de retiro al frente).

## G02_cocina_bajo_600_cajones

**Fuente:** data/referencias/cocina listado.csv: cajonera de 600 (frente cajon 598, lateral cajon 550, frente cajon 502, fondo cajones)

**Entrada reconstruida:** Mueble bajo de cocina de **600 mm de ancho, 900 de alto y 600 de profundidad** con **3 cajones** (frentes de 200, 296 y 296 mm; la suma con las luces de 2 mm entra en los 800 mm utiles). Correderas telescopicas de bolillas (juego de 13 mm por lado), fondo de cajon de 5,5 mm ranurado.

| Pieza | Cant. | Largo x Ancho final | Corte | Espesor | Cantos |
|---|---|---|---|---|---|
| lateral | 2 | 800 x 600 | 800 x 598 | 18 | L1 |
| piso | 1 | 564 x 600 | 564 x 598 | 18 | L1 |
| travesaño superior | 2 | 564 x 80 | 564 x 80 | 18 | - |
| travesaño frontal | 1 | 564 x 40 | 564 x 40 | 18 | - |
| fondo | 1 | 800 x 600 | 800 x 600 | 5.5 | - |
| frente cajón | 1 | 598 x 200 | 594 x 196 | 18 | L1 L2 A1 A2 |
| frente cajón | 2 | 598 x 296 | 594 x 292 | 18 | L1 L2 A1 A2 |
| lateral cajón | 2 | 550 x 180 | 550 x 180 | 18 | - |
| lateral cajón | 4 | 550 x 276 | 550 x 276 | 18 | - |
| frente interior cajón | 2 | 502 x 180 | 502 x 180 | 18 | - |
| frente interior cajón | 4 | 502 x 276 | 502 x 276 | 18 | - |
| fondo cajón | 3 | 510 x 522 | 510 x 522 | 5.5 | - |
| zócalo | 1 | 600 x 100 | 600 x 100 | 18 | - |

**Diferencias con tu planilla original:**

- El frente de cajon (598 de ancho), el lateral de cajon de **550** y el frente/contrafrente interior de **502** coinciden con tu listado.
- El **fondo de cajon** es de **5,5 mm ranurado** (ranura de 5 mm, entra 4 mm por lado): 510 x 522. En tu listado era de 6 mm y 524 x 512.
- Alto de la caja = alto del frente - 20 mm (180 y 276). En tu listado las alturas de laterales eran 200/100 mm segun el cajon.
- No hay estante ni puertas en este modulo.

## G03_placard_corredizas_1800

**Fuente:** data/referencias/Placares habitaciones consolidado.xlsx: laterales 2582x560, divisor 2582x480, tapa baulera, piso baulera, estantes, puertas

**Entrada reconstruida:** Placard de **1800 mm de ancho, 2600 de alto y 560 de profundidad** con **2 hojas corredizas** (kit generico, solape de 35 mm), baulera, sin piso inferior. Lleva **2 cuerpos** de 873 mm de luz (el primero con 3 estantes, el segundo con 2). El interior es 80 mm menos profundo que los laterales (480).

| Pieza | Cant. | Largo x Ancho final | Corte | Espesor | Cantos |
|---|---|---|---|---|---|
| tapa superior | 1 | 1800 x 560 | 1800 x 558 | 18 | L1 |
| lateral | 2 | 2582 x 560 | 2582 x 558 | 18 | L1 |
| divisor | 1 | 2582 x 480 | 2582 x 478 | 18 | L1 |
| piso baulera | 2 | 873 x 480 | 873 x 478 | 18 | L1 |
| estante | 5 | 873 x 480 | 873 x 478 | 18 | L1 |
| hoja corrediza | 2 | 2552 x 899.5 | 2548 x 895.5 | 18 | L1 L2 A1 A2 |

**Diferencias con tu planilla original:**

- Laterales 2582 x 560, divisor 2582 x 480 y piso de baulera/estantes de 480 de profundidad coinciden con tu planilla de placares.
- La **tapa de baulera** es de 1800 x 560 (un solo paño); en tu planilla estaba partida en 950,1 x 560.
- Hojas corredizas de **2552 x 899,5** (largo = alto, ancho = ancho de hoja, igual que las puertas batientes: la veta corre vertical) (4 lados con canto): (1764 + 35) / 2 de ancho y 2600 - 18 - 30 de alto. En tu planilla las puertas eran 930 x 2550.
- Los cantos son de **2 mm**; en tus exportaciones figuran de 1 mm.
- Correccion: el generador guardaba la hoja corrediza con la orientacion invertida (899,5 x 2552); ahora sigue la misma convencion que la puerta batiente, asi la veta corre vertical.

## G04_placard_batiente_1200

**Fuente:** data/referencias/Placares habitaciones consolidado.xlsx: placard de 2 cuerpos (laterales, divisor, estantes); variante batiente con las reglas confirmadas

**Entrada reconstruida:** Placard de **1200 mm de ancho, 2400 de alto y 600 de profundidad** con **2 puertas batientes**, **sin baulera**, con piso inferior. Lleva **2 cuerpos** de 573 mm de luz (2 y 3 estantes). Las batientes no restan profundidad al interior.

| Pieza | Cant. | Largo x Ancho final | Corte | Espesor | Cantos |
|---|---|---|---|---|---|
| lateral | 2 | 2400 x 600 | 2400 x 598 | 18 | L1 |
| techo | 1 | 1164 x 600 | 1164 x 600 | 18 | - |
| divisor | 1 | 2382 x 600 | 2382 x 598 | 18 | L1 |
| piso inferior | 2 | 573 x 600 | 573 x 598 | 18 | L1 |
| estante | 5 | 573 x 600 | 573 x 598 | 18 | L1 |
| puerta | 2 | 2398 x 598 | 2394 x 594 | 18 | L1 L2 A1 A2 |

**Diferencias con tu planilla original:**

- Es una variante del tipo de placard de tu planilla pero con puertas batientes: no figura en tus archivos tal cual.
- Puertas: 2398 de alto (alto - 2 mm de luz) y 598 de ancho ((1200 - 2 - 2) / 2); con bisagras superpuestas.
- **Cambio en la revisión final (a confirmar):** el divisor mide 2400 - 18 = 2382: va bajo el techo y apoya en el piso del hueco, entre los pisos inferiores de cada cuerpo (la misma convención "entre laterales" del resto del mueble). Antes descontaba también el piso inferior (2364). Confirmá si así lo armás. El techo es 1164 x 600 sin canto.
- Con baulera = no, el techo va entre laterales (no hay tapa superior corrida).

## G05_vanitory_1200_gola

**Fuente:** data/referencias/cortes vanitory habitacion ppal.xlsx: piso 1164x570, soporte sup 1164x100/50, gola inferior 1164x62, lateral 710x570, lateral cajon 500x200

**Entrada reconstruida:** Vanitory de **1200 mm de ancho, 810 de alto y 570 de profundidad** con **gola de melamina** (sin tiradores) y **1 cajon** (el frente visible queda de 280 mm porque la gola descuenta 62 mm). Correderas telescopicas.

| Pieza | Cant. | Largo x Ancho final | Corte | Espesor | Cantos |
|---|---|---|---|---|---|
| lateral | 2 | 710 x 570 | 710 x 568 | 18 | L1 |
| piso | 1 | 1164 x 570 | 1164 x 568 | 18 | L1 |
| travesaño superior | 2 | 1164 x 80 | 1164 x 80 | 18 | - |
| gola horizontal | 1 | 1164 x 50 | 1164 x 50 | 18 | - |
| gola vertical | 1 | 1164 x 62 | 1164 x 62 | 18 | - |
| fondo | 1 | 710 x 1200 | 710 x 1200 | 5.5 | - |
| frente cajón | 1 | 1198 x 280 | 1194 x 276 | 18 | L1 L2 A1 A2 |
| lateral cajón | 2 | 550 x 260 | 550 x 260 | 18 | - |
| frente interior cajón | 2 | 1102 x 260 | 1102 x 260 | 18 | - |
| fondo cajón | 1 | 1110 x 522 | 1110 x 522 | 5.5 | - |
| zócalo | 1 | 1200 x 100 | 1200 x 100 | 18 | - |

**Diferencias con tu planilla original:**

- Tu planilla tenia piso 1164 x 570, soportes superiores 1164 x 100 y 1164 x 50, gola inferior 1164 x 62 y laterales 710 x 570: con el metodo confirmado salen **2 travesanos de 80** + **gola horizontal 50** + **gola vertical 62** (en vez de 100/50/62).
- El **fondo trasero** es de 5,5 mm clavado (710 x 1200); en tu planilla no figuraba.
- El **zocalo de 100 mm** se agrega siempre (1200 x 100); tu vanitory no lo tenia. Si el tuyo es colgado, avisame y lo sacamos.
- El fondo del cajon es de 5,5 mm ranurado (1110 x 522; el tuyo: 1124 x 487).
- Laterales de cajon de 550 de largo (el tuyo: 500) porque se elige la corredera mas larga que entra en la profundidad util (570 - 5,5 - 10).

## G06_bajo_1500_gola_dos_modulos

**Fuente:** data/referencias/cocina listado.csv: puertas de 798 de alto y gola; combinacion de modulos de 900 y 600

**Entrada reconstruida:** Bajo de **1500 mm de ancho, 900 de alto y 600 de profundidad** con **gola de melamina**, dividido en **2 modulos**: uno de 900 con 2 puertas y otro de 600 con 1 puerta. Sin estantes.

| Pieza | Cant. | Largo x Ancho final | Corte | Espesor | Cantos |
|---|---|---|---|---|---|
| lateral | 4 | 800 x 600 | 800 x 598 | 18 | L1 |
| piso | 1 | 864 x 600 | 864 x 598 | 18 | L1 |
| travesaño superior | 2 | 864 x 80 | 864 x 80 | 18 | - |
| gola horizontal | 1 | 864 x 50 | 864 x 50 | 18 | - |
| gola vertical | 1 | 864 x 62 | 864 x 62 | 18 | - |
| fondo | 1 | 800 x 900 | 800 x 900 | 5.5 | - |
| puerta | 2 | 736 x 448 | 732 x 444 | 18 | L1 L2 A1 A2 |
| zócalo | 1 | 900 x 100 | 900 x 100 | 18 | - |
| piso | 1 | 564 x 600 | 564 x 598 | 18 | L1 |
| travesaño superior | 2 | 564 x 80 | 564 x 80 | 18 | - |
| gola horizontal | 1 | 564 x 50 | 564 x 50 | 18 | - |
| gola vertical | 1 | 564 x 62 | 564 x 62 | 18 | - |
| fondo | 1 | 800 x 600 | 800 x 600 | 5.5 | - |
| puerta | 1 | 736 x 598 | 732 x 594 | 18 | L1 L2 A1 A2 |
| zócalo | 1 | 600 x 100 | 600 x 100 | 18 | - |

**Diferencias con tu planilla original:**

- Con gola, la puerta mide **736** de alto (900 - 100 zocalo - 2 luz - 62 hueco de gola); sin gola serian 798.
- La gola reemplaza al travesano frontal: aparecen la gola horizontal (50) y la gola vertical (62) en cada modulo.
- Los laterales de los dos modulos se suman (4 de 800 x 600).
- Puertas superpuestas de 2 mm de luz: 448 de ancho en el modulo de 900 (dos puertas) y 598 en el de 600.
