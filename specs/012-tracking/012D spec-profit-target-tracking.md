# SPEC-012D — ProfitTargetTracking

Proyecto: modelo_control | Versión 1.0 | Ubicación: specs/012-tracking/spec-profit-target-tracking.md | Prerrequisitos: 012A, 012B y 012C superadas

## 1. Objetivo

Implementar el tercer modo de seguimiento: seguir nodos de acierto y reoptimizar en fallos o fin de horizonte, manteniendo una referencia de equity constante hasta que en un acierto se alcance un umbral de incremento. Liquidar todas las posiciones y comenzar nuevo ciclo en el mismo instante, sin perder BN acumulado ni historial.

Usar Strategy y ejecución comunes de 012A. No modificar BackTest ni ControladorMPC originales, sus archivos/tests; preservar también las otras policies, solver, objetivos, restricciones, trayectorias, Market y predictor. No crear un take-profit dentro del solver ni imponer el umbral como restricción de optimización. No alterar la referencia que utilizan los generadores de trayectorias.

Leer AGENTS.md, 012A/B/C, contratos reales y tests. Presentar plan y esperar aprobación antes de programar. Si hay un impedimento en un componente protegido, pedir decisión. No crear la skill todavía.

## 2. Contrato del ciclo

P-01. Parámetro U finito y estrictamente positivo, en las mismas unidades de equity del proyecto (pips × lote con la escala fijada por el proyecto). No aceptar U=0, negativo, None, NaN, infinito ni valor con unidad incompatible. Se suministra por configuración aprobada; no escoger/calibrar U por cuenta del motor. El propietario escogerá valores razonables en función del lote máximo, R, spread y las pruebas. Un umbral no implica garantía de alcanzarlo.

P-02. Distinguir ciclo de beneficio C y plan de optimización O. Inicio de C: Market valorado al precio real, EQ_ref = EQ(0) medido ANTES de ejecutar operaciones k=0 del primer plan. Normalmente el ciclo comienza sin posiciones. Si el primer estado del backtest contiene posiciones previas por un supuesto no aprobado, consultar al propietario, no liquidarlas ni cambiar referencia silenciosamente. El BN acumulado forma parte del equity pero no se reinicia.

EQ_ref, id de ciclo y objetivo absoluto EQ_ref+U permanecen FIJOS durante TODAS las reoptimizaciones del ciclo. El EQ real inicial de un plan posterior no sustituye EQ_ref. Tras un cierre por umbral, se establece una nueva referencia al iniciar el nuevo ciclo. Nunca volver a poner el equity acumulado a cero artificialmente.

P-03. Para k>=1, evaluar exclusivamente EN ACIERTO, usando el EQ real de Market valorado al precio observado ANTES de ejecutar cualquier operación prevista en Pka:

    delta = EQ_real_antes(i) - EQ_ref
    alcanzado = delta >= U

La igualdad cuenta como alcanzado. Utilizar la representación/tolerancia numérica aprobada, no redondear para hacer que un valor inferior supere el umbral. Registrar magnitudes sin pérdida de precisión cuando se decide. No comprobar el umbral en k=0 ni en fallos, ni con EQf/EQa hipotético del solver. La referencia previa a k=0 incorpora el coste del spread de aperturas del ciclo.

## 3. Tabla de transiciones vinculante

