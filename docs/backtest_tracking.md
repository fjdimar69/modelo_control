# BackTestTracking y ControladorMPCTracking

Referencia del backtest nominal de seguimiento implementado en SPEC-012A–012E.
Revisión documental: 26/12/2026, SPEC-012F. Base Git:
`a9fdf8cf928ccec7d3381af96fe0c8d0d86f2995`, **con cambios locales**.
Los resultados citados corresponden a esa copia de trabajo validada, no al
contenido limpio del commit. En 012F no se ejecutan ejemplos, tests ni campañas;
se contrastan fuentes y resultados existentes.

## 1. Finalidad, alcance y comparación con el legado

[BackTestTracking](../src/back_test/backtest_tracking.py) recorre una serie de
velas y entrega precio e histórico causal al
[ControladorMPCTracking](../src/mcpa/controlador_tracking.py). Este conserva
Market, consulta una TrackingPolicy y coordina planificación, ejecución y
captura. La estrategia temporal se inyecta por composición. Las clases nuevas
no heredan ni llaman al BackTest o ControladorMPC originales.

La arquitectura paralela permite contrastar el modo clásico con el legado,
añadir seguimiento por nodos sin modificarlo y separar decisiones temporales de
la formulación del MILP. Un único ejecutor aplica las operaciones de todos los
modos y permite conservar evidencia del plan abandonado y de los hechos reales.
Esto aporta trazabilidad; no demuestra rentabilidad, superioridad ni estabilidad
formal del control.

| Aspecto | Referencia original | Arquitectura de tracking |
|---|---|---|
| Recorrido/orquestación | BackTest / ControladorMPC | BackTestTracking / ControladorMPCTracking |
| Modo clásico | Nueva optimización y ejecución k=0 en cada instante | RecedingHorizonTracking reproduce ese comportamiento nominal |
| Seguimiento | La referencia comparada ejecuta k=0 | El contrato común permite aplicar un nodo de acierto del plan activo |
| Generación matemática | Predictor, generadores, estrategia y DifferencesSolver | Reutiliza esos componentes, sin reformularlos |
| Mercado | Estado real de posiciones y BN | Una instancia persistente dentro de cada escenario; escenarios independientes |
| Presentación | Interfaces de dibujo existentes | Consumidores externos de los registros; sin dibujo obligatorio en el backtest |
| Error del solver | El original puede registrar infactibilidad y continuar | El escenario nuevo se detiene y conserva evidencia; no se exige equivalencia en errores |

La equivalencia nominal de 012B se comprobó ejecutando ambos sistemas: ocho pares
de escenarios, 24 instantes por sistema, sin divergencias de decisiones,
objetivo o Market. No es una afirmación de equivalencia para toda entrada
posible ni una autorización para cambiar el legado. Véase
[evidencia comparativa de 012B](tracking_012b.md).

Este documento describe infraestructura, contratos y uso. La referencia de
algoritmos y jerarquía de policies será [tracking.md](tracking.md), **enlace
previsto pendiente de SPEC-012G**; ese archivo todavía no existe. No se crea en
012F. Tampoco existe `docs/backtest.md` en la copia revisada: los documentos del
legado disponibles son [backtest_debug.md](backtest_debug.md) y
[backtest_experiments.md](backtest_experiments.md), que se conservan.

## 2. Componentes y dependencias reales

```mermaid
classDiagram
    BackTestTracking --> SerieVelasBase : serie.velas()
    BackTestTracking --> ControladorMPCTracking : ejecutar()
    SerieVelasBase <|-- SerieVelasSimple
    ControladorMPCTracking *-- Market
    ControladorMPCTracking *-- PlanificadorTracking
    ControladorMPCTracking *-- EjecutorPlan
    ControladorMPCTracking --> TrackingPolicy : inyectada / decidir(contexto)
    ControladorMPCTracking --> TrackingContext
    ControladorMPCTracking --> TrackingDecision
    ControladorMPCTracking --> TrackingRecord
    TrackingRecord --> CycleState
    TrackingRecord --> OptimizationPlanState
    OptimizationPlanState --> PlanView
    OptimizationPlanState --> ProblemaSolver
    OptimizationPlanState --> ResultadoSolver
    PlanificadorTracking --> PredictorBase
    PlanificadorTracking --> CalculadorTrayectoriaBase
    PlanificadorTracking --> AdaptadorLP : posiciones reales restantes
    PlanificadorTracking --> DifferencesSolver
    DifferencesSolver --> SolverEstrategia : objetivo y restricciones
    EjecutorPlan --> Market : abrir / cerrar / valorar
    EjecutorPlan --> PositionBinding : posicion virtual / ticket
    ForexDrawing --> ProblemaSolver
    ForexDrawing --> ResultadoSolver
    EquityDrawing --> EstadoControlador : proyeccion nueva de registros
    ProfitTargetDrawing --> TrackingRecord
```

Las flechas de policy representan consulta, no acceso a Market o al solver.
`TrackingPolicy` expone `requiere_clasificacion` y `decidir(contexto)`; recibe
datos de consulta y devuelve una decisión. `SolverEstrategia` tiene otra
responsabilidad: formular restricciones y objetivo matemáticos. No son el mismo
patrón aplicado al mismo problema.

