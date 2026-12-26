# Depuración nominal de BackTest — SPEC-011A

## Alcance y configuración aprobada

Implementación autorizada tras auditoría de solo lectura el 24/12/2026.
Referencia Git inicial: rama `main`, commit `a9fdf8c`. El propietario mantiene
un cambio propio en `differences_solver_estrategias.py` (CustomKbyK), que esta
implementación no modifica. Se aplica [SPEC-011A](../specs/011-backtest-debug/spec-backtest-debug.md).

El propietario seleccionó `EstrategiaMaximizarEquityConTrayectoriaFallo` y
`TrayectoriaFalloPropuesta`, y confirmó expresamente el objetivo `SUMA`.
Ta es `None`; no se genera una trayectoria de acierto artificial. El objetivo
es la suma de EQ de acierto k=1..5, conservando todas las restricciones reales
de la estrategia, incluida EQ(k,a)>=EQ(k,f) desde k=2. No se altera ninguna
ecuación, estrategia, trayectoria ni parámetro numérico del backend.

| Parámetro de los tests reales | Valor |
|---|---|
| Bid del primer ciclo | Decimal `1.25000` |
| R, en precio | Decimal `0.00100` |
| Spread, en precio | Decimal `0.00012` |
| Punto de cotización q | `0.00001` |
| Horizonte / histórico | N=5 / H=10 |
| Rejilla / máximo efectivo por posición nueva | .01 / .10 lotes |
| Objetivo | `ObjetivoEquity.SUMA` |
| Predictor | `PredictorFijo`, cinco SUBE o cinco BAJA |
| Trayectoria de fallo | `TrayectoriaFalloPropuesta()` |
| Semilla / datos | No procede / velas sintéticas deterministas |
| Fecha inicial / intervalo | 24/12/2026 08:00, un minuto; timestamp sintético sin zona |

El generador de fallo devuelve `round(eq_real+b[k-1],4)`, con
`b=[-1.12,-.24,0,0,0]`. Se utiliza su implementación existente. Sus argumentos
históricos de calibración no intervienen en esta regla: no se confunde su
`lotes_max` histórico con el límite de posición del solver ni se recalibra.
Los lotes .01/.02 de los oráculos contables son fixtures, no decisiones
impuestas al optimizador. Véase [trayectorias](failure_trajectories.md).

El modelo conserva su limitación previa: las posiciones LP fijan internamente
q=.00001, rejilla .01 y máximo .10 aunque el constructor acepte otros valores.
Esta entrega solo valida la configuración efectiva anterior; no corrige esos
parámetros dentro del solver ni modifica Market.

## Flujo, reloj e información disponible

`BackTest.ejecutar()` mantiene `range(H,len(velas)-N)`. El instante físico i
utiliza `velas[i-1].close`, `velas[i].timestamp` y exclusivamente las H velas
anteriores `velas[i-H:i]`. No lee OHLC de la vela futura para decidir.
El timestamp corresponde al inicio conocido de la siguiente vela.

Diez movimientos históricos alternados suman cero. `SerieVelasSimple` produce
una vela más que movimientos: 15 movimientos dan 16 velas y un ciclo; 17 dan
18 velas y tres ciclos físicos 10,11,12, lógicos 0,1,2. Los cinco movimientos
auxiliares finales satisfacen el margen del bucle; no son entradas futuras del
predictor. No se añade límite de ciclos ni liquidación artificial al final.

Cada ciclo nominal:

1. Crea un intento identificable y valora Market antes de operar.
2. Predice precios de acierto k=1..N y calcula fallos por la simetría existente.
3. Calcula Tf con EQ real, conservando Ta ausente; adapta posiciones abiertas.
4. Resuelve con BN acumulado y las posiciones realmente remanentes.
5. Captura problema, solución y status antes de ejecutar k=0.
6. Valida correspondencias y cantidades, aplica exclusivamente k=0 y registra
   cada operación confirmada por Market.
7. Conserva magnitudes y posiciones posteriores al mismo precio del ciclo.

No se ejecuta k>0 ni se conserva el plan como órdenes pendientes. En el siguiente
ciclo se revaloran las posiciones abiertas reales. La rama anterior se etiqueta
solo cuando el sucesor inmediato coincide con el bid previsto de acierto/fallo
k=1; se deja ausente si no coincide. No se clasifica por el signo del beneficio.

