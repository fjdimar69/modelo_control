# SPEC-003 — Documentación del paquete market

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Tipo | Especificación de tarea de documentación |
| Alcance | src/market |
| Entregable | docs/market.md |
| Estado | Pendiente de ejecución y revisión |
| Instrucciones | [AGENTS.md](../../AGENTS.md) |
| Antecedente | [common](../../docs/common.md), [SPEC-002](../002-common/spec-common.md) |

## 1. Objetivo

Documentar de forma fiel, verificable y concisa el modelo de mercado Forex simulado: cotizaciones, posiciones BUY/SELL, tickets, cierres parciales y totales, cantidades abiertas, beneficio realizado, P&L no realizado y equity. Identificar contratos, dependencias, consumidores y pruebas asociadas.

Esta documentación será referencia para tree, DifferencesSolver, TripsSolver, controladores y backtests. No modificar código, formular nuevas estrategias ni corregir defectos automáticamente.

## 2. Alcance y estado de partida

Inspeccionar la versión local actual de src/market y sus exportaciones. En la última lectura de GitHub se encontraron:

- market.py: Market y MagnitudesMarket.
- position.py: Position (clase abstracta) y constante _PIP_SIZE.
- buy.py y sell.py: Buy y Sell, especializaciones de Position.
- partial_close.py: PartialClose.
- price.py: Price, subclase de common.Price.
- __init__.py: API exportada.

El propietario ha confirmado que solo quiere una clase Candle y que ha eliminado market.Candle localmente. La versión remota consultada antes de preparar esta tarea todavía contenía market/candle.py y su import en __init__.py. Verificar el estado local efectivo, incluida la eliminación y la existencia de imports residuales de market.Candle o market.candle. Si se encuentra una incompatibilidad, describir consumidores afectados, error y propuesta; no reintroducir la clase ni modificar imports durante esta tarea. No asumir que common.Candle conserva la información bid/ask de la clase eliminada: contrastar su API real, timestamps y uso. La documentación de common puede quedar pendiente de actualización si ha cambiado Candle.

El contrato confirmado de Price es ask > bid, con spread = ask - bid > 0. Respetarlo al elaborar ejemplos. Distinguir las validaciones efectivamente realizadas de las reglas aprobadas que aún no se aplican. No crear una segunda semántica de Price ni eliminar market.Price por iniciativa propia.

## 3. Tareas y criterios de aceptación

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| MKT-D01 | Inventario/API | Listar módulos, clases, exportaciones, firmas públicas, dependencias y diagrama de clases (herencia y composición). Diferenciar estado interno y API publicada. |
| MKT-D02 | Contratos de precios | Documentar relación de market.Price con common.Price, uso de Decimal, bid/ask y spread; comprobar validaciones, finitud, escala y mutabilidad reales. Documentar estado de Candle única y consumidores/imports afectados por la eliminación. |
| MKT-D03 | Position y PartialClose | Describir ticket, precio y tiempo de apertura, lotes originales, lista de cierres, lotes pendientes, estado cerrado y cierre parcial/total. Indicar quién crea/posee cada objeto, copias superficiales y validaciones existentes. |
| MKT-D04 | Buy y Sell | Documentar reglas de apertura/cierre bid/ask, signos de P&L realizado/no realizado y expresiones matemáticas reales con sus unidades y constante de escala. |
| MKT-D05 | Market y ciclo de vida | Verificar open_buy, open_sell, close_position, ticket e índices de posiciones, estado inicial, transición de abierta a cerrada, consultas, tratamiento de identificadores inexistentes, cantidades inválidas y errores. Precisar qué operaciones mutan el estado y si un error puede dejarlo parcialmente modificado. |
| MKT-D06 | Magnitudes financieras | Definir pl, bn_acumulado, eq, MagnitudesMarket, eq_real, sus tipos, unidades y significado. Verificar reconciliación entre cierres, posiciones pendientes y equity; documentar redondeos y fronteras Decimal/float. No inventar capital inicial, comisiones, swap ni valor monetario por pip. |
| MKT-D07 | Contratos temporales y ejecución | Precisar quién suministra precio, lotes y tiempo; qué mecanismos de ejecución existen realmente (apertura/cierre inmediato, órdenes diferidas si existen, etc.). Verificar orden temporal y costes/spread. Si no existen órdenes diferidas en Market, indicarlo y localizar consumidores pertinentes sin documentar su lógica interna. |
| MKT-D08 | Consumidores | Localizar usos directos e indirectos en src, tests y experiments; agrupar por módulo (solvers, tree si procede, controladores, backtests, etc.). Separar dependencias verificadas de hipótesis. |
| MKT-D09 | Tests | Identificar pruebas directas de Market/Position/Buy/Sell/PartialClose y pruebas indirectas. Registrar archivo/test exacto, aserciones, cobertura y estado de ejecución. Identificar huecos sin crear tests nuevos. |
| MKT-D10 | Ejemplos y revisión | Incluir casos numéricos mínimos BUY y SELL, cierre parcial y total, estado inicial/final y conciliación de magnitudes. Calcular independientemente usando Decimal y la escala real. Identificar versión/commit, diferencias locales, discrepancias y decisiones pendientes. |

