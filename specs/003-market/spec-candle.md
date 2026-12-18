# SPEC-004 — Unificación de Candle

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-18 |
| Tipo | Especificación de corrección e integración |
| Estado | Propuesta pendiente de aprobación del contrato y del plan de implementación |
| Alcance | `common.Candle` y todos sus consumidores |
| Instrucciones | [AGENTS.md](../../AGENTS.md) |
| Antecedentes | [SPEC-002](../002-common/spec-common.md), [SPEC-003](../003-market/spec-market.md), [docs/common.md](../../docs/common.md), [docs/market.md](../../docs/market.md) |
| Referencia inicial | Commit `40ce976f606aff66a2752d6c5114b5800d7193c0` |

## 1. Objetivo

Disponer de una única clase de producción `Candle`, definida en `src/common/candle.py`, que pueda utilizarse en todo el framework sin perder la información necesaria para la simulación y el control del mercado Forex.

Restablecer la importación de `market` y la compatibilidad de las series de velas, predictores, controladores, backtests, visualizaciones y demás consumidores reales. Preservar el comportamiento de ejecución, las cotizaciones bid/ask, la cronología y los resultados matemáticos existentes. No recuperar `market.Candle` como segunda clase.

Esta corrección debe preceder a nuevas tareas de documentación que dependan del contrato de Candle. No equivale al cierre de la fase 1 ni a la validación completa del backtest (SPEC-001).

## 2. Estado inicial y evidencia

En el commit de referencia:

- `src/market/candle.py` no existe; no obstante, `src/market/__init__.py`, línea 2, ejecuta `from market.candle import Candle`.
- Compilar los siete módulos Python de market no produce errores sintácticos. Importar `Market` sí falla con `ModuleNotFoundError: No module named 'market.candle'`.
- En una copia temporal de los archivos recuperados mediante GitHub, retirar solo ese import permitió importar Market y ejecutar correctamente escenarios BUY y SELL con apertura, cierre parcial y total, y conciliación de BN/EQ. Las comprobaciones se hicieron con Python 3.12.16; no fueron una ejecución completa del repositorio ni del entorno local env311.
- Los módulos operativos de Market no necesitan Candle. El problema adicional está en los consumidores externos, que todavía necesitan las características de la vela eliminada.
- La definición anterior de `market.Candle` puede consultarse en el commit `8233a2c529552c8b98dc70e069aa2da50247552b`. No restaurar ese módulo para efectuar la corrección.

### 2.1 Diferencias entre los contratos existentes

| Elemento | common.Candle actual | market.Candle eliminada |
|---|---|---|
| Organización | dataclass con slots | Clase con atributos privados por convención y propiedades de lectura |
| Tiempo | `time: pandas.Timestamp` | `timestamp: datetime` |
| OHLC | `float` | `market.Price` para cada campo |
| Volumen | `int` | `float` |
| Igualdad | Comparación de campos generada por dataclass | Identidad, sin igualdad por valor definida |
| Mutabilidad | Campos reasignables | Propiedades públicas sin setter; objetos internos no necesariamente inmutables |
| Validación de datos | No implementada | No implementada |

Las clases no son intercambiables por un cambio de import. El código de la antigua vela usa cotizaciones con bid y ask y la propiedad timestamp, mientras que la vela común está anotada con OHLC escalares. No convertir la cotización a un único escalar dentro de Candle ni fabricar el lado de precio que falte.

### 2.2 Consumidores conocidos

Los siguientes puntos se desprenden de la documentación y de la revisión del código mencionado; Codex deberá contrastarlos contra el árbol local completo antes de modificarlo.

