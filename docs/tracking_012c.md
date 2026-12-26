# SPEC-012C — SuccessPathTracking

## Alcance y decisión terminal

Se implementa exclusivamente `specs/012-tracking/012C spec-success-path-tracking.md`,
tras presentar el plan y recibir la aprobación del propietario. Esa aprobación
ratifica expresamente omitir las operaciones del último nodo PNa y reoptimizar
en el mismo instante, con las posiciones restantes y el BN real. La spec conserva
su texto de decisión pendiente; esta nota registra la ratificación recibida.

Prerrequisitos: 012A y 012B superadas. Antes de implementar se contrastaron los
193 archivos preexistentes de src/tests/docs/specs con el cierre de 012B:
ninguna diferencia. Su evidencia incluye ocho pares reales, 24 ciclos por
sistema sin divergencias. La comprobación previa del plan volvió a ejecutar
35 tests de 012A y cinco contratos de 012B: 40 correctos en 18.475 s.

Base Git: `a9fdf8cf928ccec7d3381af96fe0c8d0d86f2995`, con los cambios previos del
propietario. La validación corresponde a esa copia de trabajo, no a una revisión
limpia del commit. No se instalaron dependencias.
Entorno comprobado: Python 3.11.2, OR-Tools 9.15.6755 y SCIP 10.0.0 con
SoPlex 8.0.0, usando el intérprete local env311.

## Arquitectura y contrato implementado

Se añade `SuccessPathTracking(TrackingPolicy)`, sin estado interno ni acceso a
Market, solver, predictor o generadores. `requiere_clasificacion=True` activa la
comparación exacta bid/ask de 012A. La composición existente realiza el resto:

```text
BackTestTracking -> ControladorMPCTracking -> SuccessPathTracking
                         |
                         +-> PlanificadorTracking -> predictor / Ta,Tf / DifferencesSolver
                         +-> EjecutorPlan -> Market
```

| Observación | Acción | Ciclo/plan |
|---|---|---|
| Inicio sin plan | START_PLAN, ejecutar raíz | Nuevos |
| Acierto 1 <= k < N | EXECUTE_NODE(k), únicamente Pka | Conservar ambos |
| Fallo 1 <= k <= N | REOPTIMIZE, sin ejecutar Pkf | Nuevos en el mismo i |
| Acierto k=N | REOPTIMIZE, sin ejecutar PNa | Nuevos en el mismo i |
| Evento/nodo incompatible | ERROR | Detener escenario |

El controlador ya registra y detiene precios fuera del árbol o ambiguos y
errores de predicción, solución y ejecución. No los convierte en fallo normal.
Una reoptimización aplica exclusivamente el nuevo k=0, una sola vez; no vuelve a
clasificar el nuevo plan dentro del instante que lo creó. No se liquida ni se
reinicia Market al final del escenario.

Los planes conservan sus problemas/resultados originales, origen físico/lógico,
IDs de ciclo/plan, nodos ejecutados y vínculos estables a tickets. Continuar el
plan no vuelve a predecir, resolver ni generar trayectorias. La API de uso es:

```python
from tracking.success_path_tracking import SuccessPathTracking

# En la construcción de ControladorMPCTracking:
# policy=SuccessPathTracking()
# BackTestTracking(serie, controlador, n_historico=10).ejecutar()
```

No se modifican archivos existentes, incluyendo contratos, controlador/backtest
nuevos, MPC clásico de 012B, clases originales, ejecutor común, predictor,
generadores, estrategias, solver, Market ni pruebas de referencia.

## Fases y evidencia contable (S-04)

En aciertos intermedios se comparan Market posterior y resultado del mismo nodo:
PL, BN realizado en ese nodo (delta del acumulado) y EQ total. Las tolerancias
de 012A/011A se mantienen: .005001 para DTO genérico redondeado, 1e-8 para lotes
y 1e-6 para magnitudes exactas de las integraciones sintéticas de esta entrega.
No se altera ninguna unidad, signo, objetivo o restricción.

En fallos, el registro contiene dos evidencias distintas:

- `registro.antes`: Market real al precio observado, antes del nuevo k=0.
- `registro.plan_antes.resultado.magnitudes[(k, 'f')]`: contrafactual del LP
  posterior a sus operaciones de fallo, que no se ejecutan.

