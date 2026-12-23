# SPEC-006C — Experimento: maximizar equity de acierto con trayectoria de fallo

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.6 |
| Fecha | 2026-12-20 |
| Alcance | Primer experimento de la estrategia ya implementada; tres objetivos, ejecución pareada, informes ForexDrawing y procedimiento reutilizable |
| Dependencias | SPEC-006A y SPEC-006B; estrategia y equivalencia ya implementadas y validadas según el propietario; confirmar sus contratos locales; SPEC-007A (ForexDrawing) implementada y validada antes de regenerar los informes |
| Entregables | Un único script experiments/001-diferences_solver/experimentos_max_equity_trayectoria_fallo.py; un único informe.docx consolidado por ejecución |
| Estado | Revisión de infraestructura de experimentos ya existente; pendiente de plan y aprobación |

## 1. Objetivo

Esta versión 0.6 sustituye a la 0.5. Por decisión del propietario, se elimina la generación tanto del informe Markdown como de resultados.json: el único archivo persistente de resultados de una ejecución correcta será un Word consolidado y autosuficiente. El propietario ya ha ejecutado la primera versión del experimento y solicita corregir el dibujo mediante SPEC-007A, conservar gráficos exclusivamente en el Word y eliminar los PNG temporales tras una generación validada. Mantener el único script, los experimentos numerados y descritos, un único Word editable consolidado con espacios de comentarios por ejecución. No reimplementar la estrategia ni los solvers. Preservar el catálogo y parámetros efectivos actuales, incluidos experimentos agregados posteriormente; la tabla de la sección 3 es referencia inicial, no una lista a reinstaurar si el catálogo evolucionó. Respetar la carpeta existente experiments/001-diferences_solver.

Ejecutar pruebas/experimentos reproducibles de la primera estrategia en sus tres modos de objetivo (FINAL, SUMA, SUMA_PONDERADA), sobre el árbol de aciertos/fallos y bajo distintos estados iniciales. Usar la clase y enum ya implementados, con sus nombres y firmas efectivos; no duplicarlos ni renombrarlos. Cada combinación escenario × modo se ejecuta en DifferencesSolver y FullDifferencesSolver, con idénticos datos y estado inicial independiente. Cada prueba con solución debe incluir sus gráficos reales de ForexDrawing para ambos modelos exclusivamente en el Word; si no existe solución, registrar motivo sin inventar gráfico.

Separar pruebas automatizadas (criterios de corrección, tests/differences_solver) de experimentos (casos, ejecuciones, gráficos, resultados e informe). Los tests no generan archivos persistentes por defecto. Los experimentos reutilizan utilidades existentes sin duplicar la matemática de aserciones. Definir los escenarios de esta batería dentro del único script y no introducir nuevos módulos auxiliares. Mantener imports correctos y sin dependencia de src hacia tests o experiments.

## 2. Inspección y alcance

- Leer AGENTS.md, docs de los modelos, la estrategia y las dos specs previas. Consultar los docs actualizados y los tests ya implementados, confirmar ejecutabilidad de las dos variantes y criterios de equivalencia. No repetir la auditoría completa ni modificar los modelos o la estrategia; si surge una discrepancia real, registrarla y detener el cambio correspondiente hasta nueva aprobación.
- Inspeccionar BackTest.ejecutar y ControladorMPC.ejecutar para documentar la secuencia real de preparación: historial/precios actuales, generación de precios de acierto y fallo, generación de trayectorias, AdaptadorLP y BN, creación/llamada a solver y aplicación de decisiones raíz. En la referencia remota BackTest delegaba en el controlador; no confundirlo con una invocación directa del solver.
- La primera batería prueba problemas congelados de optimización, no un backtest histórico ni el rendimiento de una estrategia de trading. Reutilizar la lógica real de preparación y adaptadores cuando sea posible. No ejecutar órdenes ni aplicar decisiones de uno de los modelos al estado de entrada del otro. Las pruebas de secuencia de ciclos MPC, si se necesitan, deben ser una ampliación aprobada con estados de mercado independientes.
- Inspeccionar el script de experimentos y su salida actual. Reutilizar ForexDrawing actualizado por SPEC-007A, con las dos filas de comparaciones, sin cajas grises, preservando árbol y posiciones. No copiar ni modificar el renderer desde el runner.
- Contrato de trayectorias: el llamador puede especificar trayectoria_acierto y trayectoria_fallo como None. La estrategia decide si usa cada una y comprueba None antes de usarla. Preservar el valor original y estado de uso, sin inferir por el valor o nombre de clase. No convertir None a cero. Si el contrato admite elementos None, conservarlos también. Mostrar "-" para valores ausentes, 0.00 para cero explícito, y valores numéricos con indicación "ignorada" cuando no se utilicen. Si la estrategia exige una trayectoria ausente, registrar su error conforme a su contrato, no fabricar una solución.
- En la estrategia actual, si no se proporciona trayectoria de acierto, especificarla como None y representarla como ausente, no como una trayectoria de ceros ignorada. Conservar valores explícitamente especificados en escenarios que sí los tengan; si el catálogo actual usa ceros como relleno artificial, proponer el cambio de esos rellenos a None y comprobar que la formulación y resultados no cambian. Ante discrepancias, informar y solicitar decisión. No cambiar parámetros económicos ni el código de las estrategias o modelos sin autorización.
- Presentar plan acotado, archivos, oráculos, datos exactos de escenarios, tolerancias y protocolo de salida. Esperar aprobación antes de modificar código, tests, dibujo, configuración o generar ejecuciones persistentes.

