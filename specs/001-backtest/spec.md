# SPEC-001 — Validación y cierre del backtest

| Campo | Valor |
|---|---|
| Proyecto | modelo_control — proyecto Python y repositorio Git independientes |
| Fase | 1 — Backtest de referencia sin agente |
| Versión | 0.2 |
| Fecha | 2026-12-18 |
| Estado | Actualizada para el repositorio independiente; pendiente de contraste con el código y aprobación |
| Instrucciones de trabajo | [AGENTS.md](../../AGENTS.md) |

## 1. Finalidad

Disponer de un backtest correcto, causal, reproducible y trazable del framework FOREX de control predictivo adaptativo y robusto, que permita comparar el controlador nominal y el robusto utilizando las mismas condiciones experimentales.

Esta referencia permitirá valorar en una segunda fase el efecto de un agente que seleccione el radio de incertidumbre. No confundir la corrección del simulador con la mejora de una estrategia, ni la rentabilidad observada con una garantía de rentabilidad futura.

### Incluido

- Datos históricos y generación/consumo de Range Bars.
- Predicciones probabilísticas de caminos, horizontes variables y ciclos solapados.
- Flujo de control nominal y robusto, MILP y radio heurístico causal.
- Órdenes diferidas, estado de mercado simulado, operaciones, posiciones y contabilidad.
- Métricas económicas y de estabilidad, escenarios deterministas, estrés y validación fuera de muestra.
- Configuración, trazabilidad y reproducibilidad.

### Excluido

- Agente adaptativo de radio, aprendizaje por refuerzo, nueva formulación DRO o cambios en la estrategia.
- Rediseño de objetivo/restricciones, penalizaciones por cambios de órdenes o modificaciones del predictor.
- Optimización de velocidad del solver no justificada por esta validación.
- Ejecución de operaciones reales.

## 2. Modelo conceptual y contratos por confirmar

### 2.1 Contexto del repositorio y estructura de trabajo

El repositorio independiente es `fjdimar69/modelo_control`. Según la reorganización comunicada por el usuario y la última inspección disponible, la estructura de trabajo incluye:

- `src/`: módulos del framework (`back_test`, `common`, `drawing`, `lp_model`, `market`, `mcpa`, `predict_ia`, `rangebars`, `tree`).
- `main_forex.py` y `recortar_csv.py`: scripts en la raíz; determinar su función real y mantener su ubicación hasta aprobar un cambio.
- `tests/`: pruebas automatizadas independientes del código fuente.
- `experiments/`: configuraciones, scripts y resultados de experimentación.
- `data/`: datos locales, no incorporar históricos al repositorio.
- `env311/`: entorno virtual local; verificar versión real del intérprete y dependencias, sin versionar el entorno.
- `specs/`, `docs/` y `.agents/skills/`: especificaciones, documentación y skills (cuando existan).

La auditoría debe verificar la raíz real de Git, las rutas de importación tras el traslado a `src/`, el directorio de trabajo, la configuración de ejecución, la selección del intérprete y el descubrimiento de tests. No asumir que `main_forex.py` importa correctamente los módulos de `src/`. Si hay problemas de reorganización, aislarlos de defectos funcionales y proponer una solución para aprobación; no alterar el modelo matemático ni mover archivos por defecto.

### 2.2 Flujo y contratos

Flujo lógico, no afirmación de la implementación actual:

```text
Datos de mercado → Range Bars → Predictor / ciclos
                                    ↓
                        Probabilidades + horizonte
                                    ↓
    Estado simulado → Controlador nominal/robusto ← Radio causal
                                    ↓
                                Solver MILP
                                    ↓
                          Decisiones ejecutables
                                    ↓
                      Órdenes / Market simulado
                                    ↓
             Posiciones, contabilidad y evaluación
                                    ↓
                 Maduración de predicciones y errores
                                    ↓
                      Actualización causal del radio
```

En la auditoría identificar las clases y contratos reales (incluyendo, si existen, Market, ControladorRobusto, TripsSolver y CalculadorRadioCausal), las interfaces y el orden exacto de eventos. El esquema permite realimentación; no presupone que una sola decisión deba ejecutarse en cada ciclo ni fija qué planes previos se conservan.

El radio nominal se entiende como ausencia de ambigüedad distribucional. Si el DRO existente usa una bola L1, su forma conceptual es U(p,r) = {q en el simplex: ||q-p||₁ ≤ r}; el máximo geométrico de distancia L1 entre distribuciones es 2, sin que eso determine el límite operativo del proyecto. Confirmar la métrica, restricciones, escalas y formulación real. Brier puede ser una señal heurística de error, pero no una estimación directa certificada de distancia L1.

## 3. Requisitos funcionales y criterios de aceptación

