# SPEC-011A — Depuración técnica de BackTest y ControladorMPC

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-23 |
| Ubicación | specs/011-backtest-debug/spec-backtest-debug.md |
| Alcance | Predictor fijo de depuración, ciclo nominal BackTest–ControladorMPC–DifferencesSolver–Market, trazabilidad y tests deterministas |
| Horizonte de referencia | N=5 |
| Duración de referencia | Tres ciclos de control, i=0,1,2 (índice lógico) |
| Fase siguiente | SPEC-011B: experimentos de tres instantes e informe gráfico; skill después de validar ambos |

## 1. Objetivo

Depurar el sistema de control predictivo nominal en escenarios sintéticos pequeños, antes de ejecutar backtests de miles de velas. Verificar los contratos entre predictor, generadores de trayectorias, controlador, solver, adaptador y mercado; comprobar que únicamente se ejecutan las decisiones de k=0 de cada optimización y que el siguiente ciclo recibe su estado real.

Ya existen la clase BackTest, el controlador, el modelo DifferencesSolver, las estrategias y los generadores de trayectorias. No rehacerlos ni cambiar la estrategia elegida por el propietario. El predictor definitivo todavía no está desarrollado: utilizar un predictor fijo y determinista de depuración que permita repetir los mismos patrones futuros en cada instante, independiente de las velas futuras reales.

Esta spec es exclusivamente de depuración técnica y tests. No crear todavía el motor de experimentos de BackTest, el informe Word, la skill de backtest, un predictor inteligente, ni un backtest de larga duración. No interpretar los resultados como evidencia de rentabilidad.

## 2. Auditoría inicial de solo lectura

Antes de editar:

- Leer AGENTS.md y las especificaciones/documentos vigentes. Consultar git status, rama, commit y cambios locales. Trabajar con la versión real local, no sustituirla por la versión publicada ni descartar cambios del propietario.
- Localizar BackTest, ControladorMPC y su ruta efectiva de ejecución nominal, PredictorBase, SerieVelasSimple o equivalentes, EstadoControlador, RegistroInstante, AdaptadorLP, Market, posiciones, common.Candle/Price, DifferencesSolver y ResultadoSolver.
- Inspeccionar estrategias y generadores actuales de Ta/Tf, sus contratos y documentación. Obtener del propietario o de una configuración previamente aprobada la estrategia y el generador de fallo seleccionados, sus parámetros y unidades. No escoger ni recalibrar una estrategia o una trayectoria nueva. Si falta esa decisión, preguntarla antes de la ejecución de integración.
- Localizar tests/backtest_test.py y otros tests de controlador, mercado, predictor, DifferencesSolver y trayectorias; identificar cuáles se descubren realmente, cuáles son ejemplos/deshabilitados y cuáles tienen firmas antiguas. No asumir que una prueba existente ha pasado.
- Inspeccionar las llamadas a ForexDrawing, EquityDrawing y PredictorDrawing y sus formas reales de mostrar, guardar y retornar figuras. No escribir un nuevo dibujador.

### Hallazgos a contrastar, no defectos actuales demostrados

En la revisión de GitHub de la rama main, commit 5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18 (18-12-2026), se localizaron:

| Referencia de esa versión | Observación que debe verificarse en el código local |
|---|---|
| src/back_test/backtest.py, ejecutar, líneas 55–91 | El rango de iteraciones exige histórico y margen de horizonte; obtiene el precio del cierre de la vela anterior. |
| src/mcpa/controlador.py, ejecutar, líneas 162–245 | Valora Market, construye estado, invoca predictor, calcula ramas y trayectorias, traduce posiciones y llama al solver. |
| src/mcpa/controlador.py, líneas 217–226 y 252–257 | PredictorDrawing y ForexDrawing se llaman directamente; revisar bloqueo, inicialización de datos auxiliares y dependencia exclusiva de depuración. |
| src/mcpa/controlador.py, líneas 246–277 | Una respuesta None no se registra como EstadoControlador y la ejecución factible registra magnitudes después de operar. |
| src/mcpa/controlador.py, líneas 301–336; src/mcpa/adaptador_lp.py | Aplicación k=0 y mapeo de posiciones LP pasadas a tickets; comprobar orden, identidad y cierres parciales. |
| src/mcpa/estado.py; src/market/market.py | Revisar si las referencias a Position son mutables y alteran snapshots históricos. |
| src/drawing/equity_drawing.py, draw_evolucion | Usa BN acumulado a partir de cierres por ciclo, PL y EQ posteriores; verificar BN inicial, ausencias y continuidad. |
| tests/backtest_test.py | Existe PredictorControlado; algunas pruebas no se descubren y la firma de construcción de controlador puede estar desactualizada. |

