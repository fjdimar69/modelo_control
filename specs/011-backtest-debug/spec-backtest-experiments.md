# SPEC-011B — Experimentación de BackTest

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-24 |
| Ubicación | specs/011-backtest-debug/spec-backtest-experiments.md |
| Prerrequisito | SPEC-011A — Depuración técnica de BackTest y ControladorMPC |
| Alcance | Motor reutilizable de experimentación nominal, escenarios sintéticos cortos e informe Word |
| Configuración de referencia | DifferencesSolver, N=5, tres instantes reales i=0,1,2 |
| Fase siguiente | Revisión manual de los resultados y skill evaluate-backtest |

## 1. Objetivo

Crear un motor de experimentación que permita examinar, paso a paso, el funcionamiento real de BackTest con la estrategia de DifferencesSolver y el generador de trayectoria de fallo elegidos por el propietario.

El propósito no es optimizar una estrategia ni demostrar rentabilidad, sino observar cómo evoluciona el sistema al recibir nuevos precios, recalcular predicciones y trayectorias, optimizar con las posiciones anteriores, ejecutar las decisiones de k=0 y mantener el estado de mercado entre ciclos.

El resultado de una campaña será **un único documento Word editable** con una descripción escueta de cada escenario, el gráfico de ForexDrawing de cada instante y el gráfico de evolución real del mercado (PL, Equity y BN acumulado). El informe está destinado a la depuración manual por parte del propietario.

Los tests automatizados verifican la corrección técnica; los experimentos ejecutan el sistema real y presentan evidencia gráfica para su análisis. No convertir los experimentos en una segunda implementación de BackTest.

## 2. Prerrequisitos y auditoría inicial

Antes de programar:

- Leer AGENTS.md y las instrucciones aplicables, SPEC-011A, docs/backtest_debug.md (o la documentación equivalente), la documentación de BackTest, DifferencesSolver, estrategias, trayectorias, Market y drawing.
- Revisar git status, rama, commit y cambios locales. Trabajar con los contratos existentes de la versión local del proyecto.
- Revisar los tests y resultados de SPEC-011A. Ejecutar las comprobaciones necesarias para confirmar que sigue funcionando el ciclo nominal, la continuidad de estado, la reconciliación Market–solver, la causalidad, la aplicación exclusiva de k=0 y la captura de datos sin GUI. No afirmar que 011A está superada por el mero hecho de estar implementada.
- Identificar las interfaces reales de BackTest, ControladorMPC, PredictorFijo (o equivalente), los generadores de Ta/Tf, Market, EstadoControlador, RegistroInstante, ProblemaSolver, ResultadoSolver y los mecanismos de snapshots/eventos aprobados en 011A. Localizar ForexDrawing y EquityDrawing.
- Identificar la estrategia, el generador de fallo y todos sus parámetros aprobados. No deducir el escalón, lote, límites de inversión o modo objetivo a partir de experimentos históricos si no coinciden con la configuración aprobada de BackTest. Si falta algún dato, preguntar al propietario antes de ejecutar la campaña.
- Consultar el motor de evaluación de estrategias de experiments/001-differences_solver y el script experimentos_seis_trayectorias_fallo.py para reutilizar las convenciones del informe Word, incrustación de imágenes, temporales y apertura automática. No crear una dependencia innecesaria ni modificar los experimentos anteriores.

Si 011A no está cerrada o faltan registros imprescindibles, presentar el impedimento. Si hay un defecto en el núcleo de BackTest, no esconderlo ni corregirlo como parte de una refactorización de esta spec: documentarlo, reproducirlo y pedir autorización para una corrección técnica separada. No proceder con la campaña de referencia mientras existan incumplimientos críticos de 011A.

Presentar un plan de implementación y esperar aprobación antes de editar, conforme a AGENTS.md.

## 3. Motor reutilizable de experimentación

### REQ-01. Ubicación y API

Crear un único módulo/script Python:

    experiments/002-backtest/evaluate_backtest.py

Confirmar las convenciones reales del repositorio. El directorio es nuevo si no existe; no crear uno alternativo por diferencias ortográficas.

Exponer una API programática reutilizable y una forma sencilla de ejecutar la campaña de referencia desde la raíz del proyecto. Nombre propuesto de la función: evaluate_backtest. Acordar la firma concreta tras inspeccionar los constructores reales; no imponer nombres o DTO incompatibles.

