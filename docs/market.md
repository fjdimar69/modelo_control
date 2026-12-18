# Paquete `market`

Documentación de la implementación local para [SPEC-003](../specs/003-market/spec-market.md), MKT-D01 a MKT-D10. Es una descripción para revisión, no una aprobación del modelo financiero ni una certificación de funcionamiento.

## 1. Finalidad, límites e inventario

`market` modela posiciones Forex y su valoración con cotizaciones suministradas por el llamador. Gestiona aperturas y cierres inmediatos, no obtiene precios ni simula por sí mismo velas, órdenes diferidas o un broker real. En el estado local inspeccionado **no se puede importar normalmente el paquete**: su inicializador aún importa el módulo eliminado `market.candle`. Las secciones de comportamiento describen el código existente, no una ejecución satisfactoria del paquete.

| Módulo | Responsabilidad y dependencias directas |
|---|---|
| [`__init__.py`](../src/market/__init__.py#L1) | Intenta reexportar `Price`, `Candle`, `PartialClose`, `Position`, `Buy`, `Sell`, `Market`; la importación de `Candle` falla antes de completar la inicialización. No define `__all__` ni reexporta `MagnitudesMarket`. |
| [`price.py`](../src/market/price.py#L1) | `Price`, subclase de `common.price.Price`; `Decimal`. |
| [`partial_close.py`](../src/market/partial_close.py#L1) | Registro `PartialClose`; anotaciones `Decimal` y `datetime`. |
| [`position.py`](../src/market/position.py#L1) | `Position` abstracta, cálculo de lotes y constante `_PIP_SIZE`; `ABC`, `Decimal`, `datetime`, `PartialClose`, `Price`. |
| [`buy.py`](../src/market/buy.py#L1), [`sell.py`](../src/market/sell.py#L1) | Especializaciones `Buy` y `Sell`; dependen de `Position`, `_PIP_SIZE` y `Price`. |
| [`market.py`](../src/market/market.py#L1) | `Market` y dataclass `MagnitudesMarket`; depende de ambas posiciones, `PartialClose`, `Price`, `Decimal`, `datetime` y `dataclasses`. `MagnitudesMarket` está definida en este módulo, no publicada por el inicializador. |

La inicialización de [`common`](../src/common/__init__.py#L1) carga también `common.Candle`, que importa `pandas`. Las anotaciones son orientativas: no constituyen una validación automática.

## 2. Arquitectura y clases

```mermaid
classDiagram
    class CommonPrice {
      +bid
      +ask
    }
    class MarketPrice
    class Position {
      <<abstract>>
      +ticket
      +open
      +open_time
      +lots
      +closes
      +lots_open
      +is_closed
      +add_close(partial_close)
      +close(price, time, lots)
      +close_price(price)*
      +pnl_for_close(close_price, lots)*
      +pl(price)*
    }
    class Buy
    class Sell
    class PartialClose {
      +close
      +close_time
      +lots
    }
    class Market {
      +open_buy(price, lots, time)
      +open_sell(price, lots, time)
      +close_position(ticket, price, time, lots)
      +positions_open
      +positions_closed
      +bn_acumulado
      +magnitudes(price)
      +eq_real(price)
    }
    class MagnitudesMarket {
      +pl: float
      +bn_acumulado: float
      +eq: float
    }
    CommonPrice <|-- MarketPrice
    Position <|-- Buy
    Position <|-- Sell
    Position "1" *-- "0..*" PartialClose : cierres
    Market "1" o-- "0..*" Position : índice y listas
    Market ..> MagnitudesMarket : crea snapshot
    Market ..> MarketPrice : cotización
    class CommonCandle {
      +time
      +open
      +high
      +low
      +close
      +volume
    }
```

`CommonCandle` representa [`common.Candle`](../src/common/candle.py#L5); no es componente de `Market` ni una subclase de las demás clases del diagrama. El índice y las listas contienen referencias a las mismas posiciones, no copias profundas.

## 3. API y estado

### Price

[`market.Price(bid: Decimal, ask: Decimal)`](../src/market/price.py#L8) delega en [`common.Price`](../src/common/price.py#L4), sobrescribe las propiedades de lectura `bid` y `ask` y `repr`, sin añadir validaciones o conversiones. Una instancia de `market.Price` es una instancia de `common.Price`; la inversa no es cierta. Las operaciones de `Market` acceden a `.bid` o `.ask` sin comprobar la clase, de modo que un `common.Price` con valores adecuados puede servir en ejecución, aunque las anotaciones indiquen `market.Price`.

El contrato confirmado es `ask > bid`, con spread `ask - bid > 0`. Ninguna de las dos clases comprueba tipos, finitud, escala ni ese orden; tampoco cuantiza ni limita precisión. Las propiedades carecen de setter, pero `_bid` y `_ask` son reasignables. `Decimal` depende del contexto aritmético activo; no equivale a precisión infinita ni impide construir datos incorrectos.

### Position y PartialClose

[`Position(ticket: int, open: Decimal, open_time: datetime, lots: Decimal)`](../src/market/position.py#L12) es abstracta. Guarda identificador, precio **escalar** de apertura, hora, lotes originales y una lista de cierres. Sus propiedades públicas son `ticket`, `open`, `open_time`, `lots`, `closes`, `lots_open` e `is_closed`; `repr` incluye ticket, precio y lotes. La lista devuelta por `closes` es una copia superficial: sus elementos son los mismos objetos. `lots` no disminuye al cerrar.

[`PartialClose(close: Decimal, close_time: datetime, lots: Decimal)`](../src/market/partial_close.py#L5) guarda precio escalar, hora y lotes cerrados; expone propiedades de lectura y `repr`, pero sus atributos internos pueden reasignarse. `Position.close(price, time, lots) -> PartialClose` selecciona el lado mediante `close_price`, construye y añade el registro. `add_close(partial_close) -> None` también es público. Solo rechaza con `ValueError` que los lotes solicitados sean mayores que los pendientes; no comprueba positividad, finitud, tipos ni cronología. Las operaciones abstractas son `close_price(price) -> Decimal`, `pnl_for_close(close_price, lots) -> Decimal` y `pl(price) -> Decimal`.

La posición posee su lista de registros. `Market` crea las posiciones en sus aperturas y solicita a la posición que cree cada cierre; el llamador recibe las mismas instancias. Usar `Position.close` o `add_close` directamente **no** actualiza el BN, el índice ni las listas del `Market`, por lo que puede romper la conciliación. Incluso la modificación de un objeto obtenido mediante una copia superficial puede alterar el estado observado.

### Buy y Sell

[`Buy(ticket: int, open: Price, open_time: datetime, lots: Decimal)`](../src/market/buy.py#L8) guarda `open.ask` como precio de apertura y utiliza bid para cerrar o valorar. [`Sell(ticket: int, open: Price, open_time: datetime, lots: Decimal)`](../src/market/sell.py#L8) guarda `open.bid` y utiliza ask. Ambas implementan los tres métodos abstractos; el argumento llamado `open` de sus constructores es una cotización, mientras que la propiedad `Position.open` es un escalar.

### Market y MagnitudesMarket

[`Market()`](../src/market/market.py#L23) inicia contador `0`, BN `Decimal('0')`, índice y listas vacíos. Su API:

| Miembro | Resultado y efecto |
|---|---|
| `open_buy(price: Price, lots: Decimal, time: datetime) -> Buy` | Incrementa el contador, crea BUY y la registra en índice y abiertas. |
| `open_sell(price: Price, lots: Decimal, time: datetime) -> Sell` | Igual para SELL. Los tickets se asignan por instancia: 1, 2, …; no se comprueba unicidad entre mercados. |
| `close_position(ticket: int, price: Price, time: datetime, lots: Decimal) -> PartialClose` | Busca por ticket, crea cierre, suma su resultado a BN y, si `is_closed`, quita la posición del índice y de abiertas y la añade a cerradas. |
| `positions_open`, `positions_closed` | Devuelven nuevas listas con las **mismas** posiciones; modificar la lista retornada no cambia la lista interna. El índice privado contiene solo las abiertas. |
| `bn_acumulado` | Devuelve el acumulado interno `Decimal`. |
| `magnitudes(price: Price) -> MagnitudesMarket` | Calcula PL y BN, convierte cada uno a `float` y suma esos floats para EQ. |
| `eq_real(price: Price) -> Decimal` | Suma BN y PL directamente en `Decimal`, sin snapshot. |

[`MagnitudesMarket(pl: float, bn_acumulado: float, eq: float)`](../src/market/market.py#L13) es una dataclass `frozen=True`: snapshot superficial inmutable de tres floats, no capital ni estado vivo. `_counter`, `_positions_by_ticket`, `_positions_open`, `_positions_closed` y `_bn_acumulado` son internos por convención, no protección fuerte.

## 4. Ciclo de vida y errores

1. El llamador suministra cotización, lotes y tiempo. Al abrir se reserva primero el siguiente ticket y luego se construye y registra la posición.
2. `lots_open = lots - sum(cierre.lots)`; `is_closed` es `lots_open <= 0`, no exclusivamente igualdad.
3. Un cierre parcial válido añade un `PartialClose`, registra una vez su BN y conserva la posición indexada. Un cierre exacto del resto además la mueve a cerradas y retira el ticket del índice. Una nueva consulta de cierre de ese ticket o de uno inexistente produce `KeyError`.
4. Abrir lotes cero o negativos no está prohibido y aun así registra la posición en abiertas, aunque `is_closed` ya sea verdadero. Cierres cero se admiten; cierres negativos también pueden admitirse y aumentar `lots_open`. No hay control de incremento mínimo, máximo, tiempos repetidos o invertidos, validez de precio, tipos o finitud. Las operaciones y comparaciones pueden lanzar excepciones del propio Python/`Decimal`.

Un cierre mayor que los lotes pendientes falla antes de añadir ese cierre; esto no garantiza atomicidad general. Por ejemplo, con lotes originales `Decimal`, un cierre con `lots` de tipo `float` comparable se puede añadir y después fallar al multiplicar `float` por `Decimal`, dejando el cierre registrado sin incrementar BN ni actualizar listas. Asimismo, si falla la construcción de una apertura tras `_next_ticket()`, el contador ya ha avanzado. No hay rollback. [`ControladorRobusto._aplicar_raiz`](../src/mcpa/controlador_robusto.py#L284) realiza validaciones adicionales antes de operar, pero no son garantías de `Market` para otros llamadores.

## 5. Fórmulas y magnitudes

Sea `d = Decimal('0.00001')` en [`position.py`](../src/market/position.py#L9), `p0` el precio escalar de apertura, `L` los lotes de un cierre y `R` los restantes. El signo positivo denota beneficio:

| Posición | Apertura | Cierre y valoración | BN de cada cierre | PL abierto |
|---|---|---|---|---|
| BUY | ask inicial | bid actual | `L * (bid_cierre - p0) / d` | `R * (bid_actual - p0) / d` |
| SELL | bid inicial | ask actual | `L * (p0 - ask_cierre) / d` | `R * (p0 - ask_actual) / d` |

`BN_acumulado` es la suma histórica de los resultados incorporados por `Market.close_position`; no se reinicia al cerrar una posición. `PL` es la suma del PL de la lista de abiertas. `EQ = BN_acumulado + PL`; `eq_real` realiza esa suma en Decimal. Con operaciones válidas realizadas exclusivamente por `Market`, cierres y restante se reconcilian: al cerrar a una cotización fija se transfiere de PL a BN la parte cerrada. Esa igualdad no está garantizada si se mutan posiciones externamente o se interrumpe una operación con error.

La unidad de resultado es **lotes multiplicados por incrementos de precio de tamaño `d`**. Aunque la constante se llame `_PIP_SIZE`, no se establece aquí que sea un pip convencional para todo instrumento ni se especifica valor monetario por pip, divisa, tamaño de contrato o conversión. No se añade capital inicial, comisión, swap ni otros costes; el spread queda incorporado al usar lados diferentes de apertura y cierre. No identificar automáticamente esta EQ con `EQd` del solver.

La aritmética Decimal usa el contexto vigente y puede redondear; no hay `quantize` explícito. `magnitudes` convierte **cada sumando** a float y luego suma: su `eq` puede diferir de `float(eq_real(price))` por redondeo binario o por orden de operaciones. `bn_acumulado` y `eq_real` conservan Decimal si las entradas son compatibles.

### Ejemplos independientes BUY y SELL

Cada caso empieza en un `Market` vacío, `BN = PL = EQ = 0`, con un lote y `d = 0.00001`; todos los precios tienen `ask > bid`. Los resultados siguientes se calcularon independientemente con `Decimal`, **no ejecutando Market**, cuyo import está bloqueado. Para cada caso, el cierre parcial y el total restante se hacen a la misma cotización:

| Caso y fase | Bid / ask | Cálculo y estado: pendientes, BN, PL, EQ |
|---|---|---|
| BUY, apertura | `1.10000 / 1.10002` | Se compra a `1.10002`; pendientes `1`, BN `0`, PL `1*(1.10000-1.10002)/d = -2`, EQ `-2`. |
| BUY, cierre de `0.4` | `1.10012 / 1.10014` | Cierre al bid: `0.4*(1.10012-1.10002)/d = 4`; pendientes `0.6`, BN `4`, PL `0.6*10 = 6`, EQ `10`. |
| BUY, cierre de `0.6` | `1.10012 / 1.10014` | BN adicional `6`; pendientes `0`, BN `10`, PL `0`, EQ `10`. |
| SELL, apertura | `1.10012 / 1.10014` | Se vende a `1.10012`; pendientes `1`, BN `0`, PL `1*(1.10012-1.10014)/d = -2`, EQ `-2`. |
| SELL, cierre de `0.4` | `1.10000 / 1.10002` | Cierre al ask: `0.4*(1.10012-1.10002)/d = 4`; pendientes `0.6`, BN `4`, PL `0.6*10 = 6`, EQ `10`. |
| SELL, cierre de `0.6` | `1.10000 / 1.10002` | BN adicional `6`; pendientes `0`, BN `10`, PL `0`, EQ `10`. |

En cada caso, inmediatamente antes del cierre parcial el PL es `10`; después se reparte en BN `4` y PL `6`. El cierre total mueve el mismo objeto a la lista cerrada según el código. Los cálculos no demuestran que los métodos se hayan ejecutado.

## 6. Tiempo, ejecución y costes

El precio, los lotes y el `datetime` de cada llamada provienen del llamador. `Market` registra las horas sin ordenarlas ni contrastarlas con apertura o precios. No hay reloj de mercado, activación por vela, libro de órdenes, creación/modificación/cancelación/expiración de órdenes pendientes, deslizamiento ni ejecución parcial automática: cada llamada explícita abre o cierra inmediatamente por el lado indicado. Un cierre parcial es una llamada con parte de los lotes, no una orden diferida.

Los controladores pueden traducir decisiones de solver a llamadas inmediatas; el backtest aporta cotizaciones y tiempos. Esas decisiones y nodos futuros no son por sí solos órdenes diferidas implementadas por `Market`. El tratamiento de costes adicionales y el contrato temporal necesitan decisión si se desea incorporarlos.

## 7. Consumidores verificados

Las referencias siguientes son de código fuente, no una afirmación de que los imports o el flujo completo funcionen actualmente:

| Área | Dependencia observada |
|---|---|
| Controladores | [`ControladorMPC`](../src/mcpa/controlador.py#L81) crea `Market`, consulta magnitudes y ejecuta decisiones; [`ControladorAciertoFallo`](../src/mcpa/controlador_acierto_fallo.py#L299) usa aperturas/cierres; [`ControladorRobusto`](../src/mcpa/controlador_robusto.py#L284) valida y aplica operaciones. |
| Adaptación y trayectorias | [`AdaptadorLP`](../src/mcpa/adaptador_lp.py#L24) transforma `Buy`/`Sell` y lotes; [`TrayectoriaFallo`](../src/mcpa/trayectoria_fallo.py#L132) valora posiciones con `pl`. |
| Solvers y árbol | [`TripsSolver`](../src/lp_model/trips_solver.py#L217) lee posiciones y BN, y también admite `market=None`. [`DifferencesSolver`](../src/lp_model/differences_solver.py#L335) recibe BN y estructuras adaptadas, no importa `Market` directamente. [`tree`](../src/tree/arbol.py#L22) no depende de `Market`; usa precios de `common`. |
| Backtests/análisis | [`BackTest`](../src/back_test/backtest.py#L139) entrega posiciones al análisis; [`BacktestAnalysis`](../src/back_test/backtest_analysis.py#L120) reconstruye cierres y P&L. [`BackTestRobusto`](../src/back_test/backtest_robusto.py#L102) pasa el precio y tiempo de la vela al controlador, no llama directamente a `Market`. |
| Experimentos | [`experiments_trips_solver.py`](../experiments/experiments_trips_solver.py#L50) y [`new_experiments_trips_solver.py`](../experiments/new_experiments_trips_solver.py#L52) construyen `Market` para el solver. |

## 8. Candle única e incompatibilidades

El propietario ha eliminado `market/candle.py` y quiere mantener solo [`common.Candle`](../src/common/candle.py#L5). En el árbol local el archivo falta, pero [`market/__init__.py`](../src/market/__init__.py#L2) todavía lo importa: `import market` y también los imports normales de sus submódulos fallan con `ModuleNotFoundError: No module named 'market.candle'`. Pylance informa `reportMissingImports` en esa línea. No se reintroduce la clase.

Además de ese inicializador, existen imports directos incompatibles en [`serie_velas_base.py`](../src/back_test/serie_velas_base.py#L5), [`serie_velas_simple.py`](../src/back_test/serie_velas_simple.py#L6), [`serie_velas_aleatoria.py`](../src/back_test/serie_velas_aleatoria.py#L8), [`controlador.py`](../src/mcpa/controlador.py#L11), [`controlador_acierto_fallo.py`](../src/mcpa/controlador_acierto_fallo.py#L8), [`estado.py`](../src/mcpa/estado.py#L5), [`predictor_base.py`](../src/predict_ia/predictor_base.py#L4), [`predictor_simple.py`](../src/predict_ia/predictor_simple.py#L6), [`predictor_witcher.py`](../src/predict_ia/predictor_witcher.py#L4), [`predictor_drawing.py`](../src/drawing/predictor_drawing.py#L5) y [`backtest_test.py`](../tests/backtest_test.py#L10). La búsqueda abarcó `src`, `tests`, `experiments` y el script principal.

Sustituir solo el import no resuelve el contrato: la clase eliminada, según la versión Git previa, usaba `timestamp: datetime`, OHLC como `market.Price` con bid/ask y `volume: float`; `common.Candle` declara `time: pandas.Timestamp`, OHLC `float` y `volume: int`, sin validaciones. Por ejemplo, [`SerieVelasSimple._crear_vela`](../src/back_test/serie_velas_simple.py#L94) pasa `timestamp=` y precios bid/ask; [`BackTest`](../src/back_test/backtest.py#L74) espera `.timestamp` y `.open.bid`; [`predictor_simple.py`](../src/predict_ia/predictor_simple.py#L74) espera `.close.bid`. Aun cuando las anotaciones no se comprueban automáticamente, `timestamp=` no es un parámetro de `common.Candle` y sus floats previstos no proporcionan `.bid`/`.ask`. Hay que decidir la representación y migración antes de corregir consumidores; no suponer que la vela común conserva spread.

[`docs/common.md`](common.md#L80) describe aún dos clases y enlaza la clase eliminada; requiere actualización posterior autorizada, fuera de este encargo.

## 9. Pruebas existentes y estado

La búsqueda de imports y llamadas no identificó pruebas unitarias dedicadas a `Market`, `Position`, `Buy`, `Sell` o `PartialClose` en `tests`. Sí se encontraron estas pruebas indirectas:

| Archivo y test | Aserciones pertinentes | Estado en esta revisión |
|---|---|---|
| [`test_controlador_robusto.py::TestControladorRobusto.test_03_cierre_ticket`](../tests/test_controlador_robusto.py#L510) | Abre BUY `0.10`, aplica cierre `0.04` vía controlador, verifica `lots_open == 0.06`, BN `3.52` y EQ del controlador/solver. No verifica explícitamente SELL ni cierre total. | **Bloqueado**: al descubrir el módulo se produjo `IndentationError` en línea 1540; no se ejecutó el test. |
| [`test_controlador_robusto.py::TestControladorRobusto.test_02_nominal_y_robusto`](../tests/test_controlador_robusto.py#L370) | Compara `market.eq_real(P0)` con EQd de raíz para ese escenario y número de posiciones con aperturas de raíz. | Mismo bloqueo de sintaxis; no ejecutado. No demuestra equivalencia general EQ/EQd. |
| [`test_trips_solver.py::TestTripsSolver`](../tests/test_trips_solver.py#L98) | `test_3_instantes_libre_max_total_equity`, `test_3_instantes_maximizar_c0_c1_con_restriccion_c3` y `test_3_instantes_probabilidades_sesgadas` crean un `Market` vacío como entrada del solver y verifican soluciones; no son pruebas directas de ejecución de cierres en `Market`. | No ejecutados; el import normal de `Market` está bloqueado. La suite advierte que muestra gráficos por defecto. |
| [`test_backtest_robusto.py::TestBackTestRobusto.test_01_cinco_velas_evolucion`](../tests/test_backtest_robusto.py#L33) | Verifica secuencia de estados y registros, evolución del radio, copia de EQ/BN y que el backtest conserva el controlador/mercado. | Descubrimiento **fallido por `market.candle`**; no se ejecutó el test. |
| [`backtest_test.py::BackTestTests`](../tests/backtest_test.py#L66) | `test_tres_instantes_fallo_acierto_maximizar_acierto` y `test_diez_instantes_acierto_fallo_alternado_maximizar_acierto` prueban escenarios de backtest con predictor controlado. | No ejecutados; importan la vela eliminada. |
| [`test_controlador_acierto_fallo.py::TestControladorAciertoFallo.test_falla_en_k1_reoptimiza`](../tests/controlador_acierto_fallo/test_controlador_acierto_fallo.py#L60) | Comprueba resultados no nulos y dos llamadas al predictor ante fallo; usa el mercado indirectamente. | No ejecutado; depende de la serie y de imports de `market`. |

Faltan pruebas directas y aisladas para ambos lados, ticket e índice, conciliación con varios cierres y posiciones, cierre total, errores y atomicidad, lotes cero/negativos/no finitos/excesivos, precisión y conversión, mutabilidad superficial, tiempos y contrato estricto de spread. No se crearon pruebas.

Comandos ejecutados desde la raíz con `PYTHONPATH=src` y `PYTHONDONTWRITEBYTECODE=1`:

```powershell
.\env311\Scripts\python.exe -B -c "import market"
.\env311\Scripts\python.exe -B -m unittest discover -s tests -p test_controlador_robusto.py
.\env311\Scripts\python.exe -B -m unittest discover -s tests -p test_backtest_robusto.py
```

Resultados: el primero falló por `market.candle`; los dos descubrimientos fallaron antes de ejecutar casos por `IndentationError` y `ModuleNotFoundError`, respectivamente. `unittest` comunica un error de carga en cada comando; **no equivale a un test funcional ejecutado**. El intérprete invocado informó Python 3.11.2. Los ejemplos se calcularon aparte mediante aritmética `decimal.Decimal` en ese intérprete: apertura `-2`, parcial `4` y `6`, total `10` para cada lado.

## 10. Discrepancias, decisiones y trazabilidad

1. **Importación y vela:** retirar referencias incompatibles exige una migración coherente a una sola `common.Candle`; decidir representación bid/ask, nombre y tipo de tiempo, volumen y adaptación de consumidores antes de implementar. Actualizar después `docs/common.md` con autorización.
2. **Precio:** `ask > bid` es un contrato confirmado no impuesto por los constructores. Decidir validación de tipos, finitud, escala y respuesta ante errores; no atribuir a `Market` validaciones de consumidores.
3. **Lotes, tiempo y estado:** decidir restricciones y tratamiento de entradas inválidas, orden temporal, control de mutabilidad y atomicidad; hoy existen riesgos de inconsistencia y cierres por vías que eluden BN.
4. **Magnitudes:** confirmar significado económico, escala por instrumento, unidades, política de redondeo/conversión y, si procede, costes; no se ha aprobado añadirlos ni equiparar EQ con EQd.
5. **Verificación:** corregir en una tarea aprobada el bloqueo de imports y el error de indentación, y después ejecutar pruebas seguras y añadir casos deterministas según el alcance aprobado. No se concluye que el backtest ni el modelo estén validados.

Referencia inspeccionada: commit `8233a2c529552c8b98dc70e069aa2da50247552b`. Antes de crear este documento, Git mostraba modificada `specs/001-backtest/spec.md`, eliminada `src/market/candle.py` y sin seguimiento `docs/audits/`, `specs/001-backtest/backtest-mpc-trips.md` y `specs/003-market/`. Se preservan esos cambios locales. La documentación se basa en los archivos locales, no presupone que el commit refleje la eliminación. Enlaces relativos arriba identifican la evidencia fuente.