## Predictor fijo

`predict_ia.PredictorFijo(patron, R, spread)` implementa PredictorBase sin
cambiar su firma `predecir(historial,precio_actual,n_horizonte)`.
`patron` es una secuencia no vacía de cadenas SUBE/BAJA; se copia a tupla.
R y spread deben ser Decimal finitos positivos, en precio. El horizonte entero
positivo debe coincidir exactamente con el patrón: no se recorta ni rellena.
Los precios actuales/predichos deben ser positivos y el ask mayor que el bid.
Los tipos incorrectos producen TypeError; los valores inválidos, ValueError.

```python
from decimal import Decimal as D
from market import Price
from predict_ia import PredictorFijo

p = PredictorFijo(['SUBE'] * 5, D('.00100'), D('.00012'))
precios = p.predecir([], Price(D('1.25000'), D('1.25012')), 5)
# bids: 1.25100, 1.25200, 1.25300, 1.25400, 1.25500
# Con bid actual 1.25100: 1.25200, ..., 1.25600.
```

No consulta histórico, futuros, contador de llamadas, optimizaciones ni resultados
anteriores. No calcula Tf, equity ni órdenes. Los tests incluyen patrones mixtos
y bajistas, independencia de histórico y ausencia de mutación de entradas.

## Captura y política de fallos

Se amplía `EstadoControlador` con campos opcionales, reutilizando su contrato.
`BackTest.ejecutar()` sigue devolviendo la lista de estados factibles ejecutados;
`controlador.estados` y `ultimo_estado` mantienen esa semántica. Las nuevas
propiedades `controlador.intentos` y `backtest.intentos` contienen todos los
intentos, también infactibles o interrumpidos por error. Cada intento contiene:

- Índices físico/lógico, timestamp, bid/ask e histórico copiado.
- Configuración numérica, clase/parámetros simples de predictor, estrategia y
  generadores, caminos y Ta/Tf exactas, incluidos None y ceros.
- Posiciones anteriores y posteriores, BN acumulado, PL y EQ en ambas fases.
- ProblemaSolver, ResultadoSolver, status OR-Tools, fase, motivo y error.
- Eventos `OperacionEjecutada` confirmados: acción, ticket, lado, lotes, precio y fecha.
- Identidad del ciclo anterior y rama observada causalmente cuando se conoce.

Los snapshots copian datos de dominio (Position y sus cierres, Candle, Price,
listas de predicciones y trayectorias). Nunca se hace deepcopy del contexto LP,
variables ni backend. Los DTO del solver se retienen sin volver a optimizar.

`DifferencesSolver.ultimo_status` y `ultimo_problema` son diagnósticos del solve
nominal, reiniciados en cada llamada. El problema se conserva también cuando
la resolución es infactible. Un fallo previo a construir/aplicar la estrategia
puede dejar ambos ausentes; no se inventa un DTO o un status. No se amplía esta
API diagnóstica a los solvers derivados que sobrescriben `solve`.

INFEASIBLE: conservar Market, valorar y registrar sin nuevas operaciones y
continuar. Un proveedor controlado que devuelve None sin status se registra como
sin solución de motivo desconocido; no se afirma infactibilidad. Los otros
status no utilizables y errores de predicción, entrada, resolución o aplicación
se registran y propagan. FEASIBLE sigue siendo utilizable, conforme al contrato
previo, pero nunca se etiqueta OPTIMAL.

Ante una aplicación parcialmente ejecutada se conservan las operaciones ya
confirmadas y el estado real posterior; se propaga el error y no se añade ese
intento a `estados`. No hay rollback ficticio ni continuación silenciosa.

## Tickets, ejecución y reconciliación

AdaptadorLP ordena por ticket y transmite lado, apertura y lotes restantes.
El DTO de salida no lleva ticket: se comprueba la correspondencia ordenada por
número de entradas, ticket existente, lado, apertura y volumen, antes de mutar
Market. Se validan cantidades finitas/no negativas, máximo de apertura, precios,
cierres no excesivos y ausencia de aperturas duplicadas por lado. Solo k=0 tiene
efectos. Los cierres parciales conservan ticket y apertura; los totales dejan de
entrar en el ciclo siguiente.

