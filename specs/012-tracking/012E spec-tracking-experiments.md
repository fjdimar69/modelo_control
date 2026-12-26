# SPEC-012E — Motor de experimentación e informes de seguimiento

Proyecto: modelo_control | Versión 1.0 | Ubicación: specs/012-tracking/spec-tracking-experiments.md | Prerrequisitos: 012A–012D superadas

## 1. Objetivo y alcance

Ampliar la capacidad de experimentación validada en 011B para los tres modos, con un único informe Word por campaña, gráficos de cada instante y de la evolución de Market; añadir el gráfico de equity real, EQ(0) y objetivo del ciclo para ProfitTargetTracking. Facilitar depuración manual, no probar rentabilidad ni lanzar velas masivas.

Preservar BackTest, ControladorMPC y sus archivos/tests, solvers, estrategia, generadores, Market, predictor y policies aprobadas. Reutilizar el engine evaluate_backtest.py de experiments/002-backtest y sus utilidades públicas si es viable SIN alterar el comportamiento existente. Propuesta: nuevo módulo experiments/002-backtest/evaluate_backtest_tracking.py que actúe como adaptador/engine de las nuevas clases y reutilice utilidades comunes, sin reimplementar la lógica de control. Si es preciso agregar un punto de extensión al motor anterior, proponerlo para aprobación y mantener regresiones. No cambiar experimentos previos.

Leer AGENTS.md, contratos y resultados 011A/B y 012A–D. Revisar git status, API real, dibujos y generación Word. Presentar configuración de campañas, diseño del nuevo gráfico, formato, tests y plan antes de editar. Esperar aprobación; confirmar estrategia, objetivo, generadores, R, spread, escala, lotes y U aprobados, sin deducir valores económicos arbitrariamente.

## 2. API y configuración

E-01. Una API importable sin efectos laterales que recibe instancias/factorías configuradas de TrackingPolicy y componentes reales, estrategia (objetivo dentro de ella), generadores opcionales según contrato, predictor, N, M, histórico, precio inicial, R/spread/unidades, límites/rejilla, caminos explícitos o enumeración corta, directorio de resultados y open_word. U pertenece a ProfitTargetTracking; no agregarlo al solver ni exigirlo a otras políticas. Cada escenario independiente comienza desde estado limpio según configuración; Market se conserva dentro del escenario. Predictores controlados y pruebas con dobles solo para tests separados, no reportados como campañas reales.

Reutilizar series de velas y modo sin interfaz gráfica de 011A/B. Ejecutar realmente BackTestTracking y ControladorMPCTracking, no simular su comportamiento en el script. Reutilizar datos o figuras del ProblemaSolver/ResultadoSolver efectivos. No reoptimizar solo para dibujar. Exponer comandos reproducibles desde la raíz y devolver ruta del DOCX, estados, recuentos, incidencias y apertura. No crear un script por configuración o modo.

## 3. Catálogo de campañas de referencia

E-02. Configuración de referencia de precios: BID inicial 1.25000, R=0.00100, spread=0.00012, N=5, parámetros reales de 011B confirmados. Patrón de predictor fijo alcista/bajista u otros compatibles, independiente de velas futuras. M es número de observaciones reales, M-1 movimientos. No confundir horizonte con longitud del backtest. Usar escenarios numerados y descritos, orden estable.

Propuesta de catálogo (ratificar en plan): ejecutar de forma acotada los siguientes bloques, cada uno dentro de la misma campaña Word.
- R01–R08: MPC clásico, M=3, los cuatro caminos reales SS, SB, BS, BB con patrón alcista y bajista; repetir referencia de 011B.
- S01–S06: SuccessPath, caminos orientados a primer fallo, varios aciertos seguidos de fallo, último acierto, fallo en k=N y sus simetrías. Incluir M>=N+1 para un caso de fin de horizonte y M>N+1 para observar la continuación.
- P01–P08: ProfitTarget, U bajo y U alto aprobados, caminos favorables y con fallos, al menos un caso de varias reoptimizaciones en un ciclo y un caso con oportunidad de recoger beneficio y empezar otro ciclo. Usar M suficiente para el objetivo acotado (p.ej. 6–12 instantes si el propietario ratifica); incluir también final de campaña con ciclo abierto si aparece.

