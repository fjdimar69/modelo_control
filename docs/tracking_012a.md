# SPEC-012A: infraestructura de seguimiento nominal

Implementación del plan aprobado el 26/12/2026. Referencia local: rama `main`,
commit `a9fdf8cf928ccec7d3381af96fe0c8d0d86f2995`, con trabajo previo del
propietario sin commit. Alcance: REQ-A01–A08 y A-T01–A-T09 de
[012A](../specs/012-tracking/012A%20spec-tracking-architecture.md).
Esta nota registra los contratos de la infraestructura y su validación; no
constituye los documentos definitivos de 012F/G.

## Dependencias y API

Archivos nuevos de esta entrega:

```text
src/back_test/backtest_tracking.py
src/mcpa/controlador_tracking.py
src/tracking/__init__.py
src/tracking/contracts.py
src/tracking/policy.py
src/tracking/precios.py
src/tracking/planificador.py
src/tracking/ejecutor.py
src/tracking/captura.py
tests/tracking/tracking_fixtures.py
tests/tracking/test_tracking_contracts.py
tests/tracking/test_tracking_execution.py
tests/tracking/test_tracking_integration.py
docs/tracking_012a.md
```

```text
BackTestTracking -> ControladorMPCTracking -> TrackingPolicy
                             |-> PlanificadorTracking -> PredictorBase
                             |                        -> generadores calcular(...)
                             |                        -> AdaptadorLP -> DifferencesSolver
                             |-> EjecutorPlan -> Market
                             |-> TrackingRecord -> captura -> dibujadores existentes
```

Las dos clases nuevas heredan directamente de `object`. No usan instancias,
métodos ni atributos privados de BackTest o ControladorMPC. Los paquetes
existentes pueden importar esas clases mediante sus `__init__` históricos;
eso no constituye una dependencia funcional de la nueva orquestación.

```python
from decimal import Decimal
from back_test.backtest_tracking import BackTestTracking
from mcpa.controlador_tracking import ControladorMPCTracking
from tracking.policy import TrackingPolicy
from tracking.contracts import Action, TrackingDecision, TrackingExecutionError

# policy debe ser una implementación completa suministrada por el llamador.
# 012A no publica una política de producción ni el modo clásico de 012B.
controlador = ControladorMPCTracking(
    predictor, calculador_trayectoria_acierto, calculador_trayectoria_fallo,
    n_horizonte, spread, estrategia, policy,
    pip_size=Decimal('0.00001'), lots_max=0.1, solver_name='SCIP',
)
backtest = BackTestTracking(serie, controlador, n_historico=10)
registros = backtest.ejecutar()
```

Este fragmento describe la API: requiere las instancias del llamador.
No ejecuta ni selecciona una modalidad por defecto.
`controlador.registros`, `planes`, `ciclos`, `ejecucion_id`, `n_horizonte`,
`detenido` y `market` son consultas públicas. Un backtest se ejecuta una vez;
otro escenario requiere componentes nuevos e independientes. Tras un error,
el controlador queda detenido y no admite nuevas decisiones.

`TrackingPolicy` declara `requiere_clasificacion: bool` y
`decidir(contexto: TrackingContext) -> TrackingDecision`. El contexto contiene
snapshots congelados de cotización, mercado, ciclo, vista del plan y observación.
No contiene Market, predictor, generadores, estrategia concreta ni backend LP.
La política solo consulta y devuelve una decisión con motivo obligatorio.
El controlador discrimina acciones semánticas, nunca nombres o clases de modos.

| Acción | Precondición y efecto |
|---|---|
| START_PLAN | Sin ciclo/plan; `nuevo_ciclo=True`; crear ciclo y resolver/aplicar raíz. |
| REOPTIMIZE | Plan existente; `nuevo_ciclo` booleano obligatorio; abandonar el plan y resolver/aplicar raíz en el mismo i. |
| EXECUTE_NODE | Seguimiento habilitado, acierto observado y nodo esperado explícito; aplicar ese nodo una vez. |
| CLOSE_AND_RESTART | Ciclo/plan existente y `nuevo_ciclo=True`; liquidar, comprobar, terminar ciclo, fijar referencia y resolver/aplicar raíz en el mismo i. |
| ERROR | Detener y capturar la causa, sin decisiones nuevas. |

No existe HOLD. Una decisión ilegal produce error antes de operar. El campo
opcional `umbral` solo captura una comprobación: referencia, U, objetivo
absoluto y delta real; no compara umbrales ni implementa ProfitTarget.

