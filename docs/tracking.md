# Políticas de seguimiento nominal

Referencia de SPEC-012G, revisada el 26/12/2026 contra la copia de trabajo local.
Los prerrequisitos 012A–012F están implementados y documentados; sus fuentes y
límites de validación se relacionan al final. Base Git:
`a9fdf8cf928ccec7d3381af96fe0c8d0d86f2995`, con cambios previos del propietario.
La evidencia corresponde a esa copia de trabajo, no a un checkout limpio.

Este documento describe las tres policies existentes. La API del backtest,
construcción del controlador, cronología completa, ejecución de órdenes y motor
experimental se consultan en [BackTestTracking y ControladorMPCTracking](backtest_tracking.md).
Las clases originales [BackTest](../src/back_test/backtest.py) y
[ControladorMPC](../src/mcpa/controlador.py) siguen siendo independientes.

## 1. Strategy y responsabilidades

[TrackingPolicy](../src/tracking/policy.py) es la base abstracta que decide cuándo
iniciar un plan, continuar un nodo, reoptimizar o liquidar y reiniciar.
[ControladorMPCTracking](../src/mcpa/controlador_tracking.py) interpreta esa
decisión mediante la infraestructura común. No selecciona algoritmos por el tipo
concreto de policy.

```mermaid
classDiagram
    class TrackingPolicy {
        <<abstract>>
        +requiere_clasificacion bool
        +decidir(contexto) TrackingDecision
    }
    class RecedingHorizonTracking
    class SuccessPathTracking
    class ProfitTargetTracking {
        +U Decimal
        +unidad str
    }
    class ControladorMPCTracking
    TrackingPolicy <|-- RecedingHorizonTracking
    TrackingPolicy <|-- SuccessPathTracking
    TrackingPolicy <|-- ProfitTargetTracking
    ControladorMPCTracking --> TrackingPolicy : consulta
```

| Componente real | Responsabilidad |
| --- | --- |
| [receding_horizon_tracking.py](../src/tracking/receding_horizon_tracking.py), [success_path_tracking.py](../src/tracking/success_path_tracking.py), [profit_target_tracking.py](../src/tracking/profit_target_tracking.py) | Las tres derivadas del diagrama; producen decisiones, sin operar Market ni llamar al solver. |
| [PlanificadorTracking](../src/tracking/planificador.py) | Construye cada problema desde el estado real, llama al predictor, generadores y solver; conserva problema y resultado originales. |
| [SolverEstrategia](../src/lp_model/differences_solver_estrategias.py) | Define objetivo y restricciones matemáticas del modelo DifferencesSolver. Elegir policy no cambia esta estrategia LP. |
| Predictor y generadores | El predictor estima precios; los generadores construyen trayectorias de magnitudes sobre esos precios. Véanse [trayectorias de acierto](success_trajectories.md) y [de fallo](failure_trajectories.md). |
| [EjecutorPlan](../src/tracking/ejecutor.py) | Valida decisiones y operaciones, ejecuta nodos o liquidación, reconcilia el resultado con Market. |
| [Market](../src/market/market.py) | Conserva posiciones, tickets, cierres y BN reales; su estado no se sustituye por las variables previstas del solver. Véase [su contrato](market.md). |
| [BackTestTracking](../src/back_test/backtest_tracking.py) | Entrega precio e histórico causal al controlador; no decide la policy ni fuerza cierre final. |

Las policies son modos de seguimiento del mismo modelo nominal. No son solvers
LP alternativos ni incorporan aprendizaje del radio de incertidumbre.

## 2. Contratos, unidades e identidades

Las definiciones públicas están en [contracts.py](../src/tracking/contracts.py).
Las dataclasses de consulta son `frozen=True`; contienen snapshots y tuplas, no
el Market vivo. El contexto tampoco entrega el solver, problema o resultado.

| Contrato | Datos y uso real |
| --- | --- |
| `TrackingPolicy` | Propiedad abstracta `requiere_clasificacion: bool`; método `decidir(contexto: TrackingContext) -> TrackingDecision`. No tiene método `reset` ni método de ejecución. |
| `TrackingContext` | `i`, `indice_logico: int`, `timestamp: datetime`, `precio: PriceSnapshot`, `mercado: MarketSnapshot`, `ciclo: CycleState \| None`, `plan: PlanView \| None`, `observacion: Observation`. Es la entrada a la policy. |
| `MarketSnapshot` | `magnitudes: MagnitudesMarket \| None`, `bn_acumulado: Decimal`, `abiertas/cerradas: tuple[PositionSnapshot, ...]`, `eq_real: Decimal \| None`. Las magnitudes de presentación usan floats; la decisión de umbral usa `eq_real` exacto. |
| `CycleState` | `id`, `origen_i`, `origen_logico`, `eq_referencia: Decimal`, `estado`, `motivo_fin`. Estados: `activo`, `terminado`, `error`. |
| `PlanView` | `id`, `ciclo_id`, orígenes, timestamp, `horizonte`, precios esperados `aciertos/fallos`, `k`, `estado`, `vinculos`, `nodos_ejecutados`. Estados: `preparando` → `activo` → `abandonado`, o `error`. |
| `OptimizationPlanState` | `vista: PlanView`, `bn_inicial: float`, snapshots de posiciones previas y precio inicial, trayectorias, `problema`, `resultado`, `status_solver`. Es evidencia del controlador; la policy recibe solamente su vista. |
| `Observation` | `evento: Event`, `k: int \| None`, precios esperados `acierto/fallo: PriceSnapshot \| None`. |
| `TrackingDecision` | `accion: Action`, `motivo: str` obligatorio y no vacío; opcionales `nodo: int`, `nuevo_ciclo: bool`, `umbral: Decimal`. El motivo queda en la evidencia. |
| `TrackingRecord` | Contexto anterior y posterior, observación, decisión, ciclos y planes, fases, propuestas, operaciones efectivas, configuración, comprobación de umbral y error. Se conserva incluso ante fallos parciales. |
| `ThresholdCheck` | `referencia`, `U`, `objetivo_absoluto`, `delta_observado`, todos `Decimal`; evidencia de la comparación previa a operar. |

