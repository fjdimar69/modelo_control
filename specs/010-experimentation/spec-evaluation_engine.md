# SPEC-010 — Motor genérico de experimentación de DifferencesSolver

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-22 |
| Ubicación | specs/010-experimentation/spec-evaluation_engine.md |
| Código nuevo | experiments/001-differences_solver/evaluate_differences_strategy.py |
| Referencia de informe | experiments/001-differences_solver/experimentos_seis_trayectorias_fallo.py |
| Consumidor futuro | .agents/skills/evaluate-differences-strategy/SKILL.md |
| Entregables | Motor reutilizable, tests, documentación breve y un Word de validación |

## 1. Objetivo

Crear un motor de experimentación genérico para evaluar cualquier estrategia existente compatible con DifferencesSolver sobre todos los caminos de direcciones SUBE/BAJA de un horizonte. La campaña de referencia será de horizonte 5, con 32 escenarios por configuración y estado inicial.

El motor recibirá la estrategia ya configurada y las trayectorias de acierto y fallo seleccionadas. Ejecutará casos independientes, utilizará ForexDrawing para dibujar las soluciones y generará un único Word simplificado por ejecución. Al finalizar, abrirá el informe en Microsoft Word cuando el entorno lo permita.

El formato de referencia es exactamente el informe generado por experimentos_seis_trayectorias_fallo.py: encabezado/descripción escueta del caso, gráfico ForexDrawing completo y pie de figura numerado con estado del solver. Reutilizar su lógica de construcción de problemas, generación gráfica e informe; no diseñar un informe distinto.

Esta spec crea el motor, no la skill ni una estrategia. Posteriormente, la skill será la interfaz de selección de estrategias, parámetros y trayectorias y utilizará este motor sin escribir nuevos scripts permanentes en cada evaluación.

## 2. Separación de responsabilidades

| Componente | Responsabilidad |
|---|---|
| Skill (futura integración) | Descubrir estrategias y generadores; solicitar parámetros; configurar la estrategia; generar o recibir Ta/Tf; invocar el motor |
| SolverEstrategia | Definir restricciones específicas y función objetivo; decidir qué trayectorias utiliza y cómo tratar None |
| Generadores de trayectorias | Calcular Ta o Tf mediante sus métodos create |
| Motor experimental | Enumerar caminos, construir problemas independientes, invocar solver y estrategia, obtener estado, dibujar, generar y abrir Word |
| DifferencesSolver | Resolver el problema según su contrato e implementar la formulación base |
| ForexDrawing | Dibujar el árbol, magnitudes, trayectorias y posiciones usando los resultados reales |

### REQ-01. Función objetivo dentro de la estrategia

El motor recibe una instancia de SolverEstrategia ya configurada. La selección de un objetivo, si existe un enum u otro parámetro, se hace al construir la estrategia fuera del motor.

El motor no tendrá un parámetro independiente objetivo, modo_objetivo, pesos, ni un enum propio de objetivos. No modificará el objetivo, no llamará a Maximize/Minimize por su cuenta y no añadirá restricciones propias de una estrategia. No supondrá que todas las estrategias maximizan EQa, usan SUMA_PONDERADA o tienen un enum.

Podrá mostrar el nombre de la estrategia y el modo objetivo como información descriptiva, si el contrato real permite obtenerlos o el llamador proporciona una etiqueta. Esa información nunca gobierna el problema ni sustituye los parámetros de la estrategia.

### REQ-02. Trayectorias como datos de entrada

Recibir Ta y Tf explícitamente como secuencias ya generadas, de longitud N según contrato real, o None. Admitir ceros explícitos. No construir perfiles automáticos, no transformar None en ceros, no decidir si una trayectoria se usa ni relajar una restricción para conseguir factibilidad. No mutar las secuencias recibidas.

Validar únicamente el contrato de entrada compatible con el modelo y no reinterpretar los requisitos particulares de cada estrategia. Dejar que esta gestione la ausencia de una trayectoria según su implementación vigente. No modificar generadores de acierto o fallo.

## 3. Ubicación y API reutilizable

Crear un único módulo/script Python:

    experiments/001-differences_solver/evaluate_differences_strategy.py

Confirmar la ubicación real del script de referencia y los imports del proyecto. No crear carpetas duplicadas por variantes ortográficas. Conservar íntegro experimentos_seis_trayectorias_fallo.py y los demás experimentos.

