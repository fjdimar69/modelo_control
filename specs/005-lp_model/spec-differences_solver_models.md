# SPEC-005C — Familia DifferencesSolver: modelos, estrategias y pruebas

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.2 |
| Fecha | 2026-12-19 |
| Tipo | Especificación exclusivamente documental (inspección estática y recopilación de evidencias existentes) |
| Alcance | DifferencesSolver, FullDifferencesSolver, MultiDifferencesSolver y todas las clases derivadas de SolverEstrategia |
| Entregable | docs/differences_solver_models.md |
| Estado | Pendiente de ejecución y revisión del propietario |
| Ubicación | specs/005-lp_model/spec-differences_solver_models.md |
| Instrucciones | [AGENTS.md](../../AGENTS.md) |
| Antecedentes | [SPEC-005](spec-lp_model.md), [SPEC-005A](spec-differences_solver.md), [docs/lp_model.md](../../docs/lp_model.md), [docs/differences_solver.md](../../docs/differences_solver.md) |
| Referencia remota inicial | Commit 5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18 |

## 1. Objetivo

Documentar conjuntamente la familia de modelos derivada de DifferencesSolver para comprender:

- Qué problema de optimización resuelve cada clase, qué funcionalidad hereda y qué comportamiento añade, sustituye o reutiliza.
- La relación entre los tres modelos, su código común, sus variantes de formulación y sus contratos de entrada, salida y estrategias.
- Todas las clases que derivan directa o indirectamente de SolverEstrategia, su semántica matemática, parámetros, compatibilidad efectiva con cada uno de los tres modelos y comportamiento con/sin operaciones anteriores.
- Todos los tests existentes o históricamente identificables de los tres modelos, su finalidad, datos, aserciones, cobertura y resultados de ejecuciones ya realizadas que estén documentados.

Complementar, no sustituir, docs/lp_model.md y docs/differences_solver.md. Usar sus definiciones y resultados como referencia, contrastándolos con el código actual. Evitar duplicar la formulación base cuando sea correcta: enlazarla y desarrollar especialmente las diferencias de FullDifferencesSolver y MultiDifferencesSolver. No comparar esta familia con TripsSolver ni documentar TripsSolverEstrategia.

**Alcance exclusivamente documental confirmado por el propietario el 19/12/2026.** No ejecutar tests, descubrimiento de tests que importe código, solvers, ejemplos, scripts de simulación, compilaciones ni cálculos de validación nuevos; tampoco crear pruebas o proponer baterías nuevas como requisito de esta tarea. Solo inspeccionar archivos, código, documentación, historial y evidencias existentes. La tarea no autoriza corregir código, cambiar formulaciones, migrar interfaces, modificar estrategias, eliminar variantes ni reescribir tests. En caso de conflicto, esta restricción específica prevalece sobre los protocolos de ejecución de pruebas de SPEC-005 y SPEC-005A.

### 1.1 Modelo y trayectorias: aclaración del propietario

DifferencesSolver es un modelo de optimización sobre un árbol de aciertos y fallos. Recibe dos trayectorias distintas: trayectoria_acierto y trayectoria_fallo. La estrategia decide si utiliza la trayectoria de aciertos, la trayectoria de fallos o ninguna de las dos. No confundir las trayectorias de entrada con los caminos o ramas del árbol, ni deducir que ambas se imponen como restricciones por el mero hecho de recibirlas.

Documentar para cada estrategia cuál de las trayectorias utiliza realmente, cómo la utiliza y en qué condiciones (p. ej., existencia de operaciones anteriores); cuáles recibe pero ignora; qué ocurre si la trayectoria no interviene en la formulación; y si alguna usa ambas o cambia de comportamiento, describirlo únicamente con evidencia del código local. El contrato de escenario_trayectoria debe contrastarse con el comportamiento efectivo de aplicar. No inventar pisos, pesos ni reglas de obligatoriedad para trayectorias no utilizadas.

## 2. Alcance y punto de partida

Leer primero AGENTS.md, las especificaciones y docs de lp_model, differences_solver y market. Comprobar raíz de Git, rama, HEAD, estado local, configuración documentada del intérprete/backend OR-Tools y rutas de tests; no ejecutar Python para comprobarlos. Los documentos generados por las recientes ejecuciones se encuentran, según el propietario, en el entorno local; en la última referencia remota consultada todavía no estaban disponibles. La copia local efectiva es la fuente de verdad; no dar por vigentes los hallazgos históricos sin cotejarlos estáticamente con el código local y las evidencias previas.

