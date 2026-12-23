# SPEC-006F — Experimentación gráfica de la estrategia 01 con seis trayectorias de fallo

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-21 |
| Ubicación | specs/006-differences-strategies/spec-experimentos-seis_trayectorias_fallo.md |
| Script propuesto | experiments/001-differences_solver/experimentos_seis_trayectorias_fallo.py |
| Dependencias | AGENTS.md; SPEC-006B; SPEC-006E implementada y validada; SPEC-007A; experimentos previos de selección de trayectoria |
| Entregable | Un único script independiente y un único Word gráfico por ejecución |
| Estado | Pendiente de auditoría, plan y aprobación |

## 1. Objetivo

Comparar visualmente seis trayectorias de fallo proporcionadas por el propietario con la estrategia existente de maximización de equity de acierto con trayectoria de fallo, después de incorporar la nueva restricción de SPEC-006E:

    EQf(k) >= Tf(k)    para k=1,...,5
    EQa(k) >= EQf(k)   para k=2,...,5

En k=1 no se impone relación entre EQa(1) y EQf(1) ni suelo adicional de signo sobre EQa(1). El objetivo del solver es exclusivamente SUMA_PONDERADA, con su formulación vigente. No cambiar las ecuaciones ni el código de la estrategia.

Este experimento es una matriz finita de comparaciones gráficas, no una búsqueda automática, clasificación o recomendación de trayectoria. No exigir EQf estrictamente positivo desde k=2: dos perfiles contienen ceros explícitos y se permiten soluciones iguales a esos suelos. No iniciar, diseñar, modificar ni ejecutar ningún backtest.

## 2. Justificación de Tf(1) = -1.12

Para una compra aislada de L lotes, abierta al ask inicial y valorada/cerrada al bid después de una caída del bid de 0.00100, con spread de entrada 0.00012, la diferencia adversa de precio es:

    delta_precio = -(0.00100 + 0.00012) = -0.00112

Con unidad de cotización 0.00001 (si coincide con la unidad de conversión real del proyecto):

    PL = (-0.00112 / 0.00001) * L = -112 * L

Por tanto:

| Lotes | PL en unidades de cotización de 0.00001 × lotes |
|---:|---:|
| 0.10 | -11.20 |
| 0.01 | -1.12 |

Esta es la motivación del suelo inicial -1.12 indicado por el propietario. Verificar los métodos de precio, spread y conversión utilizados realmente por common y el modelo, así como la etiqueta de unidades usada por ForexDrawing; no modificar la escala. En la convención EUR/USD habitual, 0.0001 es un pip y 0.00001 es un punto (una décima de pip); distinguir la nomenclatura propia del proyecto de la convencional. El signo negativo corresponde a pérdida.

La deducción se refiere a una posición nueva aislada en el escenario descrito. No afirmar que EQf(1) siempre sea -1.12, que el valor garantice factibilidad o que Tf fije el tamaño de posición. El equity incorpora estado previo, BN, otras operaciones, costes y demás restricciones según el modelo. Mantener todos esos parámetros conforme a los escenarios existentes. No cambiar lotes a 0.01 por el mero hecho de incluir estas trayectorias.

## 3. Configuración experimental fija

- Modelo: DifferencesSolver, exclusivamente.
- Estrategia: EstrategiaMaximizarEquityConTrayectoriaFallo, versión modificada por SPEC-006E.
- Objetivo: SUMA_PONDERADA exclusivamente (preservar pesos reales).
- Horizonte N=5 en todos los experimentos.
- trayectoria_acierto = None, preservando la ausencia.
- Trayectorias de fallo: exactamente las seis siguientes, con cinco valores explícitos cada una. Utilizar Decimal u otro tipo exacto compatible con el contrato real; no sustituir 0.0 por None.

