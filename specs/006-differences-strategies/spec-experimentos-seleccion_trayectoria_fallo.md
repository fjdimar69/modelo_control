# SPEC-006D — Selección experimental de la trayectoria de fallo

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.2 |
| Fecha | 2026-12-20 |
| Ubicación | specs/006-differences-strategies/spec-experimentos-seleccion_trayectoria_fallo.md |
| Código propuesto | experiments/001-differences_solver/experimentos_seleccion_trayectoria_fallo.py |
| Dependencias | AGENTS.md; SPEC-006B (estrategia), SPEC-006C v0.6 (informes), SPEC-007A (ForexDrawing) |
| Entregable | Un único script independiente; un único informe Word consolidado por ejecución |
| Estado | Pendiente de auditoría y aprobación |

## 1. Objetivo y alcance

Encontrar, entre trayectorias candidatas y mediante búsqueda sistemática, la trayectoria de fallo que permite maximizar el equity de fallo en k=1 y mantener equity de fallo estrictamente positivo para k=2,3,4,5. El propietario identifica k=1 como punto de mayor riesgo; comprobar esta hipótesis con las magnitudes obtenidas, no asumirla en todos los escenarios.

Usar exclusivamente DifferencesSolver, la estrategia ya implementada de maximización de equity con trayectoria de fallo y su modo SUMA_PONDERADA. No ejecutar FullDifferencesSolver, MultiDifferencesSolver ni los objetivos FINAL o SUMA. No modificar la función objetivo, restricciones, estrategia ni solver. Backtest fuera de alcance: no diseñarlo, modificarlo, ejecutarlo, lanzar simulaciones históricas, ajustar predictores ni iniciar otra especificación de backtest. El propietario revisará este informe y decidirá posteriormente si adopta alguna trayectoria; no activar ninguna como valor por defecto ni integrarla en otro módulo. La trayectoria de acierto de este experimento es None. Horizonte N=5, utilizando los índices reales del contrato. No confundir la trayectoria de precios de acierto con la trayectoria de suelo de equity.

El propósito es seleccionar parámetros de un modelo simulado, no una recomendación de operar ni una garantía de rentabilidad o de riesgo real. La elección se limita a escenarios y parámetros evaluados. El informe es un entregable crítico para que el propietario pueda tomar su decisión técnica posterior: distinguir evidencia verificable, hipótesis, límites de la búsqueda y alternativas; no presentar una elección definitiva si faltan pruebas o si el finalista no supera la validación independiente. No abordar el trabajo posterior de backtest en esta tarea.

## 2. Auditoría previa

Leer AGENTS.md, código, documentación y pruebas de la estrategia y de DifferencesSolver, además del script de experimentos existente y ForexDrawing actualizado. Revisar git status. Identificar con archivo/línea y, si está disponible, historia Git, de dónde proviene el valor -12, quién lo introdujo y si se documentó su motivación; no atribuirlo sin evidencia. La spec anterior dejó los valores concretos pendientes de propuesta. Confirmar si todos los casos usan realmente -12 o existen otros valores.

Confirmar el contrato real de trayectoria_fallo, índices, unidades, tolerancias, lotes, límites, precios, spread, posiciones, BN, función SUMA_PONDERADA, estados del solver y capacidad de repetirlo. La fórmula acordada de partida es maximizar sum_{k=1..5}(6-k)*EQa(k); comprobar en código y consultar discrepancias. Presentar los datos exactos de escenarios, candidatos, criterio de positividad, presupuesto de búsqueda y plan de archivos antes de modificar. Esperar aprobación.

## 3. Criterio externo de evaluación

El solve interno permanece inalterado:
- maximizar J = suma ponderada del EQ de acierto (pesos 5,4,3,2,1 si así está implementado);
- respetar EQf(k) >= Tf(k) para k=1..5, además de todas las restricciones base;
- las trayectorias son suelos, no objetivos de igualdad. Reportar Tf(k), EQf(k) y holgura EQf(k)-Tf(k).

Para elegir el suelo se usa un criterio externo distinto. Una combinación es elegible si devuelve una solución óptima comprobada, satisface el suelo en todos los instantes y cumple EQf(k)>0 para k=2..5. Definir positividad numérica como EQf(k)>=epsilon con margen sobre tolerancia, proponiendo epsilon=0.01 en las unidades de EQ (ajustar a la unidad/granularidad real y aprobar antes de ejecutar). No confundir cero con positivo. Informar magnitudes sin redondeo engañoso.