Referencias de código verificadas en la revisión remota:

| Archivo | Aspecto que debe documentarse |
|---|---|
| src/lp_model/differences_solver.py | Clase base, ModelContext, construcción del modelo, aplicación de estrategia y extracción del resultado. |
| src/lp_model/full_differences_solver.py | Subclase directa; redefine solve, construye su propio modelo y añade EQC/eq_close. |
| src/lp_model/multi_differences_solver.py | Subclase directa; redefine solve, intenta reutilizar _build_model para múltiples estrategias y seleccionar un resultado. |
| src/lp_model/solver_estrategia.py | ABC SolverEstrategia, escenario_trayectoria, aplicar y contrato de objetivo. |
| src/lp_model/estrategia_custom.py | EstrategiaCustom. |
| src/lp_model/estrategia_maximizar_acierto.py | EstrategiaMaximizarAcierto. |
| src/lp_model/estrategia_maximin_fallo.py | EstrategiaMaximinFallo. |
| src/lp_model/posiciones.py y resultado.py | Posiciones, cierres, entradas, magnitudes, eq_close y resultados compartidos. |
| src/lp_model/__init__.py | Exportaciones; accesibilidad de las clases y estrategias de la familia. |
| src/mcpa/adaptador_lp.py y consumidores | Transformación de posiciones previas, selección de estrategias y ejecución de decisiones del modelo. |

La relación estructural de partida es:

```mermaid
classDiagram
    DifferencesSolver <|-- FullDifferencesSolver
    DifferencesSolver <|-- MultiDifferencesSolver
    DifferencesSolver ..> SolverEstrategia : aplica
    SolverEstrategia <|-- EstrategiaCustom
    SolverEstrategia <|-- EstrategiaMaximizarAcierto
    SolverEstrategia <|-- EstrategiaMaximinFallo
```

El diagrama es orientativo, no un inventario exhaustivo de subclases ni una garantía de que las llamadas a las estrategias sean compatibles. Añadir todas las subclases descubiertas, incluidas las externas, mocks y clases indirectas, identificando producción y tests. Verificar relaciones de herencia reales, métodos y dependencias.

## 3. Documentación de los tres modelos

### 3.1 Relación, herencia y contratos

Para cada clase documentar:

1. Finalidad, ámbito de uso real, casos de aplicación (incluida la ausencia de consumidores cuando corresponda), estado activo/experimental/legacy si existe evidencia.
2. Constructor, métodos públicos, heredados, redefinidos y privados relevantes; firma, defaults, tipos, validaciones, estado mutable, retorno, excepciones y precondiciones.
3. Reutilización real de _build_model, ModelContext, _construir_resultado y clases auxiliares. Distinguir herencia formal de reutilización efectiva de implementación. Identificar duplicación de construcción del modelo y divergencias.
4. Secuencia de ejecución: configuración del precio y escenario, posiciones pasadas, BN inicial, construcción, aplicación de estrategia, llamada a OR-Tools, extracción y selección de resultados si procede.
5. Contratos con ProblemaSolver, ResultadoSolver, MagnitudesEscenario, PosicionResultado, CierreResultado y consumidores. Describir acceso a resultados, estados del solver y ausencia de resultado según código y evidencia previa.
6. Dos ejemplos de invocación por modelo, sin y con operaciones anteriores, usando la firma real o ejemplos ya documentados. Solo ilustrar la API: no ejecutarlos ni inventar resultados. Si existe incompatibilidad estática, advertirla.
7. Tabla de diferencias funcionales dentro de la familia: finalidad, firma, trayectorias, modelo base/reconstruido, variables/objetivos adicionales, estrategia única/múltiple, selección de solución, resultados y compatibilidad. No clasificar modelos por rentabilidad o calidad ni suponer que son intercambiables.

Incluir un diagrama de clases y un diagrama de secuencia por clase que refleje el flujo efectivo, con los puntos de fallo conocidos si procede.

### 3.2 DifferencesSolver como referencia

