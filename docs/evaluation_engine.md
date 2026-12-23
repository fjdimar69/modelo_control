# Motor de evaluación de DifferencesSolver

Implementación de [SPEC-010](../specs/010-experimentation/spec-evaluation_engine.md)
en [evaluate_differences_strategy.py](../experiments/001-differences_solver/evaluate_differences_strategy.py).
Es un motor programático reutilizable: no crea ni selecciona estrategias,
objetivos o trayectorias. Importarlo no resuelve casos ni crea archivos o ventanas.

## API y separación de responsabilidades

```python
evaluate(strategy, horizon, success_trajectory, failure_trajectory,
         initial_price, R, spread, *, lots_max, pip_size,
         posiciones_pasadas=(), bn_acumulado=0.0, solver_name='SCIP',
         results_dir=DEFAULT_RESULTS_DIR, open_word=True,
         strategy_label=None, strategy_factory=None) -> EvaluationResult
```

La estrategia es una instancia ya configurada de `SolverEstrategia`. Sus
restricciones y función objetivo se aplican sin cambios. No existe un argumento
de objetivo, modo o pesos en el motor. `strategy_label` es únicamente texto del
informe: no se interpreta ni cambia la estrategia.

| Entrada | Tipo, unidad y contrato |
|---|---|
| `horizon` | int positivo, sin booleanos; N instantes futuros. |
| Ta/Tf | Secuencias de N números Real finitos, sin booleanos, o None. Negativos y ceros son válidos. |
| `initial_price` | common.Price con bid/ask Decimal finitos; ask-bid debe coincidir con spread. |
| `R`, `spread`, `pip_size` | Decimal en precio. R y spread no negativos; punto existente .00001. |
| `lots_max` | Máximo de nueva apertura en lotes; actualmente solo .10. |
| `posiciones_pasadas` | CompraPasada/VentaPasada, con apertura Decimal y lotes pendientes positivos en rejilla .01. |
| `bn_acumulado` | Real finito, en unidades actuales de equity. No se reinfiere de posiciones previas. |
| `solver_name` | SCIP por defecto; también CBC o SAT si están disponibles como backend MILP. |
| `results_dir` | Directorio padre configurable; cada campaña crea un subdirectorio UTC+UUID nuevo. |
| `open_word` | Booleano; True por defecto, False en automatización y tests. |

Las unidades de equity son puntos de cotización multiplicados por lotes, sin
conversión a divisa de cuenta. El lote utilizado para generar una trayectoria
es responsabilidad del llamador y no se recalcula en el motor.

**Límite del contrato actual:** las posiciones de DifferencesSolver fijan
internamente máximo .10, rejilla .01 y punto .00001, aunque el constructor recibe
lots_max/pip_size. El motor rechaza otros valores antes de empezar; no modifica
el modelo ni promete parámetros que este no aplica.

Ta/Tf se copian para cada caso sin modificar las entradas. None se conserva;
no se sustituye por cero ni se exige la presencia de una trayectoria según el
nombre de la estrategia. Las reglas particulares de ausencia pertenecen a la
estrategia: si esta rechaza None, se registra el error del caso. La validación
global solo comprueba tipo, longitud y finitud de las secuencias presentes.
Un cero explícito sigue siendo un valor, aunque una estrategia pueda ignorarlo.

## Escenarios e independencia

`generate_scenarios(N)` devuelve los 2**N productos cartesianos de SUBE/BAJA,
en ese orden. Para N=5 son S01..S32, desde cinco SUBE hasta cinco BAJA; para
N=1 son dos. El coste crece exponencialmente: no se seleccionan subconjuntos.

Se reproduce la construcción de precios del experimento anterior:

```text
bid_acierto[k] = bid_anterior + dirección[k] * R
bid_fallo[k]   = bid_anterior - dirección[k] * R
ask           = bid + spread
bid_anterior  = bid_acierto[k]
```

Cada dirección expresa una predicción de precio; BAJA también puede acertar.
Los nodos de fallo del modelo no son una cadena de fallos consecutivos.

Cada camino tiene una nueva instancia de DifferencesSolver, cotizaciones y
copias de las posiciones previas. No se encadenan soluciones. Las cinco clases
de estrategia de producción existentes permiten llamadas independientes y se
reutilizan sin copiar objetos LP. Para una clase externa se requiere
`strategy_factory`: debe devolver una instancia nueva de la misma clase por
camino, con configuración equivalente. El llamador garantiza esa equivalencia;
el motor rechaza instancias repetidas. No se copian objetos del backend.

El modelo y los datos se preparan antes de crear resultados. Errores globales
de configuración impiden iniciar la campaña. Una vez iniciada, los errores de
un caso se conservan con tipo/causa y los demás casos continúan.

