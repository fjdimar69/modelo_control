# Estrategia: maximizar equity de acierto con trayectoria de fallo

## 1. Contrato y estado

Implementación autorizada de [SPEC-006B v0.1](../specs/006-differences-strategies/spec-estrategia-01.md), tras análisis técnico y aprobación expresa del propietario («Apruebo. Escribe comentarios en el nuevo script para que yo lo entienda»). Fecha: **19/12/2026**. Se aplican [AGENTS.md](../AGENTS.md) y el contrato actualizado de [equivalencia de modelos](equivalencia_differences_solver.md), que prevalece sobre las descripciones históricas del Full anterior en otros informes.

**SPEC-006B cumple E1-01…E1-10 en los casos y entorno aprobados: 25 tests pasados.** La incidencia numérica descubierta en la entrega inicial se trata mediante una ampliación expresamente aprobada de SPEC-006A, configurando SCIP en el modelo común. Las ecuaciones y los criterios de los tests se conservan. §6–§8 registran la entrega inicial y sus fallos; §9 contiene el resultado actualizado y sus límites.

El alcance es una nueva alternativa de optimización del modelo simulado, sin activación automática en controladores o backtest. No constituye una recomendación de inversión ni garantiza resultados reales. No se inicia SPEC-006C ni se declara validado el backtest completo.

## 2. Formulación

Sean N≥1 y T_f una secuencia de N pisos en las unidades de EQ del modelo (lotes × puntos internos; no se infiere moneda de cuenta).

En **todos los modos** se añaden exclusivamente los pisos:

\[
EQ_{k,f}\ge T_f[k-1],\qquad k=1,\ldots,N.
\]

| ObjetivoEquity | Expresión a maximizar |
|---|---|
| FINAL | \(EQ_{N,a}\) |
| SUMA | \(\sum_{k=1}^N EQ_{k,a}\) |
| SUMA_PONDERADA | \(\sum_{k=1}^N (N-k+1)EQ_{k,a}\) |

Los pesos son N,N−1,…,1, sin normalización. Para N=1 los tres objetivos coinciden. Una variable continua libre `ObjetivoAcierto` se liga a la expresión mediante `objetivo_def` y se maximiza; `aplicar` la devuelve para que el solver extraiga su valor.

No se añaden pisos en raíz, restricciones de crecimiento, mínimos incrementales, comparaciones EQa≥EQf, ni términos sobre EQC o equity de fallo en el objetivo. La trayectoria de acierto no se lee ni valida. `has_posiciones_pasadas` conserva la firma de la interfaz, pero no cambia estas reglas. Las posiciones anteriores y BN histórico siguen afectando a la contabilidad y balances del modelo común.

Full añade únicamente sus igualdades de definición EQC, sin que esta estrategia las utilice. Por tanto se mantiene la justificación algebraica de extensión/proyección de SPEC-006A. Esto no sustituye la verificación de la solución numérica que entrega cada backend: la discrepancia inicial se investiga y trata mediante la ampliación de §9, sin pretender demostrar corrección universal del backend.

## 3. Código, API y validaciones