Debe permitir elegir mediante una configuración externa:

- Estrategia de DifferencesSolver, completamente configurada por el llamador. Su función objetivo y sus restricciones pertenecen a la estrategia, no al motor.
- Generador de trayectoria de fallo y sus parámetros.
- Generador de trayectoria de acierto y sus parámetros, o None cuando proceda según el contrato vigente. Admitir también ausencia de la trayectoria de fallo si la estrategia y el controlador la admiten; no confundir None con cero.
- Predictor fijo compatible con el proyecto y su patrón de direcciones.
- Horizonte de optimización N, número de instantes reales, precio inicial BID, R, spread, histórico y demás parámetros reales del controlador y de volumen.
- Uno o varios escenarios de movimientos reales; capacidad de enumerar todos los caminos cortos solicitados.
- Directorio de resultados y open_word (True en ejecución interactiva; False en tests).

Los parámetros de trayectoria, lote de referencia y volumen/límites de las decisiones deben conservar sus unidades y significado real. La función objetivo no será un parámetro independiente del motor. El motor no calcula Ta/Tf en lugar del controlador ni añade restricciones, objetivos, reglas de ejecución o ajustes de factibilidad.

La configuración puede emplear instancias, factorías o constructores según el ciclo de vida de los componentes. Crear componentes independientes para cada escenario cuando puedan contener estado mutable. No reutilizar variables de un modelo LP entre problemas ni copiar a ciegas objetos del backend.

El módulo será importable sin ejecutar simulaciones, abrir ventanas ni crear archivos. El resultado programático incluirá como mínimo la ruta del documento, recuento de escenarios y ciclos, estados registrados, incidencias y resultado de la solicitud de apertura. Conservar datos auxiliares en memoria; no exigir archivos JSON.

Proporcionar un comando reproducible o un ejemplo de invocación con los imports y parámetros reales. No generar un nuevo script permanente por cada combinación. La futura skill reutilizará este motor, no deberá generar código para ejecutar cada prueba.

### REQ-02. Uso del sistema real

Ejecutar BackTest.ejecutar y su ruta nominal real, con ControladorMPC, Market, DifferencesSolver, estrategia, predictor fijo y generadores reales.

Reutilizar los mecanismos de captura y las fixtures de 011A cuando sean apropiados; no escribir un bucle alternativo que llame directamente al solver para simular BackTest. Un experimento no es una colección de tres optimizaciones independientes: el estado del mercado debe mantenerse entre los ciclos.

No resolver el problema otra vez para dibujar. Capturar el problema y resultado asociados a la optimización que efectivamente dio lugar a las operaciones de cada ciclo.

## 4. Campaña de referencia: tres instantes

### REQ-03. Configuración común

- Tres ciclos reales de control: i=0, i=1, i=2.
- Horizonte interno de cada problema: N=5 (k=0 para ejecutar, k=1..5 para planificar).
- BID inicial: 1.25000.
- R de referencia: 0.00100.
- Spread de referencia: 0.00012.
- Estrategia y generador de fallo: los seleccionados y aprobados por el propietario para BackTest. Mantener exactamente sus parámetros y restricciones.
- Ta=None si es la configuración aprobada y no se utiliza una trayectoria de acierto.
- Estado inicial independiente para cada escenario, sin posiciones abiertas ni BN acumulado previo, salvo un requisito previo aprobado distinto que deba aclararse antes de ejecutar.
- Velas y timestamps sintéticos, deterministas y compatibles con common.Candle y la serie que usa BackTest.

Reutilizar el mecanismo validado en 011A para el histórico inicial y las velas auxiliares exigidas por el bucle/horizonte. Garantizar que se valoran exactamente los tres precios especificados. El índice lógico i no tiene por qué coincidir con el índice físico de la serie. Ninguna vela futura se utilizará para tomar decisiones y las velas auxiliares no producirán ciclos de control adicionales.

Distinguir tres precios reales de cinco movimientos predichos. Tres precios contienen dos movimientos reales; por tanto existen 2²=4 caminos reales de SUBE/BAJA.

### REQ-04. Escenarios numerados

Ejecutar cada uno de los cuatro caminos con dos predictores fijos: uno que siempre predice cinco SUBE y otro que siempre predice cinco BAJA, ambos con el patrón relativo al BID actual. El predictor mantiene su patrón en los tres instantes, aunque el mercado vaya en sentido contrario.