## Resolución, estados y resultado

Se invoca la API real `solve(Ta,Tf,bn_acumulado=...)` una sola vez por caso.
La observación local de `_build_model` y `Solve` conserva el cálculo original y
captura estado/contexto sin cambiar clases de producción. No añade restricciones,
reintentos, límites temporales ni relajaciones.

Solo OPTIMAL/FEASIBLE permiten verificar y dibujar una solución. FEASIBLE se
identifica como «FACTIBLE NO ÓPTIMA». Se comprueba `VerifySolution` antes de
recuperar magnitudes para el informe. INFEASIBLE, UNBOUNDED, ABNORMAL,
MODEL_INVALID, NOT_SOLVED y estados desconocidos no producen gráficos ficticios.
Los errores gráficos se distinguen del estado real del solver y de los errores
de resolución. No se oculta una excepción convirtiéndola en un óptimo o en cero.

`EvaluationResult` contiene:

- `report_path`: ruta absoluta del informe verificado.
- `expected_cases`, `executed_cases`, `status_counts`: cobertura y estados reales.
- `cases`: registros en memoria, con direcciones, estado, motivo, errores,
  llamadas al backend, DTOs y magnitudes de las soluciones utilizables.
- `word_opening`: solicitud, envío, mecanismo y error de apertura; `confirmed`
  permanece False porque lanzar una aplicación no acredita su ventana.

Una ruta de imagen de un registro identifica un temporal ya eliminado al acabar
correctamente: la copia persistente es la incrustada en el Word. Los recuentos
se imprimen en consola, sin JSON, CSV, logs o informes de ejecución paralelos.

## Word y apertura

Se reutilizan directamente `escribir_word`, `verificar_word` y `limpiar` de
[experimentos_seis_trayectorias_fallo.py](../experiments/001-differences_solver/experimentos_seis_trayectorias_fallo.py),
sin llamar a sus cargadores, auditorías de estrategia o campañas. Se parametrizan
solo encabezado y propiedades del documento que antes fijaban la campaña antigua.

Formato: A3 horizontal 420×297 mm, márgenes verticales 12 mm y laterales 14 mm,
Arial 11, un caso por página, título con secuencia/estado inicial/Ta/Tf, gráfico
completo ForexDrawing a 150 dpi y pie numerado con estado. Se conserva el
escalado proporcional de referencia, hasta 390×225 mm. No se añaden portada,
tablas, clasificaciones, conclusiones ni análisis al Word.

El DOCX se comprueba como ZIP válido, con cobertura y orden exactos, Ncasos-1
saltos explícitos, imágenes internas y hashes/dimensiones coincidentes. Tras
verificarlo se borran exclusivamente los PNG propios. Se vuelve a verificar
sin depender de ellos. El único fichero final es:

`experiments/001-differences_solver/resultados/evaluaciones/<UTC_UUID>/informe.docx`

Un error de escritura/verificación/limpieza se propaga, conserva la evidencia y
no abre un informe incompleto. Con open_word=True se intenta una sola apertura
después de limpiar. En Windows se busca WINWORD.EXE en registro/rutas conocidas
y se lanza sin shell; como alternativa, startfile solo con asociación Word.
No se cierran documentos ni se cambian asociaciones. Un error de lanzamiento
se devuelve sin perder el Word válido. Con False no hay apertura.

## Ejemplo: integración de referencia

Desde la raíz en PowerShell:

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/experiments/001-differences_solver"
```

En Python, con ese entorno:

```python
from decimal import Decimal as D
from common import Price
from lp_model.differences_solver_estrategias import (
    EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity,
)
from evaluate_differences_strategy import evaluate

