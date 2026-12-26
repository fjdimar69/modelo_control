# SPEC-011B: motor de experimentación nominal

El punto de entrada reutilizable es `evaluate_backtest(Config(...),
results_dir=Path(...), open_word=True)` en
`experiments/002-backtest/evaluate_backtest.py`. El módulo se importa sin
simular, cargar OR-Tools/Matplotlib, crear archivos ni abrir ventanas.
La futura skill podrá utilizar esta API; no se crea todavía.

## Prerrequisito técnico

Se revisaron SPEC-011A, `docs/backtest_debug.md`, sus pruebas y los contratos
reales. La auditoría previa a esta implementación ejecutó 25 métodos correctos
en 121.463 s: los 23 tests de contrato/predictor/diagnóstico, BT-I02 y BT-I04.
Incluyen nueve ciclos reales, continuidad, causalidad, k=0 y reconciliación.
La documentación de 011A registra además sus 30 métodos correctos, incluidos
los ocho microescenarios. Permanecen dos incidencias históricas de la regresión
general: expectativa de 4 restricciones frente a 6 en un test de estrategia e
IndentationError del test de controlador robusto. No son correcciones de 011B
ni se declara superada toda la suite histórica o cerrada la fase global.

## Ejecución reproducible

Desde la raíz, PowerShell, con el entorno existente y sin dependencias nuevas:

```powershell
$env:PYTHONPATH="$PWD/src"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& ./env311/Scripts/python.exe -B experiments/002-backtest/evaluate_backtest.py
```

`--no-open-word` desactiva la apertura y `--results-dir <ruta>` selecciona el
directorio padre. El CLI ejecuta exactamente la referencia aprobada.

Ejemplo programático, con imports compatibles con el directorio numerado:

```python
import importlib.util
import sys
from pathlib import Path
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta

spec = importlib.util.spec_from_file_location(
    'backtest_experiments', Path('experiments/002-backtest/evaluate_backtest.py'))
engine = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = engine
spec.loader.exec_module(engine)
config = engine.Config(
    strategy_factory=lambda: EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
    failure_factory=TrayectoriaFalloPropuesta,
    success_factory=None,
)
result = engine.evaluate_backtest(config, open_word=False)
```

La estrategia llega completamente configurada: no existe un objetivo separado
en el motor. Cada factoría crea una instancia nueva por escenario. Se rechazan
factorías que reutilizan la misma instancia; no se copian backends MILP.
Los generadores deben implementar la interfaz ya admitida por ControladorMPC
(`calcular`); `None` se transmite como ausencia, no como una curva de ceros.
`predictor_factory(patron, R, spread)` es opcional; por defecto es PredictorFijo.
No se desarrolla ningún predictor adicional.

Config admite `horizon`, `steps`, `history`, `initial_bid`, `R`, `spread`,
`pip_size`, `lots_max`, `solver_name`, `t0`, `interval_minutes`, `patterns` y
`paths`. Los precios y tamaños de movimiento son Decimal en unidades de precio;
los volúmenes son lotes. Se conservan las constantes efectivas del modelo actual:
pip=.00001, lote máximo=.1, rejilla=.01; se rechazan otros valores de pip o
límite en vez de aparentar que cambian el MILP. Los parámetros de un generador
son responsabilidad de su factoría; no se deducen ni recalibran.

`paths=None` enumera SUBE/BAJA por producto cartesiano de longitud M-1; una
tupla de caminos permite seleccionar explícitamente. Se cruza primero cada
patrón seleccionado con esos caminos. `scenarios(config)` calcula los IDs y
precios sin simular. Más de ocho casos o 24 ciclos exige ampliar expresamente
el alcance y pasar `allow_large=True`; el motor informa del recuento antes de
ejecutar. No enumera patrones predictivos adicionales.

## Referencia aprobada e índices

N=5, M=3, H=10, BID inicial=1.25000, R=.00100, spread=.00012,
pip=.00001, lotes máximos=.10, SCIP. Estrategia
EstrategiaMaximizarEquityConTrayectoriaFallo con ObjetivoEquity.SUMA;
Ta=None; Tf=TrayectoriaFalloPropuesta() con sus valores existentes:
escalon_user=6, gamma=.5, lotes_max=.1, range_price=.001,
spread=.00012, pip_size=.00001, escenario='f'. Varios parámetros de este
generador son heredados y no intervienen en su cálculo actual: no se modifican.
Los offsets vigentes de Tf son [-1.12,-.24,0,0,0] respecto al EQ previo.
Timestamps sintéticos desde 2026-12-24 08:00, intervalo de un minuto.

