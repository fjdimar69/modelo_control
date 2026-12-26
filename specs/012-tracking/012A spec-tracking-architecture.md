# SPEC-012A — Arquitectura extensible de seguimiento

Proyecto: modelo_control | Versión 1.0 | Ubicación: specs/012-tracking/spec-tracking-architecture.md

## 1. Objetivo y restricciones

Crear una arquitectura nominal nueva, paralela a BackTest y ControladorMPC, para desacoplar el seguimiento temporal de la optimización matemática. Usar el patrón Strategy. Esta spec crea la infraestructura común; las políticas concretas se implementan en 012B, 012C y 012D. No crear todavía la skill ni ejecutar campañas de inversión reales.

**Invariante de toda la serie 012: NO modificar las clases BackTest ni ControladorMPC, sus archivos de implementación, comportamiento ni tests existentes.** Conservarlas como referencia validada de 011A/011B. No modificar DifferencesSolver, SolverEstrategia, estrategias concretas, generadores, PredictorBase, Market, common, backtest robusto, FullDifferencesSolver, MultiDifferencesSolver o TripsSolver. Reutilizar interfaces existentes. Cualquier impedimento que exija alterar un contrato protegido debe exponerse y aprobarse por separado, no resolverse unilateralmente. No copiar toda la arquitectura antigua ni acceder a sus atributos privados para acoplar la nueva. Preferir composición frente a herencia de BackTest y ControladorMPC.

## 2. Auditoría previa y diseño

Leer AGENTS.md, specs 011A/011B, documentación y tests vigentes; revisar git status, commit y trabajo local. Localizar la implementación real de BackTest, ControladorMPC, DifferencesSolver y resultados por nodo, AdaptadorLP, Market, PredictorBase, generadores, registros y dibujadores. Revisar la evidencia de 011A y 011B y las pruebas efectivamente ejecutadas. No asumir firmas o nombres de módulos de una versión antigua.

Presentar antes de editar el diagrama de dependencias, clases, firmas, archivos, ciclo de vida, adaptación de posiciones, contratos de precio y unidades, mecanismo de captura y tests. Esperar autorización conforme a AGENTS.md.

Clases nuevas propuestas (ajustar rutas al árbol real sin crear paquetes duplicados):
- BackTestTracking: en el paquete real de backtest. Itera velas y entrega cada instante real al nuevo controlador. Mantiene el comportamiento temporal y causal de la referencia.
- ControladorMPCTracking: en el paquete del controlador o módulo nuevo coherente. Orquesta valoración, predictor, generadores, solver, ejecución y registros. Recibe una instancia de TrackingPolicy.
- TrackingPolicy: clase base abstracta nueva, preferiblemente en un paquete tracking dedicado.
- TrackingContext, CycleState, OptimizationPlanState y TrackingDecision: contratos/estructuras nuevos o equivalentes, evitando duplicación de DTO existentes.
- Ejecutor o adaptador de operaciones por nodo si el contrato actual lo requiere: componente nuevo reutilizado por todas las políticas, no tres ejecutores distintos.

La primera entrega puede incluir un doble de policy en tests para ejercer el flujo común. No publicar una política incompleta como modo funcional; en 012B se conectará el modo clásico concreto.

## 3. Contrato Strategy

REQ-A01. Policy recibe un contexto de consulta con datos reales y del plan activo, y devuelve una decisión explícita, con motivo y nodo cuando proceda. No llama a Market, predictor, solver o dibujadores, no abre/cierra posiciones ni modifica variables de optimización. No debería depender de la clase concreta de estrategia LP. El controlador no contiene ramas por nombre de policy ni isinstance de las políticas concretas.

Acciones semánticas propuestas, nombres concretos a acordar:
- START_PLAN / REOPTIMIZE: crear plan desde el estado real, ejecutar solo k=0; indicar si comienza nuevo ciclo o continúa el actual.
- EXECUTE_NODE: aplicar exactamente las operaciones de un nodo de acierto del plan activo.
- CLOSE_AND_RESTART: liquidar posiciones, terminar ciclo, establecer una nueva referencia y crear nuevo plan, todo en el mismo i.
- ERROR: invalidar ejecución indicando causa, nunca operar usando una decisión anterior.
- HOLD solo si alguna futura modalidad lo exige expresamente; no utilizarlo como sustituto silencioso de un error.

Separar acciones de estados, causas y metadata. Validar combinaciones legales en el ejecutor común. Un nuevo modo se implementa en una clase nueva con la API común, sin modificar el controlador. Evitar construir estructuras puramente decorativas: justificar cada campo con consumidor y test.

## 4. Estados y cronología

REQ-A02. Separar i (instante real), k (índice relativo al plan), ID de ciclo y ID de plan. Un nuevo plan siempre tiene k=0 y origen físico/lógico conocido. Para MPC clásico, un ciclo por optimización; para SuccessPath, un ciclo por plan; para ProfitTarget, un ciclo de recogida de beneficio puede abarcar varios planes. Identificadores estables por ejecución, sin reutilización ni mezcla entre escenarios.

CycleState: identificador, instante de inicio, referencia EQ(0) real antes de ejecutar k=0 cuando proceda, estado y motivo de fin. En ProfitTarget mantener esa referencia a través de reoptimizaciones hasta una liquidación por umbral; no confundirla con el equity contemporáneo ni con la referencia de Ta/Tf.

OptimizationPlanState: ID, ciclo asociado, origen i/timestamp, horizonte N, problema/solución real, nodo relativo alcanzado, ramas previstas, estado, vínculos inmutables de posiciones virtuales a tickets reales y evidencia de ejecución. No copiar objetos del backend indiscriminadamente. Market es la única fuente de posiciones y magnitudes efectivamente realizadas.