La versión publicada anterior no contiene necesariamente la estrategia, los generadores ni el motor experimental desarrollados durante los últimos días. No corregir un hallazgo si el código actual ya lo resuelve. Presentar una matriz de hallazgos confirmados, ya resueltos, pendientes y mejoras opcionales con evidencias de archivo/líneas.

## 3. Predictor fijo de depuración

### REQ-01. Contrato y responsabilidad

Crear o reutilizar una implementación fija de PredictorBase, nombre propuesto PredictorFijo, en el paquete real de predictores (propuesta src/predict_ia/predictor_fijo.py). Debe estar disponible para los tests y para los experimentos de la próxima spec. Si ya existe una clase equivalente que cumple el contrato, reutilizarla sin crear otra.

No modificar PredictorBase o los demás predictores para incorporar este comportamiento. La clase es únicamente una herramienta de depuración, no un algoritmo de predicción de mercado.

Respetar la firma existente de predecir(historial, precio_actual, n_horizonte), o su equivalente real. El predictor recibe el precio actual y devuelve N precios de acierto con bid/ask y sus tipos reales, sin incluir k=0. No calcula estrategias, trayectorias de equity, operaciones ni precios de fallo.

### REQ-02. Patrón repetido

Propuesta matemática a ratificar: «los mismos resultados en cada instante» significa el mismo patrón de direcciones e incrementos RELATIVOS al precio actual, no una lista de precios absolutos que permanezca inmóvil cuando cambia el precio.

Configurar una secuencia fija de N movimientos SUBE/BAJA, R positivo y spread. Para el horizonte de referencia N=5, admitir por lo menos SUBE cinco veces, BAJA cinco veces y patrones mixtos. No seleccionar patrón según el histórico, un contador de llamadas, el precio futuro real o el resultado de optimizaciones anteriores.

Para k=1,...,N:
    
    P_a(0) = bid_actual
    P_a(k) = P_a(k-1) + d[k] * R
    ask_a(k) = P_a(k) + spread

d[k] vale +1 para SUBE y -1 para BAJA. Conservar exactitud de precio, tipos y escala del proyecto. La representación concreta de las direcciones debe seguir las convenciones existentes. Validar que horizonte y longitud del patrón sean compatibles, y que R, spread y precios sean válidos según el contrato vigente. No acortar, repetir o rellenar silenciosamente un patrón mal configurado.

Ejemplo de referencia: R=0.00100, spread=0.00012, N=5, patrón SUBE en todas las componentes.

| Ciclo lógico i | Bid actual | Bids de acierto previstos k=1..5 |
|---:|---:|---|
| 0 | 1.25000 | 1.25100, 1.25200, 1.25300, 1.25400, 1.25500 |
| 1 | 1.25100 | 1.25200, 1.25300, 1.25400, 1.25500, 1.25600 |
| 2 | 1.25200 | 1.25300, 1.25400, 1.25500, 1.25600, 1.25700 |

En las pruebas con bajada o alternancia del precio real, el predictor mantiene ese patrón relativo. El hecho de predecir SUBE no obliga al mercado a subir.

Probar también un patrón fijo todo BAJA y uno mixto. Repetir llamadas con la misma entrada y con históricos diferentes; el resultado relativo será idéntico. No acceder a velas futuras ni modificar el histórico o los precios recibidos. Si el usuario desea más adelante una secuencia fija de predicciones distintas por ciclo, tratarla como un predictor controlado diferente, no como comportamiento implícito de PredictorFijo.