Enlazar la formulación base de docs/differences_solver.md. Contrastar su vigencia mediante lectura de código: construcción mediante _build_model, árbol de aciertos y fallos (raíz, ramas, nodos terminales, rutas e información compartida), trayectorias de acierto y fallo, posiciones previas, PL/BN/EQ, interfaz SolverEstrategia y resultado. Explicar por separado la generación y significado del árbol, las cotizaciones por nodo/escenario y la semántica de las dos trayectorias de entrada. Rastrear cómo se pasan a cada estrategia y qué relaciones mantienen con horizonte, índices y EQ. Describir las interfaces que las subclases necesitan para aplicar estrategias o reutilizar el modelo.

No repetir todas las ecuaciones del documento previo; reproducir las necesarias para explicar la dependencia, los cambios y las incompatibilidades de las subclases. Si la documentación previa discrepa del código, señalar la discrepancia con evidencia, sin editar ese documento.

### 3.3 FullDifferencesSolver

Documentar específicamente:

- Formulación que realmente construye solve, y en qué partes reutiliza o reconstruye el modelo base. Inventariar diferencias de variables, dominios, límites, balances, discretización, precios/escala, posiciones pasadas, PL/BN/EQ y condiciones terminales.
- Definición exacta de EQC[(k,s)] y eq_close (EquityOnClose): en qué nodos se crea, qué posiciones, aperturas, cierres y beneficios incluye o excluye, unidades, relación con EQ y significado económico. Citar las ecuaciones y líneas; no interpretar el nombre como prueba de que se cierran efectivamente todas las posiciones.
- Rastrear cómo EQC llega a MagnitudesEscenario.eq_close y ResultadoSolver.eq_on_close; comportamiento en acierto, fallo y otros nodos. Determinar si EQC interviene en la función objetivo o las restricciones de estrategias, o solo se calcula como magnitud de salida.
- Recopilar los casos numéricos ya documentados que distinguen EQ de EQC, incluidas nuevas aperturas y operaciones anteriores si existen. Explicar los valores y aserciones de esas evidencias mediante la formulación. Si no se encuentra un caso, indicar la carencia documental; no construir ni resolver uno nuevo.
- Compatibilidad del contrato de trayectorias, de SolverEstrategia.aplicar y de las estructuras de entrada/salida con la clase base actual.

### 3.4 MultiDifferencesSolver

Documentar específicamente:

- Qué se entiende por múltiple en este modelo: lista de estrategias, ejecución sucesiva, contexto OR-Tools por ejecución, reutilización de _build_model y ciclo de vida de variables/estado.
- Firma de solve, valor de estrategias=None, lista vacía, una estrategia, varias estrategias, selector, verbose y BN acumulado. Determinar qué parámetros se usan realmente.
- Aplicación y retorno de cada estrategia, tratamiento de OPTIMAL/FEASIBLE y otros estados, fallos/excepciones, resultados intermedios y reglas de descarte.
- Criterio real de selección: ecuación del score, magnitudes y nodos incluidos, sentido, empates, tratamiento de distintos objetivos y del parámetro selector. Distinguir selección entre candidatos de un problema de optimización multiobjetivo formal.
- Verificar si existen realmente ponderación, epsilon, lexicografía, restricciones entre ejecuciones u otros métodos mencionados en comentarios; no atribuirlos al modelo sin implementación.
- Examinar independencia de ejecuciones, no acumulación accidental de restricciones/variables, reutilización de posiciones previas y BN, mutaciones, posibilidad de obtener un resultado aunque alguna estrategia falle, identidad del resultado seleccionado.
- Recopilar los ejemplos y resultados ya existentes con una o varias estrategias, empates, listas vacías/infactibilidad y con/sin operaciones previas; explicar el selector y score mediante su ecuación y la evidencia disponible. No generar casos ni ejecutar el modelo.

## 4. Auditoría exhaustiva de SolverEstrategia

Localizar todas las clases que heredan directa o indirectamente de SolverEstrategia en src, tests, experiments y scripts de raíz. Buscar imports con alias, subclases indirectas y definiciones en archivos históricos o de respaldo; clasificarlas como producción, prueba/mock, ejemplo o legado según evidencia. No inventar implementaciones ausentes. No confundir SolverEstrategia con TripsSolverEstrategia.

Documentar SolverEstrategia como ABC: contrato de escenario_trayectoria, aplicar, parámetros, mutación del modelo OR-Tools y variable de objetivo retornada. Contrastar firma declarada con las firmas de cada implementación y los puntos de llamada de los tres solvers.

Para cada subclase, una ficha individual:

- Nombre cualificado, ruta/línea, clase base, constructor, parámetros/defaults y consumidores reales.
- Propósito matemático y semántica de escenario_trayectoria; tabla explícita del uso real de trayectoria_acierto y trayectoria_fallo (utilizada/ignorada/condicional), clasificación aciertos, fallos, ninguna u otra combinación constatada; relación con restricciones, función objetivo, términos, ponderaciones, variables y restricciones auxiliares; condiciones de has_posiciones_pasadas y validaciones de las trayectorias utilizadas y no utilizadas. Señalar argumentos recibidos pero no leídos. No asumir que escenario_trayectoria describe todos los usos efectivos.
- Qué restricciones de la base conserva y qué cambios introduce; unidades, límites, validaciones, excepciones y variable/valor objetivo que recibe ResultadoSolver.
- Compatibilidad de API y semántica con cada modelo, inferida por inspección estática o respaldada por pruebas ya realizadas y documentadas, sin ejecutar otras. Las estrategias de test se documentan aparte y no se presentan como estrategias de producción.
- Referencia precisa a ejemplos numéricos y pruebas ya existentes, aclarando el modelo, estrategia, trayectorias y modalidad de invocación; resultados no se extrapolan a los otros modelos. Si no hay evidencia, señalarlo. No crear ejemplos numéricos nuevos.
- Tests activos, deshabilitados, indirectos y carencias.

Incluir primero una **matriz de uso de trayectorias**: estrategia | trayectoria_acierto (sí/no/condicional y uso) | trayectoria_fallo (sí/no/condicional y uso) | clasificación | condición con/sin posiciones | restricciones | objetivo | escenario_trayectoria declarado | referencia a código. La categoría ninguna es explícita y no implica que la estrategia carezca de objetivo. La clasificación debe basarse en el cuerpo de aplicar y en funciones delegadas, no solamente en nombres o comentarios.

Incluir además una matriz estrategia × modelo con estas columnas: estrategia, clase base/origen, DifferencesSolver sin/con posiciones, FullDifferencesSolver sin/con posiciones, MultiDifferencesSolver sin/con posiciones, evidencia y observaciones. Distinguir compatibilidad sintáctica (firma), ejecución histórica documentada, compatibilidad semántica según lectura estática, incompatibilidad, sin evidencia de ejecución y no aplicable. Heredar de la misma clase abstracta no implica que todos los solvers puedan invocarla.

Como candidatos iniciales, verificar EstrategiaCustom, EstrategiaMaximizarAcierto, EstrategiaMaximinFallo y la MockStrategy de la prueba histórica de FullDifferencesSolver. No limitar la búsqueda a esta lista.

## 5. Operaciones anteriores

Para los tres modelos y las estrategias aplicables, documentar por separado:

- Invocación sin posiciones previas, con BN inicial cero y no cero si se admite.
- Invocación con CompraPasada/VentaPasada, BUY y SELL simultáneas, tickets, precios de apertura reales, lotes restantes después de cierres previos y BN acumulado.
- Cómo actúa add_posiciones_pasadas y si se acumulan entradas al reutilizar la instancia; cierres en raíz y futuros nodos, disponibilidad, conciliación y no doble contabilización.
- Diferencias en restricciones/objetivo según has_posiciones_pasadas, papel de las trayectorias y tratamiento de EQC en Full o selección de estrategias en Multi.

Explicar a partir del código, fixtures existentes y resultados documentados. No construir fixtures ni invocar los modelos. Separar comportamiento inferido por lectura, pruebas realizadas anteriormente y casos sin evidencia.

## 6. Incompatibilidades candidatas a verificar en el código local

En la referencia remota de partida se observaron los siguientes indicios. Son hipótesis de auditoría, no instrucciones de modificación ni certificación de que persistan en la versión local:

| ID | Hallazgo de revisión remota | Inspección documental requerida |
|---|---|---|
| DM-H01 | DifferencesSolver.solve recibe trayectoria_acierto y trayectoria_fallo; FullDifferencesSolver.solve y MultiDifferencesSolver.solve conservan una trayectoria. | Contrastar firmas y llamadas mediante lectura; identificar incompatibilidad estática y errores previos documentados si existen. |
| DM-H02 | SolverEstrategia.aplicar exige ambas trayectorias, mientras Full y Multi invocan aplicar con trayectoria=... | Contrastar compatibilidad de cada estrategia y de los mocks históricos; incluir excepción exacta solo si está documentada en una ejecución anterior. |
| DM-H03 | Multi llama _build_model(trayectoria=..., ...) pero la firma remota de _build_model recibe bn_acumulado y verbose. | Contrastar estáticamente la firma y la llamada; consultar evidencia histórica de funcionamiento o fallo si existe. |
| DM-H04 | Full y Multi construyen ProblemaSolver con trayectoria=..., pero la dataclass remota define trayectoria_acierto y trayectoria_fallo. | Contrastar construcción de DTO y condición que permite alcanzar esa línea; no afirmar que falló si existe bloqueo anterior. |
| DM-H05 | Multi usa pywraplp.Solver.OPTIMAL/FEASIBLE y en el archivo remoto no aparece import de pywraplp. | Verificar alcance y posible NameError; diferenciar defecto estático observado de fallo de ejecución cubierto. |
| DM-H06 | Multi declara selector, pero el código remoto selecciona mediante la suma de EQ de las magnitudes; comentarios mencionan métodos multiobjetivo. | Verificar si selector se utiliza, comportamiento en empate, criterios admitidos y si los métodos anunciados existen. |
| DM-H07 | Full reconstruye el modelo en solve y define EQC, en lugar de reutilizar _build_model; puede divergir del modelo base tras cambios. | Inventariar divergencias reales, incluidos límites/escala/contabilidad, y su incidencia en contratos de resultados. |

Para cada hallazgo indicar estado (confirmado por documentación de ejecución previa, confirmado estáticamente, descartado, pendiente, no aplicable), archivo/línea, evidencia existente, impacto en usuarios/tests y causa posible. No reproducir fallos ni ejecutar código. Si hay incompatibilidades encadenadas, describir las rutas potencialmente bloqueadas, diferenciando un error inferido de uno observado.

## 7. Inventario exhaustivo de tests

Requisito prioritario: localizar todos los tests de DifferencesSolver, FullDifferencesSolver y MultiDifferencesSolver, sin presuponer que están todos en una sola carpeta.

### 7.1 Búsqueda

- Empezar por tests/differences_solver, ubicación comunicada por el propietario; inspeccionar todo tests/ y otras carpetas existentes que puedan contener suites de Full o Multi.
- Buscar referencias a las tres clases, instanciación directa, aliases, importación de módulos, fábricas, subclases, estrategias, fixtures, mocks y tests de controladores/backtests que ejerciten indirectamente la familia.
- Distinguir tests activos y aparentemente descubribles según nombres/configuración, tests ejecutables directamente, parametrizaciones, tests deshabilitados (nombres no reconocidos, skip, comentarios), helpers, experimentos y scripts demostrativos. No confundir un archivo importado o un gráfico con una prueba automatizada.
- En la referencia Git previa existían tests/solver_test.py (TestDifferencesSolver.test_sube_baja_sube_baja_sube) y tests/full_solver_test.py (TestFullDifferencesSolverBasic.test_solve_returns_result_and_eq_close_present, más MockStrategy). Contrastar sus ubicaciones actuales, renombrados y presencia. Identificar tests específicos de Multi si existen; si no se encuentran, documentar explícitamente la búsqueda realizada y la ausencia, no inventar cobertura.
- Consultar docs/differences_solver.md, docs/lp_model.md, otros docs y logs de pruebas persistentes disponibles, y Git history cuando sea necesario para localizar tests que se hayan movido, eliminado o sustituido. Separar estado actual de histórico. No afirmar conocer todas las ejecuciones pasadas si no hay evidencias: distinguir test existente, ejecución histórica documentada y test sin resultados registrados.

### 7.2 Ficha obligatoria por test

Cada test deberá figurar en una tabla o inventario con:

- Ruta actual, nombre completo de archivo/clase/método (o parámetro/subtest), línea y ruta histórica si procede.
- Modelo o modelos que ejercita, estrategia real y parámetros, tipo de cobertura (directa, indirecta, mock, integrada).
- Datos del caso: horizonte, precios/spread, trayectorias, lotes, posiciones anteriores (tipo/ticket/lotes pendientes) y BN.
- Finalidad, comportamiento esperado, aserciones concretas y oráculo utilizado. Indicar cobertura matemática vs mera ejecución, existencia de atributo, tipo, impresión o dibujo.
- Estado de descubrimiento según configuración/código o evidencia previa, y último resultado histórico verificable: superado, fallido, error de importación/carga, omitido, deshabilitado o no ejecutado, con motivo y mensaje relevante.
- Comando, entorno, versión del solver, fecha y referencia de evidencia cuando consten en registros anteriores; indicar los datos ausentes. Si no hay datos históricos, marcar «sin evidencia histórica», no «no ejecutado nunca».