| Área | Archivos que deben revisarse |
|---|---|
| Exportaciones y tipos | `src/common/__init__.py`, `src/common/candle.py`, `src/common/price.py`, `src/market/__init__.py`, `src/market/price.py` |
| Series y backtests | `src/back_test/serie_velas_base.py`, `serie_velas_simple.py`, `serie_velas_aleatoria.py`, `backtest.py`, `backtest_robusto.py` |
| Controladores y estado | `src/mcpa/controlador.py`, `controlador_acierto_fallo.py`, `estado.py` y otros consumidores verificados |
| Predicción | `src/predict_ia/predictor_base.py`, `predictor_simple.py`, `predictor_witcher.py` |
| Visualización | `src/drawing/predictor_drawing.py` |
| Datos e integración | `src/rangebars/`, scripts de raíz, adaptadores, solvers, experimentos y otros puntos donde se construyan o consuman velas |
| Pruebas | `tests/backtest_test.py`, `tests/test_backtest_robusto.py`, `tests/test_controlador_robusto.py`, demás tests y fixtures afectados |

Ejemplos verificados: `serie_velas_simple.py:103` utiliza `timestamp=`; `backtest.py:74,78,80` accede a `vela.timestamp`, `vela.open.bid`, `vela.close.bid`; `predictor_simple.py:74` accede a `c.close.bid`. Buscar también usos no acompañados de imports explícitos, anotaciones, reexportaciones, generación de velas y accesos indirectos mediante estados/listas.

## 3. Contrato objetivo propuesto

La decisión de mantener una única clase en common está aprobada. Los detalles de API de esta sección son una propuesta de mínima migración, no una autorización para cambiar código o imponer nuevas reglas de negocio. Presentar los resultados del inventario y confirmar el contrato con el propietario antes de implementar.

### 3.1 API candidata

Se propone conservar la semántica de la antigua vela utilizada por los consumidores, trasladándola a common y usando la abstracción de precio que ya reside allí:

```python
from datetime import datetime
from common.price import Price

# Firma pública candidata; no es una implementación.
Candle(
    timestamp: datetime,
    open: Price,
    high: Price,
    low: Price,
    close: Price,
    volume: float,
)
```

La firma anterior es pseudocódigo de interfaz. La ruta pública estable será `from common import Candle`; `from common.candle import Candle` deberá referirse al mismo objeto clase. No debe existir otro tipo de vela de producción en market. No añadir alias de compatibilidad en market sin una aprobación explícita; se propone migrar directamente todos los imports.

| Elemento | Propuesta y criterio |
|---|---|
| OHLC | Cuatro objetos `common.Price` que conservan bid y ask, con valores Decimal según el contrato de Price. No introducir una dependencia de common hacia market. Admitir instancias de la subclase existente `market.Price` cuando sean válidas; no cambiar su implementación o eliminarla en esta tarea. |
| Tiempo | `timestamp`, con semántica de instante de apertura según el contrato anterior. Confirmar tipo efectivo, compatibilidad con pandas.Timestamp, zona horaria, precisión, orden y uso de instante de cierre en los productores/consumidores. No suponer duración fija para Range Bars. |
| Volumen | Preservar los valores que producen y utilizan los consumidores; se propone conservar la anotación anterior float, sin truncar ni convertir a entero de forma implícita. Confirmar significado, tipos efectivos y tratamiento de valores faltantes. |
| Acceso | Conservar `.timestamp`, `.open`, `.high`, `.low`, `.close`, `.volume` y los accesos `.bid`/`.ask` en los precios. |
| Identidad y mutabilidad | Proponer las propiedades públicas de lectura de la antigua clase para evitar cambios en consumidores; contrastar dependencia de la dataclass actual, comparación, hashing, copias, slots y serialización. No imponer igualdad por valor, congelación o mutabilidad profunda sin evidencia y aprobación. |
| Representación | Mantener la información usada por logs y visualización; no perder bid/ask aunque un repr muestre solo bid. |
| Contrato de cotización | Respetar `ask > bid` y `spread = ask - bid > 0` confirmado previamente. No imponer en esta tarea validaciones globales nuevas al constructor de Price ni cambiar política de excepción. Si los productores suministran spread cero/negativo, registrar la discrepancia y solicitar decisión. |
| Validaciones Candle | Inventariar las actuales; proponer por separado controles de OHLC por cada lado, finitud, tiempo y volumen. No introducir restricciones nuevas ni rechazos de datos históricos que cambien comportamiento sin aprobarlos. No inventar reglas de formación de high/low entre lados. |