| Componente y fuente | Responsabilidad |
|---|---|
| [BackTestTracking](../src/back_test/backtest_tracking.py) | Recorrido causal, histórico H y margen de horizonte N; ejecución de un solo uso |
| [ControladorMPCTracking](../src/mcpa/controlador_tracking.py) | Orquestación de una observación; IDs, fases, consulta, transición y registro |
| [TrackingPolicy](../src/tracking/policy.py) | Elegir una acción temporal mediante el contrato común |
| [PlanificadorTracking](../src/tracking/planificador.py) | Predictor, ramas, Ta/Tf, adaptación, resolución y conservación del problema/resultado |
| [AdaptadorLP](../src/mcpa/adaptador_lp.py) | Traducir posiciones abiertas a CompraPasada/VentaPasada ordenadas por ticket |
| [EjecutorPlan](../src/tracking/ejecutor.py) | Validar solución/decisión/inventario, vincular tickets y aplicar un nodo o liquidación |
| [Contratos](../src/tracking/contracts.py) | Contexto, decisiones, snapshots, ciclo, plan, fases, operaciones y errores |
| [Captura](../src/tracking/captura.py) | Snapshots escalares, configuración declarativa y adaptación a los dibujos existentes |
| [Market](../src/market/market.py) | Única fuente de posiciones y magnitudes efectivamente realizadas |

## 3. API, configuración y ejemplo de uso

### BackTestTracking

```python
BackTestTracking(serie, controlador, n_historico=10)
```

`serie.velas()` debe entregar una colección indexable de velas compatibles con
`common.Candle`; `controlador` proporciona `n_horizonte`, `registros` y
`ejecutar(instante, precio_actual, timestamp, historial)`. H=`n_historico` debe
ser un entero positivo, no booleano.

- `ejecutar()` recorre `range(H, len(velas) - N)` y devuelve la tupla de registros
  del controlador. No devuelve un informe ni una lista de posiciones.
- `registros` permite consultar esa misma evidencia a través del controlador.
- Repetir `ejecutar()` sobre el mismo backtest, o iniciarlo con un controlador
  que ya contiene registros, produce `RuntimeError`.
- Si la serie no proporciona observaciones en ese rango, no se inventan velas
  ni decisiones; el resultado puede estar vacío.

### ControladorMPCTracking

```python
ControladorMPCTracking(
    predictor, calculador_trayectoria_acierto, calculador_trayectoria_fallo,
    n_horizonte, spread, estrategia, policy,
    pip_size=Decimal('0.00001'), lots_max=0.1, solver_name='SCIP',
)
```

N=`n_horizonte` es un entero positivo. `policy` es una instancia de
`TrackingPolicy`, con `requiere_clasificacion` booleano. Los generadores son
componentes con `calcular(...)` o `None`; ausencia no equivale a trayectoria de
ceros. La estrategia llega configurada, incluido su objetivo. `spread` es un
Decimal positivo finito. El backend actual exige escala `.00001` y máximo `.1`;
el ejecutor utiliza rejilla `.01` lotes. No son parámetros libres que permitan
simular otra escala cambiando únicamente esta llamada.

`ejecutar(instante, precio_actual, timestamp, historial) -> TrackingRecord`
procesa una observación. El precio es `common.Price` o su subclase
`market.Price`, con bid/ask Decimal; el timestamp es `datetime` y el histórico
contiene velas anteriores. Un error del intento queda registrado y se propaga
como `TrackingExecutionError`, cuyo atributo `record` conserva la evidencia.
Una llamada posterior a un controlador detenido produce `RuntimeError`.

| Propiedad pública | Valor consultable |
|---|---|
| `n_horizonte` | N configurado |
| `market` | Instancia de Market del escenario |
| `ejecucion_id` | Identificador UUID de la ejecución |
| `registros` | Tupla de TrackingRecord |
| `planes` | Tupla con el último estado archivado de cada plan, también intentos fallidos |
| `ciclos` | Tupla con el último estado de cada ciclo |
| `detenido` | Indica error que impide seguir ejecutando |

El constructor crea `Market()` nuevo. La propiedad `market` permite consultar o
preparar estado inicial mediante su API; no hay argumento `initial_balance` ni
`reset()` en este controlador. ProfitTarget rechaza posiciones abiertas al
iniciar su ciclo bajo el contrato aprobado. No se debe mutar Market durante la
preparación/ejecución de un nodo ni reutilizar sus componentes entre escenarios.

Las clases nuevas **no tienen parámetro `debug` ni `mostrar`**. No llaman a los
dibujadores. El planificador llama al solver con `verbose=False`. Para captura
sin GUI, usar los registros y configurar `MPLBACKEND=Agg` en el consumidor.

### Ejemplo mínimo y elección de modo

Ejemplo comprobado por lectura de las firmas e imports actuales, **no ejecutado
en 012F**. Ejecutarlo sí invoca el MILP. Los valores corresponden a la referencia
aprobada; no se atribuyen resultados numéricos a este fragmento.

Desde la raíz, el entorno de imports utilizado por el proyecto es:

```powershell
$env:PYTHONPATH="$PWD/src"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
```