## 4. Contratos contables: punto de partida a contrastar

Las fórmulas siguientes se basan en el código leído antes de crear esta especificación. Confirmarlas en la versión local, citar los archivos y no cambiarlas durante esta tarea.

Sea d = _PIP_SIZE, actualmente Decimal('0.00001') en position.py; L los lotes de un cierre y L_abiertos los lotes pendientes; p0 el precio escalar almacenado al abrir la posición.

- BUY: p0 = ask de apertura; cierre al bid; beneficio realizado por cierre = L * (bid_cierre - p0) / d; P&L abierto = L_abiertos * (bid_actual - p0) / d.
- SELL: p0 = bid de apertura; cierre al ask; beneficio realizado por cierre = L * (p0 - ask_cierre) / d; P&L abierto = L_abiertos * (p0 - ask_actual) / d.
- L_abiertos = L_iniciales - suma de lotes de cierres.
- bn_acumulado: acumulación del P&L de los cierres ejecutados; verificar que cada cierre se contabiliza una sola vez.
- pl = suma de P&L abierto de todas las posiciones abiertas.
- eq = bn_acumulado + pl.
- magnitudes() devuelve, en el código inspeccionado, snapshot de floats; eq_real() conserva Decimal.

No denominar automáticamente los resultados euros, dólares o pips convencionales: documentar el significado de la escala y las unidades del modelo. No asumir que EQd de los solvers tiene idéntica definición que eq de Market.

Ejemplo orientativo para comprobar manualmente, si sigue vigente la escala d: abrir BUY de 1 lote a ask 1.10002; cotización de cierre bid 1.10012 y ask 1.10014, cerrar 0.4 lotes. La contribución del cierre es 4 y la restante al mismo precio es 6, por tanto eq = 10 para un mercado sin posiciones previas. Si se cierran los 0.6 lotes restantes al mismo precio, BN = 10, PL = 0, EQ = 10. Presentarlo como cálculo manual, no como prueba superada si no se ejecutó. Incluir también un caso SELL que refleje correctamente el lado ask en el cierre.

### Riesgos a comprobar (no son órdenes de modificación)

- Tipos, valores finitos y regla bid/ask de Price.
- Lotes cero, negativos, superiores a disponibles; límites de cierre, ticket inexistente/repetido y orden temporal.
- Inmutabilidad o mutabilidad de objetos devueltos en las colecciones; coherencia del estado tras error.
- Redondeo al convertir Decimal a float; escala _PIP_SIZE y significado de bn/pl/eq; costes adicionales si realmente existen.
- Diferencia entre acciones solicitadas y operaciones ejecutadas. No atribuir a Market un mecanismo de órdenes diferidas que no tenga.
- Eliminación de market.Candle y compatibilidad real de common.Candle con el resto del código.

## 5. Estructura requerida de docs/market.md

1. Finalidad, límites e inventario del paquete.
2. Arquitectura: diagrama de clases y dependencias con common.
3. API: Price, Position, PartialClose, Buy, Sell, Market, MagnitudesMarket y cualquier otra clase encontrada.
4. Ciclo de vida y cambios de estado de posiciones, con una secuencia apertura/cierre parcial/cierre total.
5. Formulación de las magnitudes financieras, signos, tipos, unidades y escala; ejemplos manuales BUY/SELL.
6. Contratos de datos/tiempo/lotes, spread, ejecución y manejo de errores; distinguir implementación, contrato aprobado y preguntas pendientes.
7. Consumidores y relación con solvers/controladores/backtests, sin detallar su lógica interna.
8. Tests reales: ruta, nombre, cobertura directa/indirecta, aserciones y estado.
9. Discrepancias, limitaciones, cambios de Candle y decisiones pendientes.
10. Trazabilidad: versión/commit inspeccionado, estado local pertinente y referencias al código con enlaces relativos desde docs/market.md.

## 6. Restricciones

- Crear o actualizar exclusivamente docs/market.md, previa autorización explícita en el prompt.
- No modificar código fuente, tests, configuración, dependencias, otras especificaciones ni docs/common.md.
- No reintroducir market.Candle ni mover Price, ni corregir imports. Registrar problemas derivados de la eliminación de Candle.
- No inventar funcionalidades, contratos, nombres de tests ni unidades; no atribuir validaciones al componente incorrecto.
- Ejecutar tests existentes solo si son seguros, las dependencias están disponibles y no escriben archivos, no modifican datos ni acceden a operaciones reales. Si los imports fallan, registrar el bloqueo. No instalar nuevas dependencias.
- No hacer commits ni push.
- No ampliar la tarea a documentar otros paquetes.

## 7. Cierre

La tarea concluye cuando existe docs/market.md, están cubiertos MKT-D01 a MKT-D10, las fórmulas y ejemplos se contrastan con el código, las pruebas existentes están identificadas y los riesgos y decisiones pendientes quedan documentados. Registrar las diferencias que afectan a docs/common.md sin editarlo.

Presentar en la conversación: resumen, ruta del documento, referencias principales, discrepancias relevantes y decisiones pendientes. Verificar con Git que no se han modificado archivos ajenos al entregable, preservando cambios locales anteriores del usuario. No declarar aprobado un documento pendiente de revisión.
