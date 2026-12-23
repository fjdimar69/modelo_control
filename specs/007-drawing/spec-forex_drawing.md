# SPEC-007A — ForexDrawing: comparaciones de equity y trayectorias

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-20 |
| Ubicación | specs/007-drawing/spec-forex_drawing.md |
| Dependencias | AGENTS.md; documentación de DifferencesSolver, FullDifferencesSolver, SolverEstrategia; SPEC-006A/B/C |
| Alcance | Modificación de la representación gráfica, no de la optimización |
| Entregable | ForexDrawing actualizado, pruebas y documentación del contrato visual en docs/drawing.md o documento existente equivalente |
| Estado | Pendiente de auditoría y aprobación de implementación |

## 1. Objetivo

Mejorar el gráfico generado por ForexDrawing (referencia: gráfico del experimento 03.1 FINAL) para mostrar las dos trayectorias de forma explícita, sin las cajas grises actuales, y preservar el árbol de precios, magnitudes, líneas de equity y panel de posiciones y cierres. Debe funcionar para ambas variantes de DifferencesSolver y para estrategias que utilizan ambas trayectorias, una o ninguna.

## 2. Contrato de trayectorias definido por el propietario

- El llamador puede proporcionar trayectoria_acierto y trayectoria_fallo independientemente, incluida la ausencia expresada como None.
- El modelo transmite los datos respetando su significado. No sustituir None por ceros ni descartar trayectorias recibidas por el mero hecho de que no se utilicen.
- La estrategia derivada de SolverEstrategia decide si utiliza cada trayectoria; si decide utilizarla, comprueba previamente si es None. El comportamiento ante ausencia (error explícito cuando sea imprescindible, omisión cuando sea opcional) depende del contrato concreto de esa estrategia.
- No confundir None con un cero numérico explícito, ni con una trayectoria especificada pero ignorada. Si el contrato existente admite elementos None dentro de una secuencia, preservar también su significado por instante; no extender su semántica matemática o las validaciones por cuenta propia.
- ForexDrawing es consumidor de los datos y de la decisión efectiva de la estrategia. No decide qué restricciones se aplican, no deduce uso por el valor, por el nombre de la clase ni por el color. Inspeccionar cómo obtener la información del contrato real; si falta metadato de uso, proponer su transporte mínimo y retrocompatible al dibujo (por ejemplo, parámetros opcionales o metadatos existentes en el resultado). Nunca representar una restricción como activa sin evidencia.
- Revisar en modo lectura todas las clases derivadas de SolverEstrategia y los modelos que las invocan para identificar gestión de None, uso de trayectorias e índices. Si existen defectos matemáticos o de API, documentarlos y solicitar aprobación de una corrección separada. No modificar estrategias ni solvers dentro de esta spec sin aprobación expresa.

## 3. Requisitos gráficos

1. Eliminar las cajas grises (histograma de trayectoria) y sus entradas de leyenda obsoletas. Conservar cotizaciones, bifurcaciones azul/rojo, etiquetas BN/PL/EQ, series de equity de acierto y fallo, escala y panel de posiciones/cierres. No rediseñar los colores de las series ni falsificar valores.
2. En la zona de comparaciones de equity, reservar dos filas horizontales distintas, alineadas con los instantes k=1..N según contrato real: fila superior de acierto, fila inferior inmediatamente debajo de fallo. Mantener separación suficiente de las curvas y del siguiente panel para evitar solapamientos, incluyendo horizontes mayores y etiquetas largas. No añadir una comparación en raíz si no hay valor/restricción allí.
3. En cada instante mostrar EQa frente a Ta y EQf frente a Tf, usando datos de ese nodo, sin cruzar ramas.
4. Si el contrato de la estrategia usa la trayectoria como suelo, utilizar el comparador correcto (>= si se satisface, < si no), con tolerancia numérica aprobada; no confundir una desigualdad de otro tipo con un suelo. Para estrategias con otro criterio, representar el criterio real si se conoce, o mostrar valores sin afirmar cumplimiento. El estado se calcula con valores sin redondear y las tolerancias del modelo; si el redondeo pudiera hacer contradictorio el rótulo, aumentar precisión o indicar tolerancia.
5. Color semántico de las comparaciones: verde para restricción activa satisfecha, rojo para activa incumplida, gris neutro para ausente/ignorada/no evaluable. Diferenciar estos estados también mediante texto, no solo color.
6. Formato de ejemplo para suelos (valores ilustrativos):