`Event` contiene `START`, `SUCCESS`, `FAILURE`, `END`, `UNCLASSIFIED`, `ERROR`.
Sus valores son `inicio`, `acierto`, `fallo`, `fin`, `sin_clasificar`, `error`.
`END` significa que el índice observado excede el horizonte del plan, no que se
haya agotado el fichero. No existe evento `UMBRAL`: lo documentan la decisión,
`ThresholdCheck` y las fases del registro.

| Acción permitida | Precondiciones comunes y efecto |
| --- | --- |
| `START_PLAN` | Sin plan ni ciclo; `nuevo_ciclo=True`. Crear ciclo, optimizar y ejecutar su raíz. |
| `REOPTIMIZE` | Con plan; `nuevo_ciclo` debe ser un bool explícito. Abandonar plan anterior, crear otro y ejecutar su raíz en el mismo i; cambiar ciclo solamente si se solicita. |
| `EXECUTE_NODE` | Policy con clasificación, evento `SUCCESS`, `nodo` entero igual a `observacion.k`, `nuevo_ciclo=None`. Ejecutar una vez ese nodo del plan activo. |
| `CLOSE_AND_RESTART` | Con ciclo y plan; `nuevo_ciclo=True`. Liquidar estado real, terminar ciclo anterior y crear ciclo/plan con raíz nueva. La regla de umbral pertenece a ProfitTarget, no al validador genérico. |
| `ERROR` | Motivo de parada; no permite `nuevo_ciclo`. No ejecuta operaciones de modelo. |

No hay acción `HOLD`. Todas las acciones distintas de `EXECUTE_NODE` prohíben
`nodo`; `umbral`, si se informa, requiere ciclo y Decimal finito no negativo en
el validador común. ProfitTarget exige además U estrictamente positivo.

Invariantes de interpretación:

- `i` es el índice físico de la serie; `indice_logico` cuenta las decisiones del
  backtest desde cero. En los ejemplos siguientes se muestra el lógico como i
  por legibilidad; no se cambia el origen físico de los registros reales.
- `k = i_fisico - plan.origen_i` es local al plan. La raíz tiene k=0; cada
  observación siguiente avanza una unidad. Un plan empieza en `preparando`, k=-1;
  el planificador lo marca `activo` al obtener solución utilizable y el ejecutor
  actualiza k a 0 tras aplicar la raíz. Reoptimizar no consume otra vela.
- Un ciclo C puede abarcar varios planes O. Los IDs reales incluyen un UUID de
  ejecución y sufijos `:C0`, `:P0`; O es la notación explicativa de optimización,
  no un segundo identificador del código.
- `eq_referencia` es la EQ real anterior a la primera raíz del ciclo. La EQ al
  iniciar un plan posterior puede ser diferente y no reemplaza esa referencia.
  El planificador sí recibe las magnitudes contemporáneas reales para optimizar.
- BN es beneficio neto realizado acumulado; PL es valoración de posiciones
  abiertas; EQ = BN + PL según [Market](market.md). EQ, BN y U usan puntos por
  lote con q=`Decimal('0.00001')`, no divisa monetaria ni porcentaje. Precios,
  lotes y comparación exacta usan Decimal; las DTO del solver contienen floats.
- `PositionBinding.posicion` refiere al índice original en
  `ResultadoSolver.posiciones`, enlazado a un ticket estable. No es el índice
  mutable de la lista de abiertas. Un cierre parcial conserva el vínculo; uno
  total lo desactiva. No se repiten nodos ni se revive un plan abandonado usando
  snapshots antiguos.
- Cambiar de ciclo o plan no reinicia Market, BN ni historial. Una optimización
  nueva usa únicamente posiciones restantes y estado real disponible. Las
  instancias actuales de policy no acumulan estado mutable entre decisiones.

## 3. RecedingHorizonTracking

`requiere_clasificacion=False`. En cada i válido se hace una nueva predicción y
optimización desde el estado real. Se ejecuta exclusivamente k=0, con nuevo
plan y nuevo ciclo. No hay U ni condición de permanencia en un camino.

```text
si no hay plan: START_PLAN(nuevo_ciclo=True)
en otro caso: REOPTIMIZE(nuevo_ciclo=True)
controlador: abandonar plan previo si existe → optimizar → ejecutar raíz k=0
```

| i lógico | Plan observado | Decisión | Único nodo ejecutado | Ciclo/plan resultante |
| --- | --- | --- | --- | --- |
| 0 | Ninguno | START_PLAN | O0:k0 | C0/O0 |
| 1 | O0, sucesor diagnóstico | REOPTIMIZE | O1:k0 | C1/O1 |
| 2 | O1, sucesor diagnóstico | REOPTIMIZE | O2:k0 | C2/O2 |

Los nodos posteriores de cada solución son previsiones. El diagnóstico de la
rama anterior usa BID del sucesor inmediato con prioridad de acierto si coincide
con ambas ramas; no habilita ni impide reoptimizar. Los modos de seguimiento
estricto comparan BID y ASK, como se explica en la sección 7.

Es la referencia de horizonte móvil del controlador original. La
[comparación 012B](tracking_012b.md) ejecutó ocho pares: caminos SS, SB, BS, BB
por predictor fijo alcista/bajista, tres instantes por sistema, N=5, H=10.
Configuración común: precio inicial 1.25000, range bar .00100, spread .00012,
q=.00001, lotes máximos .10, malla .01, SCIP,
`EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA)`, trayectoria
de acierto `None` y `TrayectoriaFalloPropuesta`. La configuración completa está
en [la documentación del motor](backtest_tracking.md).

