# Estándares de diseño de muebles de melamina — base de conocimiento

Fuente para las skills (`bajo-mesada`, `placard`, `vanitory`) y para las reglas del motor de despiece.
Cada regla indica su **nivel de confianza**:

- **[U]** confirmada por el usuario (autoridad del dominio en este proyecto)
- **[R]** derivada de los despieces de referencia (`data/referencias/`) y confirmada
- **[F]** ficha/catálogo de fabricante (fuente técnica)
- **[W]** web general (orientativa: usar como valor por defecto editable, no como verdad)
- **[P]** pendiente: requiere decisión o dato

---

## 1. Reglas generales de construcción

| Regla | Valor | Conf. |
|---|---|---|
| Espesor de placa estructural | 18 mm (configurable por producto) | U/R |
| Descuento por canto | medida de corte = final − 2 mm por lado con canto | U |
| Dónde va canto | sólo en lados que quedan a la vista; frentes y puertas: 4 lados | U |
| Luz de frentes | frente = módulo − 2 mm; 2 mm entre frentes contiguos | U |
| Puertas | superpuestas (tapan canto del lateral) | U |
| Fondo trasero | 5,5 mm clavado atrás | U |
| Fondo de cajón | 5,5 mm ranurado: ranura 5 mm, fondo penetra 4 mm por lado (1 mm juego) | U |
| Ancho de cajón | según corredera elegida (regla por modelo) | U/F |
| Ancho máx. módulo bajo mesada | 900 mm | U |
| Luz máx. de estante sin divisor | 900 mm (18 mm) | U |
| Retiro de estante respecto del lateral | 20 mm menos de profundidad que el lateral | W |
| Holgura de estante suelto | 2 mm en el ancho | W |