| ID | Movimientos reales | Predictor fijo |
|---|---|---|
| E01 | SUBE, SUBE | SUBE × 5 |
| E02 | SUBE, BAJA | SUBE × 5 |
| E03 | BAJA, SUBE | SUBE × 5 |
| E04 | BAJA, BAJA | SUBE × 5 |
| E05 | SUBE, SUBE | BAJA × 5 |
| E06 | SUBE, BAJA | BAJA × 5 |
| E07 | BAJA, SUBE | BAJA × 5 |
| E08 | BAJA, BAJA | BAJA × 5 |

i=0,1,2 corresponde a los índices físicos H,H+1,H+2. k=0..5 es relativo a
cada optimización. Se reutiliza SerieVelasSimple con un histórico alternante
y N movimientos auxiliares: producen exactamente M llamadas reales, sin una
cuarta optimización. Para H impar se ajusta el inicio del histórico para que
el primer BID efectivo siga siendo el configurado. No se suministran velas
futuras al controlador. Cada caso empieza con Market nuevo, BN=0 y sin posiciones;
se mantiene ese Market durante el escenario y no se fuerzan cierres finales.

## Captura, comprobaciones y dibujo

Sólo se llama a BackTest.ejecutar. Se conservan sus intentos originales de
EstadoControlador, incluso los infactibles, y sus ProblemaSolver/ResultadoSolver.
Las figuras ForexDrawing reciben esos mismos DTO, sin otra resolución. Los
snapshots de 011A contienen configuración, timestamps, precios, ramas, Ta/Tf,
inventario y operaciones efectivamente ejecutadas. El resultado programático
conserva también cada controlador/backtest, consola original y procedencia
(commit/estado Git, hashes del código relevante, versión Python/OR-Tools).

Las comprobaciones observan índices/precios, tickets/volúmenes y BN entre
ciclos, PL revalorado al precio real, EQ=BN+PL, decisiones ejecutadas de k=0
y magnitudes del solver en esa misma fase. No comparan k=1 hipotético con la
valoración siguiente ni corrigen resultados. Identidades contables usan 1e-6;
para el DTO público redondeado a centésimas se admite .005001. Los tests reales
de referencia reutilizan además el oráculo independiente de 011A con 1e-6.

Se distinguen óptimo, factible no óptimo, infactible, otros estados del solver,
errores con su fase y slots NO_EJECUTADO tras un fallo fatal. Se continúa con el
caso independiente siguiente. No se inventan EstadoControlador, operaciones ni
figuras de solver para los slots pendientes. Las incidencias quedan en memoria,
consola y bloques del Word. Un fallo de dibujo se informa por separado.

EquityDrawing mantiene su diseño y su llamada anterior; recibe opcionalmente
`indices=[0,1,2]` y entradas None para los huecos. Usa BN absoluto del snapshot,
incluido un saldo inicial, y representa ausencias como NaN. Los registros
antiguos que sólo tienen bn_al_cerrar mantienen su acumulación desde cero.
Anota fases incompletas: una valoración observada tras un fallo no se confunde
con una ejecución correcta. ForexDrawing no cambia. Ambos se usan sin show y
se cierran únicamente las figuras creadas por el motor.

## Documento y artefactos

Cada ejecución crea exclusivamente
`experiments/002-backtest/resultados/<fecha-hora-uuid>/informe.docx`, con
directorio padre configurable e ignorado por Git en la ubicación de referencia.
El Word es editable, A3 horizontal, sin tablas, clasificaciones ni conclusiones:
tres bloques ForexDrawing y uno EquityDrawing por caso, en orden E01–E08.
Incluye configuración efectiva, BID/patrón, fase/rama, operaciones y PL/BN/EQ.
Cada figura conserva su proporción y tiene un salto de página entre bloques.
Un bloque sin solución o gráfico explica la ausencia.