Estas cantidades de S/P son propuestas, no obligación de inventar resultados: concretar caminos/duraciones en el plan y justificar cobertura. No enumerar exponencialmente todos los caminos de escenarios largos ni cruzar parámetros sin solicitud. Obtener U de forma expresa en función del máximo lote, sin cambiar objetivos o restricciones para obtener liquidaciones. Un umbral no alcanzado es un resultado válido. Si el solver real no produce apertura/cierre/umbral previsto, registrar cobertura no ejercitada y diferenciar de fixtures que sí verifican esa transición. Documentar el número efectivo de escenarios, ciclos, planes, aciertos/fallos, liquidaciones e incidencias.

## 4. Informe Word

E-03. **Un único DOCX por campaña**, no uno por modo/escenario/instante. Mantener formato escueto, orientación apropiada, buen tamaño de imágenes, descripciones e IDs. Cabecera con configuración efectiva (modo, estrategia y objetivo, generadores, U si aplica, N, M, R, spread, escala, volumen, versión código/estado local y timestamps sintéticos). Por escenario: breve descripción de movimientos/patrón, evolución cronológica, gráficos. Sin tablas extensas, análisis financiero, conclusiones automáticas ni informes auxiliares.

Para cada i, mostrar:
- i, C y O, k observado y/o nuevo k=0, acierto/fallo/fin/umbral, decisión real y motivo.
- Valoración real antes y después, operaciones realmente ejecutadas (incluidos tickets/lotes/cierres o sin operaciones comprobadas). Cuando haya reinicio: distinguir liquidación, nueva referencia y nuevo k=0 en ese mismo i.
- Gráfico ForexDrawing del plan que corresponde a la decisión. Si se optimiza, usar problema/resultado recién obtenido. Si se sigue un nodo, reutilizar la figura del plan activo con identificación inequívoca del nodo seguido; no representar una optimización nueva que no ocurrió. Si se abandona un plan por fallo, horizonte o umbral, indicar el motivo y nodo observado, y mostrar el nuevo plan si existe; se admite referencia inequívoca a figura anterior sin duplicarla en esa misma página.
- Si no hay solución/gráfico, identificar error y datos reales disponibles; nunca rellenar con cifras o figuras ficticias.

Al terminar cada escenario, gráfico EquityDrawing de PL, EQ y BN acumulado reales de cada i (fase final tras operar), respetando unidades, sin forzar cierre final. Conservar diseño existente de ForexDrawing y EquityDrawing. No introducir histogramas ni modificar sus gráficas para otros consumidores.

## 5. Nuevo gráfico de ProfitTargetTracking

E-04. Crear un dibujador nuevo compatible con drawing (nombre propuesto ProfitTargetDrawing), independiente de la policy y de Market. Reutilizar convenciones de matplotlib/drawing existentes; no sustituir el gráfico de mercado ni alterar dibujos originales. Consumir registros de 012A/D, no recalcular lógica del controlador.

Representar:
- Eje x: instante real lógico i.
- Eje y: equity real en unidades del proyecto.
- Curva de EQ real observado ANTES de ejecutar las decisiones del instante, con marcadores en instantes discretos. Opcional segunda curva EQ después de operar o marcadores diferenciados, claramente etiquetados; recomendada para distinguir coste de la nueva apertura.
- Segmento horizontal por ciclo de EQ_ref (EQ(0) medido antes del primer k=0).
- Segmento horizontal por ciclo de objetivo absoluto EQ_ref + U.
- Marcadores o anotaciones legibles de aciertos, fallos, reoptimizaciones, inicio/fin de ciclo y liquidaciones por U.
- Diferenciar comprobación efectiva del umbral solo en aciertos, de un cruce en fallo sin liquidación. No inferir un cruce entre muestras como evento.
- En la liquidación y reinicio en el mismo i, mostrar punto de comprobación del ciclo anterior, cambio de referencia/objetivo del nuevo ciclo en ese mismo i y, si se muestra, EQ posterior al nuevo k=0. No desplazar artificialmente el nuevo ciclo a i+1. Utilizar segmentos/markers con fases ordenadas; las etiquetas han de permitir distinguir puntos coincidentes.
- Si termina con ciclo activo, mostrarlo como abierto. Ausencias/errores como huecos o avisos, nunca cero inventado.

