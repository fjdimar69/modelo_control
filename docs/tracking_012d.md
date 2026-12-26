# SPEC-012D — ProfitTargetTracking

## Alcance, prerrequisitos y configuración aprobada

Se implementa exclusivamente `specs/012-tracking/012D spec-profit-target-tracking.md`
tras aprobar el propietario el plan y U=Decimal('.88') / Decimal('4.00') para
las integraciones. U no tiene valor predeterminado ni se calibra en el motor.
Los umbrales de otros fixtures son valores explícitos de contrato, no una
campaña ni resultados atribuidos al solver.

012A/B/C están superadas. Se comprobaron los 196 archivos de src/tests/docs/specs
contra el cierre de 012C sin encontrar diferencias. Antes de implementar se
repitieron 50 tests (35 de 012A, cinco contratos de 012B y diez de 012C): todos
correctos en 16.646 s. La evidencia anterior incluye 97 tests y las campañas
reales de 012B/C; su regresión completa pertinente se vuelve a ejecutar aquí.

Base Git `a9fdf8cf928ccec7d3381af96fe0c8d0d86f2995`, con cambios previos del
propietario conservados. Entorno comprobado: Python 3.11.2 (env311), OR-Tools
9.15.6755, SCIP 10.0.0/SoPlex 8.0.0. Sin dependencias nuevas.

## Arquitectura y precisión

`ProfitTargetTracking` implementa TrackingPolicy mediante una configuración
inmutable: U debe ser Decimal finito y estrictamente positivo. La unidad admitida
es `puntos_lote`, con q=.00001, la escala de EQ existente en el proyecto; no hay
conversión a moneda ni a otra convención de pip. Se rechazan unidades como USD,
EUR o pips sin esta escala/volumen contractual.

```python
from decimal import Decimal
from tracking.profit_target_tracking import ProfitTargetTracking

policy = ProfitTargetTracking(U=Decimal('.88'), unidad='puntos_lote')
# Pasarla a ControladorMPCTracking(..., policy=policy).
```

La policy consulta solo el contexto inmutable y devuelve acciones. No llama a
Market, predictor, solver o generadores. El controlador y ejecutor de 012A ya
implementan la liquidación y el reinicio en el mismo instante, sin bucles.

Se añade `MarketSnapshot.eq_real: Decimal | None = None`; captura.snapshot lo
obtiene de la API existente Market.eq_real(), sin reimplementar la valoración.
Cuando no se valora, permanece ausente. El argumento opcional al final conserva
la construcción anterior de cuatro campos. Las otras policies siguen usando sus
contratos previos. ProfitTarget exige el valor exacto y no recurre a un float.

El test de frontera usa .8799999999999999999999999999, que convertido a float
sería .88: la policy mantiene la decisión de no liquidar. No se aplica redondeo
adicional ni tolerancia para adelantar el logro de U. Se mantiene la aritmética
Decimal de Market y las tolerancias existentes para reconciliar DTO del solver.

## Transiciones y referencias

| Situación | Acción | Ciclo y referencia |
|---|---|---|
| Inicio sin posiciones abiertas | START_PLAN, ejecutar raíz | Crear C; EQ_ref antes de k0 |
| Acierto intermedio, delta<U | EXECUTE_NODE, solo Pka | Conservar C/O/ref |
| Acierto en cualquier k>=1, delta>=U | CLOSE_AND_RESTART, sin Pka | Liquidar y crear C/O/ref en el mismo i |
| Último acierto sin umbral | REOPTIMIZE, omitir PNa | Conservar C/ref, nuevo O |
| Cualquier fallo | REOPTIMIZE, omitir Pkf, sin comprobar U | Conservar C/ref, nuevo O |
| Error o valoración exacta ausente | ERROR | Invalidar escenario, conservar hechos |

La referencia se fija antes de las aperturas; por ejemplo, ref=0 y EQ posterior
a una apertura BUY .01 es -.12 por spread. Por ello el incremento posterior
respecto a la referencia incluye ese coste. El BN previo no se pone a cero.
Un estado inicial con posiciones abiertas se rechaza expresamente como supuesto
que requiere aprobación del propietario; no se liquida ni cambia silenciosamente
la referencia. Un historial de posiciones cerradas y BN previo, positivo o
negativo, sí se conserva.

Solo los aciertos llevan U en la decisión: el controlador registra ThresholdCheck
con referencia, U, objetivo absoluto y delta exacto. En inicio y fallo esa
comprobación está ausente; el motivo del fallo explica que no se evalúa U.
Ta/Tf se regeneran únicamente al crear un plan y usan el EQ real contemporáneo
del contrato original, no la referencia de beneficio conservada.

En una recogida de beneficio las fases registradas son, por orden:
comprobacion_umbral, liquidacion, liquidado, referencia_ciclo, prediccion,
trayectorias/resolucion, aplicacion de k0 y ejecutado. Se conserva el mismo
Market, sus tickets y BN. La referencia nueva se mide después de liquidar y
antes del nuevo k0. No se vuelve a comprobar U en esa raíz.