Los 24 instantes por sistema coincidieron en decisiones, operaciones, estado de
Market y objetivo; todos los solves fueron OPTIMAL. En cada escenario se abrió
una sola posición inicial de .01 lotes en el sentido del predictor; las raíces
posteriores no añadieron operaciones. BN permaneció cero y EQ inicial fue -.12.
Las EQ finales, en orden
SS/SB/BS/BB, fueron [1.88, -.12, -.12, -2.12] para predictor alcista y
[-2.12, -.12, -.12, 1.88] para bajista. La repetición limpia añadió dos instantes
de control, 50 en total entre ambas ejecuciones.

No se observaron divergencias por óptimos alternativos en esos pares. Esto no
prueba unicidad del MILP ni equivalencia para todo dato: soluciones de igual
objetivo pueden tener órdenes diferentes. No se añadió desempate matemático.
La parada explícita de la arquitectura nueva ante error tampoco se interpreta
como equivalencia del tratamiento histórico de errores del original.

## 4. SuccessPathTracking

`requiere_clasificacion=True`. El inicio optimiza y ejecuta k=0. Después sigue
el mismo plan solamente en aciertos intermedios, ejecutando Pka. Un fallo en
cualquier k abandona el plan sin ejecutar Pkf. El último acierto también
abandona el plan **sin ejecutar PNa**. Ambos casos crean ciclo y plan nuevos
en el mismo i y ejecutan solamente la nueva raíz, desde posiciones y BN reales.

```text
inicio → C0/O0:k0
         acierto k1 → ejecutar O0:P1a
         acierto k2 → ejecutar O0:P2a
         fallo   k3 → OMITIR O0:P3f → C1/O1:k0 en ese mismo i

inicio → C0/O0:k0 → aciertos intermedios P1a ... P(N-1)a
         acierto kN → OMITIR O0:PNa → C1/O1:k0 en ese mismo i
```

| i lógico | Observación de O0 (ejemplo N=3) | Acción real |
| --- | --- | --- |
| 0 | Inicio | Crear C0/O0; ejecutar raíz. |
| 1 | Acierto k=1 | Ejecutar O0:P1a, conservar C0/O0. |
| 2 | Acierto k=2 | Ejecutar O0:P2a, conservar C0/O0. |
| 3 | Fallo k=3 **o** acierto terminal k=3 | Omitir nodo observado; crear C1/O1 y ejecutar O1:k0. |
| 4 | Acierto de O1, k=1 | Ejecutar O1:P1a. |

La tabla es estructural, no una lista de órdenes obtenidas del solver. Con N=1
no hay aciertos intermedios: tanto acierto como fallo llevan a una nueva raíz.
No se liquida automáticamente al cambiar de ciclo. El cierre previsto por Pkf
o PNa no es un cierre ejecutado: solo cuentan las operaciones confirmadas de
los nodos realmente aplicados.

La regla terminal está ratificada en [el cierre de 012C](tracking_012c.md).
La [spec 012C](<../specs/012-tracking/012C spec-success-path-tracking.md>) aún
conserva su redacción histórica de decisión pendiente; esa discrepancia textual
no revoca la aprobación registrada ni el comportamiento de la clase y tests.
No se modifica aquella spec en 012G.

Evidencia real de 012C: 14 ejecuciones, 48 instantes y 26 optimizaciones. Incluye
aciertos hasta N=5, fallos k=1/3/N en ambos sentidos, N=1 y repetición limpia.
En el camino completo de seis aciertos, con siete instantes de decisión, se
optimizó en i=0 y 5 y se continuó O1:k1 en i=6. Los fixtures cubren además
órdenes parciales/totales, varias posiciones, causalidad y errores.

## 5. ProfitTargetTracking

`ProfitTargetTracking(U: Decimal, unidad='puntos_lote')` exige Decimal finito,
U>0 y exactamente esa unidad. Un float se rechaza; no se convierte U desde
floats ni se redondea la diferencia para decidir. `requiere_clasificacion=True`.
Al inicio se requiere EQ exacta y ausencia de posiciones abiertas; si las hay,
se devuelve ERROR y se requiere decisión del propietario, sin liquidación
implícita. Un BN previo válido puede ser positivo o negativo y no se reinicia.

Para cada ciclo:

```text
EQ_ref = EQ real antes de la primera raíz k=0 del ciclo
objetivo_absoluto = EQ_ref + U
delta = EQ_real_antes(i) - EQ_ref
en un ACIERTO, se alcanza el umbral si delta >= U, incluida igualdad exacta
```

La EQ previa se valora al precio observado antes de aplicar Pka. No se compara
el objetivo del solver, una EQ prevista, una magnitud float ni la ganancia
respecto del último plan. En un fallo no se comprueba U.

### Tabla completa de decisiones de la policy