### 3.2 Datos y fronteras

- Identificar cómo las series históricas, generadores sintéticos y Range Bars obtienen OHLC, volumen, timestamps y spread. Documentar la fuente y significado de cada dato.
- Si los datos originales contienen solo un precio, identificar el mecanismo existente que forma el otro lado. Si no existe o no es inequívoco, detener la migración de esa frontera y pedir decisión; no asumir spread constante, cero o retrospectivo.
- Preservar todos los valores bid/ask y su precisión en la transición. Mantener el lado de precio que utiliza cada consumidor (por ejemplo bid para determinado modelo LP, bid/ask para la ejecución).
- Las conversiones Decimal/float necesarias para pandas, NumPy, visualización o el solver se efectúan en la frontera correspondiente, respetando la implementación actual. No degradar la representación canónica para simplificar consumidores.
- Respetar causalidad: al abrir una vela no se pueden usar su high, low, close ni datos posteriores si aún no están disponibles. No modificar orden de eventos, horizonte, seguimiento de caminos ni cronología de decisiones.
- Si existen consumidores legítimos de `common.Candle(time=..., open=float, ...)`, identificarlos y presentar una migración explícita de sus datos. No mantener dos APIs incompatibles silenciosamente ni inferir bid/ask a partir de floats.

## 4. Requisitos y criterios de aceptación

| ID | Requisito | Criterio verificable |
|---|---|---|
| CDL-01 | Auditoría inicial y contrato | Inventario con archivo/línea, productor o consumidor, firma, tipos, atributos, semántica temporal, conversiones y side bid/ask; plan detallado aprobado antes de cambios funcionales. |
| CDL-02 | Clase única | Una sola definición de producción Candle en `src/common/candle.py`; todas las rutas públicas aprobadas apuntan al mismo objeto clase; no existe `src/market/candle.py` ni segunda implementación funcional. |
| CDL-03 | Independencia e imports | `common` no depende de `market`; eliminadas las referencias de ejecución a `market.candle` y `market.Candle`; compilan los módulos afectados y funcionan sus imports normales, sin stubs, monkey patches, try/except que oculten errores ni parches de sys.path. |
| CDL-04 | Cotizaciones completas | Cada vela conserva OHLC bid/ask y los Decimal de origen, incluidas diferencias de spread entre puntos/velas cuando se produzcan; no hay redondeos, síntesis de spread ni selección de lado no autorizados. |
| CDL-05 | Datos temporales y volumen | Se conserva el instante y la información de volumen según contrato aprobado, sin desplazamiento horario, pérdida de precisión o truncamiento. Se verifica la cronología de consumidores. |
| CDL-06 | Productores | Series sintéticas e interfaces de datos afectadas construyen la clase común con el contrato aprobado; no crean velas homónimas ni pierden información. |
| CDL-07 | Consumidores | Adaptar imports, anotaciones, constructores y accesos reales de predictores, controladores, backtests y demás módulos afectados; mantener su selección de precio, flujo y semántica temporal. |
| CDL-08 | No regresión de Market | Market, Buy, Sell, Position, PartialClose y MagnitudesMarket conservan el comportamiento existente. Pasan pruebas deterministas de apertura, valoración, cierre parcial y total para BUY/SELL, conciliación de lotes/BN/PL/EQ y lados de ejecución. |
| CDL-09 | Regresión de integración | Pruebas representativas de serie → predictor → controlador → Market → evaluación/backtest; comparar con referencia previa reproducible y comprobar decisiones, cotizaciones, tiempos, operaciones y magnitudes dentro de tolerancias aprobadas. Ejecutar las suites afectadas disponibles sin ocultar fallos. |
| CDL-10 | Documentación y trazabilidad | Actualizar `docs/common.md` y `docs/market.md`, retirar referencias obsoletas de uso (conservar referencias históricas etiquetadas), registrar contrato aprobado, commits/estado de trabajo, archivos, pruebas, resultados y pendientes. |
| CDL-11 | Alcance mínimo | Diff circunscrito a la clase, migración de consumidores, tests y documentación aprobados; sin modificar lógica del optimizador, estrategias, calibración o cálculos financieros ni cambios ajenos al objetivo. |