Un fixture verifica dos tickets BUY/SELL y un cierre parcial previo: antes de
liquidar, BN=.88 y EQ=5.40; la liquidación deja PL=0 y BN=5.40. El nuevo ciclo
toma ref=5.40 y su apertura SELL .01 deja EQ=5.28. La apertura que proponía el
nodo antiguo se omite. Otro fixture alcanza U estando plano por un cierre normal
del nuevo k0 tras un fallo: no se inventan cierres al reiniciar después.

## Integraciones reales

Se mantiene la configuración aprobada: M según duración, N=5, H=10, BID inicial
1.25000, R=.00100, spread=.00012, q=.00001, máximo .10 y rejilla .01 lotes,
SCIP, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA), Ta=None
y TrayectoriaFalloPropuesta() con sus parámetros y desplazamientos aprobados.

SerieVelasSimple usa diez movimientos previos alternos de suma cero, movimientos
del escenario y cinco auxiliares; timestamps desde 24/12/2026 08:00, un minuto.
PredictorFijo devuelve SUBE×5 o BAJA×5. Sin datos externos, semillas ni GUI.

Se ejecutan ocho casos: dos U × dos predictores × patrones AAAAAA y FAAAAAA
(A=acierto, F=fallo). Son 60 instantes en total, con M=7 u 8. Los contadores
envuelven las APIs reales sin sustituir sus respuestas. Se verifican continuidad,
referencia, exactitud de la comprobación, fases, número de modelos y entradas
efectivas de las trayectorias. No se presupone que se alcance U ni se altera la
formulación para provocar una transición. Los ocho casos principales pasan:

| U | Predictor | Patrón | Planes | Reinicios de ciclo (i lógico) | Fallos | EQ final |
|---|---|---|---|---|---|---|
| .88 | SUBE | AAAAAA | 7 | 1,2,3,4,5,6 | — | 5.16 |
| .88 | SUBE | FAAAAAA | 7 | 3,4,5,6,7 | 1 | 4.28 |
| .88 | BAJA | AAAAAA | 7 | 1,2,3,4,5,6 | — | 5.16 |
| .88 | BAJA | FAAAAAA | 7 | 3,4,5,6,7 | 1 | 4.28 |
| 4.00 | SUBE | AAAAAA | 2 | 4 | — | 6.64 |
| 4.00 | SUBE | FAAAAAA | 3 | 6 | 1 | 8.40 |
| 4.00 | BAJA | AAAAAA | 2 | 4 | — | 6.64 |
| 4.00 | BAJA | FAAAAAA | 3 | 6 | 1 | 8.40 |

Son 38 optimizaciones en los 60 instantes principales. Con U=4 y FAAAAAA, el
reinicio en i=6 corresponde a k=5 del plan nacido tras el fallo i=1: se observa
la prioridad del umbral en el último acierto. Los fallos no comprueban U y sus
reoptimizaciones conservan la referencia. Todos los modelos fueron OPTIMAL.

En esos ocho casos no se observó último acierto sin umbral. Para ampliar esta
evidencia sin cambiar U ni la matemática, se ejecutaron además SUBE/BAJA con
U=4.00 y patrón FFFAAAAA: nueve instantes y cinco planes por caso, EQ final 5.40
en ambos. Ambos casos pasan, pero tampoco producen último acierto sin umbral.

El total real es de diez ejecuciones, 78 instantes y 48 optimizaciones OPTIMAL,
sin errores nominales. **Último acierto sin umbral: no ejercitado por el solver
real en esta selección.** Su contrato está verificado mediante fixtures,
incluido N=5, pero esos fixtures no sustituyen esa evidencia nominal ausente.
Tampoco se atribuyen a la campaña los estados planos al comprobar U o los
errores de liquidación/solución que solo se provocaron en pruebas de contrato.
No se escogieron otros U ni se alteraron restricciones para forzar esos eventos.

## Tests, aceptación y comandos

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests;$PWD/tests/tracking"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'