| ID | Descripción de precios reales | i=0 | i=1 | i=2 | Patrón de predictor (k=1..5) |
|---|---|---:|---:|---:|---|
| E01 | Tendencia alcista | 1.25000 | 1.25100 | 1.25200 | SUBE × 5 |
| E02 | Subida seguida de bajada | 1.25000 | 1.25100 | 1.25000 | SUBE × 5 |
| E03 | Bajada seguida de subida | 1.25000 | 1.24900 | 1.25000 | SUBE × 5 |
| E04 | Tendencia bajista | 1.25000 | 1.24900 | 1.24800 | SUBE × 5 |
| E05 | Tendencia alcista | 1.25000 | 1.25100 | 1.25200 | BAJA × 5 |
| E06 | Subida seguida de bajada | 1.25000 | 1.25100 | 1.25000 | BAJA × 5 |
| E07 | Bajada seguida de subida | 1.25000 | 1.24900 | 1.25000 | BAJA × 5 |
| E08 | Tendencia bajista | 1.25000 | 1.24900 | 1.24800 | BAJA × 5 |

Orden estable de ejecución y de aparición en el informe. Los experimentos E01–E08 son independientes, no tiempos sucesivos de un mismo backtest.

Generar caminos por producto cartesiano de las direcciones SUBE/BAJA repetidas M-1 veces para M instantes reales, en orden determinista, y combinar con los patrones de predictor expresamente seleccionados. M=3 y dos patrones producen 8 escenarios. No enumerar automáticamente los 32 patrones posibles de predicción N=5 ni cruzar estrategias y trayectorias sin petición del propietario.

La API permitirá usos posteriores con otro número de instantes y una selección de caminos o de patrones, sin modificar el motor. Antes de enumeraciones grandes, calcular y comunicar el número de escenarios/ciclos y pedir autorización si exceden el alcance solicitado.

La campaña de referencia comprende ocho backtests, 24 intentos de ciclo y hasta 24 gráficos de solver más ocho gráficos de evolución de mercado (32 figuras si todos los ciclos tienen una solución dibujable y todos los escenarios disponen de evolución completa).

### REQ-05. Flujo de control por instante

Conservar la secuencia real e invariantes validados en 011A:

1. Obtener y valorar el precio actual de Market, con las posiciones y BN acumulado que llegan al ciclo.
2. Obtener las predicciones causales del predictor fijo y calcular las trayectorias y ramas según los contratos actuales.
3. Trasladar al solver todas las posiciones que siguen abiertas, incluidas las abiertas en los ciclos anteriores, y el BN previo que corresponda.
4. Resolver con la estrategia configurada. Registrar el problema, respuesta, estado y datos utilizados.
5. Aplicar solo las aperturas y cierres de k=0 de la solución utilizable, según la política validada. No ejecutar las operaciones planificadas para k>0.
6. Valorar Market tras las operaciones. Registrar operaciones efectivamente ejecutadas, posiciones restantes, PL, BN y EQ.
7. Avanzar al precio real siguiente, sin reiniciar Market dentro del escenario.

En i=1 e i=2, distinguir acierto o fallo de la predicción del ciclo inmediatamente anterior, a partir de la evolución de precio observada. No deducirlo a partir de PL ni del estado del optimizador. En i=0 no existe una predicción anterior y no se observa i=3 en esta campaña.

No cerrar posiciones automáticamente al finalizar solo para mejorar o simplificar el informe. No iniciar una cuarta optimización.

## 5. Trazabilidad y control de resultados

### REQ-06. Evidencia por ciclo

Obtener de los registros reales de 011A, sin alterar su significado:

- Identidad del escenario y ciclo (por ejemplo E01-I00), BID/ASK, índices y timestamp.
- Predicción, ramas, Ta/Tf efectivamente suministradas, incluidas ausencias y ceros explícitos.
- Posiciones previas (ticket, compra/venta, precio de apertura, volumen restante), valoración antes y después de operar, problema y resultado real del solver.
- Decisiones k=0 propuestas y operaciones ejecutadas; posiciones pendientes después del ciclo.
- Estado del solver y del ciclo, reconciliaciones y motivo de cualquier discrepancia o ausencia.

Los snapshots serán independientes de mutaciones posteriores. Reutilizar estructuras existentes; no convertir el informe en una copia paralela de Market.