| ID | Tf(1) | Tf(2) | Tf(3) | Tf(4) | Tf(5) | Descripción |
|---|---:|---:|---:|---:|---:|---|
| T01 | -2.0 | 0.0 | 1.0 | 2.0 | 3.0 | Suelo inicial -2.0 y recuperación creciente |
| T02 | -2.0 | 0.0 | 0.0 | 0.0 | 0.0 | Suelo inicial -2.0 y suelo posterior cero |
| T03 | -1.64 | 0.0 | 0.0 | 0.0 | 0.0 | Suelo inicial -1.64 y suelo posterior cero |
| T04 | -1.64 | 0.0 | 1.0 | 2.0 | 3.0 | Suelo inicial -1.64 y recuperación creciente |
| T05 | -1.12 | 0.0 | 0.0 | 0.0 | 0.0 | Suelo inicial correspondiente al ejemplo de 0.01 lotes y suelo posterior cero |
| T06 | -1.12 | 0.0 | 1.0 | 2.0 | 3.0 | Suelo inicial correspondiente al ejemplo de 0.01 lotes y recuperación creciente |

No añadir otras trayectorias, no ejecutar FINAL, SUMA, FullDifferencesSolver, MultiDifferencesSolver ni búsquedas automáticas de suelo.

## 4. Escenarios

Reutilizar exactamente los problemas de referencia de horizonte cinco del experimento anterior, con sus precios, spread, lotes máximos y mínimos, estado inicial, operaciones anteriores, BN y restantes parámetros, dejando Tf como única variable. Consultar el catálogo real, sin modificarlo ni importar un script que dispare ejecuciones por efectos laterales. Se proponen los ocho escenarios básicos (EXP-01…EXP-08) usados para selección: alcista, bajista, dos alternantes, mixto sin posiciones y los tres casos con estado previo (compra, venta e historial mixto). Confirmar sus identificadores y datos reales en auditoría. No reutilizar como escenario adicional una configuración cuya única diferencia era Tf ni incluir escenarios de horizonte distinto.

Plan previsto: 6 trayectorias x 8 escenarios = 48 resoluciones. Si el catálogo real no coincide, presentar la matriz definitiva antes de implementar. No crear escenarios adicionales ni alterar parámetros sin aprobación.

Orden del informe: primero escenario y luego trayectoria T01…T06, para comparar los gráficos consecutivamente bajo condiciones idénticas. Asignar ID estable E01-T01, E01-T02, etc., título de escenario y título de trayectoria. Conservar números al filtrar. Crear instancias independientes del solver y del problema para cada par; no aplicar decisiones de un caso a otro.

## 5. Script y flujo

Crear un único fichero Python:

    experiments/001-differences_solver/experimentos_seis_trayectorias_fallo.py

Confirmar grafía de la carpeta existente antes de crear archivos; no duplicar carpetas. Reutilizar clases, constructores de problemas, validadores, utilidades de Word y ForexDrawing ya disponibles, sin duplicar la matemática de los solvers. No modificar scripts previos. Si no existen utilidades reutilizables sin efectos laterales, mantener funciones necesarias en el único script nuevo.

- Catálogo interno de las seis trayectorias y escenarios, datos y descripciones.
- Ejecución por defecto de toda la matriz; CLI propuesta --escenarios 01 06 y --trayectorias T01 T05 para filtros, con --help.
- Verificar longitud cinco, precisión de parámetros, estado solver y consistencia de EQf(k)>=Tf(k), k=1..5, y EQa(k)>=EQf(k), k=2..5, con tolerancias del modelo. No verificar esa segunda relación en k=1. Validar estado de solución antes de dibujar.
- Distinguir óptimo, factible no óptimo, infactible, estado desconocido y error. No cambiar Tf para forzar factibilidad. No ocultar los casos sin solución.
- Mantener datos de resultados en memoria; registrar por consola recuento de casos, status, errores y ubicación del Word. No crear logs o archivos numéricos persistentes.
- No ejecutar backtest. El experimento evalúa problemas congelados sin aplicar decisiones al mercado.

Comando propuesto desde la raíz, tras aprobación e implementación:

    python experiments/001-differences_solver/experimentos_seis_trayectorias_fallo.py

## 6. Informe Word simplificado: solo gráficos identificados