| Contexto/observación | Acción | Nodo viejo | Ciclo y referencia | Después de la decisión |
| --- | --- | --- | --- | --- |
| EQ exacta ausente, no Decimal o no finita | ERROR | Ninguno | Error | Parar. |
| START sin plan/ciclo, pero posiciones abiertas | ERROR | Ninguno | No crear ciclo | Requiere decisión del propietario. |
| START sin plan/ciclo y sin abiertas | START_PLAN, nuevo_ciclo=True | Ninguno | Crear C con EQ previa | Optimizar O y ejecutar k0. No comprobar U en esa raíz. |
| Plan/ciclo válidos, FAILURE, 1≤k≤N, cualquier delta | REOPTIMIZE, nuevo_ciclo=False | Omitir Pkf | Conservar C y EQ_ref | Nuevo O:k0 en el mismo i, con posiciones y BN reales. No comparar referencia/U. |
| SUCCESS, 1≤k≤N, referencia ausente/no Decimal/no finita | ERROR | Ninguno | Error | Parar. |
| SUCCESS, 1≤k≤N, delta≥U | CLOSE_AND_RESTART, nuevo_ciclo=True, umbral=U | Omitir Pka, también si k=N | Liquidar, terminar C; crear otro con EQ tras liquidar | Nuevo O:k0 en el mismo i, después de capturar nueva referencia. |
| SUCCESS, 1≤k<N, delta<U | EXECUTE_NODE, nodo=k, umbral=U | Ejecutar Pka | Conservar C y EQ_ref | Continuar el mismo O. |
| SUCCESS, k=N, delta<U | REOPTIMIZE, nuevo_ciclo=False, umbral=U | Omitir PNa | Conservar C y EQ_ref | Nuevo O:k0 en el mismo i. |
| Cualquier combinación restante: evento incompatible, k inválido, plan/ciclo incompletos | ERROR | Ninguno | Error | Parar; sin reparación automática. |

La fila de umbral tiene prioridad sobre la terminal: un último acierto con
delta=U liquida y reinicia. Un fallo con delta≥U reoptimiza conservando ciclo,
sin recoger beneficio por esa regla. La evidencia `umbral=U` se adjunta en todas
las decisiones de acierto válidas, también cuando no se alcanza.

```mermaid
stateDiagram-v2
    [*] --> SinCiclo
    SinCiclo --> Activo: START válido / referencia y raíz
    Activo --> Activo: acierto intermedio bajo U / ejecutar Pka
    Activo --> Activo: fallo / nuevo plan, mismo ciclo
    Activo --> Activo: acierto terminal bajo U / nuevo plan, mismo ciclo
    Activo --> Liquidando: acierto con delta mayor o igual a U
    Liquidando --> Activo: cierre confirmado / nuevo ciclo, referencia y raíz
    SinCiclo --> Error: contexto inicial inválido
    Activo --> Error: precio, contexto, solver o ejecución inválidos
    Liquidando --> Error: cierre o nuevo solve fallido
    Activo --> FinAbierto: fin de datos / sin cierre forzado
```

La transición de `Liquidando` a `Activo` representa otro ciclo, no la reutilización
del antiguo. Las fases observables separan `comprobacion_umbral`, `liquidacion`,
`liquidado`, `referencia_ciclo` y `ejecutado`; puede haber varias fases en un i.
Tras liquidar todas las posiciones actuales, Market mantiene BN e historial.
La nueva EQ_ref se mide después de los cierres y antes de la raíz nueva; no se
vuelve a comprobar el umbral sobre esa raíz en el mismo i.

### Ejemplo didáctico de referencia constante

Ejemplo numérico de contrato, también usado como fixture gráfico; **no es una
trayectoria obtenida de una optimización real**. U=4, C0 tiene EQ_ref=0 y
objetivo absoluto 4. No se infieren lotes ni órdenes particulares de estos datos.

| i lógico | Observación/plan anterior | EQ previa | Decisión y consecuencia |
| --- | --- | --- | --- |
| 0 | START | 0 | Crear C0/O0 con referencia 0 y ejecutar raíz. |
| 1 | Fallo de O0:k1 | -1.12 | Omitir P1f; crear O1:k0, mantener C0/ref=0 y BN. |
| 2 | Acierto de O1:k1 | 3.90 | Delta=3.90<4: ejecutar O1:P1a; mantener referencia 0. |
| 3 | Acierto de O1:k2 | 4.00 | Igualdad: omitir P2a, liquidar y crear C1/O2 en ese i. |
| 3, tras cierre | Sin posiciones abiertas | 4.00 | BN queda realizado; nueva EQ_ref=4, objetivo absoluto=8, antes de O2:k0. |
| 3, tras raíz | O2:k0 ejecutada | 3.88 | Coste ilustrativo de apertura; no se comprueba otra vez U. |

C0 abarca dos planes. Recuperarse 5.02 desde -1.12 hasta 3.90 no alcanza el
umbral de C0: la ganancia se mide desde 0. Si hubiera otro fallo, habría otro
plan con la misma referencia; si se agotara N bajo U, también. Los cierres
convierten PL en BN sin borrar el BN anterior; el ejemplo no supone BN cero
antes de liquidar. Si Market ya está plano al alcanzarse U, no se inventan
cierres, pero sí se crea ciclo y plan nuevos.

Al terminar los datos, el ciclo puede quedar inconcluso y con posiciones
abiertas. Tampoco se fuerza liquidación porque el último evento haya sido un
fallo con EQ por encima del objetivo. Acabar plano por operaciones del plan no
equivale a haber completado un ciclo por umbral.

Evidencia real [012D](tracking_012d.md): diez casos, 78 instantes y 48 solves
OPTIMAL. Se ejercitaron U=.88 y U=4, ambos sentidos, caminos de aciertos y con
fallos; los dos casos adicionales de varios fallos acabaron con EQ=5.40 y umbral
en k=N. Los escenarios no ejercitaron un último acierto **bajo** U ni un fallo
por encima de U; esas ramas están cubiertas por fixtures, no por esos solves.

## 6. Comparación de modos

