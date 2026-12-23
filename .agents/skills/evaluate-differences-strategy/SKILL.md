---
name: evaluate-differences-strategy
description: Evaluar estrategias existentes de DifferencesSolver en modelo_control usando el motor evaluate_differences_strategy.py ya implementado. Mostrar catálogos de estrategias y generadores de trayectorias de acierto y fallo, recoger la selección del usuario, ejecutar los 32 caminos SUBE/BAJA de horizonte 5 y obtener el informe gráfico Word con apertura automática. Usar para experimentación documentada, no para crear estrategias, modificar el motor o ejecutar backtest.
---

# Evaluar estrategias de DifferencesSolver

Actuar como interfaz interactiva del motor experimental existente. Responder en español. Permitir al propietario elegir una estrategia y sus trayectorias, ejecutar todos los escenarios y abrir el informe. No reimplementar ninguna responsabilidad del motor.

## 1. Consultar el proyecto y mostrar catálogos

Leer AGENTS.md, docs/evaluation_engine.md y el código real de experiments/001-differences_solver/evaluate_differences_strategy.py. Identificar su API pública, tipos, configuración y forma de invocación. Consultar docs/differences_solver_models.md, docs/differences_solver.md, docs/success_trajectories.md, documentación de fallo y de estrategias cuando existan. Localizar las clases actuales en src y comprobar sus firmas y compatibilidad.

Si el motor no existe o no se puede invocar, informar del impedimento y detenerse; no crear otro motor, no recuperar la lógica de los scripts antiguos para sustituirlo y no editar archivos sin autorización.

En cada invocación presentar tres catálogos numerados y concisos. Descubrir las clases en el código actual, no limitarse a ejemplos de esta skill.

### Estrategias

Localizar todas las estrategias de producción derivadas directa o indirectamente de SolverEstrategia que puedan utilizarse con DifferencesSolver. Separar ejemplos, mocks, legado e incompatibles. Indicar si la compatibilidad no está comprobada. No incluir estrategias de TripsSolver.

| ID | Clase | Enfoque y restricciones principales | Objetivo/modos propios | Usa Ta | Usa Tf |
|---|---|---|---|---|---|

Describir en una frase cada enfoque. Mostrar sus parámetros de constructor, opciones de enum cuando existan y el comportamiento con None cuando resulte pertinente. Referenciar el código. No inventar funciones objetivo, nombres, compatibilidad o valores predeterminados.

### Generadores de acierto

Descubrir las clases concretas derivadas de SuccessTrajectory existentes. Mostrar ID, nombre, breve enfoque (constante, escalonada u otro), parámetros específicos y firma real. Incluir trayectoria manual y None.

### Generadores de fallo

Descubrir las clases concretas derivadas de FailureTrajectory existentes. Mostrar ID, nombre, breve enfoque, parámetros específicos y firma real. Incluir trayectoria manual y None.

Ejemplos de generadores esperados, si existen: FlatSuccessTrajectory, SteppedSuccessTrajectory, FlatFailureTrajectory y SteppedFailureTrajectory. No presentar clases inexistentes como opciones. Los catálogos deben incorporar las estrategias y generadores nuevos en futuras invocaciones sin modificar esta skill.

## 2. Recoger la selección

Tras los catálogos, pedir al propietario que elija una estrategia y una opción de trayectoria de acierto y otra de fallo. Si ya especificó una elección, mostrarla marcada y no preguntarla de nuevo.

- Solicitar únicamente parámetros de constructor necesarios de la estrategia seleccionada. La **función objetivo pertenece a la estrategia**: si esta admite un enum de objetivos, el modo es un parámetro de su constructor, no una selección independiente del motor. No crear un enum, no añadir pesos o restricciones, no imponer SUMA_PONDERADA por defecto.
- Para cada trayectoria elegida, solicitar los parámetros de su generador (por ejemplo step y lote de referencia) que no estén ya especificados. Permitir una secuencia manual de cinco valores o None. Si la estrategia ignora una trayectoria, indicarlo; no obligar a elegir generador para ella. Si requiere una trayectoria y no admite None, informar antes de ejecutar.
- Usar horizonte 5 por defecto, con 32 escenarios SUBE/BAJA. No cambiarlo salvo solicitud explícita y compatibilidad con el motor.
- Proponer los parámetros de precio inicial, R, spread, lotes y límites que consten en la configuración de referencia real del motor o en docs/evaluation_engine.md. Mostrar sus valores y unidades; no inventarlos. Diferenciar lote de referencia para generar una trayectoria de los parámetros de volumen del solver.
- Estado inicial: proponer sin operaciones anteriores; permitir los estados con operaciones anteriores compatibles con el contrato real cuando el usuario los solicite. No fabricar historial ni encadenar resultados.