Generar un único informe.docx por ejecución en:

    experiments/001-differences_solver/resultados/seis_trayectorias_fallo/<id_ejecucion>/informe.docx

El documento contiene exclusivamente los gráficos reales de ForexDrawing, agrupados por escenario y ordenados por trayectoria, con la identificación mínima imprescindible. No incluir resumen ejecutivo, tablas de resultados, clasificaciones, conclusiones, descripción matemática extensa, análisis de búsqueda automática ni secciones de comentarios artificiales. El propietario puede añadir sus comentarios directamente en el Word.

- Cada gráfico lleva el ID del experimento, nombre del escenario y trayectoria con los cinco valores de Tf (y la identificación SUMA_PONDERADA / DifferencesSolver en título o encabezado común). La descripción mínima debe permitir reconocer qué datos se comparan.
- Usar ForexDrawing vigente: árbol de precios, BN/PL/EQ, series de equity, dos líneas de comparación Ta/Tf (Ta ausente como "-", Tf con sus valores incluidos ceros), posiciones y cierres. Sin cajas grises. No modificar ForexDrawing. No inventar gráficos o resultados.
- Un gráfico por combinación con solución válida, a tamaño suficiente para leer etiquetas y comparar casos; preferiblemente uno por página si es necesario para mantener legibilidad.
- Si no existe solución o no puede verificarse, incluir en el lugar correspondiente únicamente el identificador, escenario, Tf y estado/motivo breve (por ejemplo, "INFACTIBLE — sin gráfico"). Si existe una solución factible no óptima, identificarla explícitamente; no presentarla como óptima. No omitir combinaciones.
- Incrustar imágenes en Word. Si se generan PNG, mantenerlos en un directorio temporal exclusivo de la ejecución y eliminarlos solo tras guardar y verificar apertura, cobertura, títulos y relaciones internas de imágenes del DOCX.
- No generar Markdown, JSON, CSV, PDF, PNG persistentes ni otros informes adicionales. Un único archivo de resultados cuando la generación es correcta. En caso de fallo de generación o validación, conservar evidencia temporal necesaria para diagnóstico e informar.
- No sobrescribir ejecuciones anteriores, informes con comentarios o archivos del propietario.

## 7. SDD y criterios de aceptación

Leer AGENTS.md, SPEC-006E y verificar que se ha implementado y validado, código real de estrategia y experimentos anteriores, ForexDrawing y tests. Confirmar datos/escenarios, trazabilidad de unidades y entorno. Presentar plan, matriz de ejecuciones, archivos y pruebas de infraestructura (todas las nuevas pruebas experimentales N=5). Esperar aprobación antes de modificar. Si SPEC-006E no está implementada, detener el trabajo experimental e informar.

Tras autorización, crear el script, comprobar catálogo, filtros, no alteración de estado, validación de resultados, generación y limpieza segura de Word. Ejecutar batería aprobada, verificar el documento y presentar recuentos en el mensaje de cierre, no dentro de un informe adicional.

| ID | Criterio |
|---|---|
| ST-01 | Las seis trayectorias exactas, incluidos -1.12 y los ceros; sin candidatos adicionales. |
| ST-02 | N=5, DifferencesSolver y SUMA_PONDERADA únicamente, estrategia actualizada y Ta None. |
| ST-03 | Mismos escenarios y parámetros, con/sin operaciones anteriores; solo cambia Tf. |
| ST-04 | Cada caso aparece identificado con gráfico real o aviso breve de estado; no se ocultan fallos. |
| ST-05 | Verificación de suelos Tf y de EQa>=EQf desde k=2, sin restricción nueva en k=1. |
| ST-06 | Un único Word gráfico legible; sin tablas, clasificaciones ni otros archivos persistentes tras éxito. |
| ST-07 | Un único script nuevo, sin modificar solvers, estrategia, dibujo, experimentos anteriores o backtest. |

No instalar dependencias, modificar configuración, hacer commits ni push sin autorización. No afirmar factibilidad, resultados o rentabilidad sin evidencia. La elección de una trayectoria por el propietario queda fuera del alcance de este experimento.