```python
from datetime import datetime
from decimal import Decimal

from back_test.backtest_tracking import BackTestTracking
from back_test.serie_velas_simple import SerieVelasSimple
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from mcpa.controlador_tracking import ControladorMPCTracking
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from predict_ia import PredictorFijo
from tracking.receding_horizon_tracking import RecedingHorizonTracking
from tracking.success_path_tracking import SuccessPathTracking
from tracking.profit_target_tracking import ProfitTargetTracking

N, H = 5, 10
R, spread = Decimal('.00100'), Decimal('.00012')
fabricas_policy = {
    'mpc': RecedingHorizonTracking,
    'aciertos': SuccessPathTracking,
    'beneficio': lambda: ProfitTargetTracking(Decimal('4.00')),
}

def crear_controlador(policy):
    return ControladorMPCTracking(
        predictor=PredictorFijo(['SUBE'] * N, R, spread),
        calculador_trayectoria_acierto=None,
        calculador_trayectoria_fallo=TrayectoriaFalloPropuesta(),
        n_horizonte=N, spread=spread,
        estrategia=EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
        policy=policy,
        pip_size=Decimal('.00001'), lots_max=.1, solver_name='SCIP',
    )

controlador = crear_controlador(fabricas_policy['beneficio']())
serie = SerieVelasSimple(
    p0=Decimal('1.25000'),
    secuencia=[1, 0] * 5 + [1, 1] + [1] * N,
    spread=spread, step=R, t0=datetime(2026, 12, 24, 8), intervalo=1,
)
backtest = BackTestTracking(serie, controlador, n_historico=H)
registros = backtest.ejecutar()
# Consultas del contrato; un escenario nuevo necesita instancias nuevas.
planes, ciclos = controlador.planes, controlador.ciclos
```

`SerieVelasSimple` genera una vela terminal adicional. El prefijo alterno tiene
suma cero; los dos movimientos observados permiten M=3. Los N movimientos
auxiliares permiten el margen del recorrido, pero no se entregan al predictor
como futuro disponible. U pertenece exclusivamente a `ProfitTargetTracking`:
es Decimal positivo finito, con `unidad='puntos_lote'` por defecto. Los otros
dos modos no reciben U ni se agrega U a la estrategia o al solver.

## 4. Cronología, ejecución por nodo y contabilidad

### Reloj e identidades

En cada iteración física i, el backtest utiliza `velas[i-1].close` como precio,
`velas[i].timestamp` como instante y `velas[i-H:i]` como histórico. El índice
lógico `indice_logico` comienza en cero y cuenta intentos registrados. M es el
número de observaciones reales; un camino explícito tiene M-1 movimientos.
N es el horizonte de cada optimización y no la duración del backtest.

El nodo esperado del plan activo es `k = i - plan.origen_i`. La raíz de un plan
nuevo es k=0. Un mismo i puede observar un k del plan antiguo y ejecutar k=0 de
otro plan. El nuevo k=0 no genera otra observación ni una segunda consulta a la
policy en ese i.

Los IDs internos tienen forma `<ejecucion_id>:C0` y `<ejecucion_id>:P0`.
El informe identifica los planes como O, pero el sufijo real del ID usa P.
Los ciclos y planes guardan origen físico y lógico; el plan conserva timestamp
y N. Los números de ticket identifican posiciones de Market y no sustituyen
los IDs de ciclo/plan.

### Secuencia común

```mermaid
sequenceDiagram
    participant B as BackTestTracking
    participant C as ControladorMPCTracking
    participant M as Market
    participant P as TrackingPolicy
    participant L as PlanificadorTracking
    participant A as AdaptadorLP
    participant S as DifferencesSolver
    participant E as EjecutorPlan
    B->>C: ejecutar(i, precio, timestamp, historial)
    C->>C: validar entrada y reloj
    C->>M: valorar antes de operar
    C->>C: observar nodo y clasificar si corresponde
    C->>P: decidir(TrackingContext)
    P-->>C: TrackingDecision
    C->>E: validar_decision(...)
    alt EXECUTE_NODE
        C->>E: ejecutar_nodo(plan, k, ...)
        E->>M: operaciones del nodo observado
    else START_PLAN / REOPTIMIZE / CLOSE_AND_RESTART
        C->>C: invalidar plan anterior
        opt CLOSE_AND_RESTART
            C->>E: liquidar(...)
            E->>M: cerrar posiciones restantes y conciliar
        end
        opt decision.nuevo_ciclo
            C->>M: medir referencia antes del nuevo k=0
            C->>C: archivar ciclo anterior y crear CycleState
        end
        C->>L: preparar(plan, precio, historial, Market, ...)
        L->>L: predictor y generadores Ta/Tf
        L->>A: traducir(posiciones abiertas)
        L->>S: solve(Ta, Tf, bn_acumulado, verbose=False)
        S-->>L: problema / resultado y status
        L-->>C: OptimizationPlanState
        C->>E: vincular(plan) y ejecutar_nodo(..., 0, ...)
        E->>M: operaciones k=0 y conciliacion
    end
    C->>M: valorar despues
    C-->>B: TrackingRecord con fases y operaciones
```

El diagrama resume el camino nominal. La captura registra `valoracion` antes
de `consulta_policy`; la clasificación que utiliza la policy ocurre entre
ambas. En caso de excepción, el controlador registra la fase de error y lanza
`TrackingExecutionError` en lugar de devolver un resultado nominal.

Crear un plan llama al predictor con copias del precio e histórico y obtiene N
precios de acierto. El planificador construye la rama de fallo en cada k con
`bid_f = 2 * bid_anterior_acierto - bid_acierto`, y ask con el spread configurado.
Los generadores reciben el EQ real contemporáneo, origen físico, precios y
posiciones abiertas copiados. `AdaptadorLP.traducir()` utiliza únicamente los
lotes restantes, ordenados por ticket, y el problema recibe BN acumulado real.
Al seguir un nodo no se vuelve a predecir, generar Ta/Tf ni resolver.

### Tickets, cierres y reconciliaciones

`PositionBinding.posicion` referencia el índice original de
`ResultadoSolver.posiciones`; `ticket` es la posición real asociada. Las
posiciones previas del resultado, con apertura en -1, se contrastan con las
entradas del problema y los snapshots reales. Una apertura posterior añade el
ticket efectivamente creado. Un cierre parcial conserva ticket y saldo; un
cierre total desactiva su vínculo. No se usa un índice de una lista de abiertas
que pueda haber cambiado tras cerrar posiciones.

