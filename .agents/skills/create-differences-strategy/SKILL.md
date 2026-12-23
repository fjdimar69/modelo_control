---
name: create-differences-strategy
description: Crear y documentar nuevas estrategias derivadas de SolverEstrategia para los modelos DifferencesSolver del proyecto modelo_control. Utilizar cuando el usuario quiera conocer las estrategias existentes, definir una nueva mediante restricciones y función objetivo, implementar su clase o validar y documentar su creación. No utilizar para campañas experimentales, informes gráficos, TripsSolver ni modificaciones del backtest.
---

# Crear estrategias de DifferencesSolver

Transformar una definición matemática proporcionada por el propietario en una estrategia nueva, comprobable y documentada. Responder en español. Respetar AGENTS.md y el flujo SDD: inspeccionar, acordar la formulación y el plan, esperar aprobación, implementar, probar y documentar. No crear una spec separada para cada estrategia cuando este procedimiento sea suficiente.

## 1. Inventariar antes de diseñar

Empezar en modo de solo lectura, incluso cuando el usuario ya haya descrito la estrategia.

- Leer AGENTS.md aplicable y consultar el estado de Git.
- Localizar la definición efectiva de SolverEstrategia, las llamadas a su método aplicar, las variables y restricciones base de los modelos compatibles y las clases derivadas directas e indirectas. Buscar alias de importación y separar estrategias de producción, ejemplos, mocks y código legado.
- Consultar docs/differences_solver.md, docs/differences_solver_models.md, docs/success_trajectories.md, docs de trayectorias de fallo y documentación de estrategias si existen. Usar código actual como evidencia de implementación; identificar discrepancias con docs sin corregirlas por cuenta propia.
- Localizar las pruebas en tests/differences_solver y otras ubicaciones reales, así como los patrones aprobados de registro, importación y exportación de estrategias. Identificar las interfaces de DifferencesSolver, FullDifferencesSolver y MultiDifferencesSolver; no dar por supuesta su equivalencia ni compatibilidad.
- No confundir SolverEstrategia con el contrato de TripsSolver. Excluir estrategias de TripsSolver de este inventario.

Presentar una tabla breve de las estrategias de producción existentes, con una fila por clase y modos de objetivo claramente diferenciados:

| Clase | Restricciones particulares | Función objetivo y modos | Usa Ta | Usa Tf | Modelos compatibles | Referencia |
|---|---|---|---|---|---|---|

Indicar comportamiento con y sin operaciones anteriores cuando difiera, y qué ocurre si la trayectoria necesaria es None. Referenciar archivo y líneas. Distinguir compatibilidad comprobada por tests disponibles de compatibilidad que solo se infiere o está pendiente. No presentar documentación antigua como prueba de ejecución actual.

Si una estrategia existente ya satisface la definición solicitada, señalarlo y preguntar si basta reutilizarla; no duplicarla. Si el usuario solo pide inventario, terminar aquí sin cambios.

## 2. Recoger la definición de la nueva estrategia

Tras mostrar el inventario, solicitar únicamente decisiones que falten. No pedir al usuario nombres de variables o detalles técnicos que puedan obtenerse del repositorio. Admitir una descripción informal o ecuaciones.

Acordar:

- Nombre descriptivo de clase, finalidad y modelos objetivo (DifferencesSolver como punto de partida si no se ha indicado otro; confirmar explícitamente).
- Restricciones adicionales sobre EQ, BN, PL, operaciones u otras variables reales del modelo, incluyendo su signo, sentido, unidad, índices y si aplican a acierto, fallo, ambos, nodos terminales o raíz.
- Función objetivo: maximización o minimización, variables, instantes, pesos exactos, agregación y tratamiento de varios objetivos. Si existen varios modos seleccionables, acordar un enum con los modos y sus nombres; no inventar pesos, prioridades, normalizaciones, penalizaciones ni desempates. Reutilizar enum existente solo si su contrato coincide.
- Trayectorias de acierto y fallo: cuáles utiliza, si son opcionales u obligatorias y comportamiento exacto si cualquiera es None. No imponer restricciones a la trayectoria que la estrategia ignora. Una trayectoria con ceros es una trayectoria explícita, no una ausencia.
- Si se usa una trayectoria, comprobar None antes de acceder a ella. Acordar si omitir sus restricciones o rechazar la entrada con un error claro cuando falta; nunca sustituirla silenciosamente por ceros. Validar longitud, indexación y tipo según contrato real.
- Comportamiento con y sin operaciones anteriores: qué restricciones particulares cambian, si las hay. Mantener el estado recibido y el efecto de las operaciones previas en las ecuaciones base. No inventar posiciones, modificar precios ni alterar balances.
- Cualquier requisito de compatibilidad, límites o casos especiales que el usuario indique.

