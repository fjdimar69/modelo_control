# SPEC-012B — RecedingHorizonTracking

## Alcance y arquitectura

Implementación autorizada después de presentar el plan y confirmar con el
propietario la configuración SUMA recuperada de 011B. Se aplica exclusivamente
`specs/012-tracking/012B spec-receding-horizon-tracking.md`.

Prerrequisito comprobado antes de editar: 35 tests de 012A correctos en
47.142 s sobre la copia local. Base Git: `a9fdf8cf928ccec7d3381af96fe0c8d0d86f2995`,
con cambios previos del propietario; las ejecuciones usan esa copia de trabajo,
no una revisión limpia del commit. No se instalaron dependencias.

`RecedingHorizonTracking` implementa `TrackingPolicy`. En la primera consulta
devuelve START_PLAN; después devuelve REOPTIMIZE. Siempre solicita ciclo nuevo.
No consulta Market, predictor ni solver, no conserva estado y no exige
clasificación de ramas. El controlador nuevo realiza una optimización desde las
posiciones restantes y el BN real y aplica solo k=0. Archiva el plan anterior;
sus decisiones futuras nunca gobiernan la siguiente ejecución. No hay umbral
económico ni liquidación artificial al final de la serie.

No se modificaron los controladores ni backtests, originales o de 012A. Tampoco
solver, estrategias, trayectorias, predictor, Market ni pruebas de referencia.
La composición ya disponible en 012A es suficiente:

```python
from tracking.receding_horizon_tracking import RecedingHorizonTracking

# En la construcción existente de ControladorMPCTracking:
# policy=RecedingHorizonTracking()
# BackTestTracking(serie, controlador, n_historico=10).ejecutar()
```

Se añade únicamente una propiedad derivada a TrackingRecord:
`rama_anterior_observada`. Para observaciones estrictas conserva SUCCESS/FAILURE.
Para UNCLASSIFIED consulta BID del sucesor inmediato del plan previo, dando
prioridad al acierto, igual que el diagnóstico del controlador original. Devuelve
None si no puede determinarlo. No cambia Event.UNCLASSIFIED, la comparación
estricta bid/ask ni la decisión de reoptimizar. Los precios válidos fuera de las
ramas y los cambios de spread se prueban sin introducir una nueva puerta de
clasificación sobre el MPC clásico.

## Configuración reproducida

| Parámetro | Valor efectivo |
|---|---|
| M / N / histórico | 3 / 5 / 10 |
| BID inicial / rango / spread | 1.25000 / .00100 / .00012 |
| q / máximo / rejilla de lotes | .00001 / .10 / .01 |
| Solver | SCIP, sin límites de tiempo ni parada anticipada añadidos |
| Estrategia | EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA) |
| Ta | None; no se sustituye por ceros |
| Tf | TrayectoriaFalloPropuesta(6., .5, .1, .001, .00012, .00001, 'f') |
| Tf efectiva | round(EQ real + desplazamiento, 4), desplazamientos (-1.12, -.24, 0, 0, 0) |
| Predictor | PredictorFijo SUBE×5 o BAJA×5 |
| Datos | SerieVelasSimple, 10 movimientos previos alternos de suma cero, dos movimientos reales y cinco auxiliares |
| Tiempo | Desde 24/12/2026 08:00, velas sintéticas de un minuto |
| Instantes | Físicos 10, 11, 12; lógicos 0, 1, 2 |

No hay datos externos, semillas ni entrenamiento. Se usa el entorno local
env311 (Python 3.11.2, OR-Tools 9.15.6755, SCIP 10.0.0/SoPlex 8.0.0).
Las entradas se crean de nuevo para cada sistema y escenario. No se invoca
el generador de informes Word de 011B.

## Verificación y comandos

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests;$PWD/tests/tracking"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'

# Tests exclusivos de 012B; incluye ambos sistemas reales.
& ./env311/Scripts/python.exe -B -m unittest test_receding_horizon_tracking -v

# Regresiones: 012A y tests unitarios del controlador nominal original.
& ./env311/Scripts/python.exe -B -m unittest test_tracking_contracts test_tracking_execution test_tracking_integration backtest.test_backtest_cycle backtest.test_diagnostico_solver backtest.test_predictor_fijo -q