strategy = EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA_PONDERADA)
result = evaluate(
    strategy, 5, None, [-2.0, 0.0, 0.0, 0.0, 0.0],
    Price(D('1.25000'), D('1.25012')), D('.00100'), D('.00012'),
    lots_max=.1, pip_size=D('.00001'), open_word=True,
    strategy_label='SUMA_PONDERADA',
)
print(result.report_path, result.status_counts, result.word_opening)
```

El modo se selecciona al construir la estrategia; la etiqueta solo lo describe.
La integración no usa operaciones anteriores ni BN previo. Para otro estado se
pueden pasar CompraPasada/VentaPasada y bn_acumulado, sin cambiar el motor. Las
trayectorias también pueden venir de los generadores existentes; sus salidas
float se pasan explícitamente, sin recalcularlas dentro del motor.

## Tests

[test_evaluation_engine.py](../tests/experiments/test_evaluation_engine.py) cubre
EV-01..EV-15 en 14 métodos, agrupando criterios relacionados. Predominan los
dobles de coordinación; hay dos estrategias reales en N=1, un DOCX temporal
real con figura y aviso y pruebas de integridad/limpieza. No se abren ventanas
en tests; los directorios temporales se eliminan al terminar.

```powershell
$env:PYTHONPATH="$PWD/src"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/experiments -p 'test_evaluation_engine.py' -v
```

Resultado inicial validado el 2026-12-22: **14 tests correctos**, código 0,
en Python 3.11.2 con el entorno env311. Durante el desarrollo se corrigió un
carácter del encabezado incompatible con la consola cp1252 y un doble de apertura
del propio test. No se alteró código existente para resolver esos fallos.

## Evidencia de integración y regresión

La ejecución final de los tests del motor terminó con **14 métodos correctos en
4.922 s**, código 0, incluyendo protección frente a PNG ajenos al motor en el
directorio temporal. Se añadió esa comprobación de identidad sobre la limpieza
original sin modificar el experimento de referencia.

Regresión relevante, sin modificar pruebas existentes:

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/differences_solver;$PWD/tests/drawing"
& ./env311/Scripts/python.exe -B -m unittest test_contrato_trayectorias_drawing test_configuracion_numerica_solver test_forex_drawing -v
```

Resultado: **17 tests correctos en 11.301 s**, código 0. No se ejecutó la suite
global ni se repitieron campañas históricas o pruebas del backtest.

La integración N=5 del ejemplo se ejecutó el 2026-12-22, con una única llamada
real al backend para cada camino: **32 previstos, 32 ejecutados, 32 OPTIMAL,
0 FEASIBLE, 0 INFEASIBLE, 0 errores de caso y 0 errores gráficos**. Se generaron
32 figuras, todas incrustadas. Se verificaron también los identificadores
S01..S32 en orden, 31 saltos de página, ausencia de tablas, integridad ZIP y
ausencia de imágenes enlazadas. Tras la limpieza solo quedó `informe.docx`.

Informe generado:

[informe.docx](../experiments/001-differences_solver/resultados/evaluaciones/20261222T111811_502024Z_69cfbaab/informe.docx)

La ruta absoluta es
`C:\Users\jdiego\source\repos\modelo_control\experiments\001-differences_solver\resultados\evaluaciones\20261222T111811_502024Z_69cfbaab\informe.docx`.
El documento generado se excluye de Git mediante la regla existente `*.docx`.
La revisión Git de referencia fue `5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18`, con
el árbol de trabajo previamente modificado; HEAD por sí solo no describe todo
el código local utilizado. El motor y sus tests son archivos nuevos sin commit.

La apertura real se envió una sola vez a
`C:\Program Files\Microsoft Office\Root\Office16\WINWORD.EXE` sin error. Una
consulta COM posterior confirmó el informe abierto, visible y activo, con
**32 páginas y 32 figuras**. Esta confirmación es una comprobación externa a
`WordOpening.confirmed`, que el motor no presume al lanzar Word.

Se revisaron visualmente las imágenes incrustadas de S01, S16 y S32, incluyendo
árbol, magnitudes, dos filas de trayectorias y panel de posiciones. Las copias
extraídas se borraron después. No se obtuvieron capturas completas de página:
un intento posterior de recuperar Word por COM no encontró la instancia; no
se volvió a abrir el documento ni se creó otro informe. La paginación de 32
páginas procede de la consulta COM que sí tuvo éxito, no de una inferencia
basada únicamente en los saltos XML.

Se contrastaron los estados con el Word histórico de seis trayectorias,
sin reejecutar su campaña y con los mismos parámetros/estado sin previas:

| Caso histórico T02 | Caso exhaustivo | Estado en ambos |
|---|---|---|
| E01 | S01 | OPTIMAL |
| E02 | S32 | OPTIMAL |
| E03 | S11 | OPTIMAL |
| E04 | S22 | OPTIMAL |
| E05 | S06 | OPTIMAL |

El contraste es de configuración y estados. No certifica identidad de
calendarios o de objetivos: el informe histórico simplificado conserva gráficos,
sin un registro numérico independiente de esos valores. Los óptimos
alternativos no se interpretan como diferencias del motor.

## Alcance y límites

Es experimentación sintética, no backtest ni garantía de rentabilidad,
estabilidad o riesgo. No se presume que todos los caminos sean factibles.
No se modificaron estrategias, solvers, trayectorias, dibujo, experimentos
anteriores ni la skill futura. No se instaló software ni se hizo commit/push.
La reutilización de las utilidades Word depende de su contrato actual y queda
cubierta por los tests del motor.