Antes de eliminar imágenes se verifican integridad ZIP, cobertura/orden de
bloques, imágenes incrustadas, hashes y dimensiones, proporciones y saltos.
La limpieza sólo elimina PNG propios de la carpeta exclusiva de esta ejecución;
rechaza enlaces o archivos ajenos. Se vuelve a verificar el DOCX sin temporales.
Si falla verificación/limpieza se conserva evidencia y no se abre Word.
Los informes anteriores nunca se sobrescriben.

Con open_word=True se reutiliza el mecanismo existente de apertura de Word del
motor de evaluación de estrategias, una sola vez después de verificar y limpiar.
`opening.sent` acredita solicitud enviada, no una ventana confirmada ni edición
visual comprobada. No se inicia otra campaña para abrir el documento.

## Pruebas y ejecución de referencia

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/backtest;$PWD/tests/experiments;$PWD/tests/drawing"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& ./env311/Scripts/python.exe -B -m unittest test_equity_drawing test_backtest_experiments -v
& ./env311/Scripts/python.exe -B -m unittest test_backtest_cycle test_predictor_fijo test_diagnostico_solver test_forex_drawing -v
```

Los tests EXP-BT-01–11 cubren enumeración, transmisión de configuración,
aislamiento, tres ciclos reales N=5, identidad de DTO y número de resoluciones,
errores/pendientes, DOCX/orden/imágenes, EquityDrawing, limpieza, apertura y
ausencia de efectos al importar. Los dobles sólo pertenecen a infraestructura;
la integración y la campaña de referencia utilizan el sistema real.

Validación ejecutada durante la implementación:

- Selección nueva `test_equity_drawing test_backtest_experiments`: 14 métodos
  correctos, 83.206 s en la ejecución final. Incluye una integración real de
  tres ciclos N=5, cuatro figuras y DOCX temporal verificado, además de dos
  ejecuciones reales N=1 para comprobar el aislamiento entre invocaciones.
- Regresión `test_backtest_cycle test_predictor_fijo test_diagnostico_solver
  test_forex_drawing`: 33 métodos correctos, 15.360 s.
- Comprobación estructural: AST de `_build_model` y `_construir_resultado`
  igual a HEAD; Market, TrayectoriaFalloPropuesta, ForexDrawing y los
  experimentos de estrategias anteriores no presentan cambios. Los cambios
  diagnósticos de DifferencesSolver y la corrección del propietario en
  CustomKbyK son anteriores a 011B y se conservan.
- Sintaxis/whitespace de los tres archivos Python nuevos y `git diff --check`
  sobre los cambios de EquityDrawing/.gitignore: correctos.

Después de estas comprobaciones se ejecutó la campaña real E01–E08 con la API
y la configuración de referencia: **8/8 escenarios, 24/24 intentos OPTIMAL,
cero incidencias, 32 figuras**. Se aplicaron además los oráculos independientes
`TestBacktestReal.comprobar_ciclo` y `comprobar_escenario` a los 24 estados y
ocho escenarios originales, sin volver a resolver: todos correctos.

El documento de referencia quedó en
`experiments/002-backtest/resultados/20261224-111014-c09babc936a2/informe.docx`.
Se verificó dos veces, incluida una comprobación posterior a eliminar los PNG;
antes de abrir Word su carpeta contenía únicamente `informe.docx`.

La primera apertura desde el entorno aislado devolvió WinError 1312 (sesión de
Windows). Se abrió el mismo archivo desde la sesión de escritorio autorizada,
sin otra campaña ni otro documento. Se confirmó mediante proceso/COM una
ventana visible de Word, el archivo exacto abierto, **32 páginas y 32 imágenes**,
`ReadOnly=False` y ninguna ventana de vista protegida. El motor conserva en su
resultado el fallo de su primer intento; esta recuperación fue una acción de
la sesión de Codex. No se modificó el documento ni se cerraron documentos del
propietario. Word puede crear su archivo temporal de bloqueo mientras esté
abierto; no es un gráfico del generador ni se elimina por el motor.

La paginación real de Word y la verificación estructural son correctas; la
revisión visual detallada de los gráficos queda para el propietario. No se
afirma rentabilidad ni validación de la suite histórica completa. El único
artefacto persistente de la campaña es el Word; el resultado detallado permanece
en memoria y consola. No se generan informes Markdown de resultados.