Además, tabla resumen por clase y estrategia con número de tests directos/indirectos identificados, activos, con ejecución histórica documentada, pasados, fallados, bloqueados y sin evidencia; no contar una ausencia de registro como prueba de que nunca se ejecutó. Evitar doble contabilizar tests compartidos; ofrecer total único y explicar agrupaciones. Identificar específicamente tests que verifican eq_close/EQC y los que solo verifican que existe, así como pruebas de selección en Multi y ausencia de tests con varios objetivos o posiciones anteriores.

### 7.3 Recopilación de resultados ya disponibles (sin ejecución)

Consultar docs/differences_solver.md, docs/lp_model.md, otros documentos relacionados, informes de pruebas, logs persistentes ya existentes y el historial Git pertinente. Extraer resultados concretos por test, fecha, commit y entorno cuando estén registrados. No ejecutar suites, discovery, imports, casos manuales, scripts ni solvers para completar los datos. No convertir una aserción o un comentario en resultado de prueba.

Si hay varios resultados históricos, preservar su cronología y distinguir el más reciente documentado; indicar si corresponde al código actual o a una revisión anterior. Si la única evidencia es la existencia del test o de su resultado esperado, marcar «sin evidencia de ejecución». Si no consta un conteo completo de ejecuciones previas, indicarlo como limitación.

Usar los resultados de la SPEC-005A ya ejecutada como antecedente contrastable; no mezclarlos con resultados de otros commits ni reutilizarlos como evidencia de Full o Multi si no ejercitan esas clases.

## 8. Ejemplos y cobertura matemática documentada

Recopilar y presentar los ejemplos y pruebas realizados previamente, con los datos, fórmulas, resultados esperados y resultados obtenidos que estén registrados. Vincularlos con la estrategia, el árbol, las trayectorias utilizadas e ignoradas, las posiciones anteriores y las clases efectivamente ejercitadas.

Organizar la cobertura existente en estas categorías (no son escenarios nuevos que se deban ejecutar):

| Categoría | Qué identificar en la evidencia existente |
|---|---|
| DifferencesSolver | Modelo base, árbol de aciertos/fallos, cada estrategia, uso de trayectorias y operaciones previas. |
| FullDifferencesSolver | EQC/eq_close frente a EQ, distinción entre acierto y fallo, nuevas aperturas y posiciones previas. |
| MultiDifferencesSolver | Una o varias estrategias, creación de contextos, cálculo del criterio de selección, empate, infactibilidad y operaciones previas. |
| Compatibilidad | Firmas, contratos de estrategia, DTOs y llamadas de los tres modelos, con resultados registrados si existen. |

No crear nuevos casos numéricos, ejecutar ejemplos ni calcular soluciones independientes nuevas. Explicar las ecuaciones y los casos ya registrados; si no hay evidencia en una categoría, indicar «sin pruebas identificadas» o «sin resultados documentados», según corresponda. La ausencia de pruebas no constituye un fallo probado.

## 9. Requisitos y criterios de aceptación