Construir la instancia de estrategia mediante su constructor real. Generar Ta y Tf llamando a los métodos create de los generadores seleccionados, con los tipos y unidades del proyecto. No copiar fórmulas, ni recalcular las trayectorias manuales, ni añadir k=0 si no forma parte del contrato. Preservar el signo, precisión y longitud. No confundir None con cero.

Antes de lanzar, mostrar una configuración compacta:
- Clase de estrategia y configuración de constructor, incluido modo objetivo si existe.
- Horizonte, precio inicial, R, spread, parámetros de volumen y estado inicial.
- Generador y valores efectivamente obtenidos de Ta/Tf (o None).
- 32 caminos, un único informe Word y apertura automática.

Si faltan datos o se han propuesto valores por defecto no aprobados, pedir confirmación conjunta. Si el usuario ya especificó/aprobó todos los datos y solicitó ejecutar, no pedir otra aprobación redundante. Si solo solicita catálogos, no ejecutar.

## 3. Invocar el motor ya existente

Usar exclusivamente la API pública real de experiments/001-differences_solver/evaluate_differences_strategy.py, según docs/evaluation_engine.md y el código verificado.

Pasar la instancia configurada de estrategia, horizonte, Ta/Tf, parámetros del problema y estado inicial con los nombres y los tipos reales. Activar la opción de apertura automática de Word documentada por el motor, salvo petición expresa de no abrirlo. No pasar una función objetivo independiente ni una cadena de objetivo en sustitución de la estrategia.

Usar el intérprete y entorno del proyecto. Invocar la API mediante el punto de entrada existente o una llamada Python de ejecución sin fichero persistente, según corresponda. Si la ruta numérica de experiments impide el import convencional, utilizar el mecanismo de carga que documente el motor; no cambiar su organización, no evaluar texto arbitrario ni ejecutar scripts históricos con efectos laterales.

Delegar al motor:
- Enumeración determinista de todos los caminos SUBE/BAJA: 2^N; para N=5, S01 a S32, sin omisiones ni duplicados. No confundir direcciones del camino previsto con aciertos/fallos observados.
- Construcción de problemas independientes y ejecución de DifferencesSolver.
- Tratamiento de óptimos, factibles no óptimos, infactibles y errores; no modificar trayectorias para salvar casos.
- Generación de gráficos mediante ForexDrawing.
- Generación, verificación y limpieza del Word.
- Apertura del documento al terminar.

Una evaluación normal es una estrategia configurada, un par Ta/Tf y un estado inicial: 32 casos y un Word. Si se piden explícitamente varias configuraciones, mostrar el número de casos y aclarar si el motor las admite en una misma llamada; no generar campañas extra por defecto. No volver a implementar la enumeración, el solver, el dibujo o el informe en la skill.

Si el motor falla, mostrar su error y el estado de la ejecución. No modificar código ni relajar restricciones para conseguir una solución. No crear un script Python nuevo por cada evaluación, ni nuevas specs. No lanzar otro motor alternativo.

## 4. Comprobar y entregar el resultado

Comprobar el resultado real devuelto por el motor y la existencia del DOCX. El informe debe conservar el formato gráfico ya validado con experimentos_seis_trayectorias_fallo.py: descripción breve e identificador del escenario, parámetros/estrategia y trayectorias, un gráfico ForexDrawing completo por caso con solución, y pie de figura numerado con estado. Un caso por página; los casos sin solución llevan un aviso breve en lugar de un gráfico ficticio. No crear un segundo informe ni tablas o conclusiones adicionales.

El motor debe guardar un único Word por ejecución, sin sobrescribir informes anteriores, sin archivos Markdown, JSON ni imágenes persistentes; gestionar él mismo la limpieza de temporales tras verificar el documento. No borrar archivos manualmente ni abrir un informe parcial.

Comprobar el estado de apertura que devuelve el motor. Si Word ya se ha solicitado abrir, no lanzarlo otra vez. Si el entorno no tiene acceso al escritorio o Word no está disponible, informar y proporcionar la ruta absoluta; no afirmar que se abrió sin evidencia. No editar el motor para solucionar la apertura.

Dar un cierre breve: estrategia/configuración, casos ejecutados/previstos, recuento por estado, ruta absoluta del informe y estado real de apertura. No afirmar que todos los casos son óptimos, ni que una estrategia es rentable por estos experimentos.

## 5. Límites

No crear ni modificar estrategias, SolverEstrategia, solvers, clases de trayectorias, ForexDrawing, motor experimental, scripts anteriores, tests, documentación o backtest. No iniciar operaciones financieras reales. No instalar paquetes ni hacer commit o push. Si el motor requiere una mejora, plantearla como tarea separada.

La skill create-differences-strategy es responsable del desarrollo y validación técnica de estrategias. Esta skill solo configura y utiliza lo ya implementado.

Invocación habitual: «Utiliza $evaluate-differences-strategy». Mostrar los tres catálogos y esperar mi elección; invocar el motor cuando la configuración esté aprobada.