El módulo debe poder importarse sin lanzar pruebas, abrir Word, resolver problemas ni crear archivos. Exponer una función pública reutilizable, propuesta:

    evaluate(
        strategy,
        horizon,
        success_trajectory,
        failure_trajectory,
        initial_price,
        R,
        spread,
        ...,
    )

Los puntos suspensivos indican los argumentos reales de configuración del problema que se identificarán en la auditoría; no son una firma literal. Usar nombres/tipos coherentes con el repositorio. Pueden agruparse los parámetros del problema en una estructura ya existente o en una configuración simple específica del motor si es necesario.

Contrato de entradas:

- strategy: instancia configurada de SolverEstrategia compatible con DifferencesSolver.
- horizon: entero positivo; valor de referencia 5.
- success_trajectory, failure_trajectory: secuencias compatibles o None.
- initial_price, R, spread: valores de precio y sus unidades reales; R representa magnitud del movimiento por paso.
- Parámetros de volumen: lotes, límites, precisión, y otros valores requeridos por el problema real. Separarlos del lote de referencia que pueda haberse utilizado antes al generar Ta/Tf; el motor no lo recalcula.
- Estado inicial y operaciones anteriores: opcionales según contrato real. Para la ejecución de referencia usar sin operaciones anteriores. Debe ser posible pasar un estado con operaciones anteriores sin cambiar el código del motor.
- Directorio de resultados configurable, con valor por defecto dentro de experiments/001-differences_solver/resultados/evaluaciones.
- open_word=True por defecto; permitir False para automatización y tests.

No introducir valores por defecto económicos o de estrategia no autorizados. Reutilizar la configuración del experimento anterior para la validación de referencia y mostrar los valores reales en el plan. Validar entradas conforme al contrato existente y fallar claramente antes de la campaña cuando la configuración global sea inválida.

La función devolverá al menos ruta absoluta del informe, número previsto/ejecutado, recuento por estado y resultado de solicitud de apertura de Word. Mantener resultados necesarios en memoria; no exigir otros ficheros de salida.

Proporcionar un ejemplo reproducible de invocación programática con imports reales y, si conviene, un punto de entrada de línea de comandos fino, sin efectos laterales al importar. La skill podrá invocar la función con una estrategia instanciada por su constructor; si necesita un adaptador para línea de comandos, este deberá construir la estrategia a partir de sus parámetros propios, nunca definir un objetivo separado en el motor. No utilizar eval ni ejecutar código arbitrario procedente de archivos de configuración. No generar un nuevo script de experimentación permanente por cada llamada.

## 4. Generación exhaustiva de escenarios

### REQ-03. Caminos SUBE/BAJA

Enumerar exactamente todas las secuencias de N direcciones, por ejemplo producto cartesiano de (SUBE, BAJA) repetido N veces, en orden determinista: SUBE antes de BAJA.

- N=5: 32 caminos, S01 a S32, sin repetición ni omisión.
- S01 = SUBE, SUBE, SUBE, SUBE, SUBE.
- S32 = BAJA, BAJA, BAJA, BAJA, BAJA.
- N=1: 2 caminos. El algoritmo no debe codificar manualmente 32 listas; soportará los horizontes admitidos por el contrato real del modelo. La evaluación solicitada de referencia es N=5.
- Cada camino es la secuencia de direcciones prevista por el problema de DifferencesSolver, no una secuencia de resultados observados acierto/fallo. Una predicción BAJA puede acertar. No confundir el catálogo de caminos con las ramas de fallo internas del árbol.
- Mantener la generación de precios y ramas conforme a las interfaces y lógica real del experimento existente. Variar exclusivamente direcciones con el mismo R y otros parámetros fijos; no reconstruir el modelo matemático en el motor.

Para una estrategia configurada, un par Ta/Tf y un estado inicial, habrá 2^N resoluciones. Si el usuario quiere evaluar otro par de trayectorias, modo de estrategia o estado inicial, podrá invocar el mismo motor con una configuración distinta. No multiplicar automáticamente configuraciones ni lanzar campañas adicionales sin petición. No seleccionar un subconjunto de casos para ahorrar tiempo.

### REQ-04. Independencia y operaciones anteriores