Comparar una trayectoria común T en un conjunto fijo C de escenarios independientes. Criterio primario, propuesto para aprobación: maximizar W1(T)=min_{c en C} EQf_c(1), exclusivamente entre candidatas elegibles en TODOS los escenarios de C. Mostrar también por escenario, media y peor caso de EQf(1), mínimo de EQf(k>1), J, EQa y operaciones. Desempate: mayor mínimo de EQf(k>1), luego mayor J medio entre escenarios con igual escala/configuración, finalmente criterio estable de simplicidad (preferir suelo constante desde k=2 si persiste empate). Documentar diferencias y tolerancias; identificar alternativas no dominadas (protección inicial, margen posterior y J) sin imponer una ponderación adicional. No elegir por media si existe un escenario que incumple. Si ninguna candidata es elegible, informar claramente que no se ha encontrado una trayectoria que cumpla en el conjunto; no suavizar el requisito sin autorización.

Verificar si EQf(1) realmente es el mínimo de cada solución. Una solución óptima alternativa puede cambiar EQf: documentar reproducibilidad, no atribuir garantías sobre todas las soluciones óptimas si solo se evalúa la solución devuelta.

## 4. Catálogo inicial de trayectorias

Todos los valores en las unidades de EQ utilizadas por el modelo; confirmar que coinciden con la notación del usuario. Identificadores permanentes, descripción y objetivo. Los cuatro candidatos del propietario se ensayan sin alterarlos. Las demás trayectorias son propuestas de investigación, no resultados conocidos.

| ID | Tf(1), Tf(2), Tf(3), Tf(4), Tf(5) | Descripción |
|---|---|---|
| T00 | -12, -12, -12, -12, -12 | Referencia histórica a verificar. |
| T01 | -2, -2, -2, -2, -2 | Suelo constante más exigente (usuario). |
| T02 | -1, -1, -1, -1, -1 | Suelo constante cercano a cero (usuario). |
| T03 | -1, 1, 3, 5, 7 | Suelo creciente exigente (usuario). |
| T04 | -1, 0, 0, 0, 0 | Recuperación desde k=2 (usuario). No exige positividad estricta. |
| T05 | -2, 0.01, 0.01, 0.01, 0.01 | Protección inicial -2 y suelo posterior positivo mínimo (epsilon). |
| T06 | -1, 0.01, 0.01, 0.01, 0.01 | Protección inicial -1 y suelo posterior positivo mínimo (epsilon). |
| T07 | -0.5, 0.01, 0.01, 0.01, 0.01 | Probar si puede reducirse aún más la pérdida inicial. |
| T08 | 0, 0.01, 0.01, 0.01, 0.01 | Probar si es factible suelo no negativo desde k=1. |
| T09 | -1, 0.5, 0.5, 0.5, 0.5 | Colchón positivo moderado, constante. |
| T10 | -1, 1, 1, 1, 1 | Colchón positivo mayor, constante. |
| T11 | -1, 0.5, 1, 1.5, 2 | Rampa positiva suave. |

En T05–T08, 0.01 representa epsilon propuesto y se sustituye por el epsilon aprobado si fuese distinto. Conservar exactos T01–T04; T00 se ejecuta aun si el valor histórico no era universal, indicando que es referencia. No suponer que un suelo negativo obliga a obtener EQ negativo. No asumir que una rampa más exigente es mejor: puede reducir la factibilidad, J o aumentar la necesidad de posiciones.

## 5. Escenarios y diseño controlado

Reutilizar los problemas congelados del experimento anterior, sin cambiarlo ni importar un módulo con efectos ejecutivos. Propuesta: los escenarios equivalentes a EXP-01…EXP-08 (tendencias alcista/bajista, dos alternantes, mixta, compra anterior, venta anterior y historial mixto), si se verifican correspondencias y horizontes. No reutilizar como casos independientes aquellos cuya única diferencia era el suelo de fallo (p. ej. casos deliberadamente infactibles); el suelo ahora es la variable experimental. Si alguno tiene horizonte distinto, fijar un equivalente N=5 con aprobación previa. Mantener todos los demás parámetros idénticos dentro de cada escenario; cada solve parte de un estado nuevo independiente, sin aplicar decisiones del anterior.

Batería inicial propuesta: 12 trayectorias x 8 configuraciones = 96 resoluciones individuales, sin comparación entre modelos ni multiplicación por modos. Si el catálogo real es distinto, presentar matriz y conteo antes de aprobar. Reservar un conjunto de validación adicional distinto, con escenarios de precios/estados previos no usados para seleccionar el suelo; proponer en auditoría, sin mezclarlo con la selección. Los resultados describen cobertura de los casos, no cobertura probabilística ni garantía fuera de estos.

## 6. Búsqueda dirigida del mayor suelo inicial común