## 4. Cronología y configuración de la depuración

### REQ-03. Tres ciclos reales de control

Distinguir i (instante real del backtest) de k (instante relativo de una optimización). El índice lógico i=0,1,2 no obliga a modificar el índice físico de la serie de velas. Cada ciclo tiene N=5 futuros k=1..5 y ejecuta decisiones en k=0.

Datos sintéticos de referencia: precio bid inicial 1.25000 al iniciar el primer ciclo, R=0.00100, spread=0.00012 y fechas/timestamps sintéticos deterministas. Usar valores y unidades reales de common, Market y controlador; no confundir el volumen de referencia de la trayectoria con el máximo volumen permitido por posición. Conservar la configuración aprobada de estrategia y trayectoria de fallo. Usar Ta=None si la estrategia seleccionada no necesita trayectoria de acierto y el contrato lo admite. No sustituir None por ceros ni alterar el generador existente.

| Caso | Precio real | Bid en i=0 | Bid en i=1 | Bid en i=2 |
|---|---|---:|---:|---:|
| BT01 | SUBE–SUBE | 1.25000 | 1.25100 | 1.25200 |
| BT02 | SUBE–BAJA | 1.25000 | 1.25100 | 1.25000 |
| BT03 | BAJA–SUBE | 1.25000 | 1.24900 | 1.25000 |
| BT04 | BAJA–BAJA | 1.25000 | 1.24900 | 1.24800 |

Tres precios observados contienen dos movimientos. Un tercer movimiento exige una cuarta observación; no iniciar una cuarta optimización ni forzar una liquidación al finalizar i=2. Las operaciones que permanezcan abiertas al final se valoran al precio final según contrato. Un futuro caso con valoración posterior sin nueva optimización pertenece a otra ampliación.

Crear series de velas reales del tipo vigente, mediante SerieVelasSimple o fixture equivalente; no saltarse BackTest.ejecutar para las pruebas end-to-end. Preparar histórico suficiente antes del primer ciclo y, si el bucle lo exige, velas auxiliares posteriores para el margen de horizonte. Por ejemplo, si sigue vigente range(H, len(velas)-N), H=10 y N=5 implican 18 velas para exactamente tres iteraciones físicas 10,11,12. Confirmar la convención real de precios/velas y construir la secuencia para que el primer precio efectivo sea 1.25000. Las velas auxiliares no son ciclos adicionales ni entradas del predictor. Proponer un límite explícito de ciclos solo si es necesario, preservar el comportamiento normal de BackTest y requerir aprobación para cambiar su contrato.

Por cada escenario usar un Market, controlador, predictor y demás estado independientes. No heredar operaciones de un escenario a otro. Dentro de un escenario, conservar el mismo mercado y transmitir su estado a los ciclos sucesivos.

### REQ-04. Causalidad

En cada ciclo usar solo las velas completadas y el precio/timestamp conocidos en ese instante. No alimentar al predictor o a la trayectoria con el cierre, high, low ni resultado real de una vela aún futura. El acceso a precios reales futuros puede existir exclusivamente para dibujo/diagnóstico; debe quedar fuera del flujo de decisiones. Comprobar que se pueda ejecutar un ciclo sin necesidad de datos futuros reales para resolverlo.

Construir una prueba de independencia contrafactual: dos series con idéntico prefijo conocido al primer ciclo y distintos movimientos posteriores deben generar el mismo problema, trayectoria y conjunto de decisiones/valor objetivo dentro de las tolerancias si se dispone de solución única o desempate determinista. Si hay óptimos alternativos, comparar restricciones, objetivo y contenido de entradas, sin exigir identidad arbitraria de decisiones. No inferir causalidad solo por inspección visual.

## 5. Contrato del ciclo nominal

### REQ-05. Flujo que se debe verificar

La secuencia propuesta corresponde al diseño ya observado. Confirmar el orden real y no reordenar llamadas sin justificación técnica y aprobación:

1. BackTest identifica el instante lógico/físico, timestamp, precio y velas históricas disponibles.
2. ControladorMPC valora Market al precio actual ANTES de aplicar nuevas decisiones: PL, BN acumulado, EQ, posiciones y lotes pendientes.
3. PredictorFijo devuelve el camino de acierto futuro (N valores).
4. El controlador calcula precios de fallo mediante su contrato vigente (por simetría respecto al nodo previo en la versión publicada).
5. Invoca el generador de trayectoria fallo realmente escogido, y el de acierto solo si procede según interfaces vigentes. Las estrategias deciden qué restricciones aplican a Ta/Tf. No generar una trayectoria artificial para una ausente.
6. AdaptadorLP convierte las posiciones abiertas reales que llegan al ciclo, conservando ticket, tipo, precio de apertura y lotes abiertos. Transmitir también BN acumulado según el contrato del solver.
7. Crear o preparar DifferencesSolver mediante su API real, con la estrategia ya configurada. Resolver sin cambiar su objetivo, restricciones, escala ni parámetros matemáticos.
8. Registrar estado real del solver y su problema/solución si existe.
9. Si hay solución utilizable conforme al contrato, aplicar EXCLUSIVAMENTE las aperturas y cierres previstos para k=0. Las operaciones de k>0 solo son planes y no se ejecutan ni se conservan como órdenes de mercado futuras, salvo que un contrato previo aprobado establezca expresamente otra semántica; cualquier discrepancia se presenta para decisión.
10. Valorar Market después de operar al mismo precio del ciclo y registrar las operaciones realmente ejecutadas.
11. En i+1, valorar de nuevo a su nuevo precio y optimizar con las posiciones que siguen abiertas, no con todas las posiciones abiertas alguna vez ni con las operaciones previstas para el futuro.

### REQ-06. Identidad y conservación de posiciones

- Validar correspondencia de tickets Market–AdaptadorLP–posiciones previas del solver–cierres k=0, tanto para compra como venta. No depender de un orden implícito sin verificar el contrato; probar casos con varias posiciones de distinto tipo y tickets.
- Verificar apertura con el ask para compra y bid para venta, cierre con precio de lado contrario, spread, escala y volumen según implementación vigente.
- Aplicar solamente los lotes de cierres reales de k=0; cierres parciales conservan el ticket, volumen restante y precio de apertura; cierres totales pasan a la colección cerrada y no vuelven como posición previa.
- Ningún lote abierto/cerrado puede duplicarse, ser negativo o superar el permitido/pendiente según contrato. Verificar que todas las acciones ejecutables y las cantidades previstas coinciden con el Market resultante, incluidas aperturas cero/no-op según tolerancias.
- No ejecutar decisiones de k>0 ni guardar una planificación pendiente como operación realmente ejecutada.
- Probar un resultado sin nuevas operaciones. Conservar correctamente el estado.

### REQ-07. Estados infactibles y errores

Conservar evidencia de cada intento de ciclo incluso si el solver devuelve None o un estado no utilizable. No leer valores de solución inexistentes, inventar ceros, ocultar instantes o ejecutar decisiones de una optimización anterior.

En caso de infactibilidad, no introducir nuevas operaciones ni relajar restricciones ni alterar el estado de mercado por una solución inexistente. Registrar al menos precio actual, histórico conocido, estado anterior, valoración del mercado y motivo/status observables. Aplicar la política actual de continuación/terminación solo si está documentada y aprobada; si no está decidida, proponer dejar Market sin decisiones nuevas y continuar al siguiente ciclo para infactibilidad, diferenciando errores de ejecución que puedan impedir continuar con seguridad. Pedir aprobación para cambios de política o de API.

Si el solver devuelve factible no óptimo, seguir el contrato efectivo del proyecto; no presentarlo como óptimo. Si falla una aplicación de operaciones, registrar claramente qué ocurrió y no presentar el estado como ciclo correcto. Probar errores de entrada o de resolución con dobles controlados, sin fabricar resultados reales.

## 6. Reconciliación matemática Market–DifferencesSolver

### REQ-08. Magnitudes reales antes y después