| Estado | Fila acierto | Fila fallo |
|---|---|---|
| Ta ausente, Tf utilizada y satisfecha | EQa +7.60 · Ta - | EQf -11.20 >= Tf -12.00 |
| Ta cero utilizado y satisfecho | EQa +7.60 >= Ta 0.00 | según estado real |
| Ta cero especificado e ignorado | EQa +7.60 · Ta 0.00 (ignorada) | según estado real |
| Ta numérico utilizado e incumplido | EQa -7.60 < Ta 0.00 | según estado real |

Para None mostrar literalmente "-" en el lugar del valor, no 0 ni None, y añadir "sin trayectoria" cuando sea necesario para claridad. Ausente e ignorada son estados distintos. Una trayectoria especificada pero no usada conserva su valor; no hacer juicio de cumplimiento. Si una estrategia requiere una trayectoria ausente y falla antes de obtener solución, no simular un gráfico; informar la causa.

## 4. Auditoría previa y plan

Leer AGENTS.md, código real de ForexDrawing, sus invocadores (incluido BackTest y el script de experimentos), tests y docs. Revisar git status. Identificar dónde se dibujan las cajas, cómo se construyen las filas de equity, cómo se eligen trayectorias, contrato de tolerancias, y las firmas reales de draw y sus consumidores. Presentar cambios mínimos, cómo obtener el estado de uso, casos de prueba y compatibilidad. Esperar aprobación antes de editar. Después de aprobar: implementar, ejecutar pruebas y revisar diff.

## 5. Criterios de aceptación

| ID | Criterio |
|---|---|
| DR-01 | Desaparecen las cajas grises sin perder elementos restantes del gráfico de referencia. |
| DR-02 | Dos filas alineadas, acierto arriba y fallo abajo, sin cruces de datos ni solapamientos graves; todos los instantes definidos. |
| DR-03 | None se presenta como "-", cero como 0.00; ignorada con su valor, diferenciada visualmente y por texto. |
| DR-04 | Comparadores y estados correctos con tolerancia, casos de suelo negativo, cero, positivo, igualdad e incumplimiento; otros criterios no se interpretan erróneamente. |
| DR-05 | Estrategias que utilizan acierto, fallo, ambos o ninguno y casos con/sin posiciones anteriores. Usar fixtures reales o explícitamente sintéticos para probar rótulos de incumplimiento sin inventar resultados de solver. |
| DR-06 | Ambos solvers y consumidores existentes de ForexDrawing mantienen la compatibilidad; no se modifican las ecuaciones, objetivos ni resultados. |
| DR-07 | Exportación no interactiva y legible, títulos, ramas y leyenda correctos. Revisar figuras representativas y horizonte mayor, con análisis de textos/artistas y revisión visual si es posible. |
| DR-08 | Auditoría del contrato None de todas las estrategias, señalando discrepancias y archivos/líneas, sin corregir lógica matemática por cuenta propia. |

Pruebas automatizadas en la organización existente de tests; usar directorios temporales, no persistir imágenes de prueba por defecto. Registrar comandos, resultados reales, limitaciones y cambios. Actualizar documentación del dibujo. No instalar dependencias, modificar estrategias, ajustar parámetros de experimentos, ejecutar operaciones reales ni hacer commit/push sin autorización.

La modificación del almacenamiento y de los informes corresponde exclusivamente a SPEC-006C v0.4; no duplicar dicha implementación aquí.