| Aspecto | RecedingHorizon | SuccessPath | ProfitTarget |
| --- | --- | --- | --- |
| Quién optimiza | Planificador/solver comunes | Los mismos | Los mismos; U no entra en objetivo/restricciones LP |
| Cuándo optimiza | Cada i válido | Inicio, cualquier fallo, último acierto | Inicio, cualquier fallo, último acierto bajo U, acierto con umbral tras liquidar |
| Nodos ejecutados | Solo raíz nueva | Raíz y aciertos intermedios | Raíz y aciertos intermedios bajo U |
| Fallo | Diagnóstico; raíz nueva | Omitir Pkf; nuevo ciclo/plan | Omitir Pkf; nuevo plan, mismo ciclo/ref, incluso sobre U |
| Último acierto | Diagnóstico; raíz nueva | Omitir PNa; nuevo ciclo/plan | Umbral: liquidar/reiniciar; bajo U: omitir PNa, mismo ciclo/ref |
| Cambio de ciclo | Cada i | Cada reoptimización | Solo inicio y umbral alcanzado en acierto |
| Referencia | EQ previa de cada ciclo, sin criterio U | EQ previa de cada ciclo, sin criterio U | EQ previa de primera raíz; constante entre planes del ciclo |
| Posiciones y BN | Estado real conservado al reoptimizar | Estado real conservado al reoptimizar | Conservados al reoptimizar; en umbral cerrar todas, mantener BN e historial |
| Fin de datos | Sin cierre forzado | Sin cierre forzado | Sin cierre forzado ni ciclo completado artificialmente |

Esta matriz compara reglas operativas, no rentabilidad. Los resultados de la
campaña no demuestran superioridad de un modo ni estabilidad formal del lazo.

## 7. Precios, errores y efectos parciales

[precios.py](../src/tracking/precios.py) exige precios Decimal finitos positivos,
ASK>BID, reloj consecutivo y timestamps crecientes, histórico causal ordenado
y cierre previo coherente. SuccessPath y ProfitTarget clasifican el precio con
BID **y** ASK exactos, tolerancia Decimal cero, frente a una sola rama esperada.
Fuera de ambas ramas o coincidencia ambigua es error, no `FAILURE`; no se elige
el vecino más cercano. RecedingHorizon no depende de esa clasificación estricta;
admite spread observado variable si la cotización es válida.

La observación no autoriza a ejecutar ramas f. El ejecutor valida el conjunto
de operaciones propuesto antes de aplicarlo y reconcilia PL, incremento de BN y
EQ con las DTO del nodo. La tolerancia DTO .005001 absorbe el redondeo del
solver a dos decimales; no relaja coincidencia de precio ni umbral U. La
tolerancia de lotes es 1e-8, con malla .01 y máximo .10 para nuevas aperturas.
La liquidación comprueba ausencia de abiertas, PL=0, conversión PL→BN y EQ
conservada con tolerancia 1e-6. Véase [el detalle de ejecución](backtest_tracking.md).

Un estado infactible, solución ausente/incompleta, dato inválido o discrepancia
de ejecución detiene el controlador con `TrackingExecutionError`. Su atributo
`record` conserva hechos y error; si no pudo valorarse, `eq_real` queda ausente,
sin fabricar cero. Ciclo/plan activos se marcan en error, no se reutilizan para
otro intento; posteriores llamadas al controlador detenido se rechazan.
El planificador distingue solución FEASIBLE de OPTIMAL: admite una solución
FEASIBLE utilizable, pero el motor experimental la marca no validada para su
campaña, que exige OPTIMAL.

No se añaden relajaciones, reoptimización de emergencia ni reintentos silenciosos.
Validar antes no garantiza atomicidad: una operación externa de Market puede
fallar después de otras ya confirmadas. Si una liquidación falla parcialmente,
se registran los cierres confirmados y el estado restante, sin rollback ni
reinicio exitoso. Si falla el solve después de liquidar, los cierres siguen
siendo hechos y el intento de nuevo ciclo/plan no se presenta como éxito.
Una campaña detenida o no OPTIMAL queda diagnosticada como `NO_VALIDADA`, no
como resultado económico comparable válido.

## 8. Incorporar otra policy

Se deriva de `TrackingPolicy` y se implementan sus dos miembros. El constructor
del controlador ya recibe una instancia de esa base; no se copia el controlador.
La policy consulta snapshots y devuelve una acción existente con motivo y
metadatos compatibles. El controlador y ejecutor conservan la autoridad sobre
optimización, referencias, tickets y operaciones efectivas.

Este ejemplo **solo documental** reproduce una regla de horizonte móvil para
mostrar la interfaz; no añade un cuarto modo al proyecto:

```python
from tracking.contracts import Action, Event, TrackingContext, TrackingDecision
from tracking.policy import TrackingPolicy


class EjemploConceptual(TrackingPolicy):
    @property
    def requiere_clasificacion(self) -> bool:
        return False

    def decidir(self, contexto: TrackingContext) -> TrackingDecision:
        if contexto.plan is None:
            if contexto.ciclo is not None or contexto.observacion.evento != Event.START:
                return TrackingDecision(Action.ERROR, 'Contexto inicial incompatible.')
            return TrackingDecision(
                Action.START_PLAN, 'Inicio conceptual.', nuevo_ciclo=True)
        return TrackingDecision(
            Action.REOPTIMIZE, 'Replanificación conceptual.', nuevo_ciclo=True)
```

Una implementación futura necesita tests deterministas de sus transiciones,
precondiciones de `validar_decision`, precios/eventos incompatibles, causalidad,
reinicio en el mismo i, errores e independencia entre instancias; después,
integración real y regresión pertinente. No debe mutar snapshots ni llamar a
Market o solver desde `decidir`. Si necesita estado propio, se define su ciclo
de vida causal y se usa una instancia nueva por ejecución; no se presupone un
reset inexistente ni independencia estadística de ciclos solapados.

Si ninguna acción existente expresa la operación requerida, hay que especificar
y aprobar una extensión común de contratos, validación, ejecución y evidencia
antes de implementarla. No se simula una acción nueva mediante efectos laterales
de la policy ni se introducen decisiones matemáticas no aprobadas.