Cada ID deberá vincularse a una prueba, evidencia o incidencia documentada. Los cálculos de referencia deben ser independientes de la función que se prueba.

| ID | Requisito | Criterio observable de aceptación |
|---|---|---|
| BT-01 | Entrada histórica y reloj | Orden temporal, zona horaria, unidades y reglas de datos repetidos/faltantes documentados; entradas inválidas detectadas según contrato. |
| BT-02 | Range Bars | Casos sintéticos reproducen barras y tiempos esperados según algoritmo aprobado, incluidos saltos y eventos con múltiples barras si proceden. Ninguna barra se usa antes de estar disponible. |
| BT-03 | Causalidad | Dos ejecuciones con prefijo de datos idéntico y futuros distintos producen iguales decisiones de control en el prefijo, sujeto a semillas y desempate fijados. Los resultados futuros no alteran estados causales pasados. |
| BT-04 | Ciclos de predicción | Cada ciclo es identificable, con origen, horizonte, probabilidades, estado y maduración. Solapamientos y horizontes variables se resuelven sin pérdida, doble contabilización ni uso anticipado de resultados. |
| BT-05 | Probabilidades | Conforme al contrato, vectores válidos finitos, no negativos y normalizados dentro de tolerancia explícita. Orden de caminos consistente entre predictor, controlador y evaluación. Entradas inválidas se señalan. |
| BT-06 | Radio heurístico | Verificar fórmula, Brier por horizonte, ventana, límites, inicialización y maduración real. Solo se actualiza con observaciones disponibles; probar arranque sin historial, saturación y ciclos incompletos. No incorporar aprendizaje. |
| BT-07 | MILP nominal | Problemas pequeños enumerables reproducen objetivo y factibilidad esperados; comprobar lotes, signos, unidades, restricciones y estado del solver. Distinguir soluciones alternativas. |
| BT-08 | MILP robusto | Resolver microcasos con distribución adversaria calculable o referencia independiente; comprobar pertenencia al conjunto de incertidumbre, función objetivo y restricciones. Si r=0 representa la formulación nominal y discrepan solo por ambigüedad, ambos valores coinciden dentro de tolerancia; decisiones pueden diferir por óptimos alternativos. |
| BT-09 | Aplicación del control | Las decisiones de cada reoptimización se convierten en operaciones según el contrato vigente. Plan futuro y ejecución efectiva se distinguen; no se contabiliza un plan como una ejecución. |
| BT-10 | Órdenes diferidas | Verificar alta, disparo, modificación, cancelación, expiración y ejecución según estados soportados; nunca ejecutar antes de crear/activar ni ejecutar dos veces una orden. Documentar precedencia ante eventos simultáneos o gaps. |
| BT-11 | Posiciones y contabilidad | Caso manual de apertura, mantenimiento, cierre y, si se soporta, cierre parcial/reversión; reconciliar volúmenes, P&L realizado/no realizado, costes y estado final conforme al contrato. |
| BT-12 | Fin de histórico y errores | Tratar explícitamente ciclos inmaduros, órdenes abiertas, posiciones, datos faltantes, infeasibilidad y fallos del solver. No usar información ficticia ni presentar resultados parciales como completos. |
| BT-13 | Comparación experimental | Nominal y robusto usan copias independientes del estado de simulación, los mismos datos, condiciones iniciales, predictor exógeno cuando corresponda, costes y ejecución. Registrar diferencias de configuración intencionales; no forzar igualdad de estados posteriores. |
| BT-14 | Sensibilidad de decisiones | Congelar un estado completo; resolver con probabilidades nominales y perturbadas válidas. Medir invariancia, cambios de lotes, sentido de órdenes y valor objetivo. Separar óptimos alternativos de cambios efectivos de optimalidad cuando sea determinable. |
| BT-15 | Estabilidad temporal | Registrar cambios, cancelaciones y lotes entre reoptimizaciones, distinguiendo eventos exógenos y cambios de objetivos del controlador. Definir denominadores y correspondencia de órdenes. |
| BT-16 | Métricas | Resultado neto, EQd según su definición, drawdown, costes, órdenes, lotes y métricas probabilísticas trazables a eventos. Verificar con casos manuales y definir unidades, agregación y tratamiento de faltantes. |
| BT-17 | Reproducibilidad | Mismos datos, código, configuración y semillas reproducen las métricas dentro de tolerancias justificadas; si los óptimos alternativos afectan órdenes, caracterizar el efecto y documentar el desempate existente. |
| BT-18 | Validación fuera de muestra | Separación cronológica de ajuste/calibración/validación. No usar observaciones posteriores, ni etiquetas con horizontes que crucen fronteras de ajuste, para decidir parámetros. Medir dependencia por ciclos solapados; no aplicar inferencia IID sin justificarla. |