Para cada ciclo, tomar snapshots de los valores reales inmediatamente antes y después de operar, al mismo precio:

    EQ_antes   = BN_acumulado_antes   + PL_antes
    EQ_despues = BN_acumulado_despues + PL_despues
    delta_BN   = BN_acumulado_despues - BN_acumulado_antes

En la versión publicada, ResultadoSolver.pl0 y bn0 son PL y BN de k=0, y eq0 incluye BN previo más BN[0] más PL[0]. Confirmar sus definiciones en el modelo real. Para una solución aplicada correctamente y esa semántica:

    PL_despues = resultado.pl0
    delta_BN = resultado.bn0
    EQ_despues = resultado.eq0

Comparar usando unidades y tolerancias justificadas considerando redondeo de resultados LP (la versión publicada redondea ciertos DTO a dos decimales) y volumen. No ampliar tolerancias para ocultar divergencias. Si magnitudes, estados o redondeos han cambiado, documentar la comparación correcta antes de implementar. Verificar también el objetivo y las restricciones según la estrategia aprobada con los tests ya existentes y evidencia de solución, sin reimplementar las estrategias.

Comprobar continuidad entre ciclos: BN acumulado antes de i+1 es el BN acumulado después de i si no hay eventos intermedios según contrato; posiciones y lotes restantes coinciden; PL se revaloriza al nuevo bid/ask. El equity previsto de k=1 no debe igualarse automáticamente al equity real antes de operar en i+1, ya que el solver podía haber previsto aperturas/cierres nuevos en k=1. Comparar únicamente magnitudes de la misma fase bajo el mismo precio y conjunto de operaciones; usar eq_on_close si existe y su semántica es compatible. Distinguir acierto/fallo de predicción por el precio observado, no por el signo del PL.

### REQ-09. Oráculos pequeños independientes

Usar casos de Market/AdaptadorLP/aplicación del controlador con decisiones conocidas (resultado construido según DTO real o doble de solver aislado) para comprobar aperturas y cierres exactos, sin depender de que el optimizador elija un volumen determinado.

Ejemplo de referencia con q=0.00001, lote 0.01, spread 0.00012, compra nueva con bid=1.25000 y ask=1.25012:

| Momento, sin otras posiciones/BN | PL real esperado | BN acumulado | EQ |
|---|---:|---:|---:|
| Antes de abrir | 0.00 | 0.00 | 0.00 |
| Después de abrir en i=0 | -0.12 | 0.00 | -0.12 |
| Valoración en i=1 con bid=1.25100, sin cierre | +0.88 | 0.00 | +0.88 |
| Valoración en i=2 con bid=1.25200, sin cierre | +1.88 | 0.00 | +1.88 |

Caso de fallo: bid 1.24900 en i=1 con compra todavía abierta → PL=-1.12. Caso simétrico de venta, comprobando bid de apertura y ask de cierre. Caso de cierre parcial: compra 0.02 lotes a ask 1.25012; en bid 1.25100 cerrar 0.01; BN pasa de 0 a +0.88 y PL restante es +0.88, total EQ=+1.76. Al cerrar el resto al mismo precio, BN=+1.76, PL=0, EQ=+1.76. Estos valores se obtienen a mano; confirmar que coinciden con unidad del proyecto.

Son fixtures de prueba del contrato de contabilización, NO decisiones obligatorias del solver real ni una recomendación de lotes. La integración con solver real debe verificar las operaciones que efectivamente decidió y su reconciliación, aunque no abra ninguna posición o sea infactible. Incluir pruebas que fuerzan cierres parciales, totales y operaciones de k>0 planificadas que NO deben ejecutarse.

## 7. Trazabilidad y preparación para el futuro informe (sin generar Word)

### REQ-10. Evidencia por cada instante

Reutilizar EstadoControlador, RegistroInstante, ProblemaSolver, ResultadoSolver y los mecanismos disponibles. No crear una segunda representación de Market o duplicar estructuras sin necesidad. Si no alcanzan para registrar intentos y snapshots, presentar un ajuste mínimo compatible (por ejemplo evento/observador de depuración, registro adicional u otro contrato establecido) y pedir aprobación antes de modificarlo.