El ejecutor prepara y valida todo el nodo antes de operar. Solo ejecuta k=0 o
la rama de acierto de un nodo autorizado. Las operaciones de otras ramas son
contrafactuales del plan; su presencia en el resultado no acredita ejecución
real. Se prohíben nodos repetidos, no consecutivos y snapshots de planes ya
invalidados, incluso cuando un nodo no tenía operaciones.

Market conserva BN realizado y PL flotante; su EQ es BN acumulado más PL. El
snapshot conserva EQ real y BN como Decimal; `MagnitudesMarket` proporciona
PL, BN y EQ en float. Tras aplicar exactamente un nodo, el ejecutor
contrasta PL posterior, **incremento de BN de ese nodo** y EQ posterior con
`pl0/bn0/eq0`, o con `pl(k,'a')/bn(k,'a')/eq(k,'a')`. No sustituye BN acumulado
por el BN del nodo ni confunde EQ previo con el valor posterior teórico.

En liquidación explícita comprueba que no quedan posiciones abiertas, PL=0,
incremento de BN equivalente al PL previamente flotante y EQ conservado entre
ambas fases. La reapertura posterior puede reducir EQ por el spread y se
registra por separado. Estas reconciliaciones no garantizan transacciones
atómicas: si falla la segunda operación, se conserva la primera confirmada.

## 5. Ciclo de vida de planes y ciclos

`PlanView` nace en `preparando`, con k=-1; después de resolver/vincular se aplica
k=0 y el plan queda activo con ese nodo registrado. Al sustituirlo se archiva
como `abandonado`; una excepción lo marca `error`. `planes` conserva su último
estado y cada TrackingRecord conserva las referencias antes/después del intento.

`CycleState` distingue `activo`, `terminado` y `error`, con referencia y motivo
de fin. En modo clásico hay un ciclo por optimización; en SuccessPath, un ciclo
por plan; en ProfitTarget, un ciclo de beneficio puede abarcar varios planes.
En este último, reoptimizar por fallo o por horizonte sin umbral no modifica
la referencia. Los algoritmos detallados corresponden a la futura
[documentación de policies de 012G](tracking.md), todavía pendiente.

`eq_referencia` es EQ(0) real antes del primer k=0 del ciclo. Ta/Tf son perfiles
calculados para cada problema desde sus entradas vigentes. La referencia del
ciclo no se pasa a los generadores en sustitución del equity contemporáneo.
Por ello, reoptimizar un plan no equivale a volver a medir la referencia de
beneficio. El coste de aperturas posteriores se refleja en EQ real respecto de
la referencia anterior a abrir.

Cuando se liquida por U, el orden del mismo i es: comprobación previa,
liquidación, referencia del ciclo nuevo, resolución y nuevo k=0. No se crea otro
Market, no se pone BN a cero y no se vuelve a comprobar U en la raíz recién
creada. Terminar la serie tampoco ejecuta una liquidación, expiración o reinicio
artificial. Un ciclo activo al acabar permanece abierto en la evidencia.

## 6. Causalidad, unidades y estados excepcionales

El reloj exige i físico consecutivo y timestamps estrictamente crecientes.
Cada timestamp del histórico debe preceder al de decisión, y el histórico estar
ordenado. Cuando hay histórico, su último cierre debe coincidir con el precio
actual. `PredictorFijo` repite un patrón relativo al precio actual y no consulta
el futuro real. El backtest conserva velas posteriores en la serie, pero no las
entrega en el contexto de la decisión actual.

En los modos que siguen planes, `observar()` compara bid **y** ask con Pka/Pkf,
mediante `ComparadorPrecios` con tolerancia Decimal(0) en precio. Coincidencia
con ambos nodos, con ninguno, ramas incompletas o saltos temporales producen
error. No se elige la rama más cercana ni por signo del beneficio.

El modo clásico recibe `UNCLASSIFIED` sin utilizarlo como condición de decisión.
`rama_anterior_observada` conserva un diagnóstico compatible con el legado:
compara BID del sucesor inmediato y da prioridad a acierto si ambos BID
coinciden. Ese diagnóstico no convierte la clasificación estricta en opcional
para SuccessPath/ProfitTarget. `Event.END` describe rebasar un horizonte en el
observador, no el fin físico de la serie. No existe `Event.UMBRAL`: la evidencia
del umbral está en `ThresholdCheck`, la decisión y las fases.

| Magnitud/control | Contrato implementado |
|---|---|
| BID, ASK, R, spread | Decimal, en unidades de precio; bid/ask positivos finitos y ask > bid |
| Escala del modelo y Market | q=`0.00001`; no inferir otra convención de pip del instrumento |
| Lotes | Rejilla `.01`, máximo de apertura `.10`, tolerancia `LOT_TOL=1e-8` |
| PL, BN, EQ y U | Unidades nativas con esa escala, denominadas `puntos_lote` en ProfitTarget; documentación histórica también usa pips × lotes |
| DTO del solver | Reconciliación `.005001` por redondeo público a centésimas; no es una tolerancia de precio o de U |
| Liquidación real | Reconciliaciones BN/EQ a `1e-6` |
| Comparación de U | Decimal exacto, umbral inclusivo; sin redondear un valor inferior para alcanzarlo |