Los criterios no exigen que el robusto supere al nominal. Exigen que la comparación sea correcta. Si una capacidad no existe o no forma parte del modelo previsto (p. ej. expiración o cierre parcial), identificarla como no aplicable con justificación y aprobación; no añadir funcionalidad por defecto.

## 4. Plan mínimo de escenarios de prueba

| ID | Escenario | Comprobación principal | Requisitos |
|---|---|---|---|
| E-01 | Secuencias sintéticas ascendentes, descendentes, alternantes y con salto | Formación temporal de barras y semántica de precios | BT-01–03 |
| E-02 | Caminos simples de probabilidades conocidas; extremos y entradas inválidas | Normalización, mapeo y respuesta del controlador | BT-05, 07–08 |
| E-03 | Múltiples predicciones solapadas, con horizontes diferentes y maduración fuera de orden si es posible | Identidad, causalidad, Brier y actualización del radio | BT-03–06 |
| E-04 | MILP pequeño con soluciones enumeradas; caso nominal y robusto, radio cero, radios positivos | Factibilidad, valor óptimo, peor distribución y óptimos alternativos | BT-07–08 |
| E-05 | Orden diferida alcanzada/no alcanzada, modificación/cancelación y eventos simultáneos | Cronología y ejecución única conforme a reglas | BT-09–10 |
| E-06 | Operaciones y costes con balance manual esperado | Conciliación de posiciones, P&L y equity | BT-11, 16 |
| E-07 | Final abrupto, datos faltantes, probabilidades inválidas, solver infeasible/error | Estado final y manejo explícito de fallos | BT-01, 05, 12 |
| E-08 | Estado congelado y perturbaciones de probabilidad con norma L1 controlada (si procede) | Sensibilidad de operaciones raíz y objetivos | BT-14 |
| E-09 | Mismo periodo histórico: nominal, radios fijos y heurística | Comparación aislada, coste, estabilidad y riesgo | BT-13, 15–17 |
| E-10 | Bloques históricos con regímenes distintos, costes normales y estresados y, si existen datos, gaps/spread | Robustez fuera de muestra y dependencia del modelo de ejecución | BT-13, 15–18 |

### 4.1 Protocolo inicial de sensibilidad (E-08)

1. Seleccionar estados representativos sin utilizar los resultados de esta prueba como criterio de selección retrospectivo.
2. Congelar estado de mercado, posiciones, órdenes, horizonte, caminos, restricciones, costes y parámetros.
3. Resolver con p original y guardar solución, objetivo y estado del solver.
4. Generar perturbaciones q válidas del simplex, por ejemplo trasvases de masa entre pares de caminos y muestras con semilla fija. Registrar la distancia L1 **real**, no solo la solicitada.
5. Probar, si son factibles, niveles propuestos de distancia 0,001; 0,005; 0,01; 0,02 y 0,05. Son parámetros de ensayo, no umbrales científicamente calibrados.
6. Repetir para nominal y robusto; para aislar sensibilidad a p, congelar el radio en cada serie. Si se estudia también la actualización del radio, etiquetar esa prueba aparte.
7. Comparar las operaciones raíz/ejecutables usando una representación consistente. Evaluar las alternativas óptimas cuando resulte posible, sin cambiar el contrato de desempate.
8. No aplicar estas resoluciones contrafactuales sobre Market. Registrar el menor cambio encontrado como cota superior empírica de perturbación necesaria para inducir un cambio, nunca como certificado de invariancia.

### 4.2 Protocolo comparativo de referencia (E-09/E-10)

- Configuración N: controlador nominal.
- Configuración R-F: controlador robusto con radios fijos; como candidatos iniciales, si la semántica y límites existentes lo admiten: 0,10 y 0,30.
- Configuración R-H: controlador robusto con el radio heurístico causal actual.
- Usar las mismas series y costes y mantener estado independiente por configuración. Fijar semillas, criterios de simulación y período de evaluación.
- Registrar rangos de parámetros y algoritmos empleados antes de usar la evaluación fuera de muestra. Ajustar cualquier parámetro únicamente en los bloques permitidos para ello.
- Ejecutar al menos un escenario simple conocido, un periodo histórico de comparación y un escenario de estrés identificable; los intervalos y tamaños definitivos se acordarán tras conocer los datos.
- La futura configuración R-A (agente) queda reservada a SPEC de fase 2.

## 5. Métricas y trazabilidad

Conservar las métricas existentes verificables y añadir solo diagnósticos autorizados cuando sean necesarios.

