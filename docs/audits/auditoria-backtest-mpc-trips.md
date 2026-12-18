# Informe de auditoría de `BackTest` — SPEC BTM

## 1. Resumen ejecutivo

La clase auditada está en [src/back_test/backtest.py](../../src/back_test/backtest.py#L14), no en el `src/back_test/back_test.py` que menciona el borrador [specs/001-backtest/backtest-mpc-trips.md](../../specs/001-backtest/backtest-mpc-trips.md#L45).

La discrepancia principal es funcional: el `ControladorMPC` que usa `BackTest` resuelve con `DifferencesSolver`; no construye TRIPS ni llama a `TripsSolver`. Este último pertenece a otro flujo. Por tanto, las pruebas existentes de `TripsSolver` no validan la integración descrita por BTM-05 y BTM-14.

Los tests de `BackTest` están en estado rojo: los dos casos ejecutables de [tests/backtest_test.py](../../tests/backtest_test.py#L367) terminan antes de construir el controlador, al llamar a un método inexistente; el test [tests/test_lazo_abierto.py](../../tests/test_lazo_abierto.py#L22) ejecuta la simulación, pero falla al afirmar que una serie solicitada con `n=20` tiene 15 velas. No hay un test unitario aislado de `BackTest`.

No se modificó ningún archivo. El estado de Git conserva los cambios preexistentes: [specs/001-backtest/spec.md](../../specs/001-backtest/spec.md) modificado y [specs/001-backtest/backtest-mpc-trips.md](../../specs/001-backtest/backtest-mpc-trips.md) sin seguimiento.

## 2. Implementación y dependencias

### API y responsabilidades de `BackTest`

El constructor de [BackTest](../../src/back_test/backtest.py#L27) recibe una `SerieVelasBase`, un `ControladorMPC`, `n_historico` y `debug`. No valida esos parámetros. Durante `ejecutar()` obtiene el horizonte accediendo directamente al atributo privado `controlador._n_horizonte` ([línea 56](../../src/back_test/backtest.py#L56)).

Dependencias directas:

- [SerieVelasBase](../../src/back_test/serie_velas_base.py#L8): aporta la lista completa de velas. Hay series sintéticas, entre ellas [SerieVelasSimple](../../src/back_test/serie_velas_simple.py) y [SerieVelasAleatoria](../../src/back_test/serie_velas_aleatoria.py).
- [ControladorMPC](../../src/mcpa/controlador.py#L19): invoca el predictor, calcula trayectorias, crea y resuelve el modelo, aplica decisiones de raíz y registra estados.
- [EstadoControlador](../../src/mcpa/estado.py): transporta precios, posiciones y magnitudes del ciclo.
- [EquityDrawing](../../src/drawing/equity_drawing.py#L26) y [BacktestAnalyzer](../../src/back_test/backtest_analysis.py#L73): producen visualización y métricas al final. `BackTest` imprime esas métricas, pero no las devuelve; devuelve la lista de estados.

La interfaz [PredictorBase](../../src/predict_ia/predictor_base.py#L8) requiere `predecir(historial, precio_actual, n_horizonte)`. El predictor se inyecta en el controlador, no en `BackTest`.

## 3. Secuencia de ejecución

1. `BackTest.ejecutar()` recupera todas las velas y calcula el intervalo de índices: empieza en `n_historico` y termina en `len(velas) - horizonte` (límite exclusivo) ([backtest.py:53–62](../../src/back_test/backtest.py#L53)).
2. En cada índice prepara el histórico `velas[i-n_historico:i]`, toma el **cierre de la vela anterior** como precio actual y el timestamp de la vela `i` ([líneas 68–86](../../src/back_test/backtest.py#L68)). No comprueba que ese cierre coincida con la apertura de la vela actual ni valida el orden/continuidad temporal.
3. Llama a `ControladorMPC.ejecutar`. El controlador calcula magnitudes de `Market`, consulta el predictor y calcula las trayectorias ([controlador.py:128–207](../../src/mcpa/controlador.py#L128)).
4. El controlador obtiene datos futuros de `self._candles` para una gráfica ([línea 219](../../src/mcpa/controlador.py#L219)); prepara `DifferencesSolver`, carga precios y posiciones, y resuelve ([líneas 229–260](../../src/mcpa/controlador.py#L229)). Si el resultado no es factible, devuelve `None`; en caso contrario aplica las decisiones de instante cero y registra el estado.
5. Tras el bucle, `BackTest` dibuja la evolución, imprime el informe, analiza posiciones abiertas/cerradas y devuelve `controlador.estados` ([backtest.py:130–160](../../src/back_test/backtest.py#L130)).

**No aparece TRIPS en esta secuencia.** La clase [TripsSolver](../../src/lp_model/trips_solver.py#L61) resuelve un árbol y entrega resultados por nodo, pero no es invocada por el `ControladorMPC` anterior ni por `BackTest`.

## 4. Tests existentes y ejecución

No hay un test aislado que sustituya/mockee al controlador y verifique únicamente la orquestación de `BackTest`. Los tests llamados “unitarios” en `backtest_test.py` construyen el controlador y el solver reales; son intentos de integración. Además, el nombre del archivo `backtest_test.py` no coincide con el patrón habitual `test*.py` de `unittest`, por lo que requiere selección explícita.

| Test y categoría | Entrada y comprobaciones | Resultado / cobertura |
|---|---|---|
| `BackTestTests.test_tres_instantes_fallo_acierto_maximizar_acierto` en [tests/backtest_test.py:367](../../tests/backtest_test.py#L367) — integración pretendida | Serie sintética de 12 movimientos, horizonte 5, histórico 10 y tres predicciones controladas. Pretende comprobar 3 estados en los instantes 10–12 y magnitudes de equity no nulas. | **Error antes de ejecutar `BackTest`:** `TrayectoriaFallo.desde_lots_max` no existe ([helper, línea 35](../../tests/backtest_test.py#L35); clase [TrayectoriaFallo](../../src/mcpa/trayectoria_fallo.py#L9)). |
| `BackTestTests.test_diez_instantes_acierto_fallo_alternado_maximizar_acierto` en [tests/backtest_test.py:456](../../tests/backtest_test.py#L456) — integración pretendida | Serie de 24 movimientos, 10 predicciones ascendentes, histórico 10 e intento de 10 ciclos. Pretende comprobar cantidad, índices y campos de equity. | **Mismo error previo** al construir la trayectoria; ninguna aserción del backtest se alcanza. |
| `TestLazoAbierto.test_siempre_acierto` en [tests/test_lazo_abierto.py:22](../../tests/test_lazo_abierto.py#L22) — integración | Serie aleatoria con `n=20`, predictor `PredictorWitcher` configurado para leer las velas futuras, controlador real y cinco ciclos esperados. Afirma longitud 15, número de estados 5 e índices 10–14. | La ejecución llega al final del backtest, pero falla en la primera aserción: longitud real 20, esperada 15 ([línea 81](../../tests/test_lazo_abierto.py#L81)). Las aserciones siguientes no se ejecutan. El predictor usa deliberadamente datos futuros ([predictor_witcher.py](../../src/predict_ia/predictor_witcher.py#L9)); no demuestra causalidad. |
| `TestControladorAciertoFallo.test_falla_en_k1_reoptimiza` en [tests/controlador_acierto_fallo/test_controlador_acierto_fallo.py:60](../../tests/controlador_acierto_fallo/test_controlador_acierto_fallo.py#L60) — dependencia | Serie aleatoria de 20 velas; invoca manualmente el controlador en dos instantes. Comprueba resultados no nulos y dos llamadas al predictor. | **Pasó.** No ejercita `BackTest`; las llamadas gráficas están parcheadas. |
| `TestDifferencesSolver.test_sube_baja_sube_baja_sube` en [tests/solver_test.py:93](../../tests/solver_test.py#L93) — dependencia | Problema de cinco pasos con precios sintéticos. Comprueba solo que `solve()` no devuelva `None`, y dibuja el resultado. | **Pasó.** No verifica la integración de `BackTest` ni una solución de referencia. |
| `TestTripsSolver.test_3_instantes_libre_max_total_equity` en [tests/test_trips_solver.py:451](../../tests/test_trips_solver.py#L451) — dependencia de la ruta propuesta | Árbol TRIPS de 3 instantes, mercado vacío; verifica estructura y ecuaciones de magnitudes, además de gráficos. | **Pasó**, pero no llama a `BackTest` ni al controlador MPC usado por este. |
| `TestTripsSolver.test_3_instantes_maximizar_c0_c1_con_restriccion_c3` en [tests/test_trips_solver.py:625](../../tests/test_trips_solver.py#L625) — dependencia de la ruta propuesta | TRIPS de 3 instantes; verifica objetivo C0+C1 y pisos de EQd. | **Pasó**, pero el test asigna el valor de C3 también a `eqd_c2`, por lo que comprueba dos veces C3 y no valida C2 ([línea 661 aprox.](../../tests/test_trips_solver.py#L625)). |
| `TestTripsSolver.test_3_instantes_probabilidades_sesgadas` en [tests/test_trips_solver.py:676](../../tests/test_trips_solver.py#L676) — dependencia de la ruta propuesta | Probabilidades `{C0:.5,C1:.2,C2:.2,C3:.1}` y `umbral_perdidas=2.0`; pretende contrastar el objetivo ponderado. | **Error:** `TripsSolver.solve()` reporta estado 2 (sin solución). El test no llega a comprobar el objetivo. La documentación de la estrategia describe umbral positivo como `EQd >= -umbral`, pero la implementación añade `EQd >= umbral` ([estrategias:92–96 y 142](../../src/lp_model/solver_trips_estrategias.py#L92)). Es un problema de esa dependencia, no de `BackTest`. |

En [tests/backtest_test.py](../../tests/backtest_test.py), varios métodos `kk...` no son descubribles por `unittest`; algunos solo simulan y no tienen aserciones. No deben contabilizarse como cobertura ejecutada.

Las pruebas [tests/test_backtest_robusto.py](../../tests/test_backtest_robusto.py#L32) y [tests/test_controlador_robusto.py](../../tests/test_controlador_robusto.py#L27) pertenecen a `BackTestRobusto`/`ControladorRobusto`, que son otras clases. Tampoco demuestran el comportamiento de esta `BackTest`.

Los experimentos [experiments/experiments_trips_solver.py](../../experiments/experiments_trips_solver.py#L64) y [experiments/new_experiments_trips_solver.py](../../experiments/new_experiments_trips_solver.py#L86) ejecutan experimentos de `TripsSolver`, no el flujo de `BackTest`; no se ejecutaron. Las pruebas de árbol en [tests/test_arbol.py](../../tests/test_arbol.py#L73) y [tests/test_generadores_arbol.py](../../tests/test_generadores_arbol.py#L34) son reutilizables para la ruta TRIPS propuesta, pero no cubren la implementación actual de `BackTest`.

### Comandos ejecutados

Con `env311` (Python 3.11.2), `PYTHONPATH=src`, `-B` y Matplotlib `Agg`:

- `unittest discover -s tests -p backtest_test.py -v`: **2 errores**, ambos por `desde_lots_max`.
- `unittest discover -s tests -p test_lazo_abierto.py -v`: **1 fallo**, `20 != 15`.
- `unittest discover -s tests -p solver_test.py -v`: **1 pasado**.
- `unittest discover -s tests\controlador_acierto_fallo -p test_controlador_acierto_fallo.py -v`: **1 pasado**.
- `unittest discover -s tests -p test_trips_solver.py -v`, con `SHOW_PLOTS=0`: **2 pasados, 1 error**.

Sin `PYTHONPATH=src`, la colección del test de lazo abierto falla con `ModuleNotFoundError: No module named 'back_test'`. También falló `import main_forex` desde la raíz con ese mismo error. No hay configuración de empaquetado/imports detectada que incorpore `src` automáticamente. Los comandos no escribieron archivos del proyecto; el estado de Git final coincide con el inicial.

## 5. Matriz BTM-01…BTM-15

“Parcial” significa que existe ejecución o intención de prueba, pero las aserciones no establecen el criterio completo. La relación BT se toma de la matriz de [backtest-mpc-trips.md:66–80](../../specs/001-backtest/backtest-mpc-trips.md#L66).

| BTM | Cobertura actual | Evidencia y relación con BT |
|---|---|---|
| BTM-01 | **Parcial, fallida** | Intentos de construcción en [backtest_test.py](../../tests/backtest_test.py#L367) no llegan al controlador; el test de lazo sí lo construye, pero falla. Relación BT-01/05/17. |
| BTM-02 | **Ausente** | No hay test que registre y contraste las entradas/salidas del predictor por instante. El predictor oráculo del test de lazo no es válido para verificar disponibilidad temporal. BT-03–05. |
| BTM-03 | **Ausente** | No se comparan dos predictores compatibles usando el mismo `BackTest`. BT-04/05/13. |
| BTM-04 | **Parcial, fallida** | El test de lazo corre ciclos, pero falla antes de comprobar estados e índices; los tests controlados no alcanzan la ejecución. BT-01–04/09. |
| BTM-05 | **Ausente; discrepancia de arquitectura** | `ControladorMPC` llama a `DifferencesSolver`, no a TRIPS/`TripsSolver`. BT-07/09. |
| BTM-06 | **Ausente** | No hay test de BackTest que fuerce infeasibilidad/error y compruebe que Market no cambie. BT-07/12. |
| BTM-07 | **Ausente** | No se comparan dos futuros con prefijo común. El test “siempre acierto” usa datos futuros en el predictor. BT-03. |
| BTM-08 | **Ausente / contrato por decidir** | El controlador vuelve a predecir en cada paso con horizonte fijo; no hay registro de ciclos con identidad, maduración u horizonte variable. BT-04/09. |
| BTM-09 | **Parcial** | El controlador aplica decisiones de raíz; las pruebas no verifican decisiones/operaciones con referencia independiente. BT-09/10. |
| BTM-10 | **No soportado en el flujo actual; no aplicabilidad por aprobar** | El flujo actual aplica acciones de k=0, no mantiene órdenes diferidas. BT-10. |
| BTM-11 | **Ausente** | No existe caso manual de posiciones, cierres parciales, costes y reconciliación contable del `BackTest`. BT-11/16. |
| BTM-12 | **Ausente** | No hay pruebas de histórico vacío/corto, ciclos pendientes ni finalización. El bucle omite los últimos `horizonte` índices por diseño. BT-12. |
| BTM-13 | **Ausente** | No se repite una corrida para detectar estado compartido; el controlador conserva Market y estados y `BackTest` no reinicia ese estado. BT-13/17. |
| BTM-14 | **Ausente** | No existe integración `BackTest` + `ControladorMPC` + TRIPS + `TripsSolver`; el flujo actual usa otro solver. BT-03–05/07/09–12/16–17. |
| BTM-15 | **Ausente** | No hay backtest histórico reproducible con datos/configuración identificados; los tests relevantes usan series sintéticas. BT-13/16–18. |

## 6. Hallazgos y riesgos priorizados

### P0 — Resolver antes de ampliar pruebas

1. **Definir qué implementación valida BTM.** La especificación dice `ControladorMPC` + TRIPS + `TripsSolver`; el código usa `DifferencesSolver`. No es una diferencia documental menor: cambia qué pruebas y contratos son pertinentes. No se debe cambiar el solver ni la formulación como parte de esta auditoría.

### P1 — Bloqueos demostrados

2. **Fixtures de `backtest_test.py` no construyen el controlador.** La trayectoria usa `TrayectoriaFallo.desde_lots_max`, inexistente; además `_build_backtest` pasa `calculador_trayectoria=`, mientras el constructor de [ControladorMPC](../../src/mcpa/controlador.py#L60) requiere `calculador_trayectoria_acierto` y `calculador_trayectoria_fallo`. Los dos tests activos fallan antes de probar `BackTest`.

3. **`test_siempre_acierto` tiene una expectativa incompatible con la entrada.** Pide `n=20` a [SerieVelasAleatoria](../../src/back_test/serie_velas_aleatoria.py), pero espera 15 velas. La ejecución confirma 20 y termina en `AssertionError`.

4. **Dependencia oculta de `set_candles`.** [ControladorMPC](../../src/mcpa/controlador.py#L86) inicializa `_candles` solo mediante `set_candles`; luego `ejecutar()` accede a ese atributo al preparar una gráfica ([línea 219](../../src/mcpa/controlador.py#L219)). `BackTest` no llama a `set_candles`. El test de lazo abierto sí lo hace; los fixtures de `backtest_test.py` no. Sin ese paso externo, una corrida puede fallar en el primer ciclo.

5. **Imports tras la reorganización dependen de configuración externa.** Desde la raíz, las importaciones fallan sin `PYTHONPATH=src`; se observó en la colección de tests y en `main_forex`. No hay configuración de empaquetado identificada.

### Riesgos de comportamiento / evidencia pendiente

6. **Alineación temporal no comprobada.** `BackTest` combina `velas[i-1].close` como precio con `velas[i].timestamp`. En datos con gaps o distinta apertura/cierre, no valida que precio y reloj representen el mismo instante. BTM-04/07 necesita un contrato y pruebas sintéticas para esa frontera.

7. **Índices iniciales y series cortas sin validación explícita.** Si `n_historico=0`, el primer índice puede usar `velas[-1]` como cierre previo; con series demasiado cortas el bucle puede simplemente no producir estados. BTM-01/12 debe fijar el comportamiento esperado.

8. **El parámetro `debug` no controla todas las gráficas.** `BackTest` siempre dibuja el informe final si hay estados; `ControladorMPC` dibuja durante cada ciclo. En `BackTest`, las gráficas detalladas comentadas no corresponden a lo que actualmente ejecuta el controlador. Esto dificulta ejecuciones automatizadas/headless.

9. **La prueba causal usa un predictor-oráculo.** [PredictorWitcher](../../src/predict_ia/predictor_witcher.py#L9) consulta la lista completa de velas futuras. Es adecuado como fixture de escenario, pero no para demostrar causalidad ni intercambiabilidad causal de predictores.

10. **Fallo independiente de TRIPS.** En la estrategia de probabilidades sesgadas, la descripción de `umbral_perdidas` y la restricción aplicada no coinciden; el test ejecutado termina en estado solver 2. Antes de usar ese caso como evidencia de BTM-05/06, debe resolverse esa discrepancia bajo el contrato matemático aprobado.

## 7. Plan de pruebas recomendado

1. **Acordar el flujo objetivo:** `DifferencesSolver` actual o integración TRIPS/`TripsSolver`. No adaptar pruebas a una arquitectura que el usuario no haya confirmado.
2. **Reparar el arnés de tests:** alinear helper de trayectoria y argumentos del constructor; corregir la expectativa de tamaño de la serie; decidir cómo configurar `src` de forma reproducible. Mantener el cambio limitado a tests/configuración tras aprobación.
3. **Tests unitarios de `BackTest`:** controlador sustituido por doble instrumentado; verificar índices, orden, número de llamadas, contenido del histórico, precio y timestamp; entradas cortas y valores límite de `n_historico`/horizonte.
4. **Tests de causalidad y predictor:** dos predictores `PredictorBase` intercambiables; predictor determinista que solo usa argumentos recibidos; prefijo común con futuros distintos y comparación de decisiones del prefijo.
5. **Tests de integración del controlador/solver elegido:** solución calculable independientemente; estado no óptimo/infeasible/error; confirmar que no se aplican operaciones inválidas.
6. **Contabilidad y fin de serie:** apertura, mantenimiento, cierre y parcial con cálculos manuales; estado final con posiciones abiertas y horizonte pendiente; verificar que planes futuros no se cuentan como operaciones ejecutadas.
7. **Reproducibilidad:** dos ejecuciones con estado independiente, misma semilla/configuración/datos; verificar resultados y evitar acumulación de estados entre corridas.
8. **Histórico de referencia:** solo después de acordar datos, costes, configuración y trazabilidad; no es sustituible por experimentos aislados de solver.

## 8. Decisiones pendientes para la siguiente etapa

- Confirmar si el objetivo de BTM es documentar el `BackTest` actual con `DifferencesSolver` o validar una integración futura con TRIPS y `TripsSolver`.
- Resolver la ruta efectiva: el código está en `backtest.py`; el borrador menciona `back_test.py`.
- Acordar qué precio y timestamp definen el instante de decisión cuando el cierre anterior no coincide con la apertura siguiente.
- Acordar si se deben procesar los últimos índices aunque el horizonte predictivo no madure, y qué hacer con `n_historico=0` o histórico insuficiente.
- Determinar si las órdenes diferidas forman parte del alcance de este `BackTest` o se declaran no aplicables.
- Confirmar si la visualización debe ser responsabilidad del controlador, del backtest o un paso opcional separado.

## 9. Documentación y cambios

La especificación BTM ya aporta una buena matriz y un plan de pruebas; conviene conservarla como borrador hasta resolver la discrepancia con el flujo real. Tras la decisión, actualizar su diagrama y nombres de componentes. No recomiendo crear una skill todavía: primero hay que fijar el contrato real de `BackTest` y el comando de ejecución soportado.

**Archivos leídos:** [AGENTS.md](../../AGENTS.md), [spec.md](../../specs/001-backtest/spec.md), [backtest-mpc-trips.md](../../specs/001-backtest/backtest-mpc-trips.md), [backtest.py](../../src/back_test/backtest.py), controlador, predictor, solver, analyzer y los tests citados. **Archivos modificados: ninguno.**