## 3. Escenarios iniciales propuestos

Usar horizonte 5 para los experimentos 01…08 salvo ajuste aprobado; fijar precio bid inicial, ask/spread estricto, incremento, lotes máximos, paso real del modelo, trayectorias y BN en la configuración. Los movimientos se refieren al camino de acierto. Generar los fallos por el mecanismo existente de simetría cuando corresponda; contrastar cotizaciones y no anticipatividad. No inventar una convención de spread nueva.

Cada configuración es un experimento con número entero estable, identificador EXP-01…EXP-12, título y descripción explícita de qué se pretende verificar (no solo el nombre del patrón). Conservar los números al filtrar o reejecutar. Tabla inicial:

| Nº / ID | Descripción y propósito | Camino de acierto | Estado inicial |
|---|---|---|---|
| 01 / EXP-01 | Tendencia alcista: estudiar la respuesta y el suelo de fallo ante cinco subidas | Sube, sube, sube, sube, sube | Sin posiciones, BN=0 |
| 02 / EXP-02 | Tendencia bajista: estudiar la respuesta y el suelo de fallo ante cinco bajadas | Baja, baja, baja, baja, baja | Sin posiciones, BN=0 |
| 03 / EXP-03 | Alternancia alcista inicial: evaluar decisiones ante cambios de dirección | Sube, baja, sube, baja, sube | Sin posiciones, BN=0 |
| 04 / EXP-04 | Alternancia bajista inicial: evaluar el patrón inverso | Baja, sube, baja, sube, baja | Sin posiciones, BN=0 |
| 05 / EXP-05 | Camino mixto de referencia: analizar aperturas y cierres ante una trayectoria no monótona | Sube, sube, baja, sube, baja | Sin posiciones, BN=0 |
| 06 / EXP-06 | Compra previa: analizar el efecto de una posición compradora sobre el mismo camino mixto | Sube, sube, baja, sube, baja | BUY anterior |
| 07 / EXP-07 | Venta previa: analizar el efecto de una posición vendedora sobre el mismo camino mixto | Sube, sube, baja, sube, baja | SELL anterior |
| 08 / EXP-08 | Historial mixto: comprobar la contabilidad y las decisiones con posiciones y cierres anteriores | Sube, sube, baja, sube, baja | BUY y SELL anteriores, al menos un cierre previo y BN histórico |
| 09 / EXP-09 | Suelo restrictivo factible: verificar una trayectoria de fallo exigente y activa sin posiciones previas | Definir en auditoría | Sin posiciones |
| 10 / EXP-10 | Suelo restrictivo factible con operaciones anteriores: comprobar el efecto del estado previo | Definir en auditoría | Con posiciones |
| 11 / EXP-11 | Suelo infactible: comprobar que se detecta correctamente la imposibilidad de satisfacerlo | Definir en auditoría | Sin posiciones |
| 12 / EXP-12 | Suelo infactible con operaciones anteriores: comprobar el tratamiento del estado de infactibilidad | Definir en auditoría | Con posiciones |

Cada experimento tiene tres subcasos fijos: NN.1 FINAL, NN.2 SUMA, NN.3 SUMA_PONDERADA; cada subcaso resuelve con los dos modelos. Usar esta numeración en el registro del script, consola, nombres de gráficos temporales y el informe Word. Un experimento nuevo recibe el siguiente número libre, sin renumerar anteriores.

Los valores de trayectoria, lotes, cotizaciones y datos previos se proponen durante la auditoría y se acuerdan antes de ejecutar. Acreditar factibilidad/infactibilidad de los casos diseñados mediante razonamiento/oráculo independiente, no por desear un resultado. Añadir si procede un caso reducido N=1 y otro N>1 que permitan verificar los objetivos y restricciones específicas, según SPEC-006B; reutilizar los tests unitarios que ya cubran estos casos.