`PlanificadorTracking` conserva tanto `OPTIMAL` como `FEASIBLE` si recibe una
respuesta utilizable. `FEASIBLE` no certifica óptimo. Otros estados, respuesta
ausente o solución inválida producen error. El motor de experimentación añade
un requisito más estricto: un plan con status distinto de 0 (`OPTIMAL`) invalida
el escenario nominal y no se dibuja como solución válida de esa decisión.

Entradas inválidas, precio fuera del árbol, infactibilidad, desajustes de tickets,
cantidades o reconciliación detienen el escenario nuevo. Se archivan plan/ciclo
en error y se conservan propuestas, operaciones confirmadas y valoración
posterior disponible. Si no puede valorarse, las magnitudes están ausentes;
no son cero. El controlador no relaja restricciones, reutiliza un plan previo,
reintenta otro problema ni garantiza rollback. Otro escenario independiente sí
puede producir evidencia diagnóstica, pero una campaña con incidencias queda
marcada como `NO VALIDADA`.

Puede haber óptimos alternativos con decisiones diferentes. Compartir valor
objetivo no prueba igualdad de operaciones o trayectoria posterior de Market.
La comparación de 012B no encontró divergencias en sus ocho pares; no establece
unicidad general ni introduce desempates. El backend está limitado a la escala,
volumen y contratos implementados; este flujo nominal no incorpora control
robusto, calibración del radio ni aprendizaje.

## 7. Captura, dibujo y motor de experimentación

### Evidencia disponible

Los dataclasses de [contracts.py](../src/tracking/contracts.py) son congelados.
`TrackingContext` proporciona vista de plan, ciclo, precio, mercado y observación
sin referencias a posiciones vivas de Market. `TrackingRecord` conserva:

- Identidad de ejecución, i físico/lógico, timestamp, precio e histórico copiado.
- Snapshots antes/después; ciclos y planes antes/después; observación y decisión.
- `fases`, `propuestas` y `operaciones` confirmadas con tickets/lotes/precios.
- `comprobacion_umbral`, configuración declarativa y error cuando existe.

`ThresholdCheck` guarda `referencia`, `U`, `objetivo_absoluto` y
`delta_observado` cuando efectivamente se consulta U. Su ausencia en fallo no
significa delta cero ni comprobación negativa. En un reinicio, fases como
`comprobacion_umbral`, `liquidacion`, `liquidado`, `referencia_ciclo` y
`ejecutado` comparten i pero mantienen orden y snapshots diferentes.

`OptimizationPlanState` conserva `ProblemaSolver` y `ResultadoSolver` originales,
status, trayectorias efectivas, BN inicial y posiciones previas capturadas.
Congelar el contenedor no implica copiar profundamente todos los objetos del
problema o del backend; los consumidores deben tratarlos como evidencia de
lectura. No se vuelve a resolver para recuperar sus dibujos.

En [captura.py](../src/tracking/captura.py), `estado_para_equity(record)` crea
una proyección nueva al DTO existente; `dibujar_plan(plan, **kwargs)` llama a
ForexDrawing con problema/resultado originales y `mostrar=False`;
`dibujar_evolucion(registros, **kwargs)` llama a EquityDrawing con índices
lógicos. Estos helpers no son métodos del controlador. No se debe repetir el
argumento `mostrar` que ya fijan internamente.

[ProfitTargetDrawing.draw](../src/drawing/profit_target_drawing.py) recibe
`registros`, y opcionalmente `indices`, `titulo`, `mostrar=True` y
`guardar_en=None`. Para uso sin GUI hay que pasar `mostrar=False`. Consume EQ
previa/posterior, ciclos, U capturado y eventos reales; no llama a Market ni a la
policy. Distingue referencias y objetivos por ciclo, reinicios en el mismo i,
comprobación en acierto, fallo sin comprobar y ciclos abiertos. Ausencias se
representan como huecos/avisos. Los segmentos entre muestras no declaran eventos
de ejecución intermedios. El dibujador exige U capturado único y positivo; no se
utiliza para añadir umbrales a los otros modos.

### API de campañas

El módulo [evaluate_backtest_tracking.py](../experiments/002-backtest/evaluate_backtest_tracking.py)
se importa sin ejecutar campañas ni abrir ventanas. Ofrece:

```text
Selection(id, description, config, policy, lots_grid=Decimal('.01'))
select(selections, *, allow_large=False)
reference_catalog()
evaluate_tracking(selections, *, results_dir=DEFAULT_RESULTS,
                  open_word=True, allow_large=False)
```

`config` utiliza `Config` de [evaluate_backtest.py](../experiments/002-backtest/evaluate_backtest.py),
accesible a través de `legacy()`. Incluye factorías de estrategia/generadores,
`predictor_factory(patron, R, spread)`, `patterns`, `paths`, N=`horizon`,
M=`steps`, H=`history`, precios/escala/lotes/backend, `t0` e intervalo.
`policy` admite instancia configurada o factoría. El adaptador también admite
instancias en los campos de estrategia/generadores que materializa con
`_fresh`; rechaza compartir un componente entre escenarios. Para múltiples
escenarios deben utilizarse factorías nuevas. `None` se conserva como ausencia.

Un ID base que expande varios caminos recibe sufijos E01, E02, etc. Los IDs se
validan y no pueden duplicarse. `paths=None` utiliza la enumeración SUBE/BAJA de
011B; para caminos largos se deben proporcionar rutas explícitas. Por defecto,
más de ocho escenarios o 24 observaciones requiere `allow_large=True`; el CLI
lo activa para el catálogo acotado aprobado de 22/124. No es una autorización
para ampliar automáticamente una campaña o cruzar parámetros.