## 9. Pruebas y evidencia disponible

012G no ejecuta tests, campañas ni ejemplos. El inventario siguiente describe
pruebas ya ejecutadas; los nombres son métodos existentes, no comandos nuevos.
Fixtures significa escenarios controlados con resultados predeterminados
(véase [tracking_fixtures.py](../tests/tracking/tracking_fixtures.py));
integración real significa uso del solver y Market reales. Ninguna de ambas
clases de evidencia demuestra el comportamiento para toda entrada posible.

### Arquitectura común y RecedingHorizon

| Fuente | Casos y métodos representativos |
| --- | --- |
| [test_tracking_contracts.py](../tests/tracking/test_tracking_contracts.py), 11 tests | Strategy y estados: `test_a_t01_strategy_nuevo_continuar_replanificar`; snapshots/IDs: `test_a_t02_indices_ids_snapshots_y_ciclos_independientes`; precio exacto: `test_a_t03_clasificacion_exacta_y_ambiguedad`; fuera del árbol: `test_a_t03_error_fuera_de_arbol_conserva_ambas_ramas`; otra clase de policy: `test_a_t01_otra_clase_policy_y_contexto_sin_objetos_vivos`. |
| [test_tracking_execution.py](../tests/tracking/test_tracking_execution.py), 18 tests | Varias operaciones: `test_a_t04_nodos_compra_venta_parcial_total_y_posiciones_nuevas`; tickets: `test_a_t04_varias_previas_mapeadas_tras_mutar_lista_abierta`; mismo i: `test_a_t05_replanificar_mismo_i_no_ejecuta_nodo_viejo`; error parcial: `test_a_t06_ejecucion_parcial_registra_hechos_y_no_promete_rollback`; no óptimo: `test_a_t06_factible_no_optimo_se_distingue_y_tickets_invalidos_se_rechazan`. Fixtures de ejecución. |
| [test_tracking_integration.py](../tests/tracking/test_tracking_integration.py), 6 tests | Solver real: `test_a_t07_08_plan_real_n5_seis_observaciones_y_dibujo_sin_resolver`, `test_a_t07_prefijo_causal_futuros_distintos_y_margen_original`, `test_a_t06_infactibilidad_real_preserva_inputs_y_no_opera`, `test_a_t07_fin_historico_no_liquida_posiciones_abiertas`. |
| [test_receding_horizon_tracking.py](../tests/tracking/test_receding_horizon_tracking.py), 5 contratos + 2 métodos reales | Raíz por i: `test_r_t01_t02_siempre_plan_nuevo_solo_raiz_tres_llamadas`; BN: `test_r_t03_apertura_cierre_parcial_total_y_bn_acumulado`; errores: `test_r_t06_error_e_infactibilidad_no_reutilizan_plan_previo`; comparación real: `test_r_t04_ocho_pares_reales_24_ciclos_por_sistema`; repetición: `test_r_t05_repeticion_real_desde_estado_limpio`. |

### SuccessPath

[test_success_path_tracking.py](../tests/tracking/test_success_path_tracking.py)
contiene diez contratos y cuatro métodos de integración real.

| Cobertura | Método y naturaleza |
| --- | --- |
| Raíz y continuación | `test_s_t01_una_optimizacion_raiz_y_dos_aciertos`, fixture. |
| Fallo sin ejecutar f, varias posiciones y BN | `test_s_t02_fallo_k1_no_ejecuta_cierre_de_fallo`, `test_s_t03_t08_dos_aciertos_fallo_k3_varias_posiciones_bn_real`, fixtures. |
| Terminal, mismo i, N=1 | `test_s_t04_ultimo_acierto_omite_pna_y_reoptimiza_mismo_i`, `test_s_t05_fallo_kN_no_ejecuta_pnf`, `test_s_t06_n1_sin_nodos_intermedios_ni_doble_ejecucion`, fixtures. |
| Múltiples operaciones/errores | `test_s_t07_aperturas_y_cierres_parciales_totales_en_aciertos`, `test_s_t09_fuera_del_arbol_no_se_convierte_en_fallo`, `test_s_t09_infactibilidad_y_error_tras_fallo_no_reutilizan_resultado`, fixtures. |
| Solves reales | `test_s_t11_horizonte_completo_alcista_y_bajista`, `test_s_t11_fallos_reales_k1_k3_kN_en_ambos_sentidos`, `test_s_t06_n1_real_acierto_y_fallo`, `test_s_t10_repeticion_real_limpia`. |

### ProfitTarget

[test_profit_target_tracking.py](../tests/tracking/test_profit_target_tracking.py)
contiene cinco tests directos de policy, catorce contratos y dos métodos de
integración real (diez casos reales, no diez métodos).

| Cobertura | Método y naturaleza |
| --- | --- |
| U, igualdad Decimal y referencia distinta de cero | `test_p_t01_umbral_tipo_unidad_y_configuracion_inmutables`, `test_p_t03_frontera_decimal_no_redondear_desde_float`, `test_p_t04_incremento_relativo_con_referencia_positiva_o_negativa`, tests directos. |
| Referencia anterior a raíz/BN | `test_p_t02_referencia_antes_de_k0_y_spread`, `test_p_t04_bn_previo_positivo_y_negativo_no_se_reinicia`, fixtures. |
| Fallo con umbral superado | `test_p_t06_fallo_incluso_por_encima_de_u_no_recoge_beneficio`, fixture. |
| Terminal bajo U o con umbral, mismo i | `test_p_t06_t08_ultimo_acierto_y_fallo_tienen_prioridad_distinta`, directo; `test_p_t07_t08_t09_terminales_preservan_o_reinician_ciclo`, fixture. |
| Varios planes/ref constante, múltiples operaciones | `test_p_t10_varios_fallos_y_horizontes_misma_referencia`, `test_p_t11_t12_varias_posiciones_cierres_previos_y_nueva_apertura`, fixtures. |
| Plano y fin sin liquidación artificial | `test_p_t13_plano_sin_umbral_y_fin_sin_liquidacion`, `test_p_t13_plano_con_umbral_sin_inventar_cierres`, fixtures. |
| Errores y efectos parciales | `test_p_t14_fuera_del_arbol_no_es_fallo`, `test_p_t14_liquidacion_parcial_fallida_registra_prefijo_sin_reinicio`, `test_p_t14_infactibilidad_despues_de_liquidar_no_es_reinicio_exitoso`, fixtures. |
| U bajo/alto y varios fallos con solver real | `test_p_t15_reales_u_bajo_alto_aciertos_fallos_y_aislamiento`, `test_p_t15_varios_fallos_antes_de_agotar_horizonte_real`. |