Referencia de carga orientativa: estante 18 mm de 800 mm apoyado en extremos ≈ 20 kg distribuidos con flecha ≤ 3 mm ([calculadora](https://hacecuentas.com/calculadora-estantes-madera-soporte-peso)) — **[W]**, sólo como advertencia al usuario.

## 2. Bajo mesada (cocina)

| Parámetro | Valor | Conf. |
|---|---|---|
| Estructura | laterales a altura total; piso entre laterales; sin techo | R |
| Travesaños superiores | 80 mm (adelante y atrás) + travesaño frontal 40 mm | R |
| Zócalo | 100 mm | U |
| Altura de caja (sin zócalo ni mesada) | 700–800 mm; referencia del usuario: 800 | W/R |
| Altura de trabajo final | 850–920 mm (caja + zócalo + mesada 30–40 mm) | W |
| Profundidad | 580–600 mm (600 permite electrodomésticos integrables); 520 para pasillos | W |
| Anchos típicos de módulo | 300–900 mm; típico 600 | W |

Fuentes [W]: [Leroy Merlin](https://www.leroymerlin.es/ideas-y-consejos/consejos/que-medidas-deben-tener-los-muebles-de-cocina.html), [Davinia](https://www.davinia.es/diseno-de-cocinas/medidas-estandar-muebles-cocina/), [Madesa AR](https://madesa.ar/blogs/blog-madesa/mueble-bajo-mesada-organizacion), [optimizadordecorte.app](https://optimizadordecorte.app/despiece-cocina-melamina/).

## 3. Placard

| Parámetro | Valor | Conf. |
|---|---|---|
| Estructura con baulera | tapa superior sobre laterales; piso de baulera y estantes entre laterales | U/R |
| Piso inferior | opcional (referencias sin piso) | U |
| Corredizas | interior 80 mm menos profundo que laterales (espacio kit) | U/R |
| Batientes | sin reserva de 80 mm | U |
| Profundidad | 550–620 mm; mínimo para colgar 580 | W |
| Altura habitual | 2000–2600 mm (ref. usuario 2582) | W/R |
| Zonas | baulera 400–500; colgado 1000–1200; cajones/estantes 600–800 | W |
| Barral | alto 1700–1800 desde piso; bajo/doble 900–1000 | W |
| Separación de estantes | 250–300 mm | W |
| Altura de frente de cajón | 120–200 mm | W |
| Ancho de hoja corrediza | 700–1000 mm | W |

Fuentes [W]: [Moreira Maderas](https://moreiramaderas.com.uy/blog/medidas-placard/), [Bricoshop AR](https://www.bricoshop.com.ar/disenando-el-placard/), [Interni](https://www.interni.es/blog/medidas-estandar-armario-empotrado/).

## 4. Vanitory

| Parámetro | Valor | Conf. |
|---|---|---|
| Base | igual a bajo mesada; zócalo 100 mm | U |
| Altura total con bacha | 850–900 mm | W |
| Profundidad | 450–500 mm | W |
| Ancho frecuente | 600–800 mm (ref. usuario 1164) | W/R |
| Gola | ref. usuario: gola inferior de melamina 62 mm | R/P |

Fuentes [W]: [Urbania](https://urbania.pe/blog/el-mueble-ideal-para-tu-bano/), [Homecenter](https://www.homecenter.com.co/homecenter-co/content/elegir-mueble-para-lavamanos/?cid=_lnd_1333072).

## 5. Herrajes

### 5.1 Correderas
| Tipo | Regla de ancho de caja | Conf. |
|---|---|---|
| Telescópica (bolillas) | caja exterior = hueco interior − 2 × 13 mm (≈12,7) | R/F |
| Häfele Matrix Box S | ancho cajón = ancho interior − 75; profundidad libre = largo nominal − 23 (pág. 8.31) | F |
| Hettich Quadro V6 (oculta) | medida de instalación 10,5 mm con lateral de 18 mm | F |
| Oculta genérica | fórmula del fabricante por modelo (dato del catálogo) | F/P |

Largo de corredera: el mayor largo nominal disponible ≤ profundidad interior útil (típicos 250–600 cada 50 mm). Ducasse AR lista 400–600 ([ducasseindustrial.com/ar/847](https://ducasseindustrial.com/ar/847)).

### 5.2 Bisagras de cazoleta 35 mm
| Altura de puerta | Bisagras | Conf. |
|---|---|---|
| ≤ 900 mm | 2 | W/F |
| 900–1600 mm | 3 | W/F |
| 1600–2000 mm | 4 | W/F |
| > 2000 mm | 5 | W/F |

Cazoleta a 100–120 mm de los extremos; distancia al canto 3–6 mm (típ. 4); tipos: superpuesta (recta), semi-superpuesta (semicurva), embutida (curva). Fuentes: [Furnica](https://furnica.es/blogs/news/como-instalar-bisagras-de-cazoleta-de-35-mm-en-armarios-modulares), [Alce Herrajes AR](https://alceherrajes.com.ar/instalacion-de-bisagras-cazoleta-5-errores-que-arruinan-tus-muebles-de-cocina/), [Ducasse ficha 2328](http://www.ducasseindustrial.com/ar/wp-content/uploads/sites/17/wpallimport/files/AR_2328_FICHA.pdf).

### 5.3 Perfiles gola
**Gola de melamina [U]** (práctica del usuario; opción que ahorra herrajes): se arma una **L de melamina** que deja el hueco para meter la mano y tirar del frente. En el despiece agrega 2 piezas por módulo (tira horizontal + tira vertical retirada) y el frente se acorta en la altura del hueco. Referencia: vanitory, "gola inferior" 62 mm × ancho interior. Altura del hueco por defecto: 62 mm (editable).

**Gola de aluminio [F/W]** (alternativa con herraje):
- **Gola de aluminio tipo J** (entre mesada y frente superior) y **tipo C** (entre frentes, intermedia). Häfele: ref. 126.25.900 (J) y 126.25.910 (C), largo 3000 mm, útil 2960 (catálogo págs. 1.97–1.98). Perfiles empotrados "Timeless": 50,8 y 64 mm de ancho, 23 mm de profundidad (págs. 1.100–1.102).
- Fabricación habitual: **cajeado de ~60 × 30 mm** en cada módulo para alojar el perfil; pérdida de altura útil de frente ≈ 60–70 mm ([Cocieco](https://www.cocieco.com/cocina-con-gola), [Personalkitchen](https://www.personalkitchen.es/dilemas-de-diseno-gola-unero-o-tirador/)).
- **Ducasse Perfil Gola C**: se fija dentro del mueble detrás de puertas y frentes, sin mecanizado especial ([ficha](https://ducasseindustrial.com/mx/productos/perfil-gola-2/)).
- **Gola de melamina** (práctica del usuario, vanitory): tira de 62 mm de melamina retirada respecto del frente, que reemplaza al perfil de aluminio.

No hay fuente que dé una fórmula única de despiece: depende del sistema. Se modelará cada sistema gola como dato del catálogo (altura de perfil, profundidad, si requiere cajeado de laterales, cuánto se reduce el frente, si reemplaza al travesaño frontal).

### 5.4 Puertas corredizas (placard)
- Placard: reserva de 80 mm de profundidad para el kit **[U]**.
- Fórmula general **[W]**: ancho de hoja = (vano + (n − 1) × solape) / n; alto de hoja = vano − descuento de rieles del kit. Los valores dependen del kit: p. ej. solape 35 mm (perfil 16 mm) o 28 mm (perfil 19 mm) ([Boutique del Tablero](https://boutiquedeltablero.es/como-obtener-medidas-para-puertas-correderas-con-el-perfil-tirador-de-19-mm/)); ejemplo AR con melamina: alto = vano − 30 mm de kit ([Muebleando](https://muebleando.com/en/node/82), [Multiplacas](https://multiplacas.com.ar/2018/05/22/como-colocar-un-frente-de-placard/)).
- Se modela por kit en el catálogo (solape, descuento de alto, espacio de riel). Häfele Slido: sección 9 del catálogo **[F, a extraer]**.

### 5.5 Electrodomésticos en bajo mesada **[W/F]**
| Elemento | Hueco | Fuente |
|---|---|---|
| Horno empotrable 60 | ancho interior 560–568, alto mín. ≈ 590 (compactos 450) | [Teka vía Qubbos](https://qubbos.es/blogs/hornos/hornos-teka-medidas), [PcComponentes](https://www.pccomponentes.com/hornos-guia-dimensiones) |
| Lavavajillas integrable | ancho 600 (o 450), alto de nicho 818–868, zócalo 60–115 | [Cemevisa/Balay](https://cemevisa.com/files/fabricantes/6.%20Balay_septiembre_2024_Lavavajillas.pdf), [Siemens](https://www.siemens-home.bsh-group.com/es/inspiracion/blog/medidas-lavavajillas) |
| Holgura general | ≥ 5 mm por lado; respetar plano del modelo | [Click Electrodomésticos](https://www.clickelectrodomesticos.com/medidas-de-lavavajillas.html) |

En el prototipo el agente **reserva el hueco** (módulo sin piezas o con piso para horno) y advierte que se verifique con el plano del modelo.

## 8. Modelo conceptual de reglas (inspirado en la documentación pública de PolyBoard)

PolyBoard organiza las reglas de construcción como **"métodos"**: un método es un conjunto de **sub-métodos** (hojas de estilo) que se aplican a un mueble y pueden cambiarse por componente (p. ej., sólo el de cajones) ([manufacturing methods](https://wooddesigner.org/help-centre/polyboard-manufacturing-methods/), [panel assembly](https://wooddesigner.org/help-centre/polyboard-panel-assembly/)). Adoptamos la misma idea, con datos propios:

| Sub-método | Qué define | En nuestro motor |
|---|---|---|
| Estructura (casco) | qué panel pasa sobre cuál ("overpass/underpass"), uniones | `uniones`: piso entre laterales, tapa sobre/entre, travesaños |
| Fondo | ranurado / rebajado / clavado; espesor | clavado 5,5 mm [U] |
| Materiales | material por tipo de pieza (cuerpo, frentes, fondo, cajón) | elegidos con la skill de colores + catálogo |
| Cantos | canto por tipo de pieza y lado | "sólo lo visible", 4 lados en frentes [U] |
| Divisiones | estantes fijos/móviles, divisores; retiro y holgura | retiro 20 mm, holgura 2 mm [W] |
| Herrajes | herraje + regla de posición | bisagras por altura; correderas por largo |
| Puertas | luces ("slack") por tipo de puerta | 2 mm [U] |
| Cajones | luces del cajón + armado de la caja | según corredera; fondo ranurado [U] |
| Zócalo | altura y retiro | 100 mm [U] |

Cada "unión" entre dos paneles tiene una **prioridad** (cuál pasa por encima) y un **tipo** (tope, ranura con profundidad, solape). Este modelo permite que las opciones del usuario cambien el despiece sin reescribir código: **una opción de diseño = cambiar un sub-método**.

## 9. Lista de opciones de diseño a cubrir (más allá de los casos golden)

Para no quedarnos cortos, cada skill debe poder preguntar (o usar un valor por defecto explicado) sobre:

**Comunes:** material y color de cuerpo / frentes; espesor; cantos (espesor 0,45 / 1 / 2 mm); fondo trasero sí/no; tipo de tirador (tirador, gola de melamina, gola de aluminio J/C, push-open); veta continua en frentes.

**Bajo mesada / vanitory:** zócalo o patas; cantidad y ancho de módulos (≤ 900); puertas vs. cajones por módulo; alturas de frentes de cajón; tipo de corredera (telescópica / oculta / Matrix Box) y largo; bisagra (superpuesta/semi/embutida); módulo de bacha (sin travesaño trasero, sin cajón superior); huecos para horno y lavavajillas; esquinero (ciego o en L: fuera del prototipo, se advierte); relleno contra pared si el hueco no es múltiplo del módulo.

**Placard:** puertas corredizas (kit, n.º de hojas, solape) o batientes (n.º de bisagras por altura); baulera sí/no y altura; piso sí/no; divisores verticales (luz máx. 900); zonas: colgado (barral alto/bajo), estantes (separación 250–300), cajonera interna (cantidad, alturas 120–200, corredera).

**Advertencias que el agente debe dar:** estante > 900 mm sin divisor; corredera más larga que la profundidad útil; hueco menor al mínimo de un electrodoméstico; puertas batientes > 600 mm de ancho; placard con < 580 mm de profundidad para colgar.

## 6. Proveedores y marcas relevantes en Argentina
- **Placas:** Faplac (Arauco) — 1830 × 2750 mm; Egger y Sadepan (en retail).
- **Herrajes:** Häfele Argentina (catálogo con stock AR), Grupo Euro, **Ducasse Industrial** (fabricante argentino), Blum (distribuidor oficial Bisagra OH S.A.), Hettich (vía REHAU).

## 7. Pendientes
1. ~~Valores exactos de la gola de melamina en L (ancho de las dos tiras)~~ — **resuelto**: hueco vertical de 62 mm y tira horizontal de 50 mm, confirmados por el autor (casos golden el 30/11 y tira de 50 mm el 05/12/2026).
2. Extraer de Häfele: guías ocultas (8.38), bolillas (8.43), Slido (9.x), bisagras (sección de bisagras) → datos del catálogo MCP.
3. Grupo Euro: OCR opcional.