Construir para cada camino un problema y una instancia de DifferencesSolver independientes. Preservar el mismo precio inicial, R, spread, restricciones, parámetros de volumen y estado inicial. Si se reciben operaciones anteriores, adaptar/copiar los datos según el contrato vigente sin mutar el original.

Comprobar el ciclo de vida de SolverEstrategia: reutilizar la instancia configurada solo si su contrato permite llamadas independientes; si mantiene estado asociado a variables de un modelo, presentar un mecanismo compatible de recreación a partir de su configuración o una factoría suministrada por el llamador antes de implementar. No copiar a ciegas objetos del backend de optimización. No cambiar el objetivo ni la configuración de una instancia entre caminos. No modificar la clase de estrategia para conseguir independencia.

No encadenar la solución de un camino con otro, no simular un backtest, no alimentar operaciones previas fabricadas con resultados de experimentos anteriores.

## 5. Resolución y control de resultados

### REQ-05. Ejecución real

Utilizar las interfaces reales de DifferencesSolver y la estrategia suministrada, con Ta y Tf según su contrato.

Comprobar estado del solver antes de acceder a variables o generar gráficos. Distinguir óptimo, factible no óptimo, infactible, desconocido/sin solución y error según el backend; no inventar estados o leer valores inexistentes. Registrar errores por caso con su causa y continuar cuando sea seguro; una configuración global inválida impide el inicio. No resolver nuevamente con trayectorias relajadas, valores de sustitución u otras estrategias.

Imprimir por consola progreso, identificadores, estados y recuentos. Mantener la información de resultados en memoria. Una campaña completa tiene un registro por camino, incluso si hay casos sin solución. No afirmar que una resolución factible es óptima. El motor evalúa casos sintéticos y no certifica rentabilidad.

## 6. Informe Word: formato de referencia estricto

### REQ-06. Gráfico ForexDrawing

Reutilizar ForexDrawing vigente y las utilidades aplicadas por experimentos_seis_trayectorias_fallo.py, respetando sus interfaces. No sustituir el gráfico por uno desarrollado para esta spec.

Conservar el árbol de precios, magnitudes BN/PL/EQ, series de equity de acierto/fallo, comparaciones de trayectorias, posiciones abiertas y cierres, y demás elementos del gráfico de referencia. No introducir histogramas/cajas grises ni cambiar estilos. Mostrar ausencia de trayectoria como guion/indicación vigente, no cero, y conservar ceros explícitos. Diferenciar trayectoria ignorada de trayectoria aplicada mediante la información real disponible. Si ForexDrawing no permite una distinción sin alterar código de producción, informar de la limitación; no modificarlo por esta spec.

### REQ-07. Un único documento

El informe repetirá para cada caso el formato visual del documento de referencia:

- Encabezado breve: DifferencesSolver, estrategia, modo objetivo si existe como descripción, horizonte y configuración común mínima.
- Título de caso con identificador estable, descripción de la secuencia SUBE/BAJA, indicación de operaciones anteriores y valores Ta/Tf (o ausencia).
- Un único gráfico completo de ForexDrawing, con las proporciones, orientación, márgenes y tamaño que utiliza el informe anterior, procurando la legibilidad.
- Pie breve: número de figura, identificador y estado real del solver.

Un caso por página (incluidos los que no tienen gráfico), sin páginas vacías accidentales. Utilizar títulos o pies ya presentes en el formato original sin duplicaciones adicionales. Para casos no resolubles, solo identificador, escenario, trayectorias y estado/motivo breve; no dibujar un gráfico ficticio. Si falla el dibujo de un caso con solución, distinguir error gráfico de infactibilidad.

No añadir portada extensa, tablas, clasificaciones, resúmenes numéricos, análisis o conclusiones al Word. Es un documento para que el propietario examine los gráficos y añada comentarios. El recuento de resultados se muestra al terminar en consola, no en un informe paralelo.

Ruta propuesta:

    experiments/001-differences_solver/resultados/evaluaciones/<id_ejecucion>/informe.docx

Usar un identificador de ejecución único y, si es útil, incluir el nombre de estrategia en el directorio. No sobrescribir informes anteriores ni documentos comentados por el usuario.

### REQ-08. Imágenes temporales y verificación

Incrustar las imágenes en el DOCX, no enlazarlas a ficheros externos. Generar en memoria o en un directorio temporal exclusivo de la ejecución.

