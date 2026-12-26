# SPEC-012C — SuccessPathTracking

Proyecto: modelo_control | Versión 1.0 | Ubicación: specs/012-tracking/spec-success-path-tracking.md | Prerrequisitos: 012A y 012B superadas

## 1. Objetivo y alcance

Segundo modo: seguir un plan de DifferencesSolver por el camino de aciertos, ejecutando sus nodos intermedios sin volver a optimizar mientras sean observados. Reoptimizar cuando se observa un fallo o se alcanza el último acierto del horizonte. Usar la infraestructura común de 012A. Preservar íntegramente BackTest y ControladorMPC originales, sus archivos/tests, el MPC clásico nuevo, solvers, estrategia, predictor, generadores y Market. No crear skill ni alterar matemáticas.

Leer AGENTS.md y las specs previas, revisar git status, localizar contratos reales y presentar el plan antes de editar. Esperar aprobación. **Decisión pendiente de ratificación del propietario para este modo:** se propone omitir las operaciones del último nodo PNa, igual que en ProfitTargetTracking, y reoptimizar directamente con posiciones abiertas. Esta fue confirmada expresamente para ProfitTargetTracking, no de forma inequívoca para SuccessPathTracking. Confirmar esta opción en el plan de Codex antes de implementar los tests terminales; si se elige ejecutar PNa, actualizar solo esta regla y sus criterios, respetando la fase de reoptimización en el mismo i.

## 2. Algoritmo

S-01. Inicio i=0, nuevo ciclo C0 y plan O0: valorar Market, predecir, generar trayectorias y problema, optimizar con el estado real y ejecutar k=0. El siguiente instante real es el k=1 de ese plan.

S-02. Con plan activo de origen i_c, el nodo esperado en i es k=i-i_c. Clasificar precio según el contrato exacto de 012A.
- Acierto con 1 <= k < N: ejecutar únicamente las operaciones previstas en Pka del plan activo, inclusive aperturas y cierres parciales/totales. Mantener ciclo y plan, no predecir/optimizar, no regenerar trayectorias. Avanzar al siguiente k en el siguiente i.
- Fallo en cualquier k (incluido N): terminar ciclo/plan, NO ejecutar operaciones de Pkf. Valorar con posiciones realmente abiertas, iniciar ciclo y plan nuevos en el mismo i, ejecutar k=0.
- Último acierto k=N: según decisión pendiente indicada en sección 1, se propone omitir PNa, terminar ciclo/plan, iniciar ciclo/plan nuevos con las posiciones realmente abiertas y ejecutar k=0 en ese mismo i.
- Precio no clasificable, error o infactibilidad: error explícito según 012A, detener escenario y documentar. No redefinirlo como fallo ni intentar otro problema.

El nuevo plan NO se vuelve a procesar como acierto o fallo en el instante que lo creó. No forzar liquidación ni reiniciar Market al terminar el escenario.

S-03. Cada plan almacena su problema/resultado original, entradas, nodos y vínculos de posiciones virtuales/previas a tickets reales. No obtener decisiones del plan anterior después de cerrarlo. El ejecutor común garantiza que cantidades de cierres son compatibles con posiciones existentes y operaciones ya realizadas. Si el contrato de resultado no permite seguir nodos, presentar el impedimento al propietario en vez de reinterpretar variables o añadir lógica en el solver.

S-04. En las transiciones por acierto, comparar magnitudes de la misma fase del nodo teórico y Market real tras ejecutar operaciones planificadas, con unidades y tolerancias de 011A y 012A. En fallos, el equity observado antes del nuevo k=0 no equivale necesariamente al EQf teórico posterior a una liquidación planificada. No afirmar cumplimiento real de un suelo hipotético por el mero hecho de que se cumplió en el LP. Registrar ambos si están disponibles y distinguir plan/realidad.

## 3. Escenarios de prueba

Crear tests/tracking/test_success_path_tracking.py (ubicación a confirmar) y tests de integración deterministas. Usar datos sintéticos, predictor fijo y configuración aprobada; escenarios con M>N para alcanzar el horizonte. No cambiar restricciones para forzar decisiones de prueba.

| ID | Caso | Evidencia |
|---|---|---|
| S-T01 | N=5, i=0 y dos aciertos | Una sola optimización, ejecución k=0, P1a, P2a |
| S-T02 | Primer fallo en k=1 | Nueva optimización en i=1 con posiciones vigentes; no ejecutar P1f |
| S-T03 | Dos aciertos y fallo en k=3 | Órdenes de k=1/2 ejecutadas; nueva optimización en i=3 |
| S-T04 | N aciertos con M>=N+1 | Regla terminal ratificada; reoptimización exactamente en i=N |
| S-T05 | Fallo en k=N | No ejecutar PNf; plan nuevo en mismo i y k=0 |
| S-T06 | N=1 | Regla terminal/fallo sin nodos intermedios; sin doble ejecución |
| S-T07 | Fixture de apertura nueva y cierres parciales/totales en aciertos | Tickets y lotes correctos, BN/PL/EQ reconciliados |
| S-T08 | Reoptimización tras varias posiciones y BN no nulo | Trasladar solo posiciones reales restantes y BN real |
| S-T09 | Fuera del árbol/infactibilidad inducida | Error registrado y escenario inválido; no operación posterior |
| S-T10 | Causales, repetición e independencia | Sin acceso anticipado, ni mezcla de ciclos o escenarios |
| S-T11 | Reales con predictor fijo alcista y bajista | Eventos y conteo de optimizaciones coherentes, usando solver real |
| S-T12 | Regresiones 012A/B y legado | Sin cambios de resultados o archivos protegidos |

En los tests de contrato se permiten dobles para garantizar operaciones conocidas. En integración usar BackTestTracking, ControladorMPCTracking, Market, predictor, solver y generadores reales. No afirmar que una operación de apertura o cierre en k>0 se ejecutó si el solver real no la eligió. Presentar resultados y limitaciones. No se genera el Word de campaña hasta 012E.

## 4. Aceptación

La nueva policy cumple el contrato y el terminal ratificado, seguimiento sin reoptimizar en aciertos intermedios, abandono en fallos, continuidad y ejecución por nodo verificadas, errores tratados como tales. Pruebas ejecutadas y regresión satisfactoria. Preservar todas las clases originales. No commit/push.