| Métrica | Definición operativa inicial |
|---|---|
| P&L neto / equity final | Según contabilidad aprobada; costes desglosados, sin doble descuento. |
| Drawdown | Caída desde máximo previo de equity; indicar unidad, denominador y método si se publica en porcentaje. |
| EQd nominal / robusta | Registrar la definición matemática real del proyecto, horizonte y unidades; distinguir objetivo ex ante de resultado realizado ex post. |
| Cambios de órdenes | Modificaciones y cancelaciones por ciclo o por órdenes elegibles; documentar denominador y excluir expiraciones/ejecuciones automáticas si no son decisiones. |
| Variación de lotes | Distancia absoluta entre vectores comparables de órdenes; declarar correspondencia, aperturas/cierres y unidades. |
| Invariancia | Fracción de perturbaciones en las que la decisión raíz permanece igual dentro de tolerancia operativa aprobada. |
| Brier/calibración | Definición exacta del evento o camino evaluado, horizonte, número de ciclos maduros, ventana y normalización (si existe). |
| Radio | Usado por ciclo/horizonte, valor previo, fuente, saturaciones y eventos que motivaron actualización. |
| Solver | Estado, objetivo, factibilidad, gap si está disponible y tratamiento de soluciones alternativas. |

Para cada ejecución guardar un identificador de experimento, commit o estado de código (incluido diff si no está limpio), versión de dependencias/solver, datos y su identificador, configuración efectiva, semillas, período, logs relevantes, métricas y resultado de pruebas. No volcar datos sensibles.

Para incertidumbre estadística emplear agregación o remuestreo por bloques temporales adecuados si se requiere inferencia; documentar supuestos y tamaño de bloque. No sumar resultados solapados como si fueran operaciones independientes.

## 6. Auditoría inicial — solo lectura, sin modificaciones de archivos

Codex debe presentar:

1. Mapa de archivos y componentes reales, dependencias externas y comandos de ejecución. Comprobar el estado de Git, la reorganización bajo `src/`, imports y configuración de ejecución; identificar fallos de migración por separado.
2. Flujo desde los datos hasta el reporte, identificando contratos, orden de eventos y estado mutable.
3. Inventario de tests y experimentos disponibles, con estado de ejecución. Ejecutar únicamente comprobaciones locales seguras que no alteren archivos del proyecto, no generen resultados persistentes ni accedan a cuentas reales; si requieren cambios, dependencias o datos ausentes, registrar el bloqueo.
4. Matriz BT-01…BT-18: cubierto, no cubierto, discrepancia, pendiente de evidencia o no aplicable propuesto.
5. Hallazgos priorizados por severidad y evidencia, diferenciando error demostrado, riesgo, duda de contrato y mejora opcional.
6. Plan incremental de correcciones y pruebas (archivos, requisitos, reproducción, solución y criterios), sin cambiar archivos hasta aprobación. Entregar el informe en la conversación, con referencias a archivos y líneas; no crear documentos en el repositorio, ni hacer commits ni push durante la auditoría.

## 7. Decisiones y datos pendientes de confirmar con el repositorio

- Ubicación efectiva de código, punto(s) de entrada, rutas de importación y ejecución, dependencias externas, versiones y entorno Python local.
- Especificación matemática real de EQd, restricciones, granularidad de lotes y tratamiento de óptimos múltiples.
- Fuente histórica (ticks, barras u otras), definición de Range Bars y resolución de orden de eventos cuando no pueda reconstruirse.
- Cronología exacta de ciclos y maduración por horizonte; fórmula de Brier, ventana y radio vigente, límites y ausencia de observaciones.
- Reglas de órdenes, precios bid/ask, spread/comisiones/slippage/swap si son aplicables, y tratamiento de órdenes/posiciones al finalizar.
- Tolerancias numéricas, datos sintéticos, datos históricos disponibles y criterios de riesgo operativo que ya existan.

No inventar estas decisiones. Si el código no las resuelve de forma inequívoca o existe una discrepancia con el diseño, consultar al usuario.

## 8. Condición de cierre de fase 1

La referencia queda lista cuando:

- Todos los requisitos aplicables BT-01…BT-18 están respaldados por pruebas o evidencia verificable, con excepciones justificadas y aprobadas.
- Los escenarios aplicables E-01…E-10 se han ejecutado y se han registrado sus resultados; los parámetros definitivos y las tolerancias constan en la evidencia.
- No quedan defectos críticos conocidos de causalidad, contabilidad, ejecución o integración del solver sin resolver.
- La comparación nominal/robusta y los análisis de estabilidad son reproducibles y sus limitaciones quedan documentadas.
- Las condiciones, datos, configuración y versión de código de la referencia están identificadas; se propone un commit/tag de Git para autorización expresa del usuario.
- No se ha incorporado el agente de radio ni se ha alterado la estrategia sin aprobación.

Un resultado económico desfavorable es un resultado válido de un backtest correcto. No condicionar el cierre a obtener rentabilidad positiva o a que el robusto gane al nominal.