Comprobar las relaciones de 011A con sus tolerancias: EQ=BN acumulado+PL, reconciliación de las magnitudes k=0 bajo los contratos reales de ResultadoSolver, conservación de identidades y volúmenes restantes, continuidad de BN entre ciclos y revaloración al nuevo precio. No comparar indiscriminadamente una magnitud futura de k=1 con la valoración real de i+1: deben corresponder a la misma fase, precio y operaciones.

Los controles observan y detectan errores, no recalculan o corrigen estrategias, trayectorias ni resultados. No exigir que un escenario obtenga beneficios o abra posiciones.

### REQ-07. Estados sin solución y errores

Usar la política aprobada en 011A. Conservar un registro por instante previsto; si existe un error fatal que impide completar el escenario, distinguir claramente los ciclos realmente intentados de los pendientes/no ejecutados.

Diferenciar óptimo, factible no óptimo, infactible, sin solución, error de resolución, error de aplicación y error de dibujo, según los estados reales disponibles. No inventar resultados, operaciones, ceros o gráficos del solver cuando no existe una solución utilizable. Un Market real valorado antes de un fallo sigue siendo información observada; identificar su fase correctamente y no presentarlo como valoración posterior a unas operaciones inexistentes.

Continuar con otros escenarios independientes cuando sea seguro, sin relajar restricciones ni reaprovechar una solución anterior. Mostrar incidencias y recuentos en consola y declarar si la campaña se completó.

## 6. Informe Word único y fundamentalmente gráfico

### REQ-08. Formato y organización

Usar como referencia visual los informes de evaluación de estrategias existentes. Generar un único DOCX por ejecución, preferentemente en orientación horizontal y con los gráficos a tamaño legible, conservando su relación de aspecto. No crear un documento por experimento ni por instante.

Orden del informe: E01, E02, ..., E08. Para cada escenario, mostrar:

1. Encabezado corto con ID, descripción del camino real, precios observados y patrón fijo de predicción. Incluir estrategia y parámetros efectivos de la campaña, horizonte y generadores en un encabezado inicial breve; no repetir una portada por escenario.
2. Tres bloques cronológicos i=0, i=1 e i=2. Cada bloque contiene título identificador (E01-I00, E01-I01, E01-I02), BID del instante, estado y gráfico ForexDrawing.
3. Al final del escenario, un cuarto bloque con el gráfico de evolución real del mercado.

Propuesta de maquetación: un gráfico por página (cuatro páginas por escenario completo, 32 páginas de gráficos para la campaña completa); sin portada extensa ni páginas vacías. Si no puede generarse el gráfico de un instante, conservar su bloque y explicar el motivo en una línea.

Debajo del gráfico del solver, incluir una línea breve con las operaciones que realmente se ejecutaron en k=0 (tickets, tipo, lotes; o «Sin operaciones» si se ha comprobado). Si existe una incidencia de reconciliación entre solver y mercado, destacarla explícitamente. Se admite una línea compacta de PL, BN acumulado y EQ antes/después si no se pueden leer esas magnitudes reales en el gráfico y son necesarias para depurar la continuidad; no añadir tablas de resultados ni largos listados de variables.

El objetivo es poder mirar el gráfico, entender qué se ejecutó y pasar al instante siguiente; los comentarios/conclusiones los añadirá el propietario. No incorporar clasificaciones, recomendaciones de trading ni un análisis extenso de resultados.

### REQ-09. Gráfico de cada optimización: ForexDrawing

Reutilizar directamente ForexDrawing vigente y sus mecanismos de captura validados en 011A. Usar el ProblemaSolver y ResultadoSolver originales de ese ciclo, incluidos los datos de operaciones anteriores al instante de aplicar k=0. Si BackTest o ControladorMPC ya generan la figura correcta, capturar esa figura sin duplicar la resolución o dibujar otra con datos parciales.

Conservar el formato gráfico aprobado:
- Árbol de precios de acierto y fallo.
- Magnitudes BN, PL y EQ y curvas de equity.
- Comparaciones EQa/Ta y EQf/Tf, respetando ausencia de trayectoria («-»/sin trayectoria), cero explícito y uso por la estrategia.
- Posiciones, aperturas y cierres de compra/venta en el horizonte, tanto las anteriores como las planificadas.

Identificar en el título el escenario y ciclo lógico i; k continúa siendo el índice relativo del modelo. Las operaciones de k>0 mostradas son planificación del solver, no operaciones ya realizadas por Market.

