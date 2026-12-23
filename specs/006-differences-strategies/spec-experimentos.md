# SPEC-006C — Batería experimental reproducible e informes gráficos de estrategias Differences

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-19 |
| Alcance | Escenarios, ejecución pareada, informes con ForexDrawing y procedimiento reutilizable |
| Dependencias | SPEC-006A y SPEC-006B aprobadas y funcionales |
| Entregables | experiments/differences_strategies/; docs/experimentos_differences_strategies.md; informe.md por ejecución |
| Estado | Pendiente de auditoría y aprobación de implementación |

## 1. Objetivo

Ejecutar pruebas/experimentos reproducibles de la primera estrategia en sus tres modos de objetivo (FINAL, SUMA, SUMA_PONDERADA), sobre el árbol de aciertos/fallos y bajo distintos estados iniciales. Cada combinación escenario × modo se ejecuta en DifferencesSolver y FullDifferencesSolver, con idénticos datos y estado inicial independiente. Cada prueba exitosa debe incluir su gráfico real de ForexDrawing para ambos modelos; si no existe solución, registrar motivo sin inventar gráfico.

Separar pruebas automatizadas (criterios de corrección, tests/differences_solver) de experimentos (casos, ejecuciones, gráficos, resultados e informe). Los tests no generan archivos persistentes por defecto. Los experimentos reutilizan escenarios y verificadores comunes sin duplicar la matemática de aserciones. Proponer una ubicación única para casos compartidos con imports correctos y sin dependencia de src hacia tests o experiments.

## 2. Inspección y alcance

- Leer AGENTS.md, docs de los modelos, la estrategia y las dos specs previas. Confirmar ejecutabilidad de las dos variantes y criterios de equivalencia.
- Inspeccionar BackTest.ejecutar y ControladorMPC.ejecutar para documentar la secuencia real de preparación: historial/precios actuales, generación de precios de acierto y fallo, generación de trayectorias, AdaptadorLP y BN, creación/llamada a solver y aplicación de decisiones raíz. En la referencia remota BackTest delegaba en el controlador; no confundirlo con una invocación directa del solver.
- La primera batería prueba problemas congelados de optimización, no un backtest histórico ni el rendimiento de una estrategia de trading. Reutilizar la lógica real de preparación y adaptadores cuando sea posible. No ejecutar órdenes ni aplicar decisiones de uno de los modelos al estado de entrada del otro. Las pruebas de secuencia de ciclos MPC, si se necesitan, deben ser una ampliación aprobada con estados de mercado independientes.
- Inspeccionar ForexDrawing.draw(problema, solucion, titulo, mostrar, guardar_en) y la compatibilidad con ProblemaSolver. La referencia remota contenía una lectura antigua de problema.trayectoria pese a la existencia de trayectoria_acierto y trayectoria_fallo. Confirmar localmente y proponer adaptación mínima, sin alterar los cálculos del solver ni otros gráficos.
- El usuario confirma que el gráfico de referencia es el de ForexDrawing: panel superior con árbol de precios, etiquetas BN/PL/EQ y trayectoria; panel inferior con posiciones BUY/SELL y cierres. Este formato se conserva. No sustituirlo por una gráfica genérica de líneas EQ. No crear un renderer duplicado cuando pueda reutilizarse la clase existente. Consultar si hay que adaptar qué trayectoria se dibuja y cómo se indica el cumplimiento.
- Presentar plan acotado, archivos, oráculos, datos exactos de escenarios, tolerancias y protocolo de salida. Esperar aprobación antes de modificar código, tests, dibujo, configuración o generar ejecuciones persistentes.

## 3. Escenarios iniciales propuestos

Usar horizonte 5 para S01…S08 salvo ajuste aprobado; fijar precio bid inicial, ask/spread estricto, incremento, lotes máximos, paso real del modelo, trayectorias y BN en la configuración. Los movimientos se refieren al camino de acierto. Generar los fallos por el mecanismo existente de simetría cuando corresponda; contrastar cotizaciones y no anticipatividad. No inventar una convención de spread nueva.