Ejemplo ilustrativo, no datos de campaña: C0 EQ_ref=0, U=4, objetivo 4; EQ observado en i=1 -1.12 tras fallo y nuevos planes, i=2 3.90, i=3 acierto EQ=4.00. Liquidación en i=3, C1 EQ_ref=4, objetivo=8 desde i=3; si k=0 abre y reduce EQ a 3.88, distinguir ambos valores. Dibujar tramos de referencia que no cambian al reoptimizar dentro de C0. No mostrar objetivo/umbral ficticio en otros modos.

Un gráfico adicional por escenario ProfitTarget, además de ForexDrawing y EquityDrawing. Emplear tamaño, escala y leyenda que permitan lectura e interpretar cada reinicio. Validar visualmente al menos una figura de ciclos sucesivos, un fallo con equity por encima de U sin liquidación (fixture si no se obtiene de solver real), y un ciclo inconcluso.

## 6. Errores, archivo y apertura

E-05. Precios no clasificables durante seguimiento e infactibilidad son errores críticos; informar causa, escenario, referencias de plan y estado, invalidar el escenario y no fabricar gráficos. Campaña con error puede generar Word de diagnóstico con aviso inequívoco de NO VALIDADA, no un informe presentado como resultado satisfactorio. No corregir modelos o cambiar datos automáticamente. Otros escenarios independientes pueden producir evidencia diagnóstica.

E-06. Ruta propuesta experiments/002-backtest/resultados/tracking/<id_ejecucion>/informe.docx, sin sobreescribir previos. Incrustar imágenes, en memoria o directorio temporal exclusivo. Guardar/cerrar, verificar DOCX, identificación de escenarios y figuras internas, legibilidad si el entorno permite renderizar. Eliminar únicamente imágenes temporales binarias de esta ejecución después de verificar. No generar informes Markdown, resultados.json, CSV, PDF o PNG permanentes; documentación técnica de 012F/G aparte. Si falla la generación, conservar evidencia imprescindible y no presentar el documento incompleto como definitivo. Un informe de diagnóstico válido puede abrirse etiquetado como tal.

Abrir Word una vez automáticamente tras verificación y limpieza, según 011B, con ruta segura y sin abrir durante tests. open_word=False desactiva apertura. Si entorno no permite abrir, mostrar ruta absoluta y motivo, no confundir solicitud con confirmación de ventana. No instalar software ni modificar asociación.

## 7. Tests y aceptación

Crear tests/experiments/test_backtest_tracking_experiments.py y tests de dibujo específicos siguiendo la organización existente.
- E-T01: selección de modos/configuración, objetivos de estrategia no modificados, U solo en ProfitTarget.
- E-T02: catálogo, IDs, precio y conteo real de i, ciclos y planes; mismo estado dentro de escenario e independencia entre escenarios.
- E-T03: registros/figuras originales, no nueva optimización para dibujar, distinción plan seguido y nuevo plan.
- E-T04: DOCX único, todos los escenarios/bloques identificados, figuras incrustadas, gráficos existentes y nuevo gráfico adicional solo en ProfitTarget.
- E-T05: gráfico de U: referencia/objetivo constantes dentro de C, cambio mismo i en reinicio, EQ previo/posterior distinguido, ausencia de umbral en fallos, fin sin logro.
- E-T06: fallos/infeasibilidad simulados, diagnóstico no validado, ausencia de datos no convertida en cero.
- E-T07: limpieza, rutas únicas, apertura simulada después de verificación y limpieza, no apertura si desactivada.
- E-T08: ejecución real de la campaña aprobada y regresiones 011B/012A–D; inspección visual real si disponible.

Entregar comandos de invocación, configuración exacta, tests y resultados, recuentos, errores, cobertura no ejercitada, ruta y estado de apertura. 012F/G documentarán posteriormente lo implementado. No crear skill ni hacer commit/push.