La familia base para investigar el objetivo es Tf=(x, epsilon, epsilon, epsilon, epsilon), porque impone positividad posterior con la menor restricción aprobada. A diferencia de T03, no exige crecimiento innecesario. Es una hipótesis de diseño, no la mejor trayectoria numérica demostrada.

1. Evaluar la matriz explícita. Luego buscar el valor máximo factible de x para todos los escenarios de selección. Para epsilon fijo y restantes datos fijos, elevar x solo puede reducir (o mantener) el conjunto factible; verificar que la estrategia lo aplica realmente así. La factibilidad conjunta significa que cada escenario tiene solución factible, independientemente de los demás.
2. Obtener intervalo inferior factible y superior infactible con pruebas que incluyan los valores -12,-2,-1,-0.5,0 y, si es posible, valores positivos. Si no hay extremo inferior factible, relajar solo x hasta un límite inferior justificable a partir del modelo o presupuesto aprobado; si sigue sin haberlo, informar. Si no hay cota superior comprobada, ampliar hasta una cota justificada o presupuesto y no afirmar haber encontrado el máximo. No confundir TIME_LIMIT, error, estado desconocido o ausencia de certificado con infactibilidad probada.
3. Cuando la factibilidad sea monótona y exista un intervalo certificado, bisecar x con resolución propuesta 0.01 (ajustar a lotes/unidades/tolerancias aprobadas). Si hay granularidad, usar búsqueda discreta apropiada. Guardar en memoria todos los x probados, estado por escenario, W1, margen posterior, J, intervalo final y número real de solves. Evitar duplicados reutilizando solo resultados con entradas idénticas. Acotar iteraciones por presupuesto aprobado; no fabricar estados.
4. Reejecutar el finalista T*=(x*,epsilon,epsilon,epsilon,epsilon) en todos los escenarios y verificar magnitudes/holguras reales. Si se alcanza un x factible y otro infactible a distancia <= delta, informar que el máximo suelo inicial común está acotado por ese intervalo bajo las hipótesis del experimento. Esto no implica que todos los EQf(1) devueltos sean iguales a x, ni prueba un óptimo universal. Para comparación de óptimos, exigir status óptimo.
5. Con el máximo suelo inicial encontrado, explorar su vecindad y perfiles posteriores constantes/rampa (ej. q=0.5,1,2 y rampas suaves) para aumentar margen posterior sin sacrificar el criterio primario más allá de tolerancia; si se necesitan menores valores de x, mostrar explícitamente el compromiso. Probar también el finalista en el conjunto reservado sin reajustar; si falla, no ocultar el fracaso ni declararlo generalizable.
6. Si la hipótesis de monotonicidad no se cumple en código, utilizar barrido discreto acordado y documentar limitación. No modificar la formulación, crear otra estrategia ni introducir optimización continua externa sin aprobación.

El criterio primario usa EQf real, no solo el valor nominal x del suelo. La búsqueda de factibilidad certifica la frontera de suelo dentro de la familia estudiada; la clasificación final usa W1 real, requisitos de positividad y desempates aprobados. No confundir muestras de un solver con un certificado de optimalidad global fuera de la familia o ante estados indeterminados.

## 7. Script e informe

Crear exclusivamente un nuevo script Python en experiments/001-differences_solver/experimentos_seleccion_trayectoria_fallo.py (ruta expresamente indicada por el propietario; si no existe o difiere de una carpeta previa, informar en el plan y no renombrar o crear una carpeta duplicada sin aprobación). Un catálogo interno numerado de escenarios y trayectorias, ejecución individual y de matriz, búsqueda, evaluación, gráficos e informe; reutilizar utilidades existentes sin duplicar implementación de solver/estrategia. CLI propuesta: sin argumentos ejecuta matriz y búsqueda; --trayectorias T01 T03, --escenarios 01 06 permiten pruebas parciales; no declarar elección global de una ejecución filtrada. --help documenta cómo ejecutar. No modificar el primer experimento.

Salida: experiments/001-differences_solver/resultados/seleccion_trayectoria_fallo/<id_ejecucion>/informe.docx. Un solo Word editable con toda la batería, no generar MD, JSON, CSV u otros archivos de resultados persistentes en ejecución correcta. Conservar resultados estructurados en memoria. Incluir:
- objetivos, contexto, unidades, pesos, tolerancias, escenarios y datos de entrada efectivos, trayectorias, versiones, comandos, commit/diff relevante y cobertura;
- tabla global de todos los pares trayectoria-escenario con status, EQf(1), mínimo EQf posterior, EQf completo, J, elegibilidad; tabla agregada y clasificación de trayectorias;
- secciones numeradas con descripción y gráfico real de ForexDrawing para cada combinación explícita con solución (solo DifferencesSolver); rótulos EQa/Ta y EQf/Tf, Ta ausente como "-", precios, posiciones y cierres; casos sin solución explicados;
- tabla completa de iteraciones de búsqueda dirigida (no generar un gráfico por cada prueba interna de bisección: son sondas numéricas, no casos de estudio gráficos). Sí generar figuras del finalista, referencias y variantes de compromiso elegidas, además de escenarios de validación con solución. Explicar esta distinción y el conteo real de figuras.
- tablas y gráficos del ganador/alternativas, intervalo certificado o limitación, comparación con -12, hipótesis k=1 mínimo, justificación de selección y limitaciones, incluyendo cualquier caso que falle;
- comentarios editables por experimento y conclusiones generales del usuario.