Guardar y cerrar el Word. Verificar que abre como DOCX válido, que contiene exactamente un caso identificado por cada camino previsto (32 para N=5), los recursos gráficos internos correspondientes y ningún enlace externo a imágenes temporales. Si se puede renderizar en el entorno, comprobar legibilidad y páginas de una muestra representativa, incluida una sin solución si existe. No afirmar verificación visual cuando no sea posible.

Tras guardar y verificar correctamente, eliminar los gráficos temporales de esta ejecución. No borrar archivos ajenos. Si se produce un fallo de generación/verificación, informar, conservar temporalmente la evidencia necesaria para diagnóstico y no abrir un informe incompleto como definitivo.

No crear informes Markdown, resultados.json, CSV, PDF, logs persistentes ni PNG permanentes. La documentación técnica del motor (sección 9) no es un informe de ejecución.

## 7. Apertura automática en Word

### REQ-09. Apertura al finalizar

Con open_word=True, después de guardar, cerrar, verificar y limpiar imágenes temporales, solicitar la apertura del DOCX recién generado una sola vez. No solicitar al propietario que busque manualmente el archivo cuando el entorno permite abrirlo.

En Windows:
- Resolver la ruta absoluta y comprobar que el archivo existe.
- Preferir lanzar Microsoft Word directamente si se puede localizar su ejecutable, con argumentos seguros sin shell, o usar os.startfile(str(ruta_docx)) si el DOCX está asociado con Word.
- No instalar aplicaciones, modificar asociaciones de archivos, cerrar documentos abiertos ni forzar instancias.

Si el proceso se ejecuta en WSL, entorno remoto o sin interfaz gráfica, utilizar un mecanismo autorizado de apertura en el escritorio Windows del propietario si está disponible. Si no puede abrirse Word, conservar el informe, mostrar ruta absoluta y explicar el impedimento. Distinguir solicitud de apertura enviada de confirmación de que la ventana muestra efectivamente el documento. Un fallo de lanzamiento no invalida un Word correctamente generado.

Con open_word=False, no realizar ninguna apertura. Esta opción es obligatoria para tests automatizados y ejecución no interactiva.

## 8. Pruebas y validación del motor

Crear pruebas deterministas en la raíz y organización de tests real del proyecto (ubicación propuesta tests/experiments/test_evaluation_engine.py). No modificar tests antiguos; no probar de nuevo la matemática de las estrategias como si fueran nuevas. Reutilizar fixtures, datos y dobles de prueba existentes cuando proceda. No abrir ventanas de Word durante tests automatizados; simular la llamada de apertura y comprobar orden/argumentos.

| ID | Prueba | Criterio |
|---|---|---|
| EV-01 | Enumeración N=5 | Exactamente 32 secuencias únicas de longitud 5; orden estable y extremos correctos |
| EV-02 | N=1 y otros horizontes admitidos | 2^N secuencias, sin duplicados |
| EV-03 | Configuración de estrategia | La estrategia configurada llega a cada solver; no se redefine objetivo ni restricciones |
| EV-04 | Dos estrategias o modos configurados por el llamador | El motor no requiere código diferente ni interpreta el objetivo; se conserva la configuración y se obtienen estados reales en la prueba de integración |
| EV-05 | Ta/Tf presentes, None y ceros | Se transmiten sin sustitución, pérdida de información ni mutación |
| EV-06 | Parámetros de escenario | Precio inicial, R, spread y parámetros fijos se preservan; cambian solo direcciones |
| EV-07 | Sin y con operaciones previas | Casos independientes, mismo estado de referencia y sin mutar operaciones recibidas |
| EV-08 | Estados y errores | Óptimo, factible no óptimo, infactible y errores registrados sin leer soluciones inexistentes |
| EV-09 | Invocación de ForexDrawing | Solo para soluciones utilizables; argumentos reales, gráfico incrustado |
| EV-10 | Informe | Un DOCX, todos los identificadores, figuras esperadas, avisos correspondientes y orden estable |
| EV-11 | Limpieza | Borrar únicamente temporales propios tras verificación correcta; preservar anteriores |
| EV-12 | Apertura | Solicitud una sola vez tras éxito y limpieza; ninguna con open_word=False, informe inválido o error de generación |
| EV-13 | Fallo de apertura | Word válido conservado y ruta/estado informados |
| EV-14 | Importación | Sin resoluciones, archivos ni ventanas por importar |
| EV-15 | Nueva ejecución | No sobrescribe el informe anterior ni acumula estado |

