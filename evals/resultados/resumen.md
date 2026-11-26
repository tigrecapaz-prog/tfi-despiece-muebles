# Resumen de evaluacion (2026-11-26, modo todo, llm fake)

> Corrida **fake/offline**: las decisiones del agente salen de un guion de FakeLLM (sin red ni tokens). Valida el motor, el grafo, las tools y las metricas, no la calidad del modelo. La corrida real (`--llm real`) esta pendiente de la API key.

## Despiece (motor + optimizador)

- Casos: 17 (17 calculados sin error)
- Exactitud de piezas: 100.0 % (casos golden hechos a mano: 100.0 %)
- Exactitud de cantos: 100.0 %
- Placas usadas vs. cota por area: 43 vs. 40 (exceso 3, razon 1.07)
- Errores de tools: 0 de 34

- Piezas sobrantes (obtenidas que no estaban en el esperado): 0

| Caso | Piezas | Cantos | Placas / cota |
|---|---|---|---|
| G01_cocina_bajo_800_puertas | 100.0 % | 100.0 % | 2 / 2 |
| G02_cocina_bajo_600_cajones | 100.0 % | 100.0 % | 2 / 2 |
| G03_placard_corredizas_1800 | 100.0 % | 100.0 % | 3 / 3 |
| G04_placard_batiente_1200 | 100.0 % | 100.0 % | 3 / 3 |
| G05_vanitory_1200_gola | 100.0 % | 100.0 % | 2 / 2 |
| G06_bajo_1500_gola_dos_modulos | 100.0 % | 100.0 % | 3 / 2 |
| S01_bajo_300_una_puerta | 100.0 % | 100.0 % | 2 / 2 |
| S02_bajo_400_puerta_estante | 100.0 % | 100.0 % | 2 / 2 |
| S03_bajo_450_cajones_oculta | 100.0 % | 100.0 % | 2 / 2 |
| S04_bajo_500_dos_cajones | 100.0 % | 100.0 % | 2 / 2 |
| S05_bajo_700_gola | 100.0 % | 100.0 % | 2 / 2 |
| S06_bajo_900_dos_puertas | 100.0 % | 100.0 % | 2 / 2 |
| S07_bajo_1500_mixto_matrix | 100.0 % | 100.0 % | 3 / 3 |
| S08_placard_corredizas_2400_barral | 100.0 % | 100.0 % | 5 / 4 |
| S09_placard_batiente_1500_cajones | 100.0 % | 100.0 % | 3 / 3 |
| S10_vanitory_900_puertas | 100.0 % | 100.0 % | 2 / 2 |
| S11_placard_corredizas_900 | 100.0 % | 100.0 % | 3 / 2 |

## Conversaciones (agente)

- Conversaciones: 10
- Task success (llega al estado esperado con la espec esperada): 100.0 %
- Turnos promedio: 2.10
- Latencia p50 / p95: 16 ms / 22 ms (fuente: turno (bucle del agente), n=12)
- Tokens: 0 entrada / 0 salida en 0 llamadas al LLM
- Errores de tools: 1 de 37 llamadas (2.7 %); errores del LLM: 0

| Conversacion | Exito | Estado final | Interacciones |
|---|---|---|---|
| C01_bajo_aprobar | si | finalizado | 2 |
| C02_medidas_en_cm | si | finalizado | 2 |
| C03_modificar | si | finalizado | 3 |
| C04_rechazar | si | descartado | 2 |
| C05_placard_corredizas | si | finalizado | 2 |
| C06_placard_batiente | si | finalizado | 2 |
| C07_vanitory_gola | si | finalizado | 2 |
| C08_multiturno | si | finalizado | 3 |
| C09_error_de_tool_y_correccion | si | finalizado | 2 |
| C10_consulta_catalogo | si | conversando | 1 |

Costo estimado: n/a en corrida fake (no consume tokens).

Los casos golden (G*) estan `pendiente_confirmacion`: ver `docs/evaluacion/casos-golden-para-confirmar.md`.