El fixture S-T03/S-T08 deja dos tickets abiertos de .01 lotes y BN=1.64 tras
dos aciertos. En el fallo k3 el EQ real antes de reoptimizar es 2.40; el EQf
hipotético es 2.28 porque el plan de fallo habría liquidado esos tickets y
abierto otro SELL. El test exige conservar ambas evidencias y no igualarlas.
La nueva optimización recibe únicamente los dos tickets restantes y BN=1.64.
No se afirma cumplimiento real de un suelo hipotético del LP.

## Configuración e integración real

Se conserva la configuración aprobada de 012B: estrategia
`EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA)`, Ta=None,
`TrayectoriaFalloPropuesta()` con parámetros históricos por defecto
(6., .5, .1, .001, .00012, .00001, 'f'), BID inicial 1.25000, R=.00100,
spread=.00012, q=.00001, lotes máximos .10 y rejilla .01, backend SCIP.
Tf usa EQ real más (-1.12, -.24, 0, 0, 0) para N=5, o su prefijo para N=1.

SerieVelasSimple genera 10 movimientos previos alternos de suma cero, los
movimientos del escenario y N auxiliares. Timestamps sintéticos desde
24/12/2026 08:00, un minuto. Sin datasets externos, semillas ni entrenamiento.
PredictorFijo devuelve SUBE×N o BAJA×N. Se amplía la duración real, conservando
el margen causal del backtest, para alcanzar el horizonte y el primer nodo del
plan siguiente: M=7 en los escenarios de acierto con N=5.

Las integraciones ejecutan BackTestTracking, ControladorMPCTracking, Market,
predictor, generador y solver reales. Los contadores envuelven sus APIs sin
sustituir las respuestas ni la formulación. Se impide abrir GUI.

| Casos reales | Instantes por caso | Optimizaciones lógicas esperadas |
|---|---|---|
| SUBE/BAJA, seis movimientos de acierto, N=5 | 7 | 0, 5 |
| SUBE/BAJA, primer fallo en k1, N=5 | 2 | 0, 1 |
| SUBE/BAJA, dos aciertos y fallo en k3, N=5 | 4 | 0, 3 |
| SUBE/BAJA, cuatro aciertos y fallo en k5, N=5 | 6 | 0, 5 |
| SUBE/BAJA, acierto o fallo, N=1 | 2 | 0, 1 |
| Dos repeticiones SUBE limpias, N=5 | 1 | 0 |

Resultado ejecutado: 14 ejecuciones reales, 48 instantes y 26 optimizaciones,
con estados OPTIMAL y sin errores nominales. Se cumplen los conteos de la tabla.
Las aperturas/cierres conocidos se fuerzan exclusivamente mediante DTO de
contrato explícitos. Las operaciones intermedias elegidas por el solver real
se informan por escenario; no se atribuyen al optimizador los fixtures.

| Casos | Operaciones intermedias elegidas por el solver, por ejecución |
|---|---|
| Horizonte completo N=5, SUBE y BAJA | 2 en cada sentido |
| Fallo k1 N=5, SUBE y BAJA | 0 en cada sentido |
| Fallo k3 N=5, SUBE y BAJA | 0 en cada sentido |
| Fallo k5 N=5, SUBE y BAJA | 2 en cada sentido |
| Los cuatro casos N=1 | 0; no existen nodos intermedios |
| Las dos repeticiones de un instante N=5 | 0 |

Las ocho operaciones intermedias observadas en los casos reales pasan las
reconciliaciones del ejecutor común y los asserts de PL/delta BN/EQ de la
integración. Los tests de contrato verifican, por separado, tipos y cantidades
conocidos de aperturas y cierres parciales/totales. No se fuerza al solver a
elegir un tipo de operación para satisfacer una expectativa del test.

## Pruebas y criterios de aceptación

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests;$PWD/tests/tracking"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'

# Ejecutados por separado para distinguir contrato e integración.
& ./env311/Scripts/python.exe -B -m unittest test_success_path_tracking.TestContratosSuccessPath -v
& ./env311/Scripts/python.exe -B -m unittest test_success_path_tracking.TestIntegracionSuccessPath -v

# Regresión completa de 012A/B y selección nominal original.
& ./env311/Scripts/python.exe -B -m unittest test_tracking_contracts test_tracking_execution test_tracking_integration test_receding_horizon_tracking backtest.test_backtest_cycle backtest.test_diagnostico_solver backtest.test_predictor_fijo -q