| Evento | Condición | Acción en el mismo i | Ciclo/ref |
|---|---|---|---|
| Inicio (sin plan) | Estado inicial válido | Fijar referencia, predecir, generar problema, optimizar, ejecutar k=0 | Nuevo C y O |
| Acierto 1<=k<N | delta>=U | Liquidar todo, descartar plan, finalizar C; iniciar C nuevo y O nuevo, ejecutar k=0 | Nueva referencia después de liquidar y antes del nuevo k=0 |
| Acierto 1<=k<N | delta<U | Ejecutar exclusivamente operaciones Pka, seguir plan | Mismos C, O y EQ_ref |
| Acierto k=N | delta>=U | Liquidar todo, finalizar C, iniciar C y plan nuevos | Nueva referencia |
| Acierto k=N | delta<U | OMITIR PNa, terminar solo O; predecir y optimizar con posiciones abiertas, ejecutar nuevo k=0 | Mismo C/EQ_ref, nuevo O |
| Fallo cualquier k incluso N | Cualquier equity, incluso delta>=U | OMITIR Pkf, terminar solo O; predecir y optimizar con posiciones abiertas, ejecutar nuevo k=0 | Mismo C/EQ_ref, nuevo O |
| Precio fuera del árbol o ambiguo | Error | Invalidar escenario; no operar como si fuera fallo | Registrar estado, no reset |
| Infactibilidad/solución no utilizable | Error | Invalidar escenario; no usar plan anterior, no relajar restricciones | Registrar estado, no reset |

P-04. **Prioridad del umbral en acierto, incluso en k=N.** Si alcanza U, la liquidación reemplaza todas las operaciones previstas del nodo; no abrir primero las posiciones planificadas. Si último acierto no alcanza U, no ejecutar PNa (evitar liquidación terminal del modelo) y conservar posiciones. Un fallo nunca recoge beneficio automáticamente. No reoptimizar al continuar un acierto intermedio; no recalcular trayectorias hasta crear otro plan.

P-05. Orden de liquidación y reinicio:
1. Registrar EQ_ref anterior, U, EQ real antes, precio, C/O/k, rama, delta comprobado.
2. Cerrar todas las posiciones realmente abiertas con la API de Market al precio/ask/bid contractual. No ejecutar Pka. Comprobar cierres y contabilización.
3. Valorar Market: posiciones abiertas vacías, PL=0, BN acumulado conservado y actualizado; comprobar equity coherente. Si no queda ninguna posición de antemano y se alcanza U con BN realizado, no inventar cierres: registrar que estaba plano y finalizar conforme a condición.
4. Finalizar ciclo anterior; crear nuevo C con EQ_ref nuevo medido ahora, antes de operar. Crear nuevo plan con las mismas entradas y configuración que correspondan a ese instante y sin posiciones previas, BN acumulado real.
5. Predecir, optimizar, aplicar exclusivamente nuevo k=0 y obtener valoración final del instante.

Todo sucede en el mismo i/timestamp. Al nuevo k=0 no se le aplica de nuevo la comprobación de U; máximo un reinicio de ciclo por observación, sin bucles. El reinicio NO equivale a resetear Market. Registrar fases ordenadas separadas aun en el mismo i. Para cierre parcial fallido o imposibilidad de crear el plan nuevo, usar error de 012A y registrar qué se realizó; no declarar un reinicio exitoso si no fue así.

P-06. Si el ciclo queda sin posiciones por operaciones normales del plan pero no se alcanza U, mantener el ciclo y referencia. No cerrar/reiniciar por el mero hecho de estar plano. Si termina el backtest sin alcanzarlo, ciclo abierto/no finalizado; no liquidación forzada ni reinicio artificial. U alto puede quedar sin alcanzarse; es resultado experimental, no error técnico.

## 4. Ejemplo de referencia (fixture, no resultado de solver)

U=4, EQ_ref=0. En i=0 se inicia C0 y O0. En i=1 falla y EQ=-1.12: reoptimizar O1 con posiciones abiertas y conservar EQ_ref=0. En i=2 acierta con EQ=3.90: no liquidar, incluso si mejora más de 4 respecto al inicio de O1. En i=3 acierta con EQ=4.00: delta=4, liquidar y empezar C1/O2 en ese mismo i; nueva referencia 4.00 si la liquidación mantiene la valoración, antes del nuevo k=0. Si en lugar del acierto de i=3 hubiese ocurrido fallo, se reoptimizaría sin liquidar, manteniendo C0 y EQ_ref=0, aunque EQ=4.00.