Para cada ciclo debe quedar disponible, en memoria y asociado a un identificador:
- Índices lógico y físico, timestamp y precio bid/ask.
- Histórico entregado al predictor (o una referencia segura a un snapshot) y predicciones/acierto/fallo.
- Ta/Tf realmente suministradas, incluidos None y ceros; parámetros de la estrategia y del generador.
- Posiciones previas con ticket, tipo, precio, cantidad restante; BN, PL y EQ antes de operar.
- ProblemaSolver, resultado real y estado/motivo si no hay solución; no inventar resultado.
- Decisiones k=0 que se ejecutaron y posiciones/magnitudes después de operar.
- Referencia a la rama observada del ciclo anterior cuando proceda y pueda determinarse causalmente; en i=0 no hay predicción previa, y en i=2 todavía no se observa i=3.
- Evidencia para la reconciliación y futuro dibujo.

Los snapshots históricos no deben cambiar si se ejecuta un cierre posterior. Copiar los datos necesarios según contrato; no conservar referencias mutables a Position, cierres o listas cuyo contenido posterior reescriba el pasado. No deep-copy objetos del backend de optimización. Preservar el retorno actual de BackTest y los consumidores existentes salvo cambio de contrato acordado.

### REQ-11. Reutilización gráfica sin bloquear tests

Comprobar los mecanismos existentes de ForexDrawing.draw(problema, solucion, titulo, mostrar, guardar_en) y EquityDrawing.draw_evolucion(estados,...), o sus contratos actuales. PredictorDrawing es opcional; no crear un gráfico diferente.

- ForexDrawing debe poder utilizar los datos de solver ANTES de aplicar k=0 de cada ciclo, sin recalcular el problema ni perder su identidad. La obtención de evidencia no debe alterar el resultado.
- EquityDrawing debe recibir la evolución real de los tres ciclos, pudiendo distinguir ausencias y estados infactibles, respetando BN inicial/acumulado. Si la representación vigente no basta, documentar el impedimento y plantear una adaptación acotada para la siguiente spec; no dibujar un dato ausente como si fuera cero.
- Separar visualización de ejecución del controlador. Con modo de prueba sin visualización, no llamar a show() bloqueante ni requerir interfaz gráfica; debug=False o el mecanismo acordado debe permitirlo. Mantener el comportamiento interactivo existente expresamente solicitado para depuración.
- Verificar que las figuras pueden guardarse o reconstruirse posteriormente con los snapshots reales, en un entorno sin GUI (backend de pruebas o dobles de dibujo). Usar recursos temporales y cerrar únicamente figuras propias. No duplicar gráficos, no generar DOCX, ni crear un nuevo sistema de informes.
- No alterar las gráficas aprobadas de ForexDrawing (árbol, BN/PL/EQ, Ta/Tf, posiciones y cierres) para esta fase. Si es necesario un cambio de interfaz de captura o de dibujo, proponerlo con pruebas y aprobación.

## 8. Estrategia de tests

Crear o adaptar tests descubiertos por el framework existente, preferentemente dentro de tests/backtest (confirmar convenciones y evitar duplicar tests/backtest_test.py). Usar tests deterministas, sin GUI, sin datos reales masivos y con fixtures pequeños. Propuesta de archivos: test_predictor_fijo.py, test_backtest_cycle.py y test_backtest_three_steps.py; integrar en archivos existentes cuando sea más coherente. No renombrar/activar pruebas históricas de manera masiva sin revisar sus expectativas y obtener aprobación.

### 8.1. Tests unitarios y de contrato

