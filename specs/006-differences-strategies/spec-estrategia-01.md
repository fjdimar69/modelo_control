# SPEC-006B — Estrategia: maximizar equity de acierto con trayectoria de fallo

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-19 |
| Alcance | Nueva clase derivada de SolverEstrategia, tres objetivos seleccionables mediante enum |
| Dependencia | SPEC-006A; AGENTS.md; documentación de la familia DifferencesSolver |
| Entregable | docs/estrategia_maximizar_equity_con_trayectoria_fallo.md |
| Tests | tests/differences_solver/ |
| Estado | Contrato propuesto para aprobación previa a implementación |

## 1. Objetivo y decisiones

Crear una única estrategia, propuesta como EstrategiaMaximizarEquityConTrayectoriaFallo, reutilizable por DifferencesSolver y FullDifferencesSolver. No cambiar EstrategiaMaximizarAcierto ni EstrategiaCustom: la revisión remota previa mostró que las restricciones de trayectoria de la primera estaban comentadas y que su comportamiento efectivo era diferente del nuevo contrato.

El propietario pide poder ensayar los tres objetivos mediante un enum definido por la estrategia. Decisiones de los puntos 2 y 3 interpretadas de su conformidad con las opciones iniciales: sin restricciones adicionales de crecimiento/no decrecimiento de EQ y misma formulación matemática con y sin posiciones previas, sin piso adicional en la raíz. Ratificar esta interpretación en la aprobación de la auditoría.

## 2. Formulación aprobable

Sea N>=1 el horizonte. EQ(k,a) y EQ(k,f) son las magnitudes de acierto y fallo del modelo base (misma escala y unidad que su contabilidad, no moneda inferida). T_f(k) representa el valor de trayectoria_fallo para k=1..N.

Restricciones específicas de la estrategia, idénticas para los tres modos:

    EQ(k,f) >= T_f(k)    para cada k=1,...,N

No imponer restricciones de trayectoria de acierto. No imponer EQ(k+1,s)>=EQ(k,s), incrementos mínimos, relación adicional EQa>=EQf, piso en k=0 ni otro criterio de riesgo no aprobado. Las restricciones del modelo base siguen vigentes. has_posiciones_pasadas puede formar parte de la firma, pero no cambia las restricciones adicionales ni el objetivo. La presencia de posiciones sí cambia el estado y restricciones base, según su contrato.

| Modo propuesto del enum ObjetivoEquity | Función objetivo a maximizar |
|---|---|
| FINAL | EQ(N,a) |
| SUMA | suma de EQ(k,a) para k=1..N |
| SUMA_PONDERADA | suma de (N-k+1)*EQ(k,a) para k=1..N |

La selección es explícita en el constructor, sin modo implícito inicialmente. Un modo válido produce una sola función objetivo y una variable objetivo que retorna aplicar. Para la resolución N=1 los tres objetivos coinciden. En la ponderada los pesos son N,N-1,...,1, sin normalización. No ajustar pesos, términos o unidades por cuenta propia. No maximizar EQ de fallo ni EQC: la trayectoria de fallo es una restricción, no el objetivo.

### API candidata (nombres sujetos a aprobación del plan)

```python
estrategia = EstrategiaMaximizarEquityConTrayectoriaFallo(
    objetivo=ObjetivoEquity.FINAL
)
```

Definir el enum en el módulo de la nueva estrategia, con los tres miembros indicados. No introducir tres clases de estrategia duplicadas. escenario_trayectoria declara 'f'. Mantener la firma de aplicar estable del contrato SolverEstrategia con trayectoria_acierto, trayectoria_fallo y has_posiciones_pasadas. No modificar las listas recibidas.