# Market tiene un punto en el nombre: ejecución explícita.
& ./env311/Scripts/python.exe -B tests/market/test.market.py -q
```

| Selección | Resultado |
|---|---|
| Contratos 012C | 10 correctos, .023 s |
| Integración real 012C | 4 tests correctos, 432.907 s; contienen las 14 ejecuciones de la tabla |
| 012A/B y selección nominal original | 65 correctos (35 + 7 + 23), 1059.176 s; incluye ocho pares reales de 012B sin divergencias |
| Market | 18 correctos, .004 s |

En total pasan 97 tests: 14 nuevos de 012C, 65 de regresión y 18 de Market.
La comprobación previa del prerrequisito se informa aparte y no se suma de nuevo.
La regresión mantiene los resultados aprobados de E01–E08 de 012B, incluidos sus
24 ciclos por sistema original/nuevo y la repetición desde un estado limpio.

| ID | Evidencia |
|---|---|
| S-T01 | Tres instantes: una llamada a predictor, generador y solver; mismo ciclo/plan, nodos 0/1/2 y referencias originales |
| S-T02 | Fallo k1: segundo plan en el mismo i, posición conservada, cierre P1f omitido |
| S-T03 | Órdenes reales de los fixtures k1/k2 antes del fallo k3; reoptimización en ese instante |
| S-T04 | N=5 y seis observaciones: PNa propuesto se omite; nuevo ciclo/plan k0 exactamente en i=N |
| S-T05 | Fallo k=N: PNf propuesto se omite, sin cierre forzado ni doble ejecución |
| S-T06 | N=1 acierto/fallo: dos raíces de planes distintos, sin nodos intermedios; cuatro casos reales correctos |
| S-T07 | BUY/SELL, apertura k1, cierres parciales/totales, tickets y reconciliaciones manuales de PL/delta BN/EQ |
| S-T08 | Tras varias posiciones: solo cantidades restantes y BN real en el siguiente problema; snapshots abandonados no ejecutables |
| S-T09 | Fuera del árbol: error sin nueva optimización; infactibilidad/excepción tras fallo: plan nuevo fallido, escenario detenido y sin operaciones posteriores |
| S-T10 | Tres prefijos causales con futuros diferentes, IDs sin mezcla y repetición desde estado limpio; repetición real N=5 |
| S-T11 | Integraciones alcista/bajista, N=5/N=1, eventos y conteos de predictor/generador/solver observados |
| S-T12 | 65 regresiones y 18 tests de Market correctos; 193 huellas preexistentes idénticas y diff previo conservado |

Todos los criterios de aceptación S-01–S-04 y S-T01–S-T12 quedan verificados
sobre el alcance aprobado. No se detectaron impedimentos del contrato de
ResultadoSolver ni fue necesario modificar infraestructura o matemática.

## Archivos, conservación e incidencias

Solo se crean `src/tracking/success_path_tracking.py`,
`tests/tracking/test_success_path_tracking.py` y este documento.
Inventario de conservación: 193 archivos preexistentes en src/tests/docs/specs.
La comparación final confirma cero modificaciones o eliminaciones en ese
inventario. Solo aparecen los tres archivos nuevos indicados. El diff de
archivos ya versionados conserva exactamente los ocho archivos, 330 inserciones
y 193 borrados previos a esta implementación. Sintaxis y whitespace de ambos
Python nuevos y whitespace de este documento comprobados correctamente.
Huellas protegidas de referencia:

```text
src/back_test/backtest.py
89C712CF0A00EE99EF648338155FD4356B58812EA5CABE226DE27B8539FE5C33
src/mcpa/controlador.py
89597072FA6DC159B18B25CEFD8E5504E589627C5846CACAB81562E83DA32ADC
```

- El test inicial falló por ausencia del módulo nuevo; después de implementarlo
  pasaron los diez contratos. Se completaron además las magnitudes teóricas de
  los fixtures terminales, sin cambiar su conducta ni código preexistente.
- Las incidencias históricas de 012A siguen fuera de alcance: IndentationError
  en `tests/backtest_tree/test_controlador_robusto.py:1540` y expectativa de cuatro
  restricciones frente a seis en TestEstrategiaEquity. No se vuelven a ejecutar
  esas dos pruebas ni se declara superada toda la suite histórica.
- El whitespace previo de `src/lp_model/differences_solver_estrategias.py:672`
  se conserva. Los cambios previos del propietario no se revierten.
- No se crea Word ni skill; no se ejecutan 012D ni specs posteriores. Sin
  operaciones reales, commit, push ni cambios en la formulación matemática.