| ID | Caso | Evidencia esperada |
|---|---|---|
| BT-T01 | Predictor fijo alcista, bajista y mixto | N precios, ejemplos exactos, bid/ask correcto |
| BT-T02 | Repetición de patrón en tres precios e históricos distintos | Mismos desplazamientos relativos, sin estado oculto |
| BT-T03 | Configuración inválida de predictor | Error explícito compatible, no rellenar/repetir horizonte |
| BT-T04 | Precio e histórico causal | No se entrega la vela futura; índice/timestamp correcto |
| BT-T05 | Orden de llamadas y argumentos de un ciclo con dobles | Predictor, trayectoria, adaptador, solver y Market según contrato |
| BT-T06 | Posiciones previas y BN no nulo | Traducción correcta de tipo, precio, lotes restantes, ticket y BN |
| BT-T07 | Apertura compra y venta k=0 | Reconciliación con cálculo manual del spread y P&L |
| BT-T08 | Cierre parcial de k=0 | Conservación de ticket, volumen restante y BN realizado, EQ coherente |
| BT-T09 | Cierre total k=0 | Se mueve a cerradas y no se transmite como previa |
| BT-T10 | Varias compras/ventas y tickets | Cada cierre se aplica a la posición correcta |
| BT-T11 | Plan de aperturas/cierres k>0 más acciones k=0 | Solo las segundas tienen efectos en Market |
| BT-T12 | Solución sin operaciones | Market intacto y nueva valoración correcta |
| BT-T13 | Respuesta infactible/None y errores de solver con dobles | Intento trazable, sin usar solución inexistente ni ejecutar operaciones nuevas |
| BT-T14 | Ta/Tf explícitas, ceros y ausencia permitida | Se transmiten sin conversión indebida; estrategia decide uso |
| BT-T15 | Snapshots de posiciones y magnitudes | No cambian al cerrar posiciones en ciclos posteriores |
| BT-T16 | Depuración desactivada y captura habilitada | No hay show bloqueante, problema/resultado y snapshots accesibles |

### 8.2. Tests de integración reales

Ejecutar BackTest.ejecutar con Market y ControladorMPC reales, estrategia y generador de fallo aprobados, DifferencesSolver real y PredictorFijo. No sustituir el mercado, el generador elegido ni el solver por mocks en estas pruebas. Los tests del apartado anterior sí pueden utilizar dobles para aislar errores.

| ID | Caso | Evidencia esperada |
|---|---|---|
| BT-I01 | Un único ciclo sin operaciones previas | Estado ejecutado, problema, resultado o motivo, reconciliación |
| BT-I02 | Tres ciclos BT01 con predictor fijo SUBE | Exactamente tres intentos, precios correctos y continuidad de Market |
| BT-I03 | Parametrizar los cuatro caminos BT01–BT04 con predictor fijo SUBE y BAJA | Ocho microejecuciones, 24 intentos de ciclo si no hay error fatal; aciertos/fallos controlados |
| BT-I04 | Mismo prefijo, futuro distinto | Ausencia de fuga futura en decisiones y entradas |
| BT-I05 | Estado inicial con compra y/o venta anterior si contrato admite inyección | Continuidad del BN, posiciones, reconciliación y cierres correctos |
| BT-I06 | Repetición de escenario desde estado limpio | Sin mezcla de estados, resultados reproducibles dentro de tolerancias/óptimos alternativos |
| BT-I07 | Evidencia para dibujo sin interfaz gráfica | Captura por ciclo, datos de evolución coherentes, figuras disponibles si hay solución |
| BT-I08 | Regresiones relevantes | No romper tests de mercado, solver, trayectorias, controlador y backtest |

Antes de BT-I03 ejecutar y corregir primero el caso de un ciclo y el de tres ciclos BT01. No suponer que todas las configuraciones serán factibles: los tests deben distinguir estados esperados, fallos de contrato y resultados aún no determinados. Acordar expectativas de factibilidad de casos numéricos concretos con evidencia, no convertir cualquier resultado en éxito. Si la estrategia no abre posiciones en un escenario factible, los tests de decisiones forzadas siguen demostrando el contrato de ejecución. No ajustar la estrategia para que cada caso incluya operaciones.

Los ocho casos de BT-I03 son tests de integración deterministas; no son todavía el experimento gráfico ni el informe de la siguiente spec. Registrar comandos, versiones, configuración exacta, tests descubiertos, pasados, fallidos, omitidos y errores, con referencia a casos. Si la suite habitual puede ejecutarse sin datos/GUI no disponibles, ejecutarla; en caso contrario identificar las limitaciones sin declarar éxito no comprobado.