Plan inicial: 12 experimentos EXP-01…EXP-12 × 3 modos = 36 casos pareados (72 invocaciones), más los casos unitarios o de regresión adicionales autorizados. No contar combinaciones omitidas como ejecutadas; si un caso queda bloqueado, registrar el motivo.

## 4. Requisitos de ejecución

| ID | Requisito | Criterio verificable |
|---|---|---|
| EXP-01 | Configuración reusable | Escenarios identificados, datos y modos explícitos, estrategia parametrizable y registro reproducible de Decimal sin pérdida de precisión en el Word. |
| EXP-02 | Ejecución pareada | Misma configuración y estado independiente, un resultado por modelo, estado y error registrados incluso cuando no hay solución. |
| EXP-03 | Validación | Contrastar restricciones fallo, objetivo según modo, contabilidad, lotes/posiciones y equivalencia común según SPEC-006A/B. Clasificar óptimos alternativos sin ocultar discrepancias. |
| EXP-04 | Gráfico obligatorio | Para cada solución disponible generar e incrustar figura ForexDrawing de ese modelo en el Word, con título de caso/estrategia/modo/modelo; usar PNG temporal o memoria; no simular ni ocultar diferencias. |
| EXP-05 | Trayectoria correcta | Mostrar EQa/Ta y EQf/Tf según SPEC-007A. Preservar None, cero explícito y valor ignorado; representar "-" para ausencia en el Word. Etiquetas/unidades, nodos y cierres coherentes. EQC de Full se presenta en tabla o detalle adicional, sin falsear el formato de referencia. |
| EXP-06 | Informes | Generar automáticamente un único informe.docx consolidado por ejecución, con alcance, numeración, descripción, datos, resultados, veredictos, gráficos incrustados y espacio editable de comentarios. No generar informe.md, resultados.json ni otro archivo persistente de resultados. |
| EXP-07 | Reproducibilidad | Registrar commit/diff relevante, versión Python/OR-Tools/SCIP, datos/semilla, archivos, tiempo de ejecución, tolerancias, comandos y estado. |
| EXP-08 | Robustez del runner | Procesar casos independientes ante errores, emitir veredicto no exitoso/exit code adecuado según protocolo aprobado; no perder evidencias, no sobrescribir runs anteriores. |
| EXP-09 | Regresión | Tests sin ventanas ni escritura persistente por defecto; comprobación de salida del Word, PNG temporales legibles antes de incrustar, apertura válida y relaciones internas de imágenes del DOCX, ausencia de informe.md y resultados.json en la nueva ejecución, limpieza tras éxito y coherencia del Word con los datos de ejecución en memoria. |
| EXP-10 | Reutilización | El punto de entrada del experimento permite seleccionar escenarios y objetivos, separa configuración de ejecución, validación, dibujo e informe; organizar esas responsabilidades en funciones internas del único script; no crear módulos auxiliares nuevos. Documentar el contrato para futura skill. |
| EXP-11 | Limpieza | Borrar solo PNG temporales propios de la ejecución una vez guardado y verificado el Word; conservar evidencias necesarias si falla la generación; no tocar ejecuciones anteriores. |

## 5. Formato de gráficos e informe Word

Usar backend no interactivo cuando sea compatible, mostrar=False y guardar_en=...; cerrar cada figura después de guardarla. Figura por modelo y caso, conservando el estilo de ForexDrawing: árbol de aciertos/fallos, BN/PL/EQ de raíz y nodos, trayectoria relevante, panel de posiciones y cierres (color/etiquetas, lotes, instantes). Comprobar que etiquetas no se solapan gravemente y que unidades y datos coinciden con la solución. Renderizar en tamaño y resolución legibles. Si la estrategia no utiliza trayectoria en futuras ejecuciones, explicitarlo; no marcar como violación un piso que no existe.

En el Word, mostrar las figuras de ambos modelos una junto a otra si son legibles o consecutivas; figuras completas individuales incrustadas en el documento. Usar mismas escalas para facilitar comparación cuando proceda. Una figura de diferencias adicional es opcional, no reemplaza las dos figuras.

Estructura del único informe.docx de la batería completa ejecutada (no un documento por experimento):