Verificar contrato real de las trayectorias antes de implementar. La notación matemática T_f(k) se propone como trayectoria_fallo[k-1] para una secuencia de N elementos. Si el código local emplea N+1 o índice diferente, documentar y acordar el mapeo sin perder el extremo k=N ni añadir restricción de raíz. Debe existir valor finito de T_f para todos los k=1..N. Rechazar modo de enum inválido y trayectoria de fallo inválida con mecanismo de error coherente que se acuerde en auditoría. La estrategia no usa ni valida valores de trayectoria_acierto salvo contratos estructurales comunes ya existentes; no imponer un nuevo requisito sobre ella. No añadir cambios de validación global al solver.

## 3. Flujo SDD

### Fase A: inspección y propuesta, sin modificar archivos

Leer AGENTS.md, SPEC-006A y docs relacionados. Verificar estado Git, interfaces reales, pruebas y estrategias existentes; comprobar el contrato de trayectorias y la forma de representar los objetivos en OR-Tools. Presentar ubicación, clase, enum, firmas, validaciones, ecuaciones y casos de prueba. Confirmar decisiones y tolerancias; esperar autorización explícita.

### Fase B: implementación autorizada

Crear el módulo y las exportaciones nuevas estrictamente necesarias, con docstrings fieles a las ecuaciones. No activar ni alterar comportamientos de otras estrategias. No cambiar la formulación base de los modelos; cualquier defecto común vuelve a SPEC-006A para su resolución aprobada.

Crear y ejecutar pruebas deterministas autorizadas en tests/differences_solver (p. ej. test_estrategia_maximizar_equity_con_trayectoria_fallo.py). Usar el evaluador común de equivalencia cuando exista. Actualizar exclusivamente el doc asignado y archivos aprobados. No hacer commits ni push.

## 4. Requisitos de aceptación

| ID | Requisito | Criterio |
|---|---|---|
| E1-01 | Clase única | Una subclase de SolverEstrategia, enum con tres modos, constructor y exportaciones acordados. |
| E1-02 | Trayectoria fallo | Restricción en todos los instantes k=1..N, incluidos k=1 y k=N; verificar índices y casos activos/holgados. |
| E1-03 | Independencia acierto | Variar trayectoria_acierto manteniendo el resto fijo: no cambia la formulación específica de la estrategia ni su conjunto de óptimos. No inventar igualdad de decisiones entre óptimos alternativos. |
| E1-04 | Tres objetivos | Valor de objetivo recalculado independientemente a partir de EQa, con pesos exactos; probar N=1 y horizonte >1, y un caso que permita distinguir modos o justificar si no tienen soluciones distintas. |
| E1-05 | Sin restricciones extras | Ninguna monotonicidad, piso raíz u otro criterio nuevo; mismo conjunto de restricciones específicas con has_posiciones_pasadas True/False. |
| E1-06 | Estado previo | Instancias con y sin operaciones anteriores; saldo inicial, cierres, tickets, BN y balances conciliados. |
| E1-07 | Infactibilidad y errores | Trayectoria fallo infactible deliberada y datos inválidos según contrato; registrar estado real, None/excepción, nunca solución falsa. |
| E1-08 | Equivalencia | Todos los casos relevantes se ejecutan en ambos modelos aplicando SPEC-006A; EQC se comprueba aparte. |
| E1-09 | Regresión | Estrategias existentes y firmas base se preservan; resultados previos/actuales contrastados cuando existan. |
| E1-10 | Documentación | Fórmulas, código, ejemplos, tests, resultados y trazabilidad en el doc, no en la spec. |

En pruebas de factibilidad y optimalidad utilizar instancias reducidas y oráculo matemático independiente. Comprobar objetivo y todas las restricciones específicas, balances y magnitudes comunes. No evaluar aceptación por una rentabilidad positiva. Documentar los objetivos como alternativas de optimización de un modelo simulado, no recomendaciones de inversión.

## 5. Cierre

Los tres objetivos deben quedar implementados y comprobados en ambos modelos con los criterios aprobados. Registrar resultados históricos y nuevos con commit, entorno, parámetros y tolerancias, diferenciando pass/fail/bloqueo. No garantizar estrategias rentables ni que las restricciones aseguren resultados reales. El siguiente paso es ejecutar SPEC-006C con la nueva clase y sus tres modos.