| ID | Camino de acierto | Estado inicial |
|---|---|---|
| S01 | Sube, sube, sube, sube, sube | Sin posiciones, BN=0 |
| S02 | Baja, baja, baja, baja, baja | Sin posiciones, BN=0 |
| S03 | Sube, baja, sube, baja, sube | Sin posiciones, BN=0 |
| S04 | Baja, sube, baja, sube, baja | Sin posiciones, BN=0 |
| S05 | Sube, sube, baja, sube, baja | Sin posiciones, BN=0 |
| S06 | Sube, sube, baja, sube, baja | BUY anterior |
| S07 | Sube, sube, baja, sube, baja | SELL anterior |
| S08 | Sube, sube, baja, sube, baja | BUY y SELL anteriores, al menos un cierre previo y BN histórico |
| S09A/B | Caso con trayectoria fallo restrictiva pero factible | Sin/con posiciones |
| S10A/B | Caso con trayectoria fallo deliberadamente infactible | Sin/con posiciones |

Los valores de trayectoria, lotes, cotizaciones y datos previos se proponen durante la auditoría y se acuerdan antes de ejecutar. Acreditar factibilidad/infactibilidad de los casos diseñados mediante razonamiento/oráculo independiente, no por desear un resultado. Añadir si procede un caso reducido N=1 y otro N>1 que permitan verificar los objetivos y restricciones específicas, según SPEC-006B; reutilizar los tests unitarios que ya cubran estos casos.

Plan inicial: 12 configuraciones S01…S08, S09A/B y S10A/B × 3 modos = 36 casos pareados (72 invocaciones), más los casos unitarios o de regresión adicionales autorizados. No contar combinaciones omitidas como ejecutadas; si un caso queda bloqueado, registrar el motivo.

## 4. Requisitos de ejecución

| ID | Requisito | Criterio verificable |
|---|---|---|
| EXP-01 | Configuración reusable | Escenarios identificados, datos y modos explícitos, estrategia parametrizable y serialización reproducible de Decimal sin pérdida. |
| EXP-02 | Ejecución pareada | Misma configuración y estado independiente, un resultado por modelo, estado y error registrados incluso cuando no hay solución. |
| EXP-03 | Validación | Contrastar restricciones fallo, objetivo según modo, contabilidad, lotes/posiciones y equivalencia común según SPEC-006A/B. Clasificar óptimos alternativos sin ocultar discrepancias. |
| EXP-04 | Gráfico obligatorio | Para cada solución disponible, guardar figura ForexDrawing de ese modelo, con título de caso/estrategia/modo/modelo; no simular ni ocultar diferencias. |
| EXP-05 | Trayectoria correcta | Reflejar T_f sobre el escenario de fallo, no comparar cumplimiento con EQa; etiquetas/unidades, nodos y cierres coherentes. EQC de Full se presenta en tabla o detalle adicional, sin falsear el formato de referencia. |
| EXP-06 | Informes | Generar automático informe.md que incluya alcance, configuración, resumen y detalle por caso con ambos gráficos reales y resultado/veredicto. Enlaces relativos válidos. |
| EXP-07 | Reproducibilidad | Registrar commit/diff relevante, versión Python/OR-Tools/SCIP, datos/semilla, archivos, tiempo de ejecución, tolerancias, comandos y estado. |
| EXP-08 | Robustez del runner | Procesar casos independientes ante errores, emitir veredicto no exitoso/exit code adecuado según protocolo aprobado; no perder evidencias, no sobrescribir runs anteriores. |
| EXP-09 | Regresión | Tests sin ventanas ni escritura persistente por defecto; comprobación de salida de informes temporales, existencia de PNG legibles y referencias. |
| EXP-10 | Reutilización | El runner acepta estrategias/variantes configuradas de forma segura sin codificar toda la lógica en el caso concreto, con procedimiento documentado para futura skill. |