& ./env311/Scripts/python.exe -B -m unittest test_profit_target_tracking.TestPolicyProfitTarget test_profit_target_tracking.TestContratosProfitTarget -v
& ./env311/Scripts/python.exe -B -m unittest test_profit_target_tracking.TestIntegracionProfitTarget.test_p_t15_reales_u_bajo_alto_aciertos_fallos_y_aislamiento -v
& ./env311/Scripts/python.exe -B -m unittest test_profit_target_tracking.TestIntegracionProfitTarget.test_p_t15_varios_fallos_antes_de_agotar_horizonte_real -v
& ./env311/Scripts/python.exe -B -m unittest test_tracking_contracts test_tracking_execution test_tracking_integration test_receding_horizon_tracking test_success_path_tracking backtest.test_backtest_cycle backtest.test_diagnostico_solver backtest.test_predictor_fijo -q
& ./env311/Scripts/python.exe -B tests/market/test.market.py -q
```

| Selección | Resultado |
|---|---|
| Unitarios y contratos nuevos | 19 correctos, .145 s |
| Integración nueva, matriz principal | 1 test correcto con ocho casos, 997.464 s |
| Integración nueva, ampliación de cobertura terminal | 1 test correcto con dos casos, 378.618 s; el evento buscado no apareció |
| Regresión de 012A/B/C y selección nominal original | 79 correctos (35 + 7 + 14 + 23), 2243.932 s |
| Market | 18 correctos, .004 s |
| AST y whitespace de cuatro Python afectados | Correctos |

En total pasan 118 tests: 21 nuevos de 012D, 79 de regresión y 18 de Market.
La comprobación previa del prerrequisito se informa aparte y no se suma de nuevo.
La regresión incluye los ocho pares originales/nuevos de 012B sin divergencias
y las 14 ejecuciones reales de 012C con sus resultados y conteos conservados.

| Criterio | Evidencia |
|---|---|
| P-T01 | U obligatorio, tipo/unidad inválidos, no finito, cero/negativo e inmutabilidad |
| P-T02 | EQ_ref anterior a k0 y spread; posiciones iniciales rechazadas sin operar |
| P-T03 | Frontera inferior/igual/superior sin pérdida Decimal ni decisión por float |
| P-T04 | Referencias positivas/negativas y BN previo conservado en Market real |
| P-T05 | EQ real previo .88 frente a EQa .76: liquidar antes de la apertura prevista |
| P-T06 | Fallos por debajo/encima de U: referencia fija, sin comprobación ni recogida automática |
| P-T07/08/09 | Terminal N=5/N=1 por debajo, igual/superior y fallo; omitir nodo previo y aplicar solo k0 nuevo |
| P-T10 | Cinco planes por fallos/agotar horizonte con un único ciclo/ref; ejemplo U=4 de la spec |
| P-T11/12 | Liquidación BUY/SELL con cierre previo; nuevo ref, BN y apertura en el mismo timestamp; un solo reinicio |
| P-T13 | Plano sin umbral, plano con umbral y fin de serie sin cierre/reinicio artificial |
| P-T14 | Fuera de árbol, infactibilidad en reoptimización/reinicio y segundo cierre fallido; conservar prefijo confirmado y detener |
| P-T15 | Diez casos reales correctos, 78 instantes/48 optimizaciones; transiciones no observadas identificadas arriba |
| P-T16 | 79 regresiones y 18 de Market correctos; auditoría de 196 archivos y clases protegidas conservadas |

Los contratos P-01–P-08 y los criterios P-T01–P-T16 quedan verificados mediante
las pruebas indicadas, con la limitación nominal de cobertura declarada en la
sección de integraciones. No se detectaron errores nominales ni impedimentos en
los componentes protegidos. No se afirma que todas las transiciones hayan sido
elegidas por el solver real ni se declara cerrada la fase global del backtest.

## Archivos y conservación

Nuevos: src/tracking/profit_target_tracking.py,
tests/tracking/test_profit_target_tracking.py y este documento.
Modificados según plan: src/tracking/contracts.py (campo opcional exacto) y
src/tracking/captura.py (capturarlo desde Market). No se modifican controladores,
backtests, policies de 012B/C, solver, objetivos, restricciones, generadores,
predictor, Market ni pruebas preexistentes.

La comparación final SHA-256 de los 196 archivos preexistentes solo identifica
los dos cambios aprobados, captura.py y contracts.py; los otros 194 permanecen
idénticos. Solo se añaden los tres archivos declarados. Los cambios previos del
propietario en Git se conservan y HEAD no cambia.

Huellas protegidas de referencia:

```text
src/back_test/backtest.py
89C712CF0A00EE99EF648338155FD4356B58812EA5CABE226DE27B8539FE5C33
src/mcpa/controlador.py
89597072FA6DC159B18B25CEFD8E5504E589627C5846CACAB81562E83DA32ADC
```

## Incidencias y límites

- La primera ejecución de tests mostró el módulo nuevo ausente. Tras añadir la
  policy y la captura exacta, pasan los 19 unitarios/contratos. No se corrigió
  ningún test protegido ni se relajó una expectativa del modelo.
- Los errores inyectados no son resultados nominales. Un segundo cierre fallido
  deja el primer cierre confirmado y conserva el ticket restante. Una solución
  infactible después de liquidar conserva el BN realizado y registra el nuevo
  ciclo en error: no declara reinicio exitoso ni promete rollback.
- Se conservan las incidencias históricas fuera de alcance de 012A: error de
  carga en tests/backtest_tree/test_controlador_robusto.py:1540 y expectativa
  de cuatro restricciones frente a seis en TestEstrategiaEquity. No se repiten
  esas dos pruebas ni se declara superada toda la suite histórica.
- git diff --check conserva el whitespace previo de
  src/lp_model/differences_solver_estrategias.py:672. El diff de archivos ya
  versionados sigue siendo el previo: ocho archivos, 330 inserciones/193 borrados.
- No se ejecutan 012E ni specs posteriores, no se genera Word ni skill y no se
  emiten operaciones reales. Sin commit ni push.