### Motor, dibujo y regresión original

| Fuente | Evidencia |
| --- | --- |
| [test_backtest_tracking_experiments.py](../tests/experiments/test_backtest_tracking_experiments.py), 9 tests | Ocho de catálogo, aislamiento, DOCX, fallos, limpieza e importación; entre ellos `test_e_t03_04_07_docx_unico_planes_originales_sin_resolver_al_dibujar` y `test_e_t06_infactible_y_fuera_del_arbol_diagnosticos`. Integración real: `test_e_t08_integracion_tres_modos_reales_y_dibujo_no_resuelve`. |
| [test_profit_target_drawing.py](../tests/drawing/test_profit_target_drawing.py), 5 tests | Fixtures: `test_e_t05_referencias_constantes_y_fases_mismo_i`, `test_e_t05_fallo_por_encima_de_u_sin_comprobacion`, `test_e_t05_06_ausencias_no_son_ceros`, `test_e_t05_configuracion_incompatible_rechazada`, `test_e_t05_reinicios_consecutivos_etiquetas_legibles`. |
| [test_backtest_cycle.py](../tests/backtest/test_backtest_cycle.py), [test_predictor_fijo.py](../tests/backtest/test_predictor_fijo.py), [test_diagnostico_solver.py](../tests/backtest/test_diagnostico_solver.py) | 23 tests nominales originales incluidos en la última regresión seleccionada. No sustituir esta selección por una afirmación sobre toda la suite histórica. |
| [test_backtest_three_steps.py](../tests/backtest/test_backtest_three_steps.py) | Siete métodos reales del cierre anterior 011A, entre ellos `test_bt_i03_ocho_microejecuciones_24_intentos` y `test_bt_i06_repeticion_desde_estado_limpio`. Junto a los 23 anteriores completan los 30 de [backtest_debug.md](backtest_debug.md); estos siete no se suman a los 156 del cierre 012E. |
| [test_backtest_experiments.py](../tests/experiments/test_backtest_experiments.py), [test_equity_drawing.py](../tests/drawing/test_equity_drawing.py), [test_forex_drawing.py](../tests/drawing/test_forex_drawing.py) | 11 + 3 + 10 tests de motor/dibujo previos en la misma regresión. |
| [test.market.py](../tests/market/test.market.py) | 18 tests de Market ejecutados separadamente. |

El cierre existente de 012E del 26/12/2026 registró:

| Selección ejecutada entonces | Resultado |
| --- | --- |
| Nuevos tests del motor tracking y ProfitTargetDrawing | 14 correctos, 346.022 s |
| Regresión explícita 012A–D + nominal original + motor/dibujo previo | 124 correctos, 3161.887 s |
| Market | 18 correctos, .004 s |
| Total sin volver a sumar ejecuciones previas | 156 correctos |

Los 124 son 35 de A + 7 de B + 14 de C + 21 de D + 23 nominales + 11 del motor
previo + 3 de EquityDrawing + 10 de ForexDrawing. El entorno de esa ejecución
fue Python 3.11.2, OR-Tools 9.15.6755, SCIP 10.0.0/SoPlex 8.0.0; no se ha
reinstalado ni vuelto a ejecutar para esta documentación. Los comandos exactos,
alcance y antecedentes se conservan en [el inventario general](backtest_tracking.md)
y en los cierres [012A](tracking_012a.md), [012B](tracking_012b.md),
[012C](tracking_012c.md), [012D](tracking_012d.md).

La [campaña real 012E existente](../experiments/002-backtest/resultados/tracking/20261226-173609-a71083483f42/informe.docx)
contiene 22 escenarios, 124 observaciones, 72 ciclos, 80 planes/solves OPTIMAL,
80 aciertos, 22 fallos, 26 liquidaciones, 22 ciclos abiertos al final, cero
incidencias de campaña y 154 figuras. Distribución: RecedingHorizon 8 escenarios,
24 observaciones/planes/ciclos; SuccessPath 6, 38 observaciones, 14 planes/ciclos;
ProfitTarget 8, 62 observaciones, 42 planes y 34 ciclos. U=.88 y U=4 fueron
selecciones aprobadas, no valores calibrados automáticamente.

El informe no se duplica ni se incrustan sus imágenes aquí. SHA-256:
`e997b64ccfc19da2faf153740d02a807f81b665a97697900cfdd8bbf94a83e1c`.
Su apertura automática se intentó una vez y falló con WinError 1312 por falta de
sesión de Windows; la apertura en Word y su paginación no quedaron verificadas.
Sí se verificó el contenedor y se inspeccionaron figuras seleccionadas.

