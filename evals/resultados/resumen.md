# Resumen de evaluacion (2026-12-02, modo todo, llm real)

Corrida real con `gemini`.

## Despiece (motor + optimizador)

- Casos: 17 (17 calculados sin error)

**Casos golden (calculados a mano, confirmados por el autor): 6** (cifra titular)

- Exactitud de piezas: 100.0 %
- Exactitud de cantos: 100.0 %
- Placas usadas vs. cota por area: 15 vs. 14 (exceso 1, razon 1.07)

**Casos de regresión (derivados del motor): 11**. El esperado salio del mismo motor: miden que el despiece no cambie sin querer, no su exactitud.

- Exactitud de piezas: 100.0 %
- Exactitud de cantos: 100.0 %
- Placas usadas vs. cota por area: 28 vs. 26 (exceso 2, razon 1.08)

- Total placas usadas vs. cota por area: 43 vs. 40 (exceso 3, razon 1.07)
- Errores de tools: 0 de 34

- Piezas sobrantes (obtenidas que no estaban en el esperado): 0

| Caso | Tipo | Piezas | Cantos | Placas / cota |
|---|---|---|---|---|
| G01_cocina_bajo_800_puertas | golden | 100.0 % | 100.0 % | 2 / 2 |
| G02_cocina_bajo_600_cajones | golden | 100.0 % | 100.0 % | 2 / 2 |
| G03_placard_corredizas_1800 | golden | 100.0 % | 100.0 % | 3 / 3 |
| G04_placard_batiente_1200 | golden | 100.0 % | 100.0 % | 3 / 3 |
| G05_vanitory_1200_gola | golden | 100.0 % | 100.0 % | 2 / 2 |
| G06_bajo_1500_gola_dos_modulos | golden | 100.0 % | 100.0 % | 3 / 2 |
| S01_bajo_300_una_puerta | regresión | 100.0 % | 100.0 % | 2 / 2 |
| S02_bajo_400_puerta_estante | regresión | 100.0 % | 100.0 % | 2 / 2 |
| S03_bajo_450_cajones_oculta | regresión | 100.0 % | 100.0 % | 2 / 2 |
| S04_bajo_500_dos_cajones | regresión | 100.0 % | 100.0 % | 2 / 2 |
| S05_bajo_700_gola | regresión | 100.0 % | 100.0 % | 2 / 2 |
| S06_bajo_900_dos_puertas | regresión | 100.0 % | 100.0 % | 2 / 2 |
| S07_bajo_1500_mixto_matrix | regresión | 100.0 % | 100.0 % | 3 / 3 |
| S08_placard_corredizas_2400_barral | regresión | 100.0 % | 100.0 % | 5 / 4 |
| S09_placard_batiente_1500_cajones | regresión | 100.0 % | 100.0 % | 3 / 3 |
| S10_vanitory_900_puertas | regresión | 100.0 % | 100.0 % | 2 / 2 |
| S11_placard_corredizas_900 | regresión | 100.0 % | 100.0 % | 3 / 2 |

## Conversaciones (agente)

- Conversaciones: 10
- Task success (llega al estado esperado con la espec esperada): 80.0 %
- Turnos promedio: 6.30
- Latencia p50 / p95: 1399 ms / 1978 ms (fuente: llm_called, n=99)
- Tokens: 1013835 entrada / 10315 salida en 99 llamadas al LLM
- Errores de tools: 3 de 54 llamadas (5.6 %); errores del LLM: 0

| Conversacion | Exito | Estado final | Interacciones |
|---|---|---|---|
| C01_bajo_aprobar | si | finalizado | 4 |
| C02_medidas_en_cm | si | finalizado | 4 |
| C03_modificar | si | finalizado | 8 |
| C04_rechazar | si | descartado | 6 |
| C05_placard_corredizas | si | finalizado | 7 |
| C06_placard_batiente | NO | conversando | 11 |
| C07_vanitory_gola | si | finalizado | 5 |
| C08_multiturno | si | finalizado | 6 |
| C09_error_de_tool_y_correccion | NO | conversando | 11 |
| C10_consulta_catalogo | si | conversando | 1 |

Costo estimado: n/d. Defini PRECIO_INPUT_USD_MTOK y PRECIO_OUTPUT_USD_MTOK (USD por millon de tokens) para calcularlo.

Los casos golden (G*) fueron confirmados por el autor (2026-11-30): ver `docs/evaluacion/casos-golden-para-confirmar.md`.