### Resumen de decisión obligatorio al principio del Word

El informe debe permitir decidir sin recorrer todos los gráficos. Incluir una ficha de decisión con:
1. Trayectoria candidata mejor respaldada exactamente expresada [Tf(1),...,Tf(5)], unidades, epsilon y reglas de selección, o conclusión de que no se ha encontrado ninguna que cumpla.
2. Comparativa numérica frente a T00 y los cuatro candidatos del propietario, con peor EQf(1), mínimo EQf posterior, casos óptimos/elegibles/no elegibles, J y holguras. Identificar con número y descripción el escenario que limita el suelo inicial, y qué restricciones son activas si se puede verificar.
3. Separar frontera de suelo factible certificada, mejor EQf real observado y limitación del muestreo. Mostrar intervalo de búsqueda, tolerancia, presupuesto consumido y todos los estados no concluyentes. Si una variante aumenta margen posterior a costa de EQf(1) o J, cuantificar el compromiso.
4. Presentar resultados de selección y validación reservada por separado; indicar en cuáles se verifica k=1 como menor EQf. No declarar el candidato apto de forma general si falla en validación. Si varias alternativas son razonables, exponer sus diferencias y recomendar solamente dentro del criterio y la evidencia experimental aprobados.
5. Conclusión técnica clara y apartado editable «Decisión del propietario», sin rellenar la decisión por él. No cambiar parámetros de otros módulos ni iniciar un backtest.

Ordenar las figuras y las tablas por número de escenario y trayectoria para que puedan localizarse desde el resumen. Usar títulos de Word nativos y pie por figura. Registrar precisión/documentación suficiente para reproducir los experimentos exclusivamente a partir del Word y el script, sin archivos adicionales.

Mantener los principios de SPEC-006C v0.6 y SPEC-007A. Incrustar figuras en Word; si se necesitan PNG temporales, usar carpeta exclusiva del run, comprobar documento, relaciones de imágenes, recuento y cobertura, y borrar PNG solo tras éxito. Ante error de creación o validación, conservar evidencia de diagnóstico e informar. No borrar outputs anteriores o archivos del usuario, no sobrescribir comentarios.

## 8. Criterios de aceptación

| ID | Criterio |
|---|---|
| TF-01 | Auditoría del origen de -12 y catálogo real con evidencia o incertidumbre explícita. |
| TF-02 | Solo DifferencesSolver/SUMA_PONDERADA, Ta None, N=5, comparación controlada e independiente. |
| TF-03 | Cuatro trayectorias del usuario exactas, referencia y candidatas adicionales numeradas y descritas. |
| TF-04 | Cada solución incluye EQf nodal real, Tf, holguras, J, operaciones, estados y comprobación de positividad posterior; no confundir cero con positivo. |
| TF-05 | Ranking externo reproducible, peor escenario como criterio primario propuesto; no seleccionar trayectoria que falla en selección; verificar hipótesis de k=1. |
| TF-06 | Búsqueda acotada documentada con clasificación de estados, intervalo/tolerancia o limitación explícita, validación independiente y análisis de óptimos alternativos. |
| TF-07 | Un único script y Word autosuficiente con gráficos y comentarios; limpieza segura, sin otros ficheros persistentes tras éxito. |
| TF-08 | Preservación del experimento anterior, estrategia, modelos y dibujo; pruebas de funciones de evaluación, selección, filtros y salida temporal. |
| TF-09 | Conclusión concreta: mejor trayectoria observada y sus valores/escenarios, o inexistencia de candidata que cumpla; no inventar resultado ni garantía. |

Seguir SDD: presentar plan, parámetros y presupuestos; esperar aprobación; implementar y ejecutar tests y batería autorizados; revisar diff y documentar resultados reales. No instalar nuevas dependencias, hacer commit/push ni conectar cuentas reales sin autorización. No afirmar que hay una trayectoria óptima sin resultados. No modificar la spec anterior ni crear skill en esta fase. No iniciar, ejecutar, diseñar ni modificar el backtest; el informe es la frontera del alcance.