## 5. Diagnóstico y resultados

P-07. Registrar ciclo, plan, i/k, predicción, evento, EQ_ref, objetivo, delta real si se comprobó (ausente si no), decisión, operaciones y estados pre/post. En fallos, registrar por qué no se evalúa umbral; no presentar ese delta como comprobación efectuada. En reinicios registrar EQ antes, después de liquidar, nueva referencia y después de nuevo k=0. Mantener Ta/Tf como datos reales de cada plan; no usar la referencia de beneficio para desplazarlas salvo que el generador ya tenga expresamente ese contrato.

P-08. Todas las incidencias de 012A se consideran errores a corregir y documentar. Para datos/soluciones fuera de contrato no inventar una rama, reintentar o suavizar para ocultar el error. Registrar causa, condición y evidencia. El objetivo del proyecto es que no ocurran en ejecuciones nominales validadas.

## 6. Tests

Crear tests/tracking/test_profit_target_tracking.py (ubicación a confirmar); pruebas unitarias/de contrato con fixtures controladas e integración con el sistema real. Los ejemplos no imponen decisiones al solver.

| ID | Caso | Criterio |
|---|---|---|
| P-T01 | U inválido | Rechazo explícito antes de campaña |
| P-T02 | EQ_ref antes de k=0, spread | Coste inicial incluido, no referencia posterior a abrir |
| P-T03 | Acierto por debajo, igual, por encima | Solo igualdad y superior liquidan; inferior ejecuta nodo intermedio |
| P-T04 | Umbral con EQ_ref negativo o positivo y BN previo | Incremento relativo correcto, no EQ absoluto |
| P-T05 | Acierto con EQ real y EQa previsto diferentes | Usar EQ real previo al nodo |
| P-T06 | Fallo por debajo e incluso por encima | Reoptimizar, no Pkf ni liquidación por umbral; EQ_ref fijo |
| P-T07 | Último acierto por debajo | Omitir PNa y conservar posiciones, nuevo O mismo C |
| P-T08 | Último acierto igual/superior | Prioridad liquidación, nuevo C y O |
| P-T09 | Último fallo | Omitir PNf, mantener ciclo/ref |
| P-T10 | Varios fallos y agotamientos de horizonte | Misma referencia en todos los planes del ciclo |
| P-T11 | Liquidación de varias posiciones, compras/ventas, cierres anteriores | PL=0, BN acumulado y volúmenes correctos, sin reset de Market |
| P-T12 | Liquidación y nueva apertura en mismo i | Orden correcto, nueva ref antes de k=0, una sola transición por observación |
| P-T13 | Plano sin umbral, plano con umbral, fin del backtest sin umbral | No terminar por estar plano, no cierre artificial |
| P-T14 | Fuera del árbol, infactibilidad y fallo de liquidación inyectados | Error visible, sin falsa finalización ni solución vieja |
| P-T15 | Integraciones reales con U bajo/alto razonables y caminos con aciertos/fallos | Estado, referencia, continuidad y eventos correctos; no presuponer logro de U |
| P-T16 | Regresiones 012A/B/C y legado | Archivos protegidos intactos y políticas independientes |

Para integración acordar U y parámetros con el propietario, usar casos suficientes para provocar transiciones cuando sea viable, sin tocar estrategia o restricciones para fabricar éxitos. Si un evento no aparece, registrarlo como no ejercitado por el solver real; los fixtures verifican contrato pero no sustituyen esa evidencia. No generar informe Word hasta 012E.

## 7. Aceptación

Policy independiente que cumple todas las transiciones, umbral inclusivo solo en aciertos, referencia inmutable entre planes y reinicio correcto en mismo i. Tests ejecutados y regresiones satisfacen contratos; errores nominales impiden dar por cerrada la fase hasta diagnosticarlos/corregirlos con autorización. No commit/push.