## 5. Plan de ejecución SDD

### Fase A — Auditoría de solo lectura y propuesta

1. Leer AGENTS.md, especificaciones 001–003 y docs/common.md y docs/market.md. Verificar raíz Git, rama, HEAD, estado del árbol de trabajo, configuración de imports, intérprete y dependencias disponibles.
2. Buscar definiciones y referencias de Candle en Python, documentación, tests, experimentos y scripts. Revisar constructores y consumidores reales, incluidos accesos indirectos. Separar coincidencias de texto histórico, fixtures y clases de producción.
3. Reproducir el error original en el código local actual. Registrar compilación e imports por separado; identificar errores independientes ya existentes. Revisar la línea de indentación fallida en test_controlador_robusto.py mencionada en docs/market.md sin modificarla en esta fase.
4. Determinar si es posible obtener una referencia funcional anterior a la eliminación: usar una copia separada y limpia del commit anterior, sin revertir cambios del usuario ni reutilizar carpetas de datos de forma destructiva. Registrar diferencias que impidan una comparación estricta. Si no es posible, aplicar escenarios manuales deterministas y explicar la limitación; no declarar equivalencia histórica demostrada.
5. Presentar matriz de consumidores, propuesta final de contrato (incluidas las decisiones de §3), lista de archivos a modificar, estrategia de migración, pruebas y criterios.

**Punto de parada:** esperar aprobación explícita del contrato y el plan de cambios. La petición de redactar esta especificación no autoriza modificar src, tests ni docs.

### Fase B — Implementación tras aprobación

1. Añadir una prueba de reproducción del bloqueo de import o registrar evidencia previa; crear pruebas del contrato aprobado.
2. Implementar la clase canónica en common usando common.Price, ajustar su exportación y retirar el import residual de market.
3. Migrar todos los productores y consumidores identificados en el mismo conjunto coherente de cambios. No dejar una rama parcialmente migrada como resultado final.
4. Ejecutar compilación e imports, pruebas unitarias, integración y regresión indicadas abajo. Corregir únicamente defectos directamente vinculados a esta migración.
5. Actualizar ambas documentaciones. Revisar git diff y git status, y presentar evidencias y riesgos residuales. No hacer commit ni push.

## 6. Pruebas mínimas y protocolo de verificación

Los nombres siguientes identifican escenarios requeridos, no nombres de tests existentes. Ubicar pruebas nuevas fuera de src, siguiendo la organización real de tests. Usar Python del entorno local aprobado y comandos reproducibles.