No modificar el diseño de ForexDrawing, introducir histogramas o sustituirlo por gráficos de nueva creación. No usar capturas de pantalla de ventanas ni abrir una ventana por instante para construir el informe. Obtener figuras con el modo no bloqueante/sin GUI existente.

### REQ-10. Evolución del mercado: EquityDrawing

Reutilizar EquityDrawing.draw_evolucion o la interfaz vigente para representar PL, EQ y BN acumulado reales de cada escenario, con eje horizontal i=0,1,2.

La evolución debe construirse a partir de los estados reales de Market y de la fase después de operar validada en 011A. No utilizar las curvas hipotéticas de acierto/fallo de un problema LP, ni reiniciar BN en cada ciclo, ni inferir el BN de la suma de cierres si el contrato existente contiene un saldo inicial u otros movimientos.

Si hay un ciclo sin valoración posterior disponible, dejar un hueco o indicar la falta del dato según la representación existente; nunca inventar un cero. No ocultar la discontinuidad ni desplazar el índice real de los datos. Si el dibujador actual no permite representar la evolución fielmente, informar del impedimento y plantear una adaptación mínima de interfaz, previa aprobación. No sustituirlo por un gráfico nuevo.

El gráfico de mercado es uno por escenario, no uno por ciclo. No forzar cierres finales para dibujarlo.

### REQ-11. Guardado, imágenes y apertura automática

Ruta propuesta:

    experiments/002-backtest/resultados/<id_ejecucion>/informe.docx

Usar identificadores de ejecución únicos y no sobrescribir documentos anteriores o ya comentados. Permitir configurar la ruta de salida.

Incrustar las figuras dentro del Word, sin enlaces a imágenes externas. Usar memoria o un directorio temporal exclusivo de la ejecución. Cerrar únicamente las figuras propias. Guardar y cerrar el DOCX, verificar su integridad y que contiene los ocho escenarios, todos los bloques previstos y las imágenes correspondientes a los datos disponibles. Comprobar que los pies y gráficos se leen y no aparecen recortados si el entorno permite renderizar o abrir el documento; declarar cualquier limitación visual.

Una vez guardado y verificado, eliminar todos los archivos gráficos temporales propios. No borrar archivos ajenos ni informes anteriores. Si falla la generación o verificación, informar, conservar temporalmente la evidencia imprescindible y no presentar el DOCX incompleto como definitivo.

No generar informes Markdown, resultados.json, CSV, PDF, PNG persistentes ni informes individuales. La documentación técnica del motor (sección 8) es una excepción de documentación del código, no un informe experimental.

Con open_word=True y únicamente después de verificar el informe y limpiar los temporales, solicitar una sola apertura del archivo en Microsoft Word mediante el mecanismo local compatible y autorizado, reutilizando lo ya implementado en el motor anterior si procede. En Windows, se puede usar Word con su ejecutable o la asociación DOCX (os.startfile). No instalar software, cambiar asociaciones ni cerrar otros documentos.

Si no es posible abrir Word en el escritorio del propietario, conservar el informe y mostrar su ruta absoluta y el motivo. Distinguir solicitud de apertura enviada de confirmación de ventana visible. Con open_word=False, no abrir nada. Los tests no abrirán Word.

## 7. Tests del motor y ejecución integral

Crear tests de infraestructura en tests/experiments/test_backtest_experiments.py o una ubicación compatible con la organización vigente. Reusar las pruebas de contrato de 011A, sin duplicarlas ni alterar sus expectativas.

| ID | Verificación |
|---|---|
| EXP-BT-01 | Enumeración determinista: cuatro caminos reales para M=3, ocho casos con dos patrones; precios e IDs exactos |
| EXP-BT-02 | Configuración efectiva: estrategia/objetivo, generadores, None y ceros, parámetros y predictor transmitidos sin reinterpretación |
| EXP-BT-03 | Escenarios independientes; Market y posiciones conservados dentro de cada escenario |
| EXP-BT-04 | Tres ciclos reales por escenario válido, horizonte N=5; no aparece un cuarto ciclo por las velas auxiliares |
| EXP-BT-05 | Captura causal asociada al problema y resultado reales; dibujo sin una segunda resolución |
| EXP-BT-06 | Estados no utilizables, errores y datos ausentes se distinguen; no se fabrican gráficos o cifras |
| EXP-BT-07 | Un DOCX que contiene todos los bloques identificados, figuras incrustadas y avisos necesarios, en orden correcto |
| EXP-BT-08 | EquityDrawing recibe la evolución real en los índices i correctos, BN acumulado y fase identificada |
| EXP-BT-09 | Limpieza de temporales propios, conservación de informes anteriores, rutas únicas |
| EXP-BT-10 | Apertura simulada una vez tras guardar/verificar/limpiar; open_word=False y fallos no abren Word |
| EXP-BT-11 | Importación sin efectos laterales; segunda ejecución no hereda estado de la primera |