No asumir que todas las estrategias maximizan EQa ni que las dos trayectorias deben estar presentes. Consultar decisiones parciales si hay contradicciones o ambigüedad.

## 3. Formalizar y obtener aprobación

Presentar una ficha de diseño verificable antes de modificar archivos:

1. Clase propuesta, modelos compatibles previstos, ubicación y firma conforme al código real.
2. Notación: horizonte N, índices reales del solver, EQ de acierto y fallo, Ta y Tf, magnitudes necesarias y sus unidades. Diferenciar el árbol de precios de las trayectorias de límites de equity; no confundir nodos de fallo con una cadena de fallos consecutivos.
3. Restricciones adicionales enumeradas (R01, R02, ...) con expresión matemática, dominio de índices, condiciones de aplicación y tratamiento de None. Aclarar explícitamente si k=1 o k=0 quedan excluidos. Resumir qué restricciones provienen del modelo base y permanecen intactas.
4. Objetivo u objetivos enumerados (O01, O02, ...), expresión, sentido, pesos y modo de selección; especificar cómo se devuelve al solver conforme al contrato aplicar.
5. Casos con y sin operaciones previas; compatibilidad o diferencias de las interfaces de cada modelo objetivo.
6. Plan concreto: archivos que se crearán o modificarán, pruebas nuevas y regresiones, documentación, riesgos y criterios de aceptación.

Usar Ta/Tf como límites inferiores únicamente cuando así lo defina el propietario y corresponda al contrato. La estrategia decide si y cómo aplica esos límites. No añadir por defecto positividad, monotonía, relación EQa>=EQf, suelo final, ni restricciones copiadas de otra estrategia.

Detenerse después de presentar la ficha y pedir aprobación explícita. Si hay una discrepancia de interfaces, faltan variables necesarias o la formulación requiere cambiar los modelos, explicar el impedimento y solicitar una decisión antes de continuar. No implementar una variante no aprobada.

## 4. Implementar la clase aprobada

Realizar cambios mínimos, siguiendo la organización y las convenciones del repositorio.

- Crear una nueva clase derivada de SolverEstrategia; respetar ABC, firmas, tipos, escenario_trayectoria o propiedades equivalentes, registro público, constructor y contrato de retorno de aplicar.
- Reutilizar las variables y métodos de construcción del modelo, sin duplicar la matemática de los solvers. Añadir solo las restricciones y la función objetivo aprobadas. Mantener la formulación compatible con programación lineal/MILP y las capacidades del backend real.
- Si se permite seleccionar modos de objetivo, comprobar que cada modo válido produce exactamente el objetivo correspondiente. Rechazar modos inválidos según las convenciones existentes; no elegir uno por defecto sin aprobación.
- Respetar None, indexación, precisión y unidades de ambas trayectorias. No mutar listas recibidas ni datos de operaciones previas. Mantener llamadas independientes; no retener expresiones o variables asociadas a un modelo anterior.
- Si una estrategia requiere trayectorias de acierto o fallo, usar sus valores recibidos; no calcular una trayectoria sustitutiva dentro de la estrategia. Los generadores SuccessTrajectory y FailureTrajectory son responsabilidad del llamador.
- No cambiar otras estrategias, solvers, common, generadores, ForexDrawing, controlador, experimentos o backtest salvo autorización específica obtenida mediante un plan separado. No crear un nuevo motor matemático, introducir dependencias innecesarias ni relajar restricciones para conseguir una solución.

## 5. Validar técnicamente

Añadir tests deterministas en la ubicación real de pruebas de estrategias DifferencesSolver, preferentemente dentro de tests/differences_solver. Reutilizar fixtures, constructores y framework existentes. Evitar duplicar casos ya cubiertos; ampliar solo lo necesario.

Vincular al menos una prueba a cada requisito R y O de la ficha aprobada. Seleccionar casos relevantes:

- Contrato de la clase, importación, constructor y modos de objetivo.
- Horizonte mínimo y varios instantes, con casos capaces de detectar errores de índice, signo o límites excluidos.
- Trayectorias presentes, ausentes (None) y ceros explícitos. Probar ambas trayectorias, incluidas las ignoradas, y validaciones acordadas. Una trayectoria ignorada no debe cambiar la formulación ni el resultado objetivo del mismo problema.
- Restricciones específicas evaluadas independientemente sobre una solución válida. Incluir casos que permitan detectar una restricción omitida o aplicada a la rama equivocada; no limitarse a comprobar que un caso fácil es factible.
- Valor del objetivo recalculado independientemente a partir de las variables de solución y los pesos aprobados. Usar problemas pequeños con óptimo conocido cuando sea viable, además de casos que distingan los modos de objetivo.
- Casos con y sin operaciones anteriores, incluyendo operaciones previas representativas admitidas por el contrato.
- Factibilidad e infactibilidad cuando corresponda a la formulación. No tratar una infactibilidad esperada como error ni alterar datos para ocultarla.
- Llamadas independientes y ausencia de mutaciones o restricciones acumuladas.
- Cada modelo cuya compatibilidad se haya acordado. Para comparar DifferencesSolver con FullDifferencesSolver bajo idénticas entradas y estrategia, comprobar el objetivo y las magnitudes comunes según las tolerancias del proyecto; distinguir óptimos alternativos de discrepancias reales. No exigir igualdad de variables exclusivas. MultiDifferencesSolver requiere validar su propio contrato y no presumir equivalencia si no está acordada.

Usar los estados reales del solver y tolerancias existentes; no leer valores de una solución inexistente. No afirmar optimalidad únicamente por factibilidad. No validar solo por P&L positivo ni inferir rentabilidad, generalización o seguridad de una estrategia a partir de estos tests.

Ejecutar las pruebas nuevas y las regresiones relevantes existentes; si el entorno lo permite, ejecutar la suite habitual del proyecto. Registrar comandos, resultados reales, fallos y pruebas no ejecutadas. Corregir únicamente dentro del alcance autorizado; si aparece un defecto externo, informar y solicitar autorización. Revisar el diff final.

## 6. Documentar la estrategia

Crear un documento de estrategia en docs/ con nombre acorde a los docs existentes, por ejemplo docs/estrategia_<nombre>.md. Actualizar el inventario o sección correspondiente de docs/differences_solver_models.md y enlaces pertinentes si existen, sin reescribir documentación de modelos ajenos.

El documento individual debe contener:

- Nombre y finalidad, clase base, archivo e interfaz públicos e imports reales.
- Modelos compatibles y límites de compatibilidad.
- Ecuaciones y requisitos R/O acordados, dominio de índices, unidades, condiciones y distinción entre restricciones base y particulares.
- Función objetivo, modos del enum si existen, pesos y significado.
- Uso o no de cada trayectoria Ta/Tf; comportamiento con None y cero explícito.
- Diferencias con y sin operaciones anteriores, si las hay.
- Ejemplos reproducibles de construcción e invocación usando la API real, con los datos necesarios y sin inventar resultados. Mostrar generadores de trayectorias únicamente si son pertinentes.
- Tests: archivo, casos, requisitos cubiertos, comandos, resultados obtenidos y limitaciones.
- Supuestos, posibles estados de infactibilidad y decisiones pendientes.

No duplicar documentación base si basta un enlace relativo. No escribir resultados de pruebas que no se hayan ejecutado.

## 7. Cierre y límites de esta skill

Entregar un resumen de la estrategia creada, restricciones y objetivo finales, archivos modificados, pruebas ejecutadas con resultados, documentación y modelos validados. Indicar limitaciones y cualquier diferencia respecto al diseño aprobado.

Distinguir validación técnica (esta skill) de evaluación experimental de comportamiento. No generar campañas de experimentos, gráficos ni informes Word; eso pertenece a evaluate-differences-strategy cuando esté disponible. No ejecutar backtest. No iniciar operaciones financieras reales. No hacer commit ni push sin autorización expresa.

Ejemplo de uso interactivo: «Utiliza create-differences-strategy. Quiero maximizar la suma ponderada del EQ de acierto, respetando la trayectoria de fallo. Muéstrame primero las estrategias existentes». Presentar inventario, aclarar los pesos y restricciones aún no definidos, formalizar y esperar aprobación; no crear código en la primera respuesta.