El resultado es `EvaluationResult(document, cases, complete, figures, opening,
provenance)`, con propiedades `incidents` y `counts`. Cada `CaseResult` conserva
selección, escenario, registros, controlador, backtest, incidencias y consola.
Los slots posteriores a un error se dejan en `None`. Los contadores distinguen
observaciones, ciclos, planes, aciertos/fallos, liquidaciones y ciclos abiertos;
los intentos fallidos también pueden tener un ID de plan reservado.

El adaptador reutiliza Config/escenarios y utilidades internas de generación,
verificación, limpieza y apertura de 011B. Esta dependencia interna existe y
está cubierta por regresión; no constituye una API pública nueva de aquel motor.

### Invocación y configuración de referencia

Comando del CLI existente, documentado aquí y **no ejecutado en 012F**:

```powershell
$env:PYTHONPATH="$PWD/src"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& ./env311/Scripts/python.exe -B experiments/002-backtest/evaluate_backtest_tracking.py --no-open-word
```

Sin `--no-open-word`, solicita abrir Word una vez tras guardar/verificar/limpiar.
`--results-dir <ruta>` cambia el directorio padre de resultados. La ruta por
defecto es `experiments/002-backtest/resultados/tracking/<id>/informe.docx`.

| Parámetro aprobado | Valor |
|---|---|
| Estrategia / objetivo | EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA) |
| Ta | None |
| Tf | TrayectoriaFalloPropuesta(6., .5, .1, .001, .00012, .00001, 'f') |
| Tf efectiva para N=5 | EQ contemporáneo + (-1.12, -.24, 0, 0, 0), redondeada a cuatro decimales; no usa EQ_ref del ciclo |
| Precio, R, spread | BID0=1.25000; R=.00100; spread=.00012, Decimal |
| N / H | 5 / 10 |
| Escala / máximo / rejilla | .00001 / .10 / .01 lotes |
| Predictor / solver | PredictorFijo SUBE×5 o BAJA×5 / SCIP |
| U, solo ProfitTarget | Decimal('.88') o Decimal('4.00'), puntos_lote |
| Serie | Diez movimientos previos alternos, M-1 movimientos del caso y N auxiliares |
| Tiempo sintético | Serie desde 24/12/2026 08:00, un minuto; primera decisión física en i=10 |

Los parámetros históricos de Tf no se recalibran; sus offsets actuales se
documentan en [failure_trajectories.md](failure_trajectories.md). No hay datos
externos, entrenamiento ni semillas configuradas en este catálogo.

| Bloque | Caminos reales respecto al patrón fijo | M por caso | Observaciones |
|---|---|---|---:|
| R01–R08 | SS, SB, BS, BB; predictor SUBE y BAJA | 3 | 24 |
| S01–S06 | FAAF, AAAAAA, AAAAFA y sus simetrías | 5, 7, 7 por dirección | 38 |
| P01–P08 | U=.88: AAAAAA/FAAAAAA; U=4: AAAAAA/FFFAAAAA; ambas direcciones | 7, 8, 7, 9 por dirección | 62 |

En R, S/B significa SUBE/BAJA real. En S/P, A/F significa movimiento
favorable/contrario al patrón fijo. Es nomenclatura del catálogo; el controlador
clasifica con los precios observados, no con esas letras anticipadas.

### Informe y artefactos

Se produce un DOCX por campaña, con configuración, identidad de código/estado
local, bloques por instante, fases, operaciones y recuentos. Cada instante usa
ForexDrawing del plan pertinente. Continuar un nodo reutiliza la figura del
plan activo, identificando el nodo seguido; no representa otra optimización.
Cada escenario incluye EquityDrawing posterior a operar; únicamente ProfitTarget
incluye el gráfico adicional de referencia/objetivo.

Las imágenes se guardan en un directorio exclusivo de la ejecución, se
incrustan, se verifica ZIP/DOCX, orden/identificación y contenido de figuras, y
solo después se limpian los PNG propios. Se verifica otra vez antes de abrir.
Las rutas no sobrescriben informes anteriores. Si falla generación/verificación
o limpieza, se conserva evidencia y no se abre como definitivo. No se generan
JSON, CSV, PDF o informes Markdown auxiliares permanentes por campaña.

`opening.requested`, `sent`, `method`, `error` y `confirmed` distinguen intención,
solicitud enviada y confirmación de ventana. Una apertura fallida no convierte
la campaña de control en inválida; debe comunicarse junto con la ruta.

## 8. Inventario y resultados existentes

### Fuentes y naturaleza de las pruebas