REQ-A03. En cada i: obtener precio e histórico causal, valorar Market antes de operar, determinar evento según el plan activo si procede, consultar policy, ejecutar decisión, valorar/registrar estado posterior. Al crear un plan, usar predictor, generadores y solver reales con posiciones restantes y BN real. Aplicar k=0 una única vez. Continuar un plan no vuelve a llamar predictor/solver ni regenera trayectoria. Una acción con reinicio o reoptimización se completa en el mismo i; no procesar el recién creado k=0 como un nuevo acierto ni iniciar bucles de reinicios. Error y última vela no autorizan liquidación artificial.

REQ-A04. En los modos que siguen planes, clasificar el precio observado contra Pka y Pkf del plan activo para el k esperado. Utilizar la representación/ticks/tolerancia de precio aprobada y documentada; no confundir unidades, ni escoger rama por PL, ni estimar por cercanía. Precios ambiguos, fuera de ambos nodos, inexistentes, saltos incompatibles o incoherencia temporal son ERROR. No interpretar un precio fuera del árbol como fallo convencional ni reoptimizar para ocultarlo. En el MPC clásico la clasificación no gobierna la decisión; preservar su contrato para precios válidos.

## 5. Ejecución y estados excepcionales

REQ-A05. Auditar que ResultadoSolver expone aperturas/cierres de cada k en acierto y las referencias a posiciones anteriores y nuevas. Traducirlas al Market con un ejecutor común. Identidad de posición no equivale a índice actual de una lista mutada. Usar mapeo estable: posición previa del problema a ticket real; apertura en k a ticket efectivamente creado; cierres parciales conservan ticket y cantidad restante, cierres totales invalidan referencia para nuevos cierres. No ejecutar dos veces un nodo, ni aplicar órdenes del plan abandonado o de una rama no observada.

Reconciliar PL, delta BN y EQ reales con la solución en la misma fase, precio y unidad cuando se ejecuta exactamente un nodo planificado. Respetar BN acumulado y semántica real de BN de ResultadoSolver. No imponer igualdad entre un EQ teórico posterior a operaciones y un EQ real previo. Para liquidación explícita, utilizar Market y verificar colección abierta vacía, PL=0 y BN/EQ coherentes; conservar historial y BN. No reiniciar Market.

REQ-A06. Precio fuera del árbol cuando se sigue un plan, infactibilidad, ausencia de solución utilizable, error de ejecución, desajuste crítico de tickets/volúmenes o reconciliación: errores, no eventos normales. Detener el escenario de forma segura, conservar los hechos ya realizados y registrar IDs, i/k, precio, ambas ramas si disponibles, estado de mercado, configuración, problema/estado del solver y causa. No fabricar resultados, relajar restricciones, reintentar como si nada, reutilizar un plan inválido ni prometer atomicidad si Market no la ofrece. Los casos con errores inyectados sirven para probar detección; una campaña nominal con estos errores no está validada. Otros escenarios realmente independientes podrán ejecutarse para diagnóstico, sin declarar éxito global. El objetivo es que esos errores no aparezcan en las campañas finales; no afirmar garantía universal sin demostración.

## 6. Captura y extensibilidad

REQ-A07. Registrar cada i, incluso errores, con estados antes/después, plan/ciclo, k, evento (inicio/acierto/fallo/fin/umbral/error), operaciones propuestas y ejecutadas, tickets, motivo, estado de solver cuando se optimiza, inputs y solución o referencias estables a ello. En cada replanificación preservar el plan anterior para depuración. Para ProfitTarget incluir EQ de referencia, U, objetivo absoluto, delta observado cuando se comprueba, liquidación, cambio de referencia, acciones y fases ordenadas aun cuando sean en el mismo i.

Reutilizar ForexDrawing y EquityDrawing mediante sus interfaces, sin show bloqueante. Permitir captura o reconstrucción fiel, sin re-resolver. BackTestTracking no obliga a dibujar; experimentos posteriores serán consumidores de los registros.

REQ-A08. Mantener separación entre política, generación de problema/objetivo, ejecución y presentación. Preservar todos los contratos de 011A sobre causalidad, valoración, escala, volumen, snapshots, None vs cero, histórico y horizonte. No añadir una política en SolverEstrategia ni hacer depender el predictor de precios futuros.

## 7. Tests y aceptación

Ubicación propuesta tests/tracking; confirmar framework existente. Ejecutar:
- A-T01: una policy de prueba solicita plan nuevo, continuar y replanificar; demuestra independencia del controlador respecto a clases concretas.
- A-T02: índices i/k, IDs y transiciones, estados y snapshots inmutables.
- A-T03: clasificación exacta acierto/fallo, fuera del árbol, ambigüedad y precio/timestamp inconsistente.
- A-T04: aplicación determinista de decisiones k=0 y de nodos posteriores con varias posiciones previas/nuevas, compra/venta, cierre parcial y total; mapeo estable.
- A-T05: una reoptimización en el mismo i; nodo previo no repetido; liquidación y k=0 nuevo ordenados sin nueva observación.
- A-T06: control de infactibilidad y errores; no aplicar planes antiguos ni falsear valores.
- A-T07: reconciliaciones manuales de Market de 011A, continuidad y causalidad.
- A-T08: captura sin GUI; referencias de problema/resultado originales; independencia de instancias.
- A-T09: ejecutar regressiones relevantes de las clases originales; git diff demuestra intangibilidad.

Entregar infraestructura funcional con tests de contrato, código legible, diagrama/contrato breve del diseño en la respuesta y los archivos nuevos identificados. No generar los docs definitivos de 012F/G todavía. Comunicar impedimentos y pruebas realmente ejecutadas. No commit/push sin autorización.