## Tiempo, estado y unidades

El recorrido conserva `range(H, len(velas)-N)`, cierre de `velas[i-1]`,
timestamp de `velas[i]` e histórico `velas[i-H:i]`. No entrega OHLC futuros al
controlador. Se validan i consecutivos, timestamps estrictamente crecientes,
histórico ordenado anterior al instante y concordancia entre el último cierre
del histórico y la cotización actual. No se exige cadencia temporal constante.
Una llamada directa al controlador admite histórico vacío, como los oráculos
de 011A. No se liquida automáticamente al terminar el histórico.

Cada ejecución tiene un UUID; los ciclos y planes usan contadores separados
dentro de ese ámbito. La raíz tiene k=0; k=-1 en una vista en preparación indica
que aún no se ha aplicado. El origen físico, lógico y timestamp del plan se
conservan. Las transiciones reemplazan estados congelados y preservan los
anteriores en los registros. Un ciclo puede sobrevivir a varias reoptimizaciones.
Su referencia Decimal es el equity real antes del primer k=0, o después de
liquidar y antes del nuevo k=0. Los generadores reciben el equity contemporáneo,
no esa referencia histórica.

La observación seguida se compara con ambos bid/ask del k esperado mediante
ComparadorPrecios con tolerancia Decimal cero. No hay cuantización de precios,
cercanía, deducción por PL ni reinterpretación de una desviación como fallo.
Ambigüedad, nodo inexistente o precio fuera del árbol detienen el escenario.
Con `requiere_clasificacion=False`, un precio válido fuera de las ramas puede
reoptimizar: la clasificación no gobierna la decisión. Un spread observado
variable no se rechaza por sí mismo. La rama de fallo se calcula con la simetría
y el spread configurado de la referencia.

Se preservan q=.00001, rejilla=.01 y máximo=.10 de apertura nueva, constantes
efectivas del backend actual. Otros valores de q/máximo se rechazan para evitar
aparentar una parametrización que el backend no propaga. Spread y R se expresan
en precio; volúmenes en lotes; PL/BN/EQ en puntos por lotes, sin conversión a
moneda. Solo se normalizan residuos de lotes a la rejilla cuando son <=1e-8;
cantidades fuera de ella se rechazan. None y curvas de cero permanecen distintos.

## Ejecución y evidencia

En cada i: valorar, observar, consultar una vez, validar, ejecutar y registrar
el estado posterior. El planificador crea un solver nominal nuevo por problema,
con posiciones restantes y BN acumulado reales. Continuar no vuelve a llamar
predictor, generadores ni solver. Liquidación y replanificación se completan sin
nueva observación y sin procesar la raíz recién creada como otro acierto.

Cada posición virtual se identifica por su índice en la tupla ORIGINAL de
ResultadoSolver.posiciones, dentro de su plan. Las previas se comprueban contra
los tickets ordenados por AdaptadorLP y sus atributos; las nuevas reciben el
ticket devuelto efectivamente por Market. Los vínculos son snapshots inmutables:
cierre parcial conserva ticket, cierre total lo marca inactivo. Nunca se usa el
índice de una lista de posiciones abiertas que cambió por un cierre.

EjecutorPlan valida entradas/salida, historia de aperturas/cierres, cantidades,
precios, correspondencias e inventario antes de operar. También mantiene su
propio registro de nodos intentados y planes invalidados: un snapshot histórico
no autoriza repetir un nodo ni revivir un plan abandonado, aunque no tuviera
operaciones. Todos los modos futuros reutilizarán este ejecutor.

Tras ejecutar un nodo se comparan PL posterior, delta BN del nodo y EQ posterior
con pl0/bn0/eq0 o las magnitudes (k,a). BN del DTO es realizado en ese nodo, no
BN acumulado. EQ incluye el BN previo una sola vez. La cota del DTO redondeado
a centésimas es .005001; los oráculos y la integración exacta usan 1e-6. La
liquidación comprueba inventario vacío, PL=0, transferencia PL->BN y EQ continuo
con 1e-6. No reinicia Market ni elimina su historial.

TrackingRecord conserva índices, precio/histórico, antes/después, decisión,
observación, ciclos/planes, fases ordenadas con sus snapshots, operaciones
propuestas/confirmadas, tickets, configuración y error. Los planes conservan
inputs preparados incluso si no se obtuvo un problema, y las referencias
ORIGINALES de ProblemaSolver/ResultadoSolver cuando existen. Nunca se copian
contextos LP o variables. Esos DTO públicos existentes son superficialmente
frozen: sus consumidores deben tratarlos como solo lectura; no se exponen a la
policy. Los snapshots escalares de consulta sí son recursivamente inmutables.