| Fuente | Tipo y cobertura | Evidencia previa |
|---|---|---|
| [test_backtest_cycle.py](../tests/backtest/test_backtest_cycle.py), [test_predictor_fijo.py](../tests/backtest/test_predictor_fijo.py), [test_diagnostico_solver.py](../tests/backtest/test_diagnostico_solver.py), [test_backtest_three_steps.py](../tests/backtest/test_backtest_three_steps.py) | 011A: contratos/oráculos, diagnóstico y siete métodos de integración real, incluidos ocho microescenarios | 30 métodos correctos documentados en [backtest_debug.md](backtest_debug.md) |
| [test_backtest_experiments.py](../tests/experiments/test_backtest_experiments.py), [test_equity_drawing.py](../tests/drawing/test_equity_drawing.py) | 011B: API, aislamiento, datos originales, Word, limpieza/apertura, integración real y evolución con ausencias | 11 + 3 métodos correctos; campaña E01–E08: 24 intentos OPTIMAL y 32 figuras; [fuente](backtest_experiments.md) |
| [test_tracking_contracts.py](../tests/tracking/test_tracking_contracts.py), [test_tracking_execution.py](../tests/tracking/test_tracking_execution.py), [test_tracking_integration.py](../tests/tracking/test_tracking_integration.py) | A-T01–09: Strategy, causalidad, IDs, precio, ejecución por nodo, tickets, errores y captura; dobles e integración real separados | 35 métodos correctos; [fuente 012A](tracking_012a.md) |
| [test_receding_horizon_tracking.py](../tests/tracking/test_receding_horizon_tracking.py) | R-T01–07: cinco contratos y dos métodos reales; ocho pares original/nuevo y repetición limpia | 7 métodos correctos, sin divergencias; [fuente 012B](tracking_012b.md) |
| [test_success_path_tracking.py](../tests/tracking/test_success_path_tracking.py) | S-T01–12: diez contratos y cuatro métodos reales; catorce ejecuciones SUBE/BAJA y N=5/N=1 | 14 métodos correctos; [fuente 012C](tracking_012c.md) |
| [test_profit_target_tracking.py](../tests/tracking/test_profit_target_tracking.py) | P-T01–16: diecinueve unitarios/contratos y dos métodos reales, con diez casos | 21 métodos correctos; 78 instantes y 48 modelos OPTIMAL en 012D; [fuente](tracking_012d.md) |
| [test_backtest_tracking_experiments.py](../tests/experiments/test_backtest_tracking_experiments.py), [test_profit_target_drawing.py](../tests/drawing/test_profit_target_drawing.py) | E-T01–08: catálogo/configuración, registros originales, DOCX, errores, limpieza/apertura y dibujo; un método real con tres modos | 9 + 5 métodos correctos al cerrar 012E; seis observaciones/cinco resoluciones en la integración pequeña |
| [test_forex_drawing.py](../tests/drawing/test_forex_drawing.py), [test.market.py](../tests/market/test.market.py) | Regresión de presentación y operaciones/contabilidad de Market | 10 y 18 métodos, respectivamente, dentro de la selección de cierre de 012E |

Los [fixtures de tracking](../tests/tracking/tracking_fixtures.py) y los DTO
construidos a mano verifican operaciones determinadas, fronteras y errores.
No son resultados atribuidos al optimizador. Las integraciones reales utilizan
backtest, controlador, Market, predictor, generadores y solver efectivos;
envolver llamadas para contarlas no reemplaza sus resultados.

### Último cierre ejecutado: 012E, 26/12/2026

| Selección registrada | Resultado |
|---|---|
| Suite nueva: dibujo y experimentos de tracking | 14 correctos, 346.022 s |
| Regresión explícita de 011B/012A–D, nominal original y dibujo | 124 correctos, 3161.887 s |
| Market, ejecución explícita del archivo con punto en el nombre | 18 correctos, .004 s |
| Total de esas tres selecciones | **156 tests correctos**, sin sumar otra vez repeticiones o comprobaciones de prerrequisitos |

Los 124 comprenden 35 de 012A, 7 de 012B, 14 de 012C, 21 de 012D, 23 nominales
originales, 11 del motor 011B, 3 de EquityDrawing y 10 de ForexDrawing. Las
cifras históricas por spec de la tabla anterior no se suman a este total.
No se dispone aquí de una fecha de ejecución inequívoca para cada selección
histórica anterior; sus documentos mantienen sus resultados originales.

Entorno registrado en las validaciones: Python 3.11.2 de `env311`, OR-Tools
9.15.6755, SCIP 10.0.0/SoPlex 8.0.0, Matplotlib 3.10.9, python-docx 1.2.0 y
Pillow 12.3.0. Estos datos se consultan de la evidencia previa; no se vuelven a
comprobar mediante ejecución del entorno en 012F.