## 9. Documentación técnica

Crear docs/backtest_debug.md (o sección equivalente de la documentación BackTest existente acordada en el plan). Documentar:

- Flujo real del ciclo, i/k, histórico y horizonte.
- PredictorFijo: contrato, parámetros, patrón relativo, ejemplos y limitaciones.
- Estrategia y generador de fallo utilizados para los casos de referencia, sus parámetros reales sin duplicar la matemática de su documentación.
- Invariantes de ejecución k=0, adaptación/tickets, continuidad y reconciliación.
- Política y trazabilidad de estados infactibles/errores y mecanismo de captura para ForexDrawing/EquityDrawing.
- Tests y resultados efectivamente ejecutados, hallazgos confirmados y correcciones mínimas, archivos y líneas.
- Pendientes para la siguiente spec de experimentos gráficos.

No crear un informe experimental Markdown ni Word. La documentación anterior es técnica, no un informe de gráficos. No añadir una skill en esta fase.

## 10. Alcance excluido

No implementar predictor definitivo, aprendizaje automático, calibración nueva del radio, estrategias nuevas o cambios matemáticos a DifferencesSolver, objetivo, generadores ni Market. No comparar FullDifferencesSolver, MultiDifferencesSolver ni TripsSolver, ni modificar backtest robusto. Si se demuestra un defecto en un componente ya validado que excede el alcance, reproducirlo, informar y obtener aprobación explícita para la corrección mínima separada; no cambiar su semántica por iniciativa propia.

No lanzar miles de velas, usar datos reales masivos, ejecutar operaciones reales, generar el informe Word, modificar el motor de evaluación de estrategias ya existente, crear el nuevo motor experimental BackTest ni la skill. No instalar nuevas dependencias, hacer commit ni push sin autorización.

## 11. Flujo SDD y aceptación

Fase 1: auditoría de solo lectura, clasificar hallazgos, confirmar contratos y presentar plan de implementación con cambios mínimos concretos. Presentar la configuración de referencia (estrategia, objetivo dentro de estrategia, generador de fallo, trayectoria de acierto o None, lote de referencia y límites, spread, R, escala, histórico y horizonte), política ante infactibilidad, elección de PredictorFijo, mecanismos de snapshot y visualización, y matriz de tests. Resolver ambigüedades con el propietario y esperar su aprobación ANTES de editar.

Fase 2, tras aprobación: reproducir cada defecto confirmado cuando sea viable, implementar predictor fijo y correcciones autorizadas, tests unitarios y de contrato, después integrar con solver real un ciclo, tres ciclos y los restantes caminos. Revisar diff y documentación. No ocultar fallos ni modificar restricciones para conseguir una prueba factible.

Criterios de aceptación:
1. Predictor fijo determinista, causal, mismo patrón en cada ciclo, con tests reproducibles.
2. Exactamente tres intentos de ciclo en escenarios válidos de referencia; un único ciclo en la prueba aislada.
3. Identidad de posiciones, BN acumulado, continuidad y aplicación exclusiva k=0 comprobadas.
4. PL, BN y EQ reconciliados con Market y solver, en la misma fase y unidades, con tolerancias justificadas; casos manuales y reales distinguidos.
5. Cada ciclo queda trazable, incluso sin solución, y los snapshots son estables.
6. El modo sin GUI funciona y la evidencia permite reutilizar los dibujadores para el informe posterior.
7. Tests nuevos y regresiones ejecutados con resultados reales o impedimentos explícitos; defectos no resueltos se enumeran.
8. Se conservan las estrategias, trayectorias y formulación aprobadas. No se genera Word ni skill.

La fase de depuración no se declara cerrada si quedan incumplimientos críticos de causalidad, aplicación de operaciones, magnitudes o continuidad. El propietario revisará la evidencia y decidirá cuándo autorizar la SPEC-011B para experimentos e informes de tres instantes.