INFEASIBLE, ausencia de solución o status no utilizable son errores fatales en
012A; FEASIBLE se conserva con ese status, sin etiquetarlo OPTIMAL. Los errores
de ejecución no prometen rollback: quedan propuestas, operaciones confirmadas
y estado realmente observado. Si falta valoración, se conserva None junto al
error, no un cero. TrackingExecutionError.record y controlador.registros
permiten consultar el intento fallido. Los instantes posteriores no se ejecutan.

`tracking.captura.dibujar_plan(plan, ...)` pasa los DTO originales a ForexDrawing.
`dibujar_evolucion(registros, ...)` crea una proyección independiente del
EstadoControlador existente para EquityDrawing. Ambas fijan `mostrar=False`;
no se dibuja durante el control ni se resuelve otra vez. El llamador cierra sus
figuras. Los PNG de los tests se crean únicamente en directorios temporales.

## Pruebas y aceptación

Desde la raíz, sin instalar dependencias:

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/tracking"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/tracking -v
```

Se usa unittest y descubrimiento explícito. No se añade `tests/tracking/__init__.py`
para evitar colisión con el paquete de producción `tracking` al descubrir desde
tests. No se añaden parches sys.path ni se modifica el entorno.

| Requisitos | Tests/evidencia de aceptación |
|---|---|
| REQ-A01 / A-T01 | Dos clases de policy de prueba; decisiones explícitas y combinaciones ilegales. |
| REQ-A02 / A-T02 | i físico/lógico, k, UUID/ciclo/plan, reoptimización dentro/fuera de ciclo y snapshots inmutables. |
| REQ-A03 / A-T05 | Continuar sin predecir/resolver; replanificación sin repetir nodo; liquidación, referencia y raíz ordenadas en un i. |
| REQ-A04 / A-T03 | Acierto/fallo bid/ask exactos, cercanía rechazada, ambigüedad, ramas incompletas, saltos y reloj; modo sin clasificación. |
| REQ-A05 / A-T04 | Varias previas y nuevas, BUY/SELL, cierres parciales/totales, inventario mutable, duplicados y snapshots de planes abandonados. |
| REQ-A06 / A-T06 | Infactible/None/status no utilizable, errores parciales/valoración, reconciliación, tickets/volúmenes y detención. |
| REQ-A08 / A-T07 | Contabilidad manual, BN inicial, referencia de ciclo frente a EQ contemporáneo, prefijo causal y fin sin liquidación. |
| REQ-A07 / A-T08 | None/cero, captura, evidencia opcional de umbral, DTO originales, figuras sin re-resolver y dos instancias reales independientes. |
| A-T09 | Regresiones existentes y comparación SHA-256 de los archivos anteriores a esta entrega. |

La integración nueva real usa la configuración aprobada de 011A: objetivo SUMA,
Ta=None, TrayectoriaFalloPropuesta, PredictorFijo SUBE, N=5, H=10, BID inicial
1.25000, R=.00100, spread=.00012, SCIP. Se sigue un plan desde k=0 hasta k=5,
se comprueba manualmente cada estado y se reconstruyen dos figuras sin otro
solve. Timestamps sintéticos desde 24/12/2026 08:00, un minuto; sin semillas ni
datos externos. Dos ejecuciones N=1 prueban aislamiento. Los demás DTO forzados
son dobles expresamente identificados, no soluciones atribuidas al optimizador.

Entorno verificado: Python 3.11.2 (`env311`), OR-Tools 9.15.6755,
SCIP 10.0.0/SoPlex 8.0.0, Matplotlib 3.10.9 y NumPy 2.4.6.
No se instalaron dependencias.

Comandos de regresión nominal y del motor 011B:

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/backtest;$PWD/tests/experiments"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/backtest -v
& ./env311/Scripts/python.exe -B -m unittest test_backtest_experiments -v
& ./env311/Scripts/python.exe -B tests/market/test.market.py
```

La selección ampliada se ejecutó en memoria con este agregador, usando
PYTHONPATH `src;tests/differences_solver;tests/backtest_trip` y backend Agg:

```python
import unittest

directorios = ['tests/common', 'tests/trayectorias', 'tests/drawing',
               'tests/tree/following_tree', 'tests/backtest_tree']
modulos = ['test_configuracion_numerica_solver', 'test_equivalencia_modelos',
           'test_contrato_trayectorias_drawing',
           'test_estrategia_maximizar_equity_con_trayectoria_fallo',
           'test_controlador_acierto_fallo']
suites = [unittest.TestLoader().discover(p) for p in directorios]
suites += [unittest.defaultTestLoader.loadTestsFromName(n) for n in modulos]
result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(suites))
raise SystemExit(not result.wasSuccessful())
```

| Selección | Resultado de esta entrega |
|---|---|
| Tests nuevos 012A | 35 correctos, 43.327 s, incluida integración real y reconstrucción sin GUI. |
| Todos los tests de tests/backtest (011A) | 30 correctos, 1697.270 s; siete métodos de integración reales, incluidos los ocho microescenarios/24 intentos. |
| test_backtest_experiments (011B) | 11 correctos, 61.751 s; sin apertura de Word. |
| Market, archivo test.market.py | 18 correctos, .010 s. |
| Agregador ampliado | 134 entradas en 371.609 s: 132 correctas, 1 fallo histórico y 1 error histórico de carga; ninguna omitida. |
| Sintaxis y whitespace nuevos | AST de 13 archivos Python correcto; sin whitespace final. |
| Separación arquitectónica | BackTestTracking y ControladorMPCTracking heredan directamente de object. |

Los tests del motor 011B usan sus temporales propios y no ejecutan la campaña
persistente E01–E08 ni abren Word. Se registran por separado las ejecuciones
intermedias de desarrollo: las últimas ampliaciones añadieron precio ausente,
soluciones estructuralmente inválidas, fin de plan y replanificación sobre fallo.
Un test adicional usa un generador deliberadamente infactible con solver real
N=1 para comprobar status/evidencia/detención; no es una campaña nominal válida.

Se compararon SHA-256 de los 176 archivos preexistentes en src/tests/docs/specs:
ninguno cambiado. El diff de archivos ya versionados mantiene exactamente los
8 archivos, 330 inserciones y 193 borrados del estado inicial del propietario;
los cambios de 012A son únicamente archivos nuevos. Referencias de las clases
protegidas, antes y después:

```text
src/back_test/backtest.py
89C712CF0A00EE99EF648338155FD4356B58812EA5CABE226DE27B8539FE5C33
src/mcpa/controlador.py
89597072FA6DC159B18B25CEFD8E5504E589627C5846CACAB81562E83DA32ADC
```

La validación de cierre de 012A no equivale a declarar superada la suite histórica
completa: las dos incidencias siguientes siguen abiertas.

## Incidencias y límites

- Durante la construcción del ejecutor se reprodujeron dos fallos de reutilización
  de snapshots históricos, incluso para nodos sin operaciones. Se corrigieron con
  invalidación y control de nodos intentados dentro del ejecutor; sus dos tests
  permanecen como regresión de 012A.
- Un test nuevo instanció inicialmente la estrategia sin su objetivo obligatorio.
  Se corrigió el fixture para pasar ObjetivoEquity.SUMA; no se cambió la estrategia.
- Incidencia histórica de carga: tests/backtest_tree/test_controlador_robusto.py,
  línea 1540, IndentationError. El primer agregador mediante loadTestsFromName
  se interrumpió al importar ese archivo. Se sustituyó por discover para registrar
  la incidencia y ejecutar los demás tests, sin tocar el archivo protegido.
- Fallo histórico confirmado en
  `TestEstrategiaEquity.test_restricciones_exactas_y_equity_decreciente`, línea
  256: `lp.NumConstraints()` devuelve 6 frente a 4 esperadas. Se conserva el test
  y la formulación; no se cambian expectativas para presentar una suite verde.
- `git diff --check` global señala whitespace previo en
  `src/lp_model/differences_solver_estrategias.py:672`, dentro del cambio del
  propietario. Su hash no cambia y no se corrige fuera de alcance. Los archivos
  Python nuevos pasan la comprobación independiente de whitespace.
- El encabezado de 012A conserva la ruta anterior sin el prefijo `012A `;
  se ha leído el archivo real indicado por el propietario, sin modificar la spec.
- No se implementan políticas de producción de 012B/C/D, campañas de 012E,
  documentación definitiva 012F/G, skill, aprendizaje ni operaciones reales.
  No se hace commit/push ni se declara cerrada la fase global del backtest.