| ID | Escenario | Comprobación |
|---|---|---|
| C-01 | Compilación e importación | Compilar todos los módulos afectados; importar common, market y consumidores en procesos limpios. La compilación sola no cumple CDL-03. |
| C-02 | Identidad y API | La clase exportada por common coincide con common.candle.Candle; no existe otra clase de producción; comprobar los seis atributos y tipos según contrato aprobado, sus políticas de acceso y la compatibilidad con market.Price. |
| C-03 | Vela sintética con cuatro cotizaciones distintas | Conservar todas las parejas bid/ask, incluidos spreads distintos, Decimal exactos, timestamp y volumen fraccionario cuando la fuente lo admita. Comprobar que no hay pérdida ni conversiones triviales a float. |
| C-04 | Creación de series y datos | Casos deterministas de series simples/aleatorias (semilla cuando proceda) y fuente histórica o Range Bars si producen velas; comprobar orden, OHLCV, spread y tipo de cada vela. |
| C-05 | Consumidores de precios | Verificar que predictor y controlador leen el mismo lado de precio que antes; que la apertura y el cierre de Market reciben la cotización y el instante correctos, sin anticipación de datos de vela. |
| C-06 | Mercado aislado | BUY y SELL: apertura de 1 lote con spread de 0.00002, cierre de 0.4 seguido de cierre de 0.6 a cotización favorable de 10 incrementos según _PIP_SIZE. Verificar EQ inicial -2, parcial BN=4/PL=6/EQ=10 y final BN=10/PL=0/EQ=10; lotes, tickets e índices. |
| C-07 | Backtest determinista | Ejecutar al menos un escenario pequeño con entradas conocidas hasta la evaluación; registrar secuencia temporal, cotizaciones, decisiones, posiciones, cierres y magnitudes. Cuando exista referencia previa comparable, contrastar resultados y tolerancias; no exigir rentabilidad positiva. |
| C-08 | Suites existentes | Descubrir y ejecutar tests pertinentes de backtest, controlador robusto/acierto-fallo, árbol y solvers cuando sean seguros y exista el entorno. Separar fallos de migración de bloqueos preexistentes (p. ej. IndentationError); no dar por superadas pruebas no ejecutadas. |
| C-09 | Entradas límite | Probar las reglas de error y validación que se acuerden en fase A; si no se añaden validaciones, verificar que no se han modificado de forma inadvertida las reglas de productores y consumidores. |

Para C-06 usar, por ejemplo, cotización inicial bid 1.10000/ask 1.10002 y final bid 1.10012/ask 1.10014 para BUY; invertir las dos cotizaciones para SELL. Confirmar la escala Decimal('0.00001') antes de ejecutar. Resultados financieros expresados en unidades del modelo, no en divisa. C-03 deberá usar también cotizaciones con spreads diferentes: C-06 no comprueba por sí solo esa preservación.

Para C-07 fijar datos, estado inicial, configuración, semilla, costes, modelo de ejecución, parámetros de solver y opciones de control; guardar comparación por evento, no solo equity final. Si hay óptimos alternativos, usar el contrato de desempate existente o documentar la comparación factible y no penalizar diferencias equivalentes sin criterio aprobado.

Comandos orientativos para adaptar al entorno existente: compilación en memoria (compile), importación con el intérprete local y PYTHONPATH/configuración habitual del repositorio, y runner de pruebas ya utilizado (unittest si corresponde). Evitar caches, figuras persistentes y datasets modificados durante las comprobaciones; controlar backend gráfico cuando proceda. No instalar nuevas dependencias, conectar cuentas reales ni lanzar operaciones reales.

## 7. Fuera de alcance

- Unificar `market.Price` y `common.Price`, modificar la validación global de Price o reestructurar otros paquetes.
- Cambiar las fórmulas BN/PL/EQ/EQd, políticas de ejecución, optimización, predicción, probabilidades, radio, Range Bars o estrategias.
- Introducir nuevos modelos de spread o de costes, reinterpretar volumen, inventar timestamps o completar datos ausentes.
- Resolver defectos ya existentes ajenos a Candle (por ejemplo el error de indentación documentado), salvo autorización específica.
- Incorporar nuevas dependencias, editar datasets, revertir archivos del usuario, hacer commits, tags o push.

## 8. Condición de cierre

Se puede dar por cerrada SPEC-004 cuando el contrato ha sido aprobado, CDL-01 a CDL-11 están satisfechos con evidencia y las pruebas C-01 a C-09 aplicables se han ejecutado con resultados verificables. No debe quedar ningún import residual roto ni consumidor que dependa de la clase eliminada.

Un bloqueo de integración relevante impide declarar la migración plenamente validada. Si un test no puede ejecutarse por un problema ajeno, registrar motivo, evidencia, riesgo y propuesta de resolución; solo admitir excepciones expresamente aprobadas sin ocultar lo que falta. No certificar el backtest completo por haber superado las pruebas de Market.

Entregar resumen en la conversación con: decisión de contrato, requisitos, código y documentos modificados, pruebas/comandos/resultados, comparación de referencia, discrepancias pendientes y diff revisado. Solicitar aprobación antes de versionar en Git.