Ubicación actual: [differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py#L385), módulo común de la base y las cinco estrategias de DifferencesSolver. Esta clase y su enum de tres miembros siguen reexportados por [lp_model/__init__.py](../src/lp_model/__init__.py). Los comentarios en español explican la validación previa, índices, pisos, pesos y variable objetivo. La reorganización conserva su formulación; véase el [índice del módulo](differences_solver_estrategias.md).

```python
EstrategiaMaximizarEquityConTrayectoriaFallo(objetivo: ObjetivoEquity)

aplicar(self, lp, EQ, N, trayectoria_acierto, trayectoria_fallo,
        has_posiciones_pasadas) -> pywraplp.Variable
```

`escenario_trayectoria` devuelve `'f'`. La selección del enum es obligatoria, sin valor predeterminado ni interpretación de cadenas.

Contrato de errores aprobado, local a esta estrategia:

- Objetivo que no sea miembro de ObjetivoEquity: `ValueError` en el constructor. Omitir el argumento produce el `TypeError` normal de Python.
- N que no sea un entero positivo, incluido bool: `ValueError` en `aplicar`.
- Fallo que no sea una `collections.abc.Sequence` de exactamente N elementos: `ValueError`. Listas y tuplas son válidas; textos, bytes, diccionarios y generadores se rechazan.
- Cada elemento debe implementar `numbers.Real`, excluyendo bool, y ser representable como float finito. Se admiten int/float; se rechazan cadenas numéricas, complejos, None, NaN, infinitos y enteros que desbordan float. Decimal no implementa Real y no forma parte de este contrato `List[float]`.
- Se valida el vector completo antes de añadir variables o restricciones de estrategia. La adaptación de números reales válidos a float es la representación numérica del backend; no se modifican las listas recibidas.

No se añaden validaciones globales de trayectorias a los solvers. Su construcción común sucede antes de `aplicar`: una entrada inválida de precios o un horizonte vacío pueden fallar antes de llegar a la validación local de la estrategia. La prueba de N inválido se realiza directamente sobre `aplicar`. La ampliación de §9 añade una comprobación independiente de aceptación de parámetros de SCIP.

La estrategia permite una trayectoria de acierto vacía o con valores arbitrarios. La API pública del solver todavía la convierte a tupla para el DTO: conservar esa operación no equivale a usarla como restricción; un objeto no iterable no es una nueva entrada pública admitida.

## 4. Uso

Ejemplo mínimo reproducible, con datos sintéticos y piso holgado:

```python
from decimal import Decimal
from common.price import Price
from lp_model import (
    DifferencesSolver,
    EstrategiaMaximizarEquityConTrayectoriaFallo,
    ObjetivoEquity,
)
from lp_model.full_differences_solver import FullDifferencesSolver
from lp_model.posiciones import CompraPasada, VentaPasada

def cotizacion(bid):
    bid = Decimal(bid)
    return Price(bid=bid, ask=bid + Decimal('0.00012'))

for clase in (DifferencesSolver, FullDifferencesSolver):
    for modo in ObjetivoEquity:
        solver = clase(
            spread=Decimal('0.00012'),
            estrategia=EstrategiaMaximizarEquityConTrayectoriaFallo(modo),
        )
        solver.set_precio_inicial(cotizacion('1.25000'))
        solver.set_precios([cotizacion('1.25100')], [cotizacion('1.24900')])
        # Sin operaciones anteriores: omitir esta carga y usar BN histórico 0.
        solver.add_posiciones_pasadas([
            CompraPasada(1, 'buy_previa', Decimal('1.24950'), .02),
            VentaPasada(2, 'sell_previa', Decimal('1.25050'), .03),
        ])
        par = solver.solve([], [-999.0], bn_acumulado=.30)
        if par is None:
            raise RuntimeError('El modelo no devolvió solución admisible.')
        problema, resultado = par
        print(clase.__name__, modo.name, resultado.objetivo)
```

Los seis casos con previas y piso holgado están incluidos en las pruebas; el óptimo independiente es 13,24. Además se ejecutó literalmente este bloque del documento: las seis combinaciones imprimen 13.24, salida 0. Se crea una instancia nueva por comparación. No volver a cargar las mismas previas para repetir una resolución: la carga existente es acumulativa. BN ya realizado se suministra una sola vez; los lotes previos representan el remanente, sin duplicar cierres históricos.

La API devuelve `(ProblemaSolver, ResultadoSolver)` para OPTIMAL/FEASIBLE y None para otros estados. Su DTO no expone el status real ni la cota. Las pruebas los observan antes del redondeo, sin sustituir el cálculo del backend. El hallazgo de §6 demuestra además que status/cota coincidentes por sí solos no bastan para contrastar el óptimo matemático.

## 5. Pruebas y oráculos

Archivo nuevo: [test_estrategia_maximizar_equity_con_trayectoria_fallo.py](../tests/differences_solver/test_estrategia_maximizar_equity_con_trayectoria_fallo.py). Se separa la auditoría contable existente en [auditoria_soluciones.py](../tests/differences_solver/auditoria_soluciones.py); [test_equivalencia_modelos.py](../tests/differences_solver/test_equivalencia_modelos.py) conserva sus casos y comprobaciones de estrategias anteriores, llamando al auxiliar común.

El auxiliar exige OPTIMAL, objetivo/cota coincidentes, disponibilidad por evento, cantidades en rejilla, cierre terminal, PL/BN/EQ por todas las rutas y consistencia del DTO. Reconstruye beneficios bid/ask con Decimal, sin usar `Posicion.pl` ni los helpers de rutas del modelo. Full verifica EQC excluyendo las aperturas propias, con EQC=EQ en acierto terminal. Los tickets se comprueban en la entrada conservada; `PosicionResultado` no ofrece campo ticket, por lo que las operaciones de salida se concilian por orden, origen, lado, apertura y cantidades, sin inventar ese campo.

Tolerancias: **1e-6** en magnitudes, objetivo y cota; **1e-8 lotes**; 1e-6 en unidades de rejilla .01. El DTO conserva redondeo a dos decimales; EQC se contrasta además dentro de .005+1e-6. No se amplían tolerancias para ocultar divergencias.

| Test | Cobertura |
|---|---|
| `test_api_y_seleccion_explicita` | Clase única, herencia, enum, escenario y selección obligatoria. |
| `test_n1_oraculo_tres_objetivos_y_estado_previo` | Ambos modelos, tres objetivos, sin previas B=0/3 y BUY/SELL previas .02/.03 B=.30; pisos −999, −5.6 y 0. Enumera todos los lotes raíz y cierres previos en Decimal; exige pertenencia al conjunto de calendarios óptimos. |
| `test_n2_oraculo_pisos_y_equivalencia` | N=2, pisos [−5.6,−2.24], sin/con BUY/SELL previas .01/.01 y B=0/.30; enumera los calendarios completos y conserva todos los vectores EQ óptimos. |
| `test_casos_que_distinguen_los_objetivos` | Dos fixtures N=2 sin previas y pisos holgados separan las preferencias de los tres modos. Comprueba conjuntos de EQ óptimos, no igualdad artificial de decisiones. |
| `test_independencia_acierto_y_listas_intactas` | Ambos modelos/modos, sin/con previas, cambia acierto por [], valores extremos y NaN/texto. LP exportado idéntico, mismo objetivo y entradas intactas. |
| `test_restricciones_exactas_y_equity_decreciente` | LP aislado N=3: exactamente tres pisos y definición objetivo; cada fila tiene su coeficiente/límite exacto. Raíz negativa, equities decrecientes y EQa<EQf admitidos. Flag True/False produce la misma formulación. Todos los pisos distintos y activos. |
| `test_piso_en_cada_instante_e_infactibilidad_real` | N=3, piso imposible alternativamente en k=1, k=2 y k=N; ambos modelos, modos y estados previos: exige INFEASIBLE real y None. |
| `test_n3_piso_intermedio_activo_y_extremos_holgados` | Precios planos sin spread; valor constante calculable a mano, con/sin previas; piso intermedio activo y extremos holgados. |
| `test_trayectorias_invalidas_antes_de_mutar_lp` | Fallo inválido por forma, longitud, tipo o finitud; sin cambios parciales del LP, incluido error en último elemento; excepción por API pública en ambos modelos/modos. |
| `test_horizonte_invalido_y_secuencia_valida` | Rechazo local de N inválido y aceptación de tupla válida por ambos solvers. |
| `test_repeticion_y_optimos_alternativos` | Contextos nuevos sin recargar previas, estado intacto, mismo objetivo; precios planos sin spread con 121 parejas raíz óptimas. |

Para N=1 se enumeran 121 calendarios sin previas y 1452 con previas .02/.03. En N=2 se enumeran 66 calendarios por lado raíz (cantidad y cierre en 1a), 11 cantidades por lado de apertura en 1a y, con previas .01/.01, 3 calendarios por posición (cerrar en raíz, en 1a o en la hoja). Total: 527.076 calendarios sin previas y 4.743.684 con previas, antes de filtrar pisos. Las hojas cierran el remanente. No se llama al constructor OR-Tools para calcular expectativas.

Los beneficios en puntos enteros se obtienen mediante diferencias Decimal. Para los fixtures N=2, una unidad de lote .01 por un punto produce .01 unidades EQ: se enumeran centésimas enteras exactas, incluyendo BN y spread, y se validan todos los vectores de EQ óptimos. No se presupone que los tres objetivos elijan el mismo calendario.

Datos sintéticos direccionales: raíz bid 1.25000, acierto 1.25100/1.25200, fallo 1.24900/1.25000; ask=bid+.00012. Previas BUY a 1.24950 y SELL a 1.25050. Punto .00001, rejilla .01 y máximo por apertura .1, según la implementación común. Sin aleatoriedad en datos ni muestreo; no se configura semilla interna del backend. No se usan datasets externos ni intervalos históricos.

## 6. Referencias matemáticas y hallazgo numérico

Óptimos **independientes** N=1 (coinciden las tres funciones):

| Estado | T_f=−999 | T_f=−5.6 | T_f=0 |
|---|---:|---:|---:|
| Sin previas, B=0 | 8.80 | **4.40** | 0.00 |
| Sin previas, B=3 | 11.80 | 9.16 | 4.76 |
| BUY .02 / SELL .03, B=.30 | 13.24 | 8.84 | 4.44 |

N=2, pisos [−5.6,−2.24]: el oráculo obtiene FINAL/SUMA/PONDERADA = **10.28/14.56/18.84** sin previas, y **14.34/20.68/27.02** con previas .01/.01, B=.30. Hay respectivamente uno y dos vectores EQ óptimos por modo. Estos son valores de referencia; un resultado numérico que no los alcance no pasa la aceptación.

Casos que sí separan objetivos, con pisos [−999,−999], sin previas y B=0:

| Segundo acierto | FINAL | SUMA | SUMA_PONDERADA | Preferencia de apertura nueva en 1a |
|---|---:|---:|---:|---|
| 1.25118 | 11.20 | 19.40 | 28.20 | FINAL compra .10; SUMA y PONDERADA no abren. |
| 1.25130 | 13.60 | 21.20 | 29.40 | FINAL y SUMA compran .10; PONDERADA no abre. |

Los pisos no se eliminan en estas pruebas: resultan holgados. En 1.25118 los pares (EQ1a,EQ2a) óptimos son (7.60,11.20) para FINAL y (8.80,10.60) para los otros. En 1.25130 son (7.60,13.60) para FINAL/SUMA y (8.80,11.80) para PONDERADA. Ambos modelos alcanzan las referencias de estos dos fixtures.

### Incidencia inicial reproducida, antes de la corrección: OPTIMAL subóptimo

Sin previas, B=0, N=1, T_f=[−5.6], cotizaciones direccionales anteriores:

- El backend predeterminado entrega compra raíz .10 y venta raíz .07, EQa=.96 y EQf=−5.04; estado **0 OPTIMAL**, cota .96.
- La enumeración completa encuentra compra raíz .05 y venta raíz 0: EQa=.05×88=**4.40** y EQf=.05×(−112)=**−5.60**. Es el calendario óptimo único.
- Añadir **solo en una ejecución diagnóstica** las igualdades C0=.05 y V0=0 al mismo modelo hace que SCIP resuelva OPTIMAL con objetivo 4.40. El plan superior es admisible para las restricciones originales; no es una comparación entre óptimos alternativos.
- Ambos solvers y los tres modos exhiben el fallo N=1. Variar el piso a −5.60001 o −5.59999 también entrega .96 en el diagnóstico; la diferencia no se explica únicamente por estar exactamente sobre la frontera.
- En una ejecución diagnóstica separada, `SetSolverSpecificParametersAsString('presolving/maxrounds = 0')` devuelve True y recupera 4.40. Desactivar solo strong/weak dual reductions no lo recupera. **Estos parámetros no se incorporan al código ni a los tests de aceptación.**

En N=2 se observa además que Full/FINAL entrega el vector (EQ1a,EQ1f,EQ2a,EQ2f)=(4.16,−5.60,10.16,−1.84), frente al óptimo independiente (4.28,−5.60,10.28,−1.72). La diferencia .12 es muy superior a la tolerancia 1e-6.

Con previas N=2, Base/FINAL y Base/PONDERADA alcanzan los valores del oráculo (14.34 y 27.02), pero sus cotas son 14.341103736316748 y 27.02077088095639 respectivamente. Las diferencias de .0011037363 y .000770881 superan el criterio acordado de 1e-6 aunque el status sea OPTIMAL. **Estos dos fallos son de certificación a la tolerancia exigida, no evidencia de que los planes sean subóptimos.** El auditor se detiene en esa aserción inicial, por lo que su recorrido contable completo queda pendiente en esos dos subcasos. No se relaja el criterio para aceptarlos.

El LP exportado incluye el piso y la definición de objetivo correctos. La ejecución sin presolve y el plan fijado acotan el diagnóstico, pero **no identifican todavía el componente exacto ni prueban una corrección general**. No se atribuye el fallo a una versión del backend sin una investigación adicional. La restricción nueva hace observable una incidencia del procesamiento del modelo común que no cubría la referencia anterior.

Comprobación breve del caso en la raíz (con PYTHONPATH incluyendo src y tests/differences_solver). El comentario distingue el resultado histórico del obtenido con la corrección de §9:

```python
from test_equivalencia_modelos import MODELOS, configurar, resolver_observando
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity

for clase in MODELOS:
    modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.FINAL))
    r = resolver_observando(modelo, tf=[-5.6])
    print(clase.__name__, r['status'], r['ctx'].lp.Objective().Value())
    # Antes de corregir: estado 0, objetivo .96. Con la corrección: 4.40.
    ctx = modelo._build_model(0, False)
    obj = modelo._estrategia.aplicar(ctx.lp, ctx.EQ, 1, [], [-5.6], False)
    ctx.lp.Add(ctx.C0.var == .05)
    ctx.lp.Add(ctx.V0.var == 0)
    print(ctx.lp.Solve(), obj.solution_value())  # 0, 4.40
```

## 7. Entorno, comandos y resultados de la entrega inicial

Raíz Git verificada: repositorio independiente `modelo_control`; HEAD **5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18**, con cambios previos del propietario. La comprobación de propiedad Git requiere `-c safe.directory=C:/Users/jdiego/source/repos/modelo_control` por comando en este sandbox; no se modifica configuración Git.

Windows, `env311/Scripts/python.exe`, Python **3.11.2**, OR-Tools **9.15.6755**, SCIP **10.0.0**, SoPlex **8.0.0**. No se instalan dependencias.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH=Join-Path (Get-Location) 'src'
$env:MPLBACKEND='Agg'
$env:MPLCONFIGDIR=Join-Path $env:TEMP 'modelo-control-mpl'
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p '*test*.py' -v
```

Referencia anterior a esta implementación: **10 tests en 2.002 s, OK, salida 0**. Antes de crear la clase, la prueba de su API falla con ImportError, evidenciando la funcionalidad ausente. Primera ejecución integrada: **20 tests en 126.553 s, salida 1, tres fallos y dos errores**. Los dos errores eran del arnés de tests (comparación de listas incompletas tras una aserción fallida) y se corrigen; los fallos de optimalidad no se eliminan. Se amplía la cobertura N=3 y se continúa la ejecución de los modos aunque falle una comparación.

Resultado final de la **entrega inicial, anterior a la corrección**, con todos los modos recorridos: **21 métodos en 94.520 s; 19 métodos pasan y dos contienen 10 subtests fallidos; cero errores de ejecución; salida 1, FAILED (failures=10)**. Los diez métodos históricos pasan. Los dos métodos que fallan son los de oráculo N=1 y N=2:

| Fallos finales | Cantidad | Clasificación |
|---|---:|---|
| N=1, sin previas/B=0, piso −5.6; ambos modelos y tres modos | 6 | Calendario entregado (10,7) fuera del conjunto óptimo {(5,0)}; objetivo .96 frente a 4.40. |
| N=2, sin previas, Full/FINAL | 1 | Vector fuera del conjunto óptimo; objetivo 10.16 frente a 10.28. |
| Comparación N=2, sin previas, FINAL Base/Full | 1 | 10.28 frente a 10.16; equivalencia numérica incumplida. |
| N=2, con previas, Base/FINAL y Base/PONDERADA | 2 | Objetivo coincide con oráculo, pero distancia objetivo/cota supera 1e-6. |

Las comparaciones de equivalencia se aíslan en subtests para seguir ejecutando los otros modos aunque una falle. La iteración anterior a ese ajuste ejecutó 21 métodos en 78.491 s, con ocho fallos y sin errores; se descarta como resultado de cobertura completa N=2 porque su primera comparación fallida interrumpía ese método. La ejecución de 94.520 s es la referencia histórica anterior a la ampliación; §9 contiene el resultado actualizado.

Revisión de integridad frente a la instantánea SHA-256 previa: **128 de 130 archivos existentes bajo src/tests/docs/specs intactos**. Solo se modifican `src/lp_model/__init__.py` y `tests/differences_solver/test_equivalencia_modelos.py`; se crean el módulo de estrategia, auxiliar contable, test nuevo y este informe: seis archivos de alcance. Al recomponer el método anterior a partir del auxiliar y del wrapper, y retirar su import nuevo, el SHA-256 del test reconstruido coincide exactamente con el original (`9843161ed746f3dd0412804621db1574c435b7161c8141a597b0c241d3e6ef97`): las aserciones se conservan, solo cambia su ubicación y orden de ejecución. Solvers y estrategias anteriores permanecen idénticos a la instantánea. Se comprueba sintaxis con AST en los cinco archivos Python afectados y se revisa el diff; no se introducen espacios finales (el inicializador ya tenía uno en una línea intacta). `git diff --check` sale 0, con avisos de conversión LF/CRLF.

El aviso `FigureCanvasAgg is non-interactive` pertenece al test gráfico antiguo: no abre ventana ni produce fallo. La caracterización de NameError de MaximinFallo sigue pasando como caracterización del defecto preexistente, sin validar funcionalmente esa estrategia.

## 8. Trazabilidad de la entrega inicial, antes de la ampliación

| ID | Estado |
|---|---|
| E1-01 | Implementado: clase única, enum, constructor explícito y exportaciones. |
| E1-02 | Implementado y comprobado estructuralmente: pisos en todos los instantes; casos activos/holgados, extremos y nodo intermedio, e infactibilidad real. La aceptación numérica completa sigue ligada a la incidencia del solver. |
| E1-03 | Comprobado: no se lee/valida acierto; LP idéntico al variar sus valores y listas intactas. |
| E1-04 | Tres expresiones implementadas y distinguidas por oráculos N=2; **pendiente de aceptación global** por los casos subóptimos N=1/N=2. |
| E1-05 | Comprobado: solo pisos y definición objetivo; mismo LP con flag True/False; sin monotonicidad ni piso raíz. |
| E1-06 | Casos con BUY/SELL, BN histórico, cierres y balances. Los casos que completan el auditor concilian; en Base N=2 con previas/FINAL y PONDERADA la auditoría se detiene por la cota, pendiente de resolución. |
| E1-07 | Errores locales explícitos e infactibilidad con status real. Los falsos certificados de optimalidad quedan expuestos como fallos, sin fallback. |
| E1-08 | **No aceptado**: igualdad estructural justificada, pero discrepancia numérica Base/Full y óptimos independientes incumplidos. |
| E1-09 | Regresión histórica conservada; fuentes de estrategias y solvers sin cambios. Maximin conserva su error conocido. |
| E1-10 | Este informe conserva contrato, ejemplos, referencias, comandos, resultados y limitaciones. |

En la entrega inicial se solicitó autorizar una investigación/corrección acotada de SPEC-006A para la incidencia numérica. El propietario autorizó investigar y después aprobó el plan concreto. §9 registra su implementación y aceptación. Desactivar todo el presolve quedó como observación diagnóstica; la solución aprobada impide únicamente multiagregación y fija los límites de gap a cero.

La entrega inicial autorizó la nueva estrategia, sus exportaciones, tests/auxiliar contable y este documento. La ampliación autoriza además configurar SCIP en la base, añadir su test de regresión y actualizar ambos informes. No se modifican especificaciones, estrategias anteriores, modelo matemático, Market, backtest ni datos. No hay commit, push ni tags.

## 9. Corrección aprobada y aceptación actual

El propietario aprobó ampliar SPEC-006A y después aprobó el plan específico de configuración común. El diagnóstico, los parámetros efectivos y sus fuentes se documentan en [equivalencia de modelos §9](equivalencia_differences_solver.md#9-corrección-numérica-aprobada-al-ejecutar-spec-006b), evitando duplicar aquí el contrato del solver.

La configuración se aplica en `DifferencesSolver._build_model` y Full la hereda; no cambia ninguna expresión de esta estrategia. Impide la multiagregación problemática de SCIP y solicita cerrar el gap relativo y absoluto. Un rechazo de configuración produce RuntimeError antes de Solve. Otros backends conservan su configuración; el caso mínimo CBC se comprueba por separado, sin afirmar validación general de ese backend.

Se añade [test_configuracion_numerica_solver.py](../tests/differences_solver/test_configuracion_numerica_solver.py), con cuatro métodos: caso mínimo con oráculo Decimal, rechazo de configuración, ausencia de parámetros SCIP en CBC e igualdad del modelo matemático exportado. Antes del cambio reprodujo ocho subtests fallidos en .413 s; tras el cambio, cuatro métodos en .357 s, OK. Los 21 métodos ya existentes se ejecutan sin cambiar aserciones o tolerancias.

**Resultado integrado: 25 métodos en 121.344 s, OK, salida 0, sin fallos, errores ni skips.** Se ejecuta el comando de §7 con `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1`, `-B`, `MPLBACKEND=Agg` y `MPLCONFIGDIR` en TEMP. Entorno: Python 3.11.2, OR-Tools 9.15.6755, SCIP 10.0.0 y SoPlex 8.0.0; HEAD `5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18` más los cambios locales preservados y esta implementación. El aviso gráfico de Agg no produce fallo.

Los seis casos N=1 con B=0/T_f=−5.6 alcanzan ahora 4.40 con compra raíz .05/venta 0. En N=2, ambos modelos y los tres modos alcanzan los valores del oráculo de §6, incluidos 10.28 para Full/FINAL sin previas y 14.34/27.02 para Base con previas/FINAL y PONDERADA. Se comprueba también la cota dentro de 1e-6. Las auditorías que antes se interrumpían se completan y concilian PL/BN/EQ, cierres y balances; EQC se contrasta por separado. La comparación admite todos los óptimos alternativos calculados y no impone desempates nuevos.

| ID | Aceptación actual y evidencia |
|---|---|
| E1-01 | Cumplido: única clase, enum con tres miembros, constructor obligatorio y exportaciones; prueba de API. |
| E1-02 | Cumplido: pisos en k=1…N, índices y coeficientes exactos; casos activos/holgados, extremos y nodo intermedio, incluido N=3. |
| E1-03 | Cumplido: acierto no se usa ni valida; formulaciones idénticas al variar sus valores y entradas intactas. |
| E1-04 | Cumplido: tres objetivos recalculados, oráculos exhaustivos N=1/N=2 y dos fixtures que distinguen sus preferencias. |
| E1-05 | Cumplido: únicamente pisos de fallo y definición objetivo; flag previo no cambia la formulación; admite raíz negativa, equities decrecientes y EQa<EQf. |
| E1-06 | Cumplido en los casos aprobados: BUY/SELL previas, BN histórico y remanentes, tickets de entrada, cierres por origen, contabilidad y balances conciliados en ambos modelos. |
| E1-07 | Cumplido: datos inválidos con errores explícitos e infactibilidad real/None; rechazo de configuración sin resolver ni fallback silencioso. |
| E1-08 | Cumplido: ambos modelos para todos los casos relevantes; objetivo/cota a tolerancia, factibilidad, contabilidad por cada solución y EQC aparte. Proyección matemática preservada. |
| E1-09 | Cumplido: diez métodos históricos pasan; estrategias anteriores y firmas intactas, referencias de objetivo conservadas. La selección de un óptimo alternativo puede cambiar con la configuración del backend. |
| E1-10 | Cumplido: contrato, fórmulas, ejemplos, tests, resultados históricos/actuales, entorno, parámetros y limitaciones en este informe y el del solver. |

SPEC-006B queda entregada bajo ese contrato. La política numérica evita la incidencia reproducida en este entorno; no demuestra corrección universal de SCIP ni corrige su código interno. Puede aumentar el trabajo del solver. El defecto preexistente de MaximinFallo sigue fuera de alcance y no supone una validación de esa estrategia ni del backtest completo. No se añaden dependencias ni se hacen commits/push/tags. El siguiente trabajo previsto por la especificación es SPEC-006C; no se inicia en esta entrega.

Integridad de esta ampliación: 131 de 134 archivos existentes permanecen intactos; solo cambian la configuración de DifferencesSolver y los dos informes, y se añade el test de configuración. La clase, el enum, las exportaciones y los tests contables/de estrategia entregados antes permanecen sin cambios. La revisión de diff, sintaxis, enlaces locales y whitespace se registra en el informe del solver §9.4.