# Market tiene un punto en el nombre y requiere ejecución explícita.
& ./env311/Scripts/python.exe -B tests/market/test.market.py -q
```

Durante esta entrega los tests de 012B se ejecutan en dos selecciones:
`test_receding_horizon_tracking.TestContratosRecedingHorizon` y
`test_receding_horizon_tracking.TestComparacionReal`. Es el mismo conjunto de
tests que el primer comando completo, sin duplicar la campaña.

| Selección | Resultado |
|---|---|
| Contratos de 012B | 5 correctos, .045 s |
| Comparación y repetición reales de 012B | 2 correctos, 1013.324 s; 48 ciclos de campaña + 2 ciclos nuevos de repetición limpia |
| 012A + unitarios nominales originales | 58 correctos (35 + 23), 16.877 s |
| Market | 18 correctos, .002 s |
| Sintaxis y whitespace de los tres Python afectados | Correctos |

Resultado: los siete tests de 012B pasan. Sumados a las regresiones seleccionadas,
son 83 tests correctos en esta implementación; la comprobación previa del
prerrequisito se informa aparte y no se suma de nuevo. No hubo divergencias de
decisiones, estado de Market ni objetivo en los ocho pares comparados.

| Caso 011B | Predictor | Camino | Ciclos original/nuevo | Solver en ambos | EQ inicial / final en ambos | BN final |
|---|---|---|---|---|---|---|
| E01 | SUBE×5 | SS | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / +1.88 | 0 |
| E02 | SUBE×5 | SB | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / -.12 | 0 |
| E03 | SUBE×5 | BS | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / -.12 | 0 |
| E04 | SUBE×5 | BB | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / -2.12 | 0 |
| E05 | BAJA×5 | SS | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / -2.12 | 0 |
| E06 | BAJA×5 | SB | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / -.12 | 0 |
| E07 | BAJA×5 | BS | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / -.12 | 0 |
| E08 | BAJA×5 | BB | 3 / 3 | 3 OPTIMAL / 3 OPTIMAL | -.12 / +1.88 | 0 |

En todos los casos se observa una única apertura inicial de .01 lotes (BUY para
SUBE, SELL para BAJA) y ninguna operación adicional. El último registro conserva
una posición abierta y ninguna cerrada; no existe un cuarto ciclo ni cierre
final forzado. Esta es evidencia de equivalencia sobre esta configuración, no
una afirmación de rentabilidad o equivalencia universal para cualquier problema.

R-T04 vuelve a ejecutar BackTest y ControladorMPC originales sin sustituir sus
componentes de cálculo. Conserva en memoria las instancias de los ocho pares
y todos sus registros reales mientras realiza la comparación. Reutiliza además
los verificadores independientes `comprobar_ciclo`/`comprobar_escenario` de 011A,
sin editar ni cambiar las expectativas de esas pruebas.

Por instante compara precio, histórico completo y timestamps, ramas predichas,
Ta/Tf efectivas, posiciones pasadas del problema y posiciones reales, BN inicial,
status, objetivo, PL/BN/EQ raíz, operaciones confirmadas y Market pre/post. Los
tickets se relacionan por las aperturas correspondientes; no se exige igualdad
de UUID ni identificadores de ciclos/planes entre instancias. Usa tolerancias
de 011A: 1e-6 para magnitudes/objetivo y 1e-8 para lotes. La regresión de 012A
mantiene la tolerancia genérica de DTO redondeado donde corresponde.

Una divergencia de decisiones o Market hace fallar el test; igualdad de objetivo
no convierte automáticamente dos soluciones distintas en equivalentes. No se
añade ningún desempate al modelo. El oráculo observado de R-05 se verifica
después de resolver, nunca se impone como restricción.

## Criterios de aceptación

| Requisito | Evidencia |
|---|---|
| R-01, R-T01/02 | Tres llamadas a predictor/solver, tres aplicaciones k=0; IDs de ciclos/planes distintos; aperturas futuras de planes abandonados no ejecutadas |
| R-02, R-T03 | Fixture de apertura .03 BUY, cierre parcial .01 y total .02; posiciones restantes y BN (0, -.12, -.36) se conservan entre optimizaciones |
| R-03 | Policy independiente; registros i/C/plan/k0 y fases; diagnóstico sin condicionar optimización, incluso con ASK distinto o BID fuera de ambas ramas |
| R-04/05, R-T04 | Ocho pares reales y 24 ciclos por sistema correctos; tabla E01–E08 y oráculo observado reproducidos sin divergencias |
| R-T05 | Prefijo causal con futuros distintos y tres instancias limpias; dos ejecuciones reales N=5 desde estado limpio con igual decisión, objetivo y Market |
| R-T06 | Infeasibilidad y excepción inyectadas tras un plan válido: plan nuevo fallido, sin operaciones ni reutilización; escenario detenido. 012A conserva test de infactibilidad real |
| R-T07 | 58 regresiones más 18 de Market; revisión de diff y huellas de archivos preexistentes |

Todos los criterios de aceptación de 012B quedan verificados sobre el alcance
aprobado. No se ha necesitado desempate ni aprobación de una divergencia.

## Archivos e incidencias

Nuevos: `src/tracking/receding_horizon_tracking.py`,
`tests/tracking/test_receding_horizon_tracking.py` y este documento.
Modificado: `src/tracking/contracts.py`, propiedad diagnóstica derivada.

La comparación SHA-256 contra el inventario de 190 archivos preexistentes
solo detecta ese cambio autorizado en contracts.py. Los archivos originales
conservan sus huellas:

```text
src/back_test/backtest.py
89C712CF0A00EE99EF648338155FD4356B58812EA5CABE226DE27B8539FE5C33
src/mcpa/controlador.py
89597072FA6DC159B18B25CEFD8E5504E589627C5846CACAB81562E83DA32ADC
```

- Diferencia intencional de errores: el original puede registrar INFEASIBLE y
  continuar; el sistema nuevo invalida el escenario y propaga TrackingExecutionError,
  conforme a 012A. La equivalencia nominal se exige sobre ejecuciones válidas.
- En la primera ejecución de los tests nuevos hubo errores en sus fixtures
  (precio futuro no actualizado, nombre de propiedad de lotes y un intento de
  mutar Price). Se corrigieron los fixtures usando los contratos reales; la
  selección de cinco tests pasó después. No se modificó código protegido.
- `git diff --check` global conserva whitespace previo en
  `src/lp_model/differences_solver_estrategias.py:672`. El diff de archivos ya
  versionados sigue siendo el previo: ocho archivos, 330 inserciones/193 borrados.
- Siguen documentadas en `docs/tracking_012a.md` dos incidencias históricas fuera
  de alcance: IndentationError en `tests/backtest_tree/test_controlador_robusto.py:1540`
  y expectativa de cuatro restricciones frente a seis en TestEstrategiaEquity.
  No se han vuelto a ejecutar esas dos pruebas en 012B ni se afirma que la suite
  histórica completa esté superada.
- No se ejecutan 012C ni especificaciones posteriores. Sin Word, skill,
  operaciones reales, commit ni push.