Las comparaciones usan la misma fase, precio y operaciones:

```text
EQ_antes   = BN_acumulado_antes   + PL_antes
EQ_despues = BN_acumulado_despues + PL_despues
PL_despues = resultado.pl0
BN_acumulado_despues - BN_acumulado_antes = resultado.bn0
EQ_despues = resultado.eq0
```

`eq0` sí incluye BN previo en la ecuación efectiva del modelo, pese al resumen
incompleto del docstring histórico del DTO. No se suma BN previo dos veces.
Se prueba el cierre parcial .02→.01 a bid 1.25100, apertura ask 1.25012:
BN=.88, PL=.88, EQ=1.76; tras cerrar el resto, BN=1.76 y PL=0. Se comprueba
también venta, mantenimiento y pérdida prevista frente al movimiento observado.

El DTO redondea magnitudes a dos decimales. En estos escenarios, precios en
puntos enteros y lotes .01 dan resultados en centésimas: tolerancia de equity
1e-6 y lotes 1e-8. Para otras entradas se debe justificar por separado el error
de redondeo, cuyo límite genérico del DTO es .005 más error numérico. No se
amplían tolerancias para ocultar diferencias. No se identifica EQ previsto k=1
con EQ real del ciclo siguiente: el plan podía incluir nuevas operaciones allí.

## Dibujadores y limitaciones para SPEC-011B

El controlador usa `debug=False` por defecto: captura sin dibujar ni necesitar
`set_candles`. Con `debug=True` muestra PredictorDrawing y ForexDrawing antes
de aplicar k=0, manteniendo el dibujo interactivo expresamente solicitado.
`set_candles` solo aporta futuros a esa vista opcional, fuera del cálculo.
BackTest.debug controla la gráfica final y su salida detallada propia.

ForexDrawing se reconstruye después con `intento.problema` e
`intento.resultado`, `mostrar=False` y `guardar_en=...`; no se recalcula el LP.
No se modifica su representación aprobada. Los tests guardan figuras temporales
y cierran únicamente sus propias figuras, prohibiendo llamadas a show.

**Límite pendiente:** EquityDrawing todavía suma cierres desde BN inicial cero,
sustituye ausencias por ceros y no marca infactibles. Puede reutilizarse en el
caso probado de tres ciclos ejecutados y BN inicial cero; no debe interpretarse
su salida como representación válida de una historia general con BN inicial o
ausencias. Los snapshots ya conservan la evidencia necesaria para adaptar ese
consumidor en SPEC-011B. Esta entrega no altera el dibujador ni fabrica datos.

## Tests, ejecución y evidencia