1. Objetivo, alcance y versión.
2. Estrategia, tres objetivos y criterio de fallo; configuración común, tolerancias.
3. Índice/tabla resumen de experimentos numerados, título, descripción breve y estado por modo: pass, fail, bloqueo, infactibilidad esperada/inesperada, óptimo alternativo, no ejecutado.
4. Una sección por experimento, con encabezado «Experimento NN — Título», descripción del propósito, datos de entrada (precios, trayectorias, posiciones previas, BN), comportamiento esperado y criterio de comprobación.
5. Dentro de cada sección, subapartados NN.1 FINAL, NN.2 SUMA y NN.3 SUMA_PONDERADA, con objetivo esperado/obtenido, status, EQ/PL/BN por nodo, con datos completos en el propio documento o sus anexos, EQC de Full según contrato, operaciones, discrepancias y veredicto. Incluir dos gráficos reales de ForexDrawing, uno por modelo con solución, con sus leyendas; si no hay solución, explicar el motivo. Los gráficos deben ser suficientemente grandes y legibles; preferir uno por fila/página frente a reducir su tamaño en exceso.
6. Tras cada subcaso y al final de cada experimento, apartado «Comentarios del usuario» vacío y editable, con espacio para anotaciones y valoración personal. No rellenarlo con conclusiones inventadas. Distinguir de las conclusiones automáticas.
7. Cobertura, fallos y conclusiones técnicas; archivos y comando de reproducción. Último apartado de observaciones generales del usuario.

### Word editable

- Generar un .docx real, no HTML renombrado ni PDF, con texto y tablas nativos editables, encabezados, pies de figura con número de experimento, subcaso y modelo, e imágenes PNG incrustadas (no enlaces a archivos externos).
- Usar estilos de títulos de Word para facilitar navegación y comentarios. Introducir saltos de página entre experimentos cuando mejoren la legibilidad; evitar tablas o imágenes recortadas. El documento debe poder abrirse y comentarse sin Codex ni el repositorio.
- El Word se genera a partir de resultados estructurados en memoria, sin recalcular el solver para elaborar el informe. Debe contener todos los datos de entrada efectivos, precisión numérica, configuración, versiones, tolerancias, estados, magnitudes, decisiones, resultados y verificaciones necesarios para interpretar y reproducir los experimentos, mediante tablas y anexos dentro del mismo documento. No remitir a archivos de evidencia que no se generan. Eliminar la generación de nuevos informes Markdown y JSON; no borrar ni modificar informes anteriores ni documentación del repositorio.
- Inspeccionar dependencias; si python-docx u otra herramienta compatible ya está disponible, aprovecharla; de no estarlo, solicitar autorización para añadirla antes de instalar. Documentar la dependencia y comando. No degradar silenciosamente el requisito Word.
- Validar que el DOCX abre, que contiene las secciones y gráficos esperados y que las tablas y notas son editables. Revisar visualmente al menos una sección representativa de cada tipo de caso y comprobar el conjunto de páginas cuando haya medios de renderizado. Registrar límites de verificación.
- Una nueva ejecución nunca debe sobrescribir el Word previo ni los comentarios añadidos manualmente. El informe no constituye prueba de rentabilidad.

### Gestión de imágenes y limpieza segura

- Renderizar cada gráfico usando ForexDrawing; preferir memoria si la interfaz lo permite o generar PNG en un directorio temporal exclusivo de la ejecución. Cerrar las figuras después de guardarlas. No crear un directorio de gráficos persistente en ejecuciones correctas.
- Incrustar cada imagen en el DOCX, no vincular archivos externos. Registrar en el propio Word el identificador de figura, modelo, estado de generación y número de gráficos esperados/insertados; conservar valores numéricos en el documento, no rutas a PNG borrados. Mantener el registro técnico en memoria durante la ejecución.
- Guardar Word; verificar que puede abrirse y que su cobertura y resultados coinciden con los datos de ejecución en memoria, subapartados y pies de figura por cada modelo con solución, y que las imágenes están realmente embebidas (relaciones internas y contenido multimedia del DOCX, no solo número de ficheros diferentes porque puede haber deduplicación). Confirmar que no se genera informe.md ni resultados.json, ni otros archivos persistentes en una ejecución correcta, y que no hay vínculos externos de imagen en DOCX.
- Solo tras superar esas comprobaciones eliminar PNG y directorio temporal exclusivo del run (si está vacío). Si el Word falla o queda incompleto, o falla su validación, conservar los PNG de esa ejecución en ubicación de diagnóstico e informar error, no borrar evidencias necesarias y no declarar generación correcta. Si falla la limpieza, informar explícitamente.
- No eliminar imágenes en otras carpetas, ejecuciones anteriores, archivos del usuario ni informes previos. No sobrescribir Word con comentarios. Probar éxito, fallo simulado de creación/validación y preservación de archivos ajenos/anteriores.
- Controlar tamaño del DOCX con resolución y compresión razonables que preserven la legibilidad; no reducir calidad hasta hacer ilegibles las magnitudes. No crear un PDF, HTML ni otro informe adicional.