| ID | Requisito | Criterio |
|---|---|---|
| DM-01 | Alcance y jerarquía | Los tres modelos y todos sus métodos relevantes están inventariados, con diagrama de herencia y reutilización real. |
| DM-02 | Contratos | API, árbol de aciertos/fallos, dos trayectorias y semántica, operaciones previas, retorno, status, errores y consumidores, con ejemplos ilustrativos o existentes no ejecutados. |
| DM-03 | Full | Formulación diferencial, ecuación EQC y relación con EQ, uso y extracción descritos con referencias estáticas y evidencia histórica si existe. |
| DM-04 | Multi | Orquestación y selección real, ecuación del criterio, comportamiento en múltiples ejecuciones, límites y errores descritos con evidencia estática o histórica. |
| DM-05 | Estrategias | Todas las subclases directas/indirectas encontradas, incluidas pruebas, con fichas matemáticas, matriz explícita de uso de ambas trayectorias (acierto/fallo/ninguna/otra constatada) y matriz de compatibilidad. |
| DM-06 | Operaciones anteriores | Casos con/sin posiciones, BUY/SELL, BN y balance de lotes documentados por modelo y estrategia aplicable. |
| DM-07 | Inventario de tests | Todos los tests localizados de los tres modelos, datos, aserciones, cobertura, estado y referencias, incluidos los históricos identificables. |
| DM-08 | Evidencia histórica | Recopilación de resultados de pruebas previamente realizadas, con comandos/entorno/commit si constan; distinguir resultados desconocidos y código actual. Sin ejecuciones nuevas. |
| DM-09 | Ejemplos y cobertura documentada | Ejemplos y pruebas ya registrados organizados por clase, estrategia, trayectorias y modalidad; carencias identificadas sin nuevas comprobaciones de ejecución. |
| DM-10 | Discrepancias | DM-H01…DM-H07 revisados, otros hallazgos y riesgos documentados mediante lectura estática o evidencia previa, sin reproducir errores ni realizar correcciones. |
| DM-11 | Trazabilidad | Documento único, referencias a docs existentes, commit/estado local y diff revisado; solo se modifica el entregable autorizado. |

## 10. Estructura requerida de docs/differences_solver_models.md

1. Finalidad, alcance, estado de los modelos y antecedentes.
2. Jerarquía de clases, relación y reutilización: diagramas y tabla de diferencias funcionales.
3. API y flujo de ejecución de los tres modelos; árbol de aciertos/fallos y significado de las dos trayectorias.
4. FullDifferencesSolver: formulación diferencial, EQC/eq_close y ejemplos existentes.
5. MultiDifferencesSolver: ejecuciones, selección, formulación del score y ejemplos existentes.
6. SolverEstrategia y fichas individuales de todas las derivadas, separando producción de mocks/legado.
7. Matriz de uso de trayectorias (acierto/fallo/ninguna/otra constatada y razón), y matriz de compatibilidad estrategia × modelo × modalidad de invocación, con evidencia estática e histórica.
8. Operaciones anteriores, casos sin/con posiciones y conciliación matemática.
9. Inventario completo de tests por clase/estrategia, historial disponible, aserciones, resultados de ejecuciones anteriores y resumen de cobertura.
10. Hallazgos estáticos, fallos históricos, carencias documentales y preguntas pendientes.
11. Matriz de aceptación DM-01…DM-11 y trazabilidad (commit, estado local, referencias, comandos, entorno).

Utilizar enlaces relativos desde docs/differences_solver_models.md hacia src, tests, specs y los docs anteriores. Mantener el documento legible, con tablas de síntesis e información detallada suficiente para entender los ejemplos ya realizados; no duplicar íntegramente otros docs.

## 11. Restricciones y cierre

- Tarea única de documentación: creación/actualización exclusiva de docs/differences_solver_models.md, previa autorización explícita en el prompt.
- No ejecutar ningún test existente o nuevo, ni discovery que importe código, ni solver, ni ejemplo, ni compilación, ni experimento o cálculo de validación nuevo. Solo lectura e inspección estática de código, documentación, resultados existentes e historial. No modificar código, tests, otras especificaciones, otros docs, configuración, dependencias, entorno ni datos.
- No corregir interfaces, fórmulas, estrategias, lógica de optimización ni resultados; no refactorizar, mover clases, reorganizar tests o hacer commits, tags ni push.
- Si se detectan fallos o carencias, registrarlos con evidencia y dejar cualquier validación o corrección para una tarea posterior expresamente autorizada. No preparar ni ejecutar nuevos tests en esta spec.
- El inventario debe reflejar todos los tests encontrados y el ámbito de búsqueda; no garantizar ejecuciones históricas no registradas. Resultados y hallazgos en el doc, no en la spec.
- La tarea documental se entrega cuando DM-01…DM-11 tienen referencias o una carencia explícitamente consignada. La entrega no certifica el funcionamiento ni la validación matemática actual de los modelos.
- Presentar en la conversación: resumen, modelos y estado constatado, estrategias y uso de trayectorias, compatibilidad estática/histórica, totales de tests por clase y resultados previos disponibles, fallos documentados y carencias de cobertura, decisiones pendientes y ruta del documento. Preservar el árbol de trabajo del usuario y confirmar mediante git diff/status.