Desde la raíz, sin instalar dependencias:

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/backtest"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/backtest -v
```

El nuevo paquete `tests/backtest` tiene `__init__.py`; también se descubre desde
`tests`. No se añaden parches sys.path ni se activan masivamente tests antiguos.
El resto de carpetas conserva sus mecanismos de descubrimiento históricos.

| IDs | Evidencia automatizada |
|---|---|
| BT-T01–03 | test_predictor_fijo: patrones, repetición relativa, entradas inválidas |
| BT-T04–06 | test_backtest_cycle: cronología, orden de llamadas, previas y BN |
| BT-T07–12 | Oráculos compra/venta, parcial/total, tickets, solo k=0 y no-op |
| BT-T13–16 | Infactible, errores, ausencia/ceros, snapshots y captura sin GUI |
| BT-I01/I02 | Solver y mercado reales: uno y tres ciclos BT01 |
| BT-I03 | Ocho microejecuciones BT01–BT04 × SUBE/BAJA, 24 intentos |
| BT-I04–06 | Contrafactual causal, inventario/BN inicial, repetición limpia |
| BT-I07 | Reconstrucción de ForexDrawing y EquityDrawing en archivos temporales |
| BT-I08 | Regresiones separadas de mercado, solver, trayectorias y controladores |

Los tests de contrato utilizan DTO/dobles explícitos para forzar decisiones;
no se atribuyen al optimizador. Los tests reales no sustituyen predictor fijo,
generador, controlador, solver ni mercado. Exigen OPTIMAL en la referencia
numérica y reconciliación: una respuesta cualquiera no se acepta como éxito.

Entorno verificado: Python 3.11.2 de `env311`, OR-Tools 9.15.6755,
SCIP 10.0.0 (SoPlex 8.0.0), Matplotlib 3.10.9 y NumPy 2.4.6.
No está instalado pytest; se utiliza unittest sin instalar dependencias.

Resultados ya ejecutados durante la implementación:

| Selección | Resultado |
|---|---|
| `-m unittest test_backtest_cycle test_predictor_fijo test_diagnostico_solver` | 23 correctos |
| `test_backtest_three_steps.TestBacktestReal.test_bt_i01_un_ciclo_real` | 1 correcto, OPTIMAL |
| `test_backtest_three_steps.TestBacktestReal.test_bt_i02_tres_ciclos_bt01_sube` | 1 correcto, tres ciclos OPTIMAL |
| BT-I03, ocho microejecuciones | 1 método correcto; 24 intentos OPTIMAL, reconciliados |
| BT-I04–07, contrafactual, BN inicial, repetición y dibujo | 4 métodos correctos; PNG temporales generados sin show |
| `-B tests/market/test.market.py` | 18 correctos |
| Regresión agregada descrita a continuación | 101 entradas: 99 correctas, 1 fallo, 1 error de carga; ninguna omitida |

La regresión agregada usa `unittest.TestLoader.discover` sobre common,
trayectorias, drawing y backtest_tree; selecciona además
`test_controlador_acierto_fallo`, `test_configuracion_numerica_solver`,
`test_equivalencia_modelos`, `test_contrato_trayectorias_drawing` y
`test_estrategia_maximizar_equity_con_trayectoria_fallo`. Incluye los tests ya
existentes de modelos derivados como regresión, sin iniciar comparaciones o
experimentos nuevos con esos modelos.

Incidencias ajenas a esta entrega, conservadas y no convertidas en éxito:

- `TestEstrategiaEquity.test_restricciones_exactas_y_equity_decreciente`, línea
  256: espera 4 filas, recibe 6. El test no incorpora las dos comparaciones
  EQa>=EQf añadidas desde k=2 a la estrategia vigente. Ya falló en la auditoría.
- `tests/backtest_tree/test_controlador_robusto.py`, línea 1540: IndentationError
  al importar. Ese archivo no tiene modificaciones en esta entrega.
- Los dos métodos antiguos seleccionados de `tests/backtest_trip/backtest_test.py`
  fallaron en la auditoría por `TrayectoriaFallo.desde_lots_max` inexistente;
  también conservan una firma antigua. No se activan ni reescriben aquí.

Resultado conjunto de SPEC-011A: **30 métodos nuevos correctos** (23 unitarios/
contrato/diagnóstico y 7 de integración). No hay omisiones ni fallos en estos
tests. Se ejecutó primero BT-I01, después BT-I02, y finalmente los cinco métodos
BT-I03–07 en una selección explícita de unittest, que terminó correctamente en
901.497 s. BT-I03 exige las ocho combinaciones y sus 24 intentos; no considera
un resultado infactible como equivalente a uno óptimo. Los siete métodos de
integración pasan con la configuración SUMA/Ta=None/Tf aprobada.

Después del ajuste del manejo de errores de valoración posterior se repitieron
los 23 tests de contrato/diagnóstico y el caso real aislado BT-I01: correctos.
El ajuste afecta a cuándo se declara correcto un ciclo, no al cálculo ni a sus
decisiones. La repetición real aislada terminó en 21.282 s. El descubrimiento
desde `tests` incluye los 30 métodos nuevos; las carpetas históricas siguen
requiriendo sus selecciones explícitas descritas antes.

Las dos incidencias de la regresión general quedan abiertas y documentadas.
No se declara validada la suite completa ni cerrada la fase global del backtest.

Comprobaciones estructurales ejecutadas: los AST de `_build_model` y
`_construir_resultado` coinciden con HEAD; `git diff --exit-code` confirma que
Market y los generadores no cambian. La revisión de whitespace de los archivos
de esta entrega pasa. El diff general también muestra whitespace previo en
la línea modificada por el propietario de CustomKbyK, que se conserva intacta.

No se crea predictor definitivo, motor experimental de BackTest, Word ni skill.
No se valida rentabilidad ni se declara cerrada la fase global del backtest.