## 5. Formato de gráficos e informe

Usar backend no interactivo cuando sea compatible, mostrar=False y guardar_en=...; cerrar cada figura después de guardarla. Figura por modelo y caso, conservando el estilo de ForexDrawing: árbol de aciertos/fallos, BN/PL/EQ de raíz y nodos, trayectoria relevante, panel de posiciones y cierres (color/etiquetas, lotes, instantes). Comprobar que etiquetas no se solapan gravemente y que unidades y datos coinciden con la solución. Renderizar en tamaño y resolución legibles. Si la estrategia no utiliza trayectoria en futuras ejecuciones, explicitarlo; no marcar como violación un piso que no existe.

En el informe, mostrar las figuras de ambos modelos una junto a otra si son legibles o consecutivas; figuras completas individuales siempre disponibles. Usar mismas escalas para facilitar comparación cuando proceda. Una figura de diferencias adicional es opcional, no reemplaza las dos figuras.

Estructura de informe.md:
1. Objetivo, alcance y versión.
2. Estrategia, tres objetivos y criterio de fallo; configuración común, tolerancias.
3. Resumen de casos por modo/estado: pass, fail, bloqueo, infactibilidad esperada/inesperada, óptimo alternativo, no ejecutado.
4. Sección individual por caso y modo: precios, trayectorias, posiciones previas/BN, objetivo esperado/obtenido, status, EQ/PL/BN por nodo o enlace a datos completos, EQC de Full según contrato, operaciones, discrepancias y veredicto.
5. Dos gráficos reales con sus leyendas; si un modelo no tiene solución, explicación en su lugar.
6. Cobertura, fallos y conclusiones técnicas; archivos y comando de reproducción. No considerar el informe como prueba de rentabilidad.

## 6. Organización propuesta

```text
experiments/
  differences_strategies/
    escenarios/
    ejecutar_experimentos.py
    resultados/
      <run_id>/
        configuracion.json
        resultados.json
        informe.md
        graficos/
          S01_FINAL_differences.png
          S01_FINAL_full.png
          ...
```

Confirmar organización real y ubicación de fixtures comunes antes de crear archivos. Usar nombres únicos de run, no sobrescribir salidas. En docs/experimentos_differences_strategies.md incluir guía de ejecución y enlace al run de referencia, no duplicar todos los PNG ni versiones de resultados. Mantener artefactos generados no masivos, y acordar qué versionar; no modificar .gitignore ni hacer commit/push sin aprobación.

## 7. Skill futura

Una vez que la primera batería y los informes funcionen, documentar la interfaz estable del runner, definición de escenarios, criterios de validación, selección de estrategias y modos, manejo de fallos y ubicación de salida. Proponer entonces una skill local Codex en .agents/skills/differences-experiments/SKILL.md. La skill deberá invocar el runner existente, no reimplementar modelos, crear estrategias ni modificar código de forma implícita. Debe permitir seleccionar estrategia, modos, escenarios y run; conservar trazabilidad y generar informe. Validar su procedimiento con una ejecución reproducible después de autorización independiente. No crear la skill hasta que el procedimiento esté estabilizado y aprobado.

## 8. Cierre y límites

No realizar operaciones reales, no conectar cuentas, no cambiar reglas de estrategias, Market, predictor o BackTest, salvo la adaptación explícitamente aprobada de dibujo e infraestructura de experimentos. No instalar dependencias, cambiar configuración ni tocar otros paquetes sin autorización. No hacer commits ni push. La tarea concluye cuando se generan informes reproducibles para cada caso ejecutado, se conservan los resultados y gráficos reales, se documenta el estado de cada requisito y se han registrado las pruebas no exitosas. La creación del informe no acredita por sí sola la corrección del modelo; deben cumplirse las comprobaciones especificadas.