Los tests de infraestructura pueden utilizar dobles para estados no óptimos, errores o apertura de Word. No presentar sus figuras o datos como resultados del experimento real.

Tras superar los tests de infraestructura y las regresiones relevantes de 011A, ejecutar la campaña E01–E08 con los componentes reales aprobados. Generar el Word único de referencia y verificar los recuentos. No sustituir el solver, controlador, mercado o generador por mocks en esta campaña.

Si el entorno permite la apertura interactiva, abrir el informe de referencia al final. No generar una campaña o un documento adicional solo para demostrar la apertura.

## 8. Documentación técnica

Crear docs/backtest_experiments.md con una descripción breve y actualizada de:

- La API y el comando real para repetir la campaña.
- Parámetros, unidades, instanciación de estrategia y generadores, predictor fijo y selección de caminos.
- Diferencia entre i y k, configuración aprobada y catálogo E01–E08.
- Reutilización de registros de 011A y de los gráficos de ForexDrawing y EquityDrawing.
- Formato del Word, ruta, limpieza y apertura automática.
- Tests realizados y resultados reales, limitaciones y tratamiento de errores.
- Punto de entrada que empleará la futura skill evaluate-backtest.

No copiar la documentación matemática de las estrategias ni generar un informe Markdown de resultados.

## 9. Exclusiones

No crear todavía la skill evaluate-backtest. No crear nuevas estrategias, generadores de trayectorias o predictores inteligentes. No cambiar la formulación, objetivo, restricciones, volumen, spread, contratos de mercado ni decisiones matemáticas ya aprobadas. No modificar DifferencesSolver, FullDifferencesSolver, MultiDifferencesSolver, TripsSolver ni backtest robusto. No reescribir BackTest o el controlador ni modificar los experimentos de estrategias anteriores. Cualquier ajuste indispensable fuera del motor y documentación deberá plantearse por separado y recibir aprobación expresa.

No ejecutar backtests largos, velas históricas masivas, optimización de parámetros ni operaciones reales. No instalar nuevas dependencias, hacer commit o push sin autorización.

## 10. Criterios de aceptación y entrega

1. Confirmación documentada del prerrequisito técnico 011A y configuración aprobada usada.
2. Un módulo de experimentación reutilizable que invoca BackTest real y permite otras configuraciones sin cambiar su código.
3. Ocho escenarios numerados y descritos, cada uno con tres instantes previstos de precio real, dos movimientos observados y N=5. En ejecución completa sin errores fatales, 24 intentos reales de control.
4. Evidencia de continuidad, uso de posiciones anteriores, revaloración y aplicación de decisiones k=0, sin duplicar la lógica del núcleo.
5. Un único DOCX con los 24 bloques de solver y ocho bloques de evolución de mercado, usando gráficos existentes. Los casos con errores/ausencias se identifican, sin datos ficticios. En una campaña totalmente dibujable, 32 figuras.
6. Documento verificado, imágenes incrustadas, temporales de generación eliminados y apertura automática solicitada cuando el entorno lo permita.
7. Tests nuevos y regresiones ejecutados. Documentación técnica y comandos reproducibles.
8. No se declaran resueltos los defectos técnicos que aparezcan en el experimento sin reproducirlos y validarlos. No se interpreta la campaña como evidencia de rentabilidad.

Al concluir, indicar en consola y en la respuesta de Codex la configuración exacta, archivos creados/modificados, comandos y resultados de tests, escenarios/ciclos previstos e intentados, estados e incidencias, cantidad de gráficos incorporados, ruta absoluta del Word y estado real de apertura. Revisar git diff y preservar el trabajo del usuario.

El propietario revisará el Word para decidir si el comportamiento del sistema es correcto. Solo tras esa revisión se abordará la skill evaluate-backtest y, posteriormente, escenarios de mayor duración.