## 6. Organización: un solo fichero Python

Carpeta base indicada por el propietario: experiments/001-diferences_solver/. No crear experiments/differences_strategies/ ni renombrar la carpeta existente. Todos los experimentos de esta estrategia se implementan en un único fichero, directamente en la carpeta indicada:

```text
experiments/
  001-diferences_solver/
    experimentos_max_equity_trayectoria_fallo.py
    resultados/
      max_equity_trayectoria_fallo/
        <id_ejecucion>/
          informe.docx
```

- El único archivo fuente existente debe seguir conteniendo catálogo numerado de experimentos (número, título, descripción, datos, expectativa), funciones de construcción, resolución pareada, validación, dibujo, informe Word y main. No crear escenarios.py, ejecutar.py separado, un script por experimento, un módulo independiente de reportes ni README adicional. Aprovechar las clases y verificadores existentes, sin copiar las ecuaciones del solver ni la secuencia de BackTest.
- El catálogo puede ser una lista o estructura de datos definida al inicio del script; cada experimento debe poder identificarse y editarse con facilidad. Documentar el uso en una docstring inicial y en --help.
- El único archivo persistente de resultados de una ejecución correcta será informe.docx, generado por el script. Consolidar en él toda la configuración efectiva, metadatos y resultados numéricos de los casos; usar estructuras en memoria y no generar JSON, Markdown, CSV, logs u otros archivos de salida adicionales. No mantener PNG de salida cuando la generación y validación fueron exitosas.
- Interfaz CLI propuesta: sin argumentos ejecuta la batería completa; opciones --experimentos 01 06 y --objetivos FINAL SUMA para seleccionar sin renumerar. Seleccionar ambos modelos obligatoriamente para cada caso comparativo. Si se permite ejecutar solo uno para diagnóstico, el informe no lo considera una comparación superada.
- Comando propuesto desde la raíz (confirmar imports y entorno real antes del plan):

```bash
python experiments/001-diferences_solver/experimentos_max_equity_trayectoria_fallo.py
python experiments/001-diferences_solver/experimentos_max_equity_trayectoria_fallo.py --experimentos 01 06 --objetivos FINAL
```

- Crear un directorio de resultados diferente por ejecución, con identificador único. No sobrescribir ejecuciones anteriores. Ejecutar sin intervención de Codex, sin ventanas gráficas y con código de salida documentado.
- No duplicar el informe entero en docs/. Los resultados permanecen en resultados/ y los gráficos únicamente incrustados en el Word. Acordar qué resultados compactos de referencia se versionan; no modificar .gitignore ni hacer commit/push sin aprobación.
- Confirmar la estructura local, convenciones de imports y disponibilidad de dependencias antes de implementar. Mantener el requisito de un solo fichero fuente de experimentos; cualquier excepción requeriría aprobación del propietario. Las pruebas automatizadas de regresión existentes conservan su ubicación.

## 7. Skill futura

Una vez que la primera batería y los informes funcionen, documentar la interfaz estable del runner, definición de escenarios, criterios de validación, selección de estrategias y modos, manejo de fallos y ubicación de salida, numeración y formato del informe Word. Proponer entonces una skill local Codex en .agents/skills/differences-experiments/SKILL.md. La skill deberá invocar el script existente o el runner común que resulte necesario, no reimplementar modelos, crear estrategias ni modificar código de forma implícita. Debe permitir seleccionar estrategia, modos, escenarios y run; conservar trazabilidad y generar informe. Validar su procedimiento con una ejecución reproducible después de autorización independiente. No crear la skill hasta que el procedimiento esté estabilizado y aprobado.

## 8. Cierre y límites

No realizar operaciones reales ni conectar cuentas. No modificar los modelos, la estrategia ya implementada, Market, predictor o BackTest. Si el dibujo no es compatible, resolver mediante SPEC-007A antes de continuar; no duplicar el renderer. No instalar dependencias, cambiar configuración ni tocar otros paquetes sin autorización. No hacer commits ni push. La tarea concluye cuando se genera un único informe Word consolidado y reproducible de la batería, con todos los experimentos numerados y descritos, gráficos reales incrustados exclusivamente en Word y campos editables de comentarios, se conservan los resultados numéricos y se eliminan PNG temporales tras verificar el Word, se documenta el estado de cada requisito y se han registrado las pruebas no exitosas. La creación del informe no acredita por sí sola la corrección del modelo; deben cumplirse las comprobaciones especificadas.