Límites pendientes: cero casos reales de fallo por encima del umbral y de último
acierto por debajo de U en esa campaña. Ambos comportamientos tienen fixtures;
queda pendiente evidencia adicional con solver real si se autoriza otra campaña.
No se fuerza una modificación económica para hacerlos aparecer en 012G.
La suite histórica completa tampoco se declara superada: constan un
IndentationError previo en `tests/backtest_tree/test_controlador_robusto.py:1540`
y una expectativa antigua de cuatro restricciones frente a seis en
`TestEstrategiaEquity`, ajenos a la selección anterior. Hay whitespace previo en
`src/lp_model/differences_solver_estrategias.py:672`; no se corrige en esta spec.

## 10. Motor experimental, gráfico y trazabilidad documental

El motor independiente [evaluate_backtest_tracking.py](../experiments/002-backtest/evaluate_backtest_tracking.py)
expone `reference_catalog()`, `select(...)` y `evaluate_tracking(...)`. Usa
instancias nuevas por escenario y los registros reales del backtest, conserva
problemas/resultados originales y no vuelve a resolver al dibujar. El catálogo
acotado aprobado contiene los 22 escenarios anteriores. La selección de modo
es independiente de estrategia LP, predictor y generadores.

Para construir selecciones, invocar CLI/API, consultar configuración efectiva,
límites de tamaño, protocolo DOCX, limpieza y apertura, usar
[la referencia del motor en BackTestTracking](backtest_tracking.md) y
[el motor previo](backtest_experiments.md). Este documento no ejecuta esos
ejemplos ni genera otro informe. Los escenarios inválidos quedan diagnosticados
y no se ocultan dentro de las métricas de los válidos.

[ProfitTargetDrawing](../src/drawing/profit_target_drawing.py) ofrece
`draw(registros, *, indices=None, titulo=..., mostrar=True, guardar_en=None)`.
Solo consulta evidencia; no accede al solver ni toma decisiones de trading.
Se añade al dibujo de Forex por instante y Equity por escenario para el modo
ProfitTarget. Representa:

- EQ real **previa** de cada observación y puntos de las fases posteriores;
  `indices` proporciona una coordenada horizontal por registro y debe tener
  la misma longitud. Por defecto se utiliza el índice lógico.
- EQ_ref constante por ciclo y objetivo absoluto EQ_ref+U, sin tomar la EQ de
  una nueva optimización como nueva referencia.
- Aciertos/fallos y comprobaciones `ThresholdCheck` capturadas; en un fallo
  sobre U no inventa una comprobación ni un reinicio.
- Cierre, referencia nueva y raíz en el mismo i mediante fases diferenciadas;
  el último punto de la raíz no reemplaza el punto previo que decidió el umbral.
- Datos ausentes como ausentes, no cero, y ciclos abiertos al final. Las etiquetas
  separan reinicios consecutivos para mantener legibilidad.

Fuentes normativas: [AGENTS.md](../AGENTS.md),
[012A arquitectura](<../specs/012-tracking/012A spec-tracking-architecture.md>),
[012B horizonte móvil](<../specs/012-tracking/012B spec-receding-horizon-tracking.md>),
[012C camino de aciertos](<../specs/012-tracking/012C spec-success-path-tracking.md>),
[012D objetivo de beneficio](<../specs/012-tracking/012D spec-profit-target-tracking.md>),
[012E experimentos](<../specs/012-tracking/012E spec-tracking-experiments.md>),
[012F backtest](<../specs/012-tracking/012F spec-backtest-documentation.md>) y
[012G documentación de policies](<../specs/012-tracking/012G spec-tracking-documentation.md>).
Los nombres de archivo efectivos llevan prefijo 012A–G aunque algunas cabeceras
de specs aún muestran la ruta anterior sin ese prefijo.

La documentación general de [modelos DifferencesSolver](differences_solver_models.md),
[estrategias LP](differences_solver_estrategias.md), [dibujo](drawing.md) y
[Market](market.md) conserva sus respectivos contratos. No se añaden estrategias,
penalizaciones, aprendizaje ni cambios de formulación en esta referencia.

### Correspondencia con SPEC-012G

| Requisito | Ubicación y comprobación documental |
| --- | --- |
| §3.1 Separación y Strategy | Sección 1: base abstracta, tres derivadas, rutas y responsabilidades reales. |
| §3.2 Contratos e invariantes | Sección 2: métodos, snapshots, tipos, unidades, eventos, acciones, estados, i/k/C/O y tickets. |
| §3.3 RecedingHorizon | Sección 3: pseudocódigo, i=0/1/2, comparación 012B y límite de óptimos alternativos. |
| §3.4 SuccessPath | Sección 4: caminos de fallo/terminal, mismo i, regla ratificada y evidencia separada. |
| §3.5 ProfitTarget | Sección 5: transiciones exhaustivas, diagrama, referencia/umbral exactos y ejemplo didáctico. |
| §3.6 Comparación | Sección 6: modos, optimización, nodos, ciclo, referencia, posiciones y BN. |
| §3.7 Errores | Sección 7: precisión, fuera del árbol, solver, detención y hechos parciales. |
| §3.8 Extensibilidad | Sección 8: ejemplo compatible solo documental, validación, estado y extensión aprobada de acciones. |
| §3.9 Pruebas/evidencia | Sección 9: rutas/métodos, fixtures y solves reales, resultados existentes, Word y casos pendientes. |
| §3.10 Uso y referencias | Sección 10: motor, gráfico de ProfitTarget, fases y enlaces a documentación general. |
| §4 Entrega y alcance | Único archivo nuevo `docs/tracking.md`; cotejo estático de enlaces, sintaxis del ejemplo, contratos y evidencia. Sin nuevas pruebas/campañas ni cambios de producción. |

La futura skill `evaluate-backtest` queda fuera de esta serie. Corresponde al
propietario decidir después si desea crearla; aquí no se crea ni se inicia la
siguiente especificación. Tampoco se hace commit ni push.