Ejecutar pruebas nuevas y regresiones relevantes. Para una prueba de integración end-to-end con el solver real:

1. Reutilizar los precios, spread, R, límites, lotes y demás configuración del experimento anterior sin operaciones previas. Confirmar sus valores reales y unidades en el plan.
2. Instanciar EstrategiaMaximizarEquityConTrayectoriaFallo existente con su modo SUMA_PONDERADA mediante el constructor vigente, fuera del motor. No modificar la estrategia.
3. Pasar Ta=None y Tf=[-2.0, 0.0, 0.0, 0.0, 0.0], una trayectoria ya empleada en el informe de referencia.
4. Ejecutar los 32 caminos N=5. No presuponer que todos serán factibles: los datos anteriores únicamente justifican elegir una configuración de referencia reproducible.
5. Contrastar, si es viable, los caminos comunes con los resultados del script anterior bajo parámetros exactamente equivalentes; explicar diferencias de configuración o de óptimos alternativos. No reejecutar toda la campaña histórica solo para esta comparación.
6. Generar un único Word gráfico y comprobar que tiene 32 casos identificados, con solución/gráfico o aviso según corresponda. No generar un Word por test unitario.
7. Abrir automáticamente ese Word al finalizar la validación manual si el entorno lo permite. Registrar si se probó la apertura real o solo una simulación.

Si esta configuración no coincide con los contratos existentes, mostrar la discrepancia y proponer una configuración de referencia alternativa antes de implementar. No modificar solvers, estrategias ni datos para fabricar resultados.

## 9. Documentación técnica breve

Crear docs/evaluation_engine.md con la API real, parámetros/unidades, separación de responsabilidad de estrategia/objetivo, enumeración de caminos, operación con y sin posiciones previas, ejemplo reproducible de invocación con una estrategia configurada y Ta/Tf ya calculadas, estructura del Word, apertura automática y manejo de errores. Incluir comandos y resultados reales de tests realizados.

El documento es la referencia que utilizará posteriormente evaluate-differences-strategy. No actualizar todavía la skill ni crear otras skills.

## 10. Alcance excluido

No modificar DifferencesSolver, FullDifferencesSolver, MultiDifferencesSolver, TripsSolver, SolverEstrategia, estrategias concretas, clases de trayectorias, common, ForexDrawing, experimentos anteriores, controlador, backtest ni tests existentes. No añadir funciones objetivo en el motor. No seleccionar estrategias o trayectorias automáticamente. No hacer campañas de comparación de estrategias ni optimización de escalones. No generar scripts nuevos por estrategia. No instalar dependencias sin autorización. No hacer commit ni push.

## 11. Flujo SDD y aceptación

Leer AGENTS.md, código y documentos aplicables, script experimental de referencia, interfaces reales, pruebas existentes y estado de Git. Presentar un plan acotado antes de editar: API exacta del motor, reutilización de utilidades, formato de Word, ciclo de vida de la estrategia, configuración real de la validación, ubicación de tests y forma de apertura de Word. Si existen discrepancias matemáticas o dependencias que requieren modificar código excluido, detenerse y solicitar decisión. Esperar aprobación del propietario.

Tras aprobación, crear motor, tests y documentación, ejecutar validación y revisar el diff.

Criterios de aceptación:
- Una API reutilizable recibe la estrategia configurada, sin parámetro objetivo independiente, y Ta/Tf.
- La campaña N=5 evalúa los 32 caminos completos y conserva el aislamiento de cada caso.
- Se puede utilizar con otros generadores, trayectorias manuales, None y estados iniciales sin reescribir el motor.
- Se genera un único Word con el formato de referencia, un caso por página y gráficos ForexDrawing reales.
- No quedan imágenes temporales tras una generación correcta.
- Se solicita automáticamente la apertura del Word; si no es posible se informa sin perder el documento.
- Tests, documentación y prueba de integración tienen evidencia real; cualquier impedimento se declara.
- Se preservan las estrategias, modelos, generadores, dibujo, experimentos anteriores, skill y backtest.

Al finalizar indicar archivos creados, comandos y resultados de tests, configuración usada, número de casos por estado, ruta absoluta del informe y estado real de apertura. No afirmar que se ejecutaron pruebas no realizadas.