Los comandos usados en ese cierre, conservados como referencia y **no
ejecutados por esta spec**, son:

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/tracking;$PWD/tests/experiments;$PWD/tests/drawing;$PWD/tests/backtest;$PWD/tests"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& ./env311/Scripts/python.exe -B -m unittest test_profit_target_drawing test_backtest_tracking_experiments -q
& ./env311/Scripts/python.exe -B -m unittest test_backtest_experiments test_equity_drawing test_forex_drawing test_tracking_contracts test_tracking_execution test_tracking_integration test_receding_horizon_tracking test_success_path_tracking test_profit_target_tracking backtest.test_backtest_cycle backtest.test_diagnostico_solver backtest.test_predictor_fijo -v
& ./env311/Scripts/python.exe -B tests/market/test.market.py -q
```

### Campaña real de referencia 012E

El [informe existente](../experiments/002-backtest/resultados/tracking/20261226-173609-a71083483f42/informe.docx)
es evidencia local, ignorada por Git; su disponibilidad fuera de esta copia de
trabajo no se garantiza. No se copia ni modifica en 012F.

| Recuento efectivo | Valor |
|---|---:|
| Escenarios / observaciones previstas y realizadas | 22 / 124 de 124 |
| Ciclos / planes | 72 / 80 |
| Aciertos / fallos observados | 80 / 22 |
| Liquidaciones / ciclos abiertos al final | 26 / 22 |
| Errores / incidencias en escenarios | 0 / 0 |
| Bloques / figuras incrustadas | 199 / 154 |

Los 80 planes fueron OPTIMAL bajo la comprobación del motor. El documento
contiene 100 imágenes únicas por reutilización/deduplicación de figuras. La
inspección visual detectó etiquetas superpuestas en ciclos consecutivos: se
corrigió el dibujador y se añadieron comprobaciones geométricas de legibilidad.
Se redibujaron ocho figuras de ProfitTarget desde EQ, ciclos y U ya capturados
en el Word, sin resolver otra vez; las otras 92 imágenes únicas quedaron
idénticas. La revisión del dibujador figura en el propio documento.

SHA-256 del informe revisado:

```text
e997b64ccfc19da2faf153740d02a807f81b665a97697900cfdd8bbf94a83e1c
```

La apertura automática de esa campaña se solicitó una vez, pero no se envió:
`WinError 1312`, sesión de inicio de Windows no disponible. Tampoco había sesión
conectada/COM accesible para renderizar el paginado. Se verificaron estructura,
imágenes y legibilidad de figuras reales; no se declara revisado visualmente el
paginado completo ni confirmada una ventana de Word.

La campaña no produjo fallo con EQ por encima del objetivo ni último acierto
por debajo de U: `failure_above_target=0` y `terminal_below_target=0`.
Los fixtures sí comprueban esos contratos, incluida ausencia de liquidación
en fallo; no completan por sí mismos la evidencia nominal del solver. Tampoco
se atribuyen a la campaña los errores inyectados ni todos los estados planos
verificados por pruebas de contrato.

## 9. Estado documental, limitaciones y referencias

La auditoría inicial de 012F encontró 202 archivos de src/tests/docs/specs
idénticos al cierre de 012E. Se contrastaron además los motores de
experimentación y la huella del Word anterior. Las clases originales conservan
las huellas de trabajo protegidas:

```text
src/back_test/backtest.py
89c712cf0a00ee99ef648338155fd4356b58812ea5cabe226de27b8539fe5c33
src/mcpa/controlador.py
89597072fa6dc159b18b25cefd8e5504e589627c5846cacab81562e83da32adc
```

La [spec 012C](<../specs/012-tracking/012C spec-success-path-tracking.md>) conserva
en su línea 9 una decisión descrita como pendiente. La aprobación recibida y la
regla terminal implementada —omitir PNa y reoptimizar en el mismo instante—
están registradas en [tracking_012c.md, sección inicial](tracking_012c.md) y en
[success_path_tracking.py](../src/tracking/success_path_tracking.py), líneas
19–22. Es un desfase documental conocido, no una nueva elección matemática.
No se corrige la spec dentro de esta entrega. Los encabezados de varias specs
también conservan rutas anteriores; los enlaces aquí utilizan los nombres
efectivamente existentes.

Persisten incidencias históricas ajenas al alcance: error de carga
`IndentationError` en `tests/backtest_tree/test_controlador_robusto.py:1540`,
expectativa de cuatro restricciones frente a seis en TestEstrategiaEquity y
whitespace previo en `src/lp_model/differences_solver_estrategias.py:672`.
Sus fuentes y alcance están en [tracking_012a.md](tracking_012a.md). La selección
de 156 tests no equivale a declarar superada toda la suite histórica.

No se afirma cobertura exhaustiva, unicidad del óptimo, garantías estadísticas,
rentabilidad o estabilidad formal. El resultado depende del backend y de la
copia local indicada. Nuevos instrumentos/escalas, desempates, políticas,
predictor definitivo, robustez, aprendizaje y skill requieren especificación
y aprobación propias. 012F no implementa ninguna de esas extensiones ni ejecuta
012G.

Referencias técnicas de los componentes reutilizados:

- [Market y posiciones](market.md), [tipos comunes](common.md).
- [DifferencesSolver](differences_solver.md), [modelos](differences_solver_models.md),
  [estrategias LP](differences_solver_estrategias.md) y
  [estrategia de equity con fallo](estrategia_maximizar_equity_con_trayectoria_fallo.md).
- [Trayectorias de acierto](success_trajectories.md),
  [trayectorias de fallo](failure_trajectories.md), [dibujo](drawing.md).
- [011A](../specs/011-backtest-debug/spec-backtest-debug.md),
  [011B](../specs/011-backtest-debug/spec-backtest-experiments.md),
  [012A](<../specs/012-tracking/012A spec-tracking-architecture.md>),
  [012B](<../specs/012-tracking/012B spec-receding-horizon-tracking.md>),
  [012C](<../specs/012-tracking/012C spec-success-path-tracking.md>),
  [012D](<../specs/012-tracking/012D spec-profit-target-tracking.md>),
  [012E](<../specs/012-tracking/012E spec-tracking-experiments.md>),
  [012F](<../specs/012-tracking/012F spec-backtest-documentation.md>).

### Correspondencia con la aceptación documental de 012F

| Requisito de SPEC-012F | Ubicación en esta referencia |
|---|---|
| §3.1: finalidad, comparación y límites | Sección 1 |
| §3.2: composición y responsabilidades | Sección 2 y diagrama de clases |
| §3.3: API, tipos, unidades y ejemplos | Secciones 3 y 6 |
| §3.4: secuencia, identidades, posiciones y fases | Sección 4 |
| §3.5: plan/ciclo, referencias y ausencia de reset | Sección 5; enlace a tracking.md marcado como futuro |
| §3.6: causalidad, excepciones, backend y óptimos | Sección 6 |
| §3.7: captura, experimentación e informes | Sección 7 |
| §3.8: pruebas, evidencia y cobertura pendiente | Sección 8 |
| §3.9: limitaciones, extensiones y referencias | Sección 9 |
| §4: único documento, fuentes y preservación | Solo se crea este archivo; revisión de firmas/enlaces/diff y huellas, sin ejecutar código del proyecto ni modificar fuentes o informes previos |
