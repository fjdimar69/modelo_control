# Paquete `lp_model`

Las estrategias de DifferencesSolver y su base se definen ahora en un único
módulo: [differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py).
El [índice de estrategias](differences_solver_estrategias.md) indica clases,
importaciones y validación de la reorganización. Las descripciones históricas
de este documento no sustituyen ese índice de ubicación actual.

## 1. Finalidad y límites

Mapa técnico de la implementación local para [SPEC-005](../specs/005-lp_model/spec-lp_model.md), requisitos LP-D01…LP-D09. Inspección y ejecución: 18/12/2026. Referencia Git: `5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18`. Describe arquitectura, contratos, extensión y consumidores; no valida las formulaciones ni establece equivalencias entre modelos.

`DifferencesSolver` construye decisiones de apertura y cierre para una secuencia de aciertos con fallos terminales. `TripsSolver` construye decisiones sobre un árbol de historias suministrado por el llamador. Cada uno delega objetivo y restricciones particulares a una estrategia. Los solvers producen planes condicionados por escenario; la aplicación de operaciones corresponde a los controladores y a `market`.

Las formulaciones, oráculos independientes y validaciones matemáticas quedan pendientes de [SPEC-005A](../specs/005-lp_model/spec-differences_solver.md) y [SPEC-005B](../specs/005-lp_model/spec-trips_solver.md). Los documentos `docs/differences_solver.md` y `docs/trips_solver.md` no existen en esta inspección. Este documento no los sustituye ni declara cerrada la fase de backtest de [SPEC-001](../specs/001-backtest/spec.md).

Contexto documental leído: [AGENTS.md](../AGENTS.md), SPEC-001, SPEC-005, [common](common.md), [market](market.md), [tree](tree.md) y la [auditoría previa de backtest](audits/auditoria-backtest-mpc-trips.md). Las rutas antiguas de tests de esta última no describen la organización local actual.

## 2. Inventario y exportaciones

Los enlaces señalan definiciones o puntos de entrada. «Consumido» significa que se encontró una referencia estática; no certifica que esa ruta funcione.

| Módulo | Clases, API y papel | Dependencias / estado |
|---|---|---|
| [__init__.py](../src/lp_model/__init__.py#L1) | Exporta `Price`, `Posicion`, `Compra`, `Venta`, `CerrarCompra`, `CerrarVenta`, `DifferencesSolver`, `MultiDifferencesSolver`, `EstrategiaCustom`, `EstrategiaMaximizarAcierto`, `EstrategiaMaximinFallo` mediante `__all__`. | Importa `common.price` y los módulos correspondientes; importar el paquete requiere OR-Tools. |
| [posiciones.py](../src/lp_model/posiciones.py#L8) | `Posicion`, `Compra`, `Venta`, `CompraPasada`, `VentaPasada`, `CerrarCompra`, `CerrarVenta`; propiedades, `pl(precio)` y `discretizar(solver)`. | `Decimal`, `common.Price`, OR-Tools. Objetos de optimización. |
| [resultado.py](../src/lp_model/resultado.py#L13) | `ProblemaSolver`, `MagnitudesEscenario`, `CierreResultado`, `PosicionResultado`, `ResultadoSolver`; DTO y accesos (§4). | `dataclasses`, tipos estándar, `Decimal`, `Price`. Consumido por controlador y dibujo. |
| [differences_solver.py](../src/lp_model/differences_solver.py#L22) | `ModelContext`, `DifferencesSolver`, alias `PosicionPasada`; setters, carga de posiciones y `solve`. | Posiciones, resultados, `SolverEstrategia`, OR-Tools. Construcción común en `_build_model`; extracción en `_construir_resultado`. |
| [differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py#L26) | ABC `SolverEstrategia`, propiedad `escenario_trayectoria`, método `aplicar`. | OR-Tools y ABC; contrato de extensión. |
| [differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py#L106) | `EstrategiaCustom`. | Subclase de `SolverEstrategia`, usada por tests y `main_forex.py`. |
| [differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py#L233) | `EstrategiaMaximizarAcierto`. | Subclase de `SolverEstrategia`, referencias en tests y scripts. |
| [differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py#L326) | `EstrategiaMaximinFallo`. | Subclase de `SolverEstrategia`; contrato roto por nombre no definido (§9). |
| [full_differences_solver.py](../src/lp_model/full_differences_solver.py#L18) | `FullDifferencesSolver(DifferencesSolver)`, alias `PosicionPasada`. Redefine `solve` y añade `EQC`/`eq_close` en acierto. | Repite construcción común; test específico existente; incompatibilidad de firmas demostrada. |
| [multi_differences_solver.py](../src/lp_model/multi_differences_solver.py#L7) | `MultiDifferencesSolver(DifferencesSolver)`. Pretende construir un contexto fresco por estrategia y escoger resultado. | Reutiliza `_build_model`; exportado, sin consumidor adicional encontrado fuera de la definición/exportación. Incompatibilidades pendientes (§9). |
| [trips_solver.py](../src/lp_model/trips_solver.py#L16) | `OperacionTrip`, `ResultadoNodoTrip`, `ResultadoTrips`, `ContextoTrips`, `TripsSolver`. | OR-Tools, `Decimal`, dataclasses, interfaz y estrategia terminal del módulo siguiente. Consume árbol y mercado mediante atributos, sin importar sus clases. |
| [solver_trips_estrategias.py](../src/lp_model/solver_trips_estrategias.py#L7) | `TripsSolverEstrategia`, `IdentificadorCaminoTrips`, `IdentificadorCaminoPorIndice` y ocho estrategias (§6). Alias `MaximizarConEQdMínimo`. | ABC y `Mapping`; opera sobre el contexto OR-Tools. Consumido por solver, controlador, tests y experimentos. |
| [new_solver_trips_estrategias.py](../src/lp_model/new_solver_trips_estrategias.py#L32) | Módulo alternativo con sus propias interfaces de estrategia e identificador, ocho estrategias y helper privado `_datos_caminos`. | Consumido explícitamente por `experiments/new_experiments_trips_solver.py`; no es el módulo predeterminado de `TripsSolver`. |
| [differences_solver  copia_seguridad.py](../src/lp_model/differences_solver%20%20copia_seguridad.py#L17) | Copia con `DifferencesSolver`, alias `PosicionPasada`; setters, carga y `solve`, helpers de extracción/impresión. | Fuente histórica/auxiliar: no se encontró importación activa. No es la clase reexportada. |
| [trips_solver - Copy.py](../src/lp_model/trips_solver%20-%20Copy.py#L11) | Copia con los cuatro DTO/contextos, `TripsSolver`, `TripsSolverEstrategia` y `MaximizarEQTerminal` internos. | Fuente histórica/auxiliar: no se encontró importación activa. Conservada sin cambios. |

No hay funciones públicas libres en los módulos activos del paquete: la API se ofrece mediante clases y métodos; hay alias de tipos y el alias acentuado. `TripsSolver`, DTO, interfaces, posiciones pasadas y `FullDifferencesSolver` se importan desde sus módulos; no aparecen en `__all__` del paquete.

## 3. Arquitectura y flujo de datos

### 3.1 Familia Differences

```mermaid
classDiagram
    DifferencesSolver <|-- FullDifferencesSolver
    DifferencesSolver <|-- MultiDifferencesSolver
    DifferencesSolver o-- SolverEstrategia : inyectada
    SolverEstrategia <|-- EstrategiaCustom
    SolverEstrategia <|-- EstrategiaMaximizarAcierto
    SolverEstrategia <|-- EstrategiaMaximinFallo
    DifferencesSolver ..> ModelContext : construye
    ModelContext o-- Posicion
    Posicion <|-- Compra
    Posicion <|-- Venta
    Posicion <|-- CerrarCompra
    Posicion <|-- CerrarVenta
    CerrarCompra --> CompraPasada : admite también Compra
    CerrarVenta --> VentaPasada : admite también Venta
    DifferencesSolver ..> ProblemaSolver
    DifferencesSolver ..> ResultadoSolver
    ResultadoSolver *-- MagnitudesEscenario
    ResultadoSolver *-- PosicionResultado
    PosicionResultado *-- CierreResultado
```

Flujo efectivo: controlador prepara precios, trayectorias, posiciones traducidas y BN previo → setters/carga → `_build_model(bn_acumulado, verbose)` crea backend, aperturas/cierres, magnitudes y balances → `estrategia.aplicar(...)` añade restricciones y objetivo → `lp.Solve()` → `_construir_resultado(...)` extrae DTO → controlador interpreta operaciones del nodo aplicable → `Market` registra ejecución. El solver no abre ni cierra posiciones de mercado.

[`ModelContext`](../src/lp_model/differences_solver.py#L22) contiene `lp`, `N`, funciones `precio(k,s)`, `path_to(k,s)`, `leaf_paths()`, aperturas raíz `C0/V0`, aperturas por escenario `C/V`, cierres `cC/cV` y diccionarios `PL/BN/EQ`. Es contexto interno reutilizable por derivados, no el argumento de `SolverEstrategia`: esta recibe solo `lp`, `EQ`, horizonte, trayectorias y la bandera de posiciones pasadas. `leaf_paths` está anotado como callable que devuelve lista, pero la implementación es un generador.

### 3.2 Familia Trips

```mermaid
classDiagram
    TripsSolver o-- TripsSolverEstrategia : inyectada o predeterminada
    TripsSolver ..> ContextoTrips : construye
    TripsSolver ..> Arbol : consulta
    TripsSolver ..> Market : lee posiciones y BN
    TripsSolverEstrategia <|-- MaximizarEQTerminal
    TripsSolverEstrategia <|-- MaximizarConEQdMinimo
    TripsSolverEstrategia <|-- MaximizarEQdRobustoL1
    MaximizarConEQdMinimo o-- IdentificadorCaminoTrips
    IdentificadorCaminoTrips <|-- IdentificadorCaminoPorIndice
    TripsSolver ..> ResultadoTrips
    ResultadoTrips *-- ResultadoNodoTrip
    ResultadoNodoTrip *-- OperacionTrip
    ControladorRobusto ..> TripsSolver
    ControladorRobusto ..> Market : ejecuta raíz
```

El diagrama muestra ejemplos de estrategias; el catálogo exhaustivo está en §6. Flujo: árbol y mercado opcional → validación de raíz/padres/rutas y orden por profundidad e ID → lectura de inventario previo y BN → variables enteras de apertura/cierre y magnitudes por nodo → `ContextoTrips` → `estrategia.aplicar(contexto)` → `Solve()` → extracción de nodos, operaciones y caminos → consumidor selecciona la raíz o el camino pertinente. Las probabilidades no se leen de las ramas del árbol: las estrategias que las necesitan las reciben por separado.

[`ContextoTrips`](../src/lp_model/trips_solver.py#L44): `lp: Any`, `nodos: list[str]` ordenados, `hojas: list[str]` en el orden de `arbol.hojas()`, `aperturas[(id,lado)]`, `cierres[(id,key)]`, `magnitudes[(id,nombre)]`, `inventario_final[(id,key)]`. `lado` es `buy/sell`; `key` es `('new', id_origen, lado)` o `('past', índice_en_lista_como_str, lado)`. Aperturas/cierres se expresan en unidades discretas, no en lotes; inventario contiene expresiones LP. El contexto permite a estrategias añadir variables y restricciones sin modificar el constructor común.

## 4. Posiciones, contratos y resultados

### 4.1 Abstracciones de posiciones

[`Posicion`](../src/lp_model/posiciones.py#L8) almacena `ticket`, variable `var`, apertura `open`, límite `lots_max=0.1` y punto interno `0.00001`. Tiene `@abstractmethod` en `pl`, pero no hereda de `ABC`: no impide por sí sola instanciar la clase base. `discretizar` añade selectores booleanos para una cantidad única en pasos de 0.01 lotes. No es una posición ejecutada ni hereda de [`market.Position`](../src/market/position.py).

| Clase / constructor | Datos y comportamiento |
|---|---|
| `Compra(ticket, name, open: Price, solver)` | Apertura a ask; variable de lotes; valoración PL a bid. |
| `Venta(ticket, name, open: Price, solver)` | Apertura a bid; variable de lotes; valoración PL a ask. |
| `CompraPasada(ticket, name, open_ask: Decimal, lotes: float)` | No hereda de `Posicion`. Lotes constantes en `lots_max`, `var=None`; PL numérico a bid. |
| `VentaPasada(ticket, name, open_bid: Decimal, lotes: float)` | Mismo contrato de datos previos, valoración a ask. |
| `CerrarCompra(compra, name, solver)` | Hereda de `Posicion`; toma ticket, límite y apertura de Compra o CompraPasada mediante atributos. Variable de lotes cerrados. |
| `CerrarVenta(venta, name, solver)` | Admite Venta o VentaPasada mediante el mismo contrato. |

Las clases de cierre conservan la apertura original en `_compra/_venta`; su propiedad heredada `open` no es el precio de cierre. El precio de valoración llega a `pl(precio)`. Un ticket LP identifica una referencia interna; las aperturas nuevas usan tickets de nivel, no tickets únicos del mercado. Los DTO de Differences no conservan tickets: el consumidor reconstruye la correspondencia por orden de posiciones pasadas.

Precios: cotizaciones `Decimal` en el contrato de `common.Price`; lotes y coeficientes LP: `float`. PL, BN y equity usan la escala de lotes multiplicados por diferencias en puntos del código; no hay conversión documentada a divisa de cuenta ni multiplicador de contrato. No denominarlos euros o dólares. `pip_size` de Differences se almacena, pero las clases de posiciones usan el punto fijo interno; véase §9.

### 4.2 Entrada/salida Differences

DTO definidos en [`resultado.py`](../src/lp_model/resultado.py#L13); dataclasses `frozen=True`, sin validación automática y con inmutabilidad superficial (el diccionario de magnitudes puede mutarse).

| Tipo | Campos, accesos y unidades |
|---|---|
| `ProblemaSolver` | `precio_inicial: Price`; `precios_acierto/fallo: Tuple[Price,...]`; `trayectoria_acierto/fallo: Tuple[float,...]` en escala de equity; `posiciones_pasadas: Tuple`. `n` toma longitud de aciertos; `precio_acierto(k)` y `precio_fallo(k)` usan índice `k-1`. No contiene BN inicial ni estado del solver. |
| `MagnitudesEscenario` | `pl`, `bn`, `eq: float`; `eq_close: Optional[float]=None`. PL flotante y BN realizado en ese nodo; equity incluye BN previo y acumulación a lo largo de la ruta. `eq_close` describe valoración excluyendo nuevas aperturas del nodo. |
| `CierreResultado` | `instante: int` (0 o futuro), `escenario: Optional[str]` (`a/f`, None en raíz), `precio_cierre: Decimal`, `lotes: float`. |
| `PosicionResultado` | `tipo: str` (`compra/venta`), `instante_apertura: int` (-1 pasada, 0 raíz, futuro), `escenario_apertura: Optional[str]`, `precio_apertura: Decimal`, `lotes_apertura: float`, `cierres: Tuple[CierreResultado,...]`. Cierres en ramas alternativas no representan ejecuciones simultáneas. |
| `ResultadoSolver` | `objetivo`, `pl0`, `bn0`, `eq0: float`; `magnitudes: Dict[Tuple[int,str], MagnitudesEscenario]`; `posiciones: Tuple[PosicionResultado,...]`. `riesgo` es alias de `objetivo`, no una medida universal de riesgo. |

Accesos públicos: `eq(k,s)`, `bn(k,s)`, `pl(k,s)` indexan el diccionario y pueden lanzar `KeyError`; `eq_on_close(k,s)` devuelve None si falta el nodo o su magnitud; `imprimir_operaciones(titulo=...)` escribe en consola. `DifferencesSolver` redondea magnitudes y objetivo a dos decimales, deja lotes sin ese redondeo, filtra aperturas/cierres con tolerancia `1e-9` y entrega `eq_close=None`. Full pretende calcular `eq_close` para acierto. El docstring de `eq0` omite el BN previo que sí incorpora el constructor del modelo.

### 4.3 Salida Trips

Definiciones en [`trips_solver.py:16`](../src/lp_model/trips_solver.py#L16).

| Tipo | Campos y contrato |
|---|---|
| `OperacionTrip` | Frozen: `tipo: str` (`ABRIR_BUY`, `ABRIR_SELL`, `CERRAR_BUY`, `CERRAR_SELL`), `posicion: str` (`buy@id`, `sell@id`, `pasada:ticket`), `lotes: float`, `precio: Decimal`. Cantidades positivas recuperadas, redondeadas a ocho decimales. |
| `ResultadoNodoTrip` | Mutable: `id: str`, `padre: str|None`, `instante: int`, `nombre_precio: str`, `bid/ask: Decimal`, `magnitudes: dict[str,float]`, `operaciones: list[OperacionTrip]`. |
| `ResultadoTrips` | Mutable: `nodos: dict[str,ResultadoNodoTrip]`, `caminos: list[list[str]]` de raíz a cada hoja, `objetivo: float`, `estado: int` OR-Tools. |

Magnitudes por nodo: `PLa` es PL antes de operar; `PLd` PL después de cierres y aperturas; `delta_BN` es lo realizado en ese nodo; `BN` realizado acumulado incluyendo el histórico del mercado; `EQa` equity antes de operar y `EQd` después. Son valores `float` en la escala económica del solver, sin redondeo de dos decimales. No equiparar estas claves con `EQ` de Differences por el parecido del nombre ni reinterpretar EQd como incremento respecto de cero. El BN histórico puede desplazar su nivel.

Acceso: `resultado.nodos[id].magnitudes['EQd']`, `.operaciones`, y `resultado.caminos[i][-1]` para la hoja. No hay métodos de ejecución en estos DTO. Se emiten aperturas antes que cierres en la lista, pero el controlador robusto valida y ejecuta primero cierres. En hojas puede conservarse inventario; un plan no implica liquidación terminal automática.

## 5. API e invocaciones

### 5.1 DifferencesSolver

[`Constructor`](../src/lp_model/differences_solver.py#L46): `DifferencesSolver(spread: Decimal, estrategia: SolverEstrategia, solver_name='SCIP', lots_max=0.1, pip_size=Decimal('0.00001'))`. Estrategia obligatoria, sin valor predeterminado.

1. `set_precio_inicial(precio: Price)` fija k=0.
2. `set_precios(precios_acierto: List[Price], precios_fallo: List[Price])` copia listas y exige igual longitud. Esta longitud es el horizonte N.
3. Opcional: `add_posiciones_pasadas(List[CompraPasada|VentaPasada])` valida tipos y **acumula** posiciones; no reemplaza ni limpia las anteriores.
4. `solve(trayectoria_acierto: List[float], trayectoria_fallo: List[float], bn_acumulado=0.0, verbose=False)` devuelve `(ProblemaSolver, ResultadoSolver)` o None.

Ejemplo de uso de la API actual, con datos preparados por el consumidor (no es un test matemático adicional):

```python
solver = DifferencesSolver(spread=spread, estrategia=estrategia)
solver.set_precio_inicial(precio_actual)
solver.set_precios(precios_acierto, precios_fallo)
# Sin operaciones anteriores: omitir add_posiciones_pasadas.
par = solver.solve(trayectoria_acierto, trayectoria_fallo, bn_acumulado=0.0)
```

Con operaciones anteriores se crea preferentemente un solver nuevo por optimización, se llama `AdaptadorLP.traducir(market.positions_open)`, se guardan los tickets de los pares y se cargan sus objetos LP; se pasa `float` compatible con `market.bn_acumulado` a `solve`. El precio actual se suministra por separado: no se deduce de aperturas previas. Los límites de lotes de nuevas aperturas están realmente fijados por las clases de posiciones (§9); las pasadas conservan su lote abierto como límite de cierre.

Differences no recibe `market`: ausencia de mercado en la invocación directa no implica ausencia de historia económica. Mercado vacío y BN=0 se representa con lista vacía y BN cero; mercado sin posiciones pero con BN acumulado requiere lista vacía **y ese BN explícito**. La bandera `has_posiciones_pasadas` solo depende de la lista, no de BN distinto de cero.

No se comprueba explícitamente precio inicial establecido, N positivo ni longitud de las dos trayectorias en el `solve` base. El consumidor debe preparar entradas coherentes; no hay garantía general de error de validación anticipado.

Derivados: [`Full.solve(trayectoria, bn_acumulado=0.0, verbose=False)`](../src/lp_model/full_differences_solver.py#L25) conserva interfaz de una trayectoria y exige longitud N. [`Multi.solve(trayectoria, bn_acumulado=0.0, estrategias=None, selector='pick_best_sum', verbose=False)`](../src/lp_model/multi_differences_solver.py#L15) pretende resolver con varias estrategias; `selector` no gobierna una selección alternativa en el código leído. No usar estos derivados como ejemplos ejecutables de la API base actual: presentan incompatibilidades (§9).

### 5.2 TripsSolver

[`Constructor`](../src/lp_model/trips_solver.py#L78): `TripsSolver(arbol, market=None, estrategia=None, lots_max=0.1, lote_paso=0.01, pip_size=Decimal('0.00001'), solver_name='SCIP', usar_nombres_variables=True)`. `solve(verbose=False) -> ResultadoTrips`.

Árbol requerido: `raiz` (Nodo o ID), `nodos` (iterable o dict de nodos), `padre(id)`, `hojas()`; cada nodo tiene `id`, `instante`, `precio.bid/ask`, opcional `nombre_precio`. Horizonte y cotizaciones vienen del árbol; no existe argumento horizonte en el solver. La validación comprueba raíz, padres, ciclos, conexión y existencia de hojas. No equivale a validar todos los precios o todo el contrato del árbol.

| Modalidad | Invocación / lectura efectiva |
|---|---|
| Sin market | `TripsSolver(arbol, estrategia=estrategia).solve()`; inventario previo vacío, BN inicial cero. |
| Market vacío y BN cero | `TripsSolver(arbol, market=market, estrategia=estrategia).solve()`; lee lista vacía y cero. Es una modalidad distinta de omitir el objeto, aunque esos datos iniciales coincidan. |
| Sin posiciones pero con BN previo | Lee lista vacía y `float(market.bn_acumulado)`; omitir market perdería ese saldo. |
| Con posiciones previas | Lee `list(market.positions_open)`, `open`, `lots_open`, `ticket`; reconoce lado por nombre de clase que contenga buy/compra o sell/venta. Lee BN de forma independiente. No usa `AdaptadorLP`. |

`lots_max` limita unidades de cada nueva apertura; `lote_paso` determina la discretización. Se exige que ambos sean positivos y que las cantidades usadas sean múltiplos del paso dentro de `1e-7`; posiciones previas pueden tener otro límite total, pero sus lotes deben cumplir el paso. `pip_size` parametriza coeficientes. Con estrategia None se crea `MaximizarEQTerminal`; el código usa `estrategia or ...`, por lo que también sustituye un objeto de estrategia falsy.

`solve` lee el estado actual al ejecutarse, crea un LP nuevo y no llama métodos mutadores de market. `ControladorRobusto` ejecuta únicamente operaciones de raíz tras resolver; los nodos futuros son planes. No hay conexión a cuentas reales en esta API.

## 6. Catálogo de estrategias y extensión

### 6.1 SolverEstrategia

Firma abstracta en [`differences_solver_estrategias.py:64`](../src/lp_model/differences_solver_estrategias.py#L64): `aplicar(self, lp, EQ: dict, N: int, trayectoria_acierto: List[float], trayectoria_fallo: List[float], has_posiciones_pasadas: bool) -> pywraplp.Variable`. Propiedad abstracta `escenario_trayectoria -> str` (`a/f`). `EQ` tiene clave 0 y claves `(k,s)`. La implementación añade restricciones particulares, fija `lp.Maximize/Minimize` y devuelve la variable cuyo valor se extrae como objetivo. No recibe objetos de mercado ni el contexto completo.

| Implementación | Escenario declarado / comportamiento efectivo y consumidores |
|---|---|
| [EstrategiaMaximinFallo](../src/lp_model/differences_solver_estrategias.py#L349) | Declara `a`; pretende piso en acierto y objetivo maximin en fallo, incluyendo raíz con posiciones previas. Usa `trayectoria` no definido; para N positivo esa ruta produce NameError. Referenciada por main y tests de backtest. |
| [EstrategiaMaximizarAcierto](../src/lp_model/differences_solver_estrategias.py#L262) | Declara `f`; el cuerpo activo exige no decrecimiento de ambas series y maximiza agregado simple de aciertos. Los pisos y ponderación descritos en el docstring están comentados. Usada por main y prueba Full. |
| [EstrategiaCustom](../src/lp_model/differences_solver_estrategias.py#L115) | Declara `f`; el cuerpo fija internamente trayectoria de acierto, añade condiciones de crecimiento/orden entre escenarios y maximiza agregado de fallos. No aplica los pisos recibidos como sugiere el contrato general. Usada por main y test base. |
| [MockStrategy](../tests/differences_solver/full_solver_test.py#L20) | Auxiliar externo en tests; objetivo constante, interfaz antigua de una trayectoria. No se usa en el test activo de Full. |

Búsqueda en `src`, `tests`, `experiments`: no se encontraron otras subclases externas de `SolverEstrategia`. La extensión requiere implementar la firma vigente, no copiar la de MockStrategy ni las llamadas de Full/Multi. Los detalles matemáticos y decisiones sobre comentarios frente a código se reservan a SPEC-005A.

### 6.2 TripsSolverEstrategia e identificación de caminos

[`TripsSolverEstrategia.aplicar(self, contexto) -> None`](../src/lp_model/solver_trips_estrategias.py#L7). Puede consumir todo el contexto (§3), crear variables auxiliares y restricciones y fijar el objetivo directamente; el retorno no se utiliza. El solver no comprueba `isinstance`, por lo que también admite un objeto compatible por su método `aplicar`.

[`IdentificadorCaminoTrips.identificar(indice_camino: int, hoja_terminal: str) -> str`](../src/lp_model/solver_trips_estrategias.py#L13) desacopla etiquetas lógicas de IDs del árbol. `IdentificadorCaminoPorIndice(prefijo='C')` produce C0, C1… por orden de hojas, no por precio ni clasificación financiera. Ese orden coincide con `ResultadoTrips.caminos`. No debe sustituirse por orden lexicográfico sin revisar el contrato del consumidor.

Todas las filas siguientes implementan `aplicar(contexto)`. Las firmas indicadas son las de constructor; objetivo y restricciones particulares viven en ese método, no en `TripsSolver`.

| Estrategia de solver_trips_estrategias | Parámetros / responsabilidad efectiva |
|---|---|
| [MaximizarEQTerminal](../src/lp_model/solver_trips_estrategias.py#L42) | Sin parámetros; predeterminada. Agrega EQd terminal sin ponderación. El cuerpo suma, aunque el docstring dice media. Usada en tests y experimentos. |
| [MaximizarEQdCaminoC0](../src/lp_model/solver_trips_estrategias.py#L57) | `nodo_objetivo='S21'`; usa ese nodo si existe, aunque no sea hoja; alternativa: hoja lexicográficamente menor. Tests no descubiertos (§8). |
| [MaximizarEQdCaminoC3](../src/lp_model/solver_trips_estrategias.py#L411) | `nodo_objetivo='S23'`; alternativa lexicográficamente mayor. Tests no descubiertos. |
| [MaximizarEQdP22](../src/lp_model/solver_trips_estrategias.py#L383) | `prefijo_nodo='S22'`; agrega EQd de nodos con ese prefijo; falla si no hay coincidencias. Test no descubierto. |
| [MaximizarEQdEsperadoConProbabilidades](../src/lp_model/solver_trips_estrategias.py#L84) | `probabilidades_por_camino`, `identificador_camino=None`, `umbral_perdidas=2.0`; pondera hojas y añade piso directo con el umbral recibido. Prueba activa sesgada y experimentos. No convierte el signo positivo como dice el docstring. |
| [MaximizarConEQdMinimo](../src/lp_model/solver_trips_estrategias.py#L147) | `caminos_objetivo`, `eqd_minimos_por_camino`, `probabilidades_por_camino=None`, `identificador_camino=None`; separa selección de caminos objetivo y pisos. Pesos uno si no se dan probabilidades. Alias `MaximizarConEQdMínimo` apunta a la misma clase. Test activo y experimentos. |
| [MaximizarBeneficioRiesgoPonderado](../src/lp_model/solver_trips_estrategias.py#L254) | `probabilidades_por_camino`, `lambda_beneficio`, `identificador_camino=None`; compromiso de beneficio y pérdida con auxiliares. Valida lambda en [0,1]. Usada en experimentos. |
| [CustomEstrategia](../src/lp_model/solver_trips_estrategias.py#L331) | `umbral`, `identificador_camino=None`; requiere C0…C3. El cuerpo usa condiciones fijas sobre C0/C1 y equilibrio C2/C3, objetivo agregado C2/C3; no usa el umbral guardado. Docstring describe otra selección. Consumida por experimento custom. |

Las estrategias con probabilidades comprueban presencia y no negatividad en sus caminos usados; no certifican en general finitud ni suma uno. No asumir el validador del controlador robusto en invocaciones directas.

### 6.3 Módulo alternativo y extensiones externas

[`new_solver_trips_estrategias.py`](../src/lp_model/new_solver_trips_estrategias.py#L1) tiene interfaces distintas como objetos Python aunque repitan nombre y contrato. Puede inyectarse explícitamente sin cambiar imports del solver, gracias a `aplicar(contexto)`. Su consumidor verificado es [new_experiments_trips_solver.py](../experiments/new_experiments_trips_solver.py#L40), no el constructor predeterminado.

| Clases del módulo alternativo | Constructor / papel |
|---|---|
| `TripsSolverEstrategia`, `IdentificadorCaminoTrips`, `IdentificadorCaminoPorIndice` | Mismas firmas de métodos descritas arriba; identificador concreto con `prefijo='C'`. |
| `MaximizarEQTerminal` | Sin parámetros; agregado terminal. |
| `MaximizarEQdEsperadoConProbabilidades` | `probabilidades_por_camino, identificador_camino=None, umbral_perdidas=2.0`; ponderación y piso. |
| `MaximizarConEQdMinimo` | `caminos_objetivo, eqd_minimos_por_camino, probabilidades_por_camino=None, identificador_camino=None`; selección y pisos. |
| `MaximizarBeneficioRiesgoPonderado` | `probabilidades_por_camino, lambda_beneficio, identificador_camino=None`; beneficio/riesgo. |
| [MaximizarMediaCVaR](../src/lp_model/new_solver_trips_estrategias.py#L354) | `probabilidades_por_camino, alfa=0.95, gamma_riesgo=1.0, identificador_camino=None`; objetivo con riesgo de cola. |
| [MaximizarConRestriccionProbabilistica](../src/lp_model/new_solver_trips_estrategias.py#L393) | `probabilidades_por_camino, piso_eqd, probabilidad_maxima_incumplimiento, cotas_inferiores_eqd_por_camino, identificador_camino=None`; restricción probabilística, requiere cotas válidas del integrador. |
| [MaximizarPeorCamino](../src/lp_model/new_solver_trips_estrategias.py#L440) | Sin parámetros; objetivo sobre peor hoja. |
| [MaximizarDROProbabilidadesIntervalo](../src/lp_model/new_solver_trips_estrategias.py#L453) | `probabilidades_minimas_por_camino, probabilidades_maximas_por_camino, identificador_camino=None`; incertidumbre por intervalos. |

El helper privado `_datos_caminos` centraliza datos/validaciones para algunas estrategias nuevas; no implica que todas las estrategias del paquete compartan esas validaciones. El módulo declara EQd como resultado diferencial respecto de cero: su compatibilidad económica con BN histórico necesita decisión (§9), no una reinterpretación automática.

Extensión productiva fuera del paquete: [`MaximizarEQdRobustoL1`](../src/mcpa/controlador_robusto.py#L44), subclase de la interfaz original, constructor `(probabilidades_por_hoja, radio, piso_eqd=None)`, método `aplicar(contexto)`. Usa IDs reales de hojas, valida probabilidades finitas y normalizadas, radio en [0,2] y piso finito; añade objetivo y protección opcional. La crea `ControladorRobusto`; sus detalles quedan para SPEC-005B. No se modificó calibración del radio.

Extensión externa de prueba: [`EstrategiaPrueba`](../tests/trips_solver/test_trips_solver.py#L62), constructor `(raiz_id, nodo_subida_id)`, fija una apertura/cierre parcial y delega objetivo a `MaximizarEQTerminal`. Sus helpers se conservan, pero ningún método activo la ejercita. La copia histórica de Trips define otra interfaz y estrategia internas; no es una extensión productiva. No se encontraron otros implementadores externos en las fuentes buscadas.

## 7. Consumidores, adaptadores y dependencias técnicas

| Componente | Relación verificada |
|---|---|
| [common.Price](../src/common/price.py) | Cotizaciones bid/ask de entrada; también reexportado por lp_model. Ver [contrato](common.md). |
| [market](market.md) | Mantiene tickets, posiciones ejecutadas, cierres y BN. El solver de optimización no reemplaza su contabilidad. Trips lee atributos; Differences recibe objetos traducidos. |
| [AdaptadorLP](../src/mcpa/adaptador_lp.py#L12) | `traducir(posiciones)` ordena por ticket y devuelve pares `(ticket, CompraPasada|VentaPasada)` con `open` y `float(lots_open)`. Todo objeto no Buy se trata como venta; no valida explícitamente Sell. Su afirmación de ser el único punto que conoce ambos dominios no abarca la lectura directa de market en Trips. |
| [ControladorMPC](../src/mcpa/controlador.py#L229) | Crea Differences por ciclo, prepara precios/ambas trayectorias y BN, aplica solo k=0 con `_aplicar_decisiones_k0`; reconstruye tickets por orden. Las gráficas de depuración son responsabilidad de este consumidor. |
| [ControladorAciertoFallo](../src/mcpa/controlador_acierto_fallo.py#L170) | Optimiza y aplica k=0; conserva resultado/plan y correspondencias de tickets. `_aplicar_nodo_plan` interpreta posteriormente el nodo observado; no ejecuta todas las ramas. |
| [ControladorRobusto](../src/mcpa/controlador_robusto.py#L320) | Genera árbol con `DatosMultitrip`/`GeneradorMultitrip`, recibe probabilidades y radio, crea estrategia externa y Trips. Exige OPTIMAL, contrasta objetivo y magnitudes; `_aplicar_raiz` valida operaciones, cierra y abre en Market. |
| [tree](tree.md) | Define árbol, nodos y generadores; las historias/IDs y orden de hojas determinan el mapeo de caminos. Trips consume su contrato estructural. Differences construye su topología internamente. |
| [back_test/backtest.py](../src/back_test/backtest.py#L43) | Consume controlador y estados; llega al solver mediante controlador. La evaluación reside en `backtest_analysis.py`. |
| [back_test/backtest_robusto.py](../src/back_test/backtest_robusto.py#L82) | Orquesta ControladorRobusto y registros; no es el constructor matemático. |
| [ForexDrawing](../src/drawing/forex_drawing.py#L66) | Lee ProblemaSolver/ResultadoSolver; puede mostrar o guardar figuras si se solicita. |
| [DibujadorTrips](../src/drawing/dibujador_trips.py#L1) | Interpreta nodos, operaciones, caminos y magnitudes de ResultadoTrips para dibujo; no ejecuta el plan. |
| [experiments_trips_solver.py](../experiments/experiments_trips_solver.py#L41) | Invoca estrategias del módulo original y Trips, calcula indicadores y genera salidas de experimentación; no es suite de corrección. |
| [new_experiments_trips_solver.py](../experiments/new_experiments_trips_solver.py#L40) | Consumidor explícito del módulo alternativo. No ejecutado para evitar salidas persistentes y ampliar alcance. |
| [main_forex.py](../main_forex.py#L10) | Selecciona estrategias Differences para el flujo de backtest. No ejecutado. |

Backend y entorno comprobados: Windows, `env311/Scripts/python.exe`, Python **3.11.2**, OR-Tools **9.15.6755**, SCIP **10.0.0**, SoPlex **8.0.0**, Matplotlib **3.10.9**. No se encontró manifiesto habitual de dependencias en raíz con la búsqueda de requirements/pyproject/configuración. No se instaló nada ni se editó el entorno. [.vscode/settings.json](../.vscode/settings.json) añade `src` a Pylance y `PYTHONPATH` de terminal Windows; no fija intérprete ni runner de tests. Se usó explícitamente env311, sin afirmar que sea el seleccionado en el IDE.

Los imports son de paquetes superiores (`lp_model`, `common`, `market`…); requieren `src` en la ruta de Python. No hay dependencia de pandas/matplotlib en el núcleo de los solvers; el dibujo/tests sí importan Matplotlib. Frontera numérica: cotizaciones Decimal → coeficientes float al construir LP; soluciones OR-Tools float → lotes Decimal mediante `Decimal(str(...))` en controladores. No se ha certificado tolerancia económica global.

`solver_name='SCIP'` es configurable. `verbose` habilita salida del backend; `usar_nombres_variables` de Trips solo gobierna nombres. No se establecen aquí límites de tiempo, tolerancia del gap ni semilla explícita. Los backends deben admitir integridad; no asumir que cualquier nombre configurable la respeta.

Estados reales de pywraplp comprobados: `OPTIMAL=0`, `FEASIBLE=1`, `INFEASIBLE=2`, `UNBOUNDED=3`, `ABNORMAL=4`, `MODEL_INVALID=5`, `NOT_SOLVED=6`. Differences acepta 0/1, retorna None en los demás y pierde el estado en su DTO; creación de backend fallida lanza RuntimeError. Trips acepta 0/1 y conserva estado; los demás producen RuntimeError con código. Su consumidor robusto exige específicamente 0. Aceptar FEASIBLE no equivale a certificar óptimo. Los DTO no publican gap/cota; no se añadieron diagnósticos al código.

## 8. Tests existentes y descubrimiento

Suites `unittest`, conservadas en sus carpetas actuales. Se inspeccionaron antes de ejecutar: sin conexiones reales ni escritura de datasets. Matplotlib se ejecutó con Agg y caché fuera del repositorio. La prueba Differences que solicita mostrar figura emitió aviso de backend no interactivo, sin abrir ventana ni guardar imagen.

### 8.1 Ejecución reproducible y resultados

Desde la raíz, PowerShell:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH="$PWD/src"
$env:SHOW_PLOTS='0'
$env:MPLBACKEND='Agg'
$env:MPLCONFIGDIR="$env:TEMP/modelo-control-mpl"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p '*test.py' -v
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/trips_solver -p 'test*.py' -v
```

| Archivo / test activo | Modelo, estrategia, modalidad y resultado observado |
|---|---|
| [solver_test.py:93](../tests/differences_solver/solver_test.py#L93) `test_sube_baja_sube_baja_sube` | Differences / Custom, cinco pasos alternantes, sin posiciones previas y BN=0. **Pasa**. Aserción de resultado no nulo; dibujo, sin oráculo independiente. |
| [full_solver_test.py:37](../tests/differences_solver/full_solver_test.py#L37) `test_solve_returns_result_and_eq_close_present` | Full / MaximizarAcierto, N=1, sin posiciones previas, BN=0. **Error TypeError**: keyword `trayectoria` no admitida por estrategia actual (`full_differences_solver.py:252`). No alcanza aserciones de eq_close. |
| [test_trips_solver.py:451](../tests/trips_solver/test_trips_solver.py#L451) `test_3_instantes_libre_max_total_equity` | Trips / MaximizarEQTerminal, horizonte 2, Market vacío y BN=0. **Pasa**. Comprueba estructura, magnitudes y gráficos; nombre/docstring/impresiones no coinciden entre sí sobre objetivo C0 frente a terminal agregado. |
| [test_trips_solver.py:625](../tests/trips_solver/test_trips_solver.py#L625) `test_3_instantes_maximizar_c0_c1_con_restriccion_c3` | Trips / MaximizarConEQdMinimo, objetivo C0/C1, pisos -2 en C2/C3, Market vacío. **Pasa**, con carencia de aserción C2: se lee hoja C3 para ambos valores. |
| [test_trips_solver.py:676](../tests/trips_solver/test_trips_solver.py#L676) `test_3_instantes_probabilidades_sesgadas` | Trips / EsperadoConProbabilidades, pesos C0=.5,C1=.2,C2=.2,C3=.1, umbral +2, Market vacío. **Error RuntimeError**, estado **2 INFEASIBLE**; no alcanza comprobación del objetivo. |

Resultado agregado de comandos: Differences **2 tests, 1 pasa y 1 error**, salida 1; Trips **3 tests, 2 pasan y 1 error**, salida 1. No hubo fallos de importación en este entorno. También se ejecutó `unittest discover -s tests/differences_solver -v`: **0 tests**, salida 0, porque el patrón predeterminado `test*.py` no coincide con los nombres `solver_test.py/full_solver_test.py`. Cero tests no valida la suite.

No se registraron semillas: los datos de estos casos son sintéticos explícitos y no usan muestreo. No se ejecutó batería de óptimos independientes ni se afirma optimalidad de todos los casos que pasan: estos resultados describen únicamente los tests existentes. Los estados de las resoluciones exitosas no se imprimen por test; Differences tampoco los conserva.

### 8.2 Métodos no descubiertos, helpers y cobertura

En Trips hay **siete métodos** con prefijos ajenos a `test`: `kktest_3_instantes`, `kkkest_4_instantes`, `kktest_5_instantes`, `kktest_3_instantes_camino_C0`, `kktest_3_instantes_caminos_S22`, `kktest_3_instantes_camino_C3`, `kktest_3_instantes_probabilidades_uniformes`. No son skips de unittest ni se activaron en esta tarea. Cubren de forma pretendida EstrategiaPrueba, C0, P22, C3 y probabilidades uniformes.

Helpers Trips: `crear_arbol`, `resolver`, `resolver_con_estrategia`, `comprobar_estructura`, `comprobar_magnitudes`, `comprobar_operaciones`, `comprobar_no_anticipatividad`, `comprobar_y_mostrar_graficos`, `comprobar_instantes`. Helpers Differences: `calcular_precios_acierto_fallo`, `solve_a_secuencia`; Full define `MockStrategy` y `setUp`. No se encontraron decoradores de skip en estas tres fuentes. La presencia de helper no demuestra ejecución ni cobertura de una aserción.

| Familia / estrategias | Sin operaciones anteriores | Con operaciones anteriores |
|---|---|---|
| Differences Custom | Test base ejecutado y pasa | No hay caso directo activo en esta suite. |
| Differences MaximizarAcierto | Caso Full ejecutado, error antes de resolver | Sin caso directo activo. |
| Differences MaximinFallo | Importaciones, sin test directo activo | Sin caso directo activo. |
| Multi | Sin test directo encontrado | Sin test directo encontrado. |
| Trips Terminal | Test activo pasa | Sin caso directo activo. |
| Trips ConEQdMinimo | Test activo pasa, carencia C2 | Sin caso directo activo. |
| Trips EsperadoConProbabilidades | Caso sesgado activo: INFEASIBLE; uniforme no descubierto | Sin caso directo activo. |
| Trips C0, C3, P22 | Solo métodos no descubiertos | Sin caso directo activo. |
| Trips BeneficioRiesgoPonderado, Custom | Experimentos, sin test directo activo | Sin caso directo activo. |
| Trips EstrategiaPrueba | Helpers y métodos no descubiertos | Sin caso directo activo. |
| Ocho estrategias del módulo alternativo | Experimentos, sin tests directos encontrados | Sin tests directos encontrados. |
| Trips RobustoL1 externo | Tests indirectos en backtest_tree, no ejecutados aquí | Evidencia indirecta por ciclos de controlador, no certificada aquí. |

La tabla mapea suites, no desarrolla casos matemáticos ni constituye la matriz de validación particular de SPEC-005A/B. Las suites directas activas no cubren `market=None`, inventario previo ni mercado sin posiciones con BN previo distinto de cero. Las ausencias se registran como carencias, no como casos no aplicables.

Tests indirectos localizados: [tests/backtest_trip/backtest_test.py](../tests/backtest_trip/backtest_test.py), [tests/backtest_trip/test_controlador_acierto_fallo.py](../tests/backtest_trip/test_controlador_acierto_fallo.py), [tests/backtest_tree/test_controlador_robusto.py](../tests/backtest_tree/test_controlador_robusto.py) y [tests/backtest_tree/test_backtest_robusto.py](../tests/backtest_tree/test_backtest_robusto.py). Ejercitan consumidores/estado causal, no sustituyen los tests directos. No se ejecutaron en esta tarea documental ni se trasladan resultados de auditorías anteriores como evidencia actual.

Los docstrings de Trips todavía sugieren `tests/test_trips_solver.py`; el parche local de sys.path usa `parents[1]`, que ahora corresponde a `tests`, no a la raíz. Full también añade `tests` mediante `..`. El comando explícito con PYTHONPATH evita depender de esos parches; no se corrigieron ni se añadieron otros. El descubrimiento global desde tests no se certifica: usar los comandos por carpeta registrados.

## 9. Discrepancias, limitaciones, decisiones y trazabilidad

### 9.1 Hallazgos demostrados y dudas de contrato

| ID | Evidencia / alcance | Decisión o trabajo pendiente |
|---|---|---|
| LP-H01 | Full llama `aplicar(... trayectoria=...)` ([252](../src/lp_model/full_differences_solver.py#L252)); el test reproduce TypeError. También construye ProblemaSolver con `trayectoria`, campo ausente en DTO actual. | Acordar adaptación de derivados al contrato vigente antes de corregir. No se validó eq_close. |
| LP-H02 | Multi pasa `trayectoria` a `_build_model`, cuya firma no la acepta ([36](../src/lp_model/multi_differences_solver.py#L36)); llama interfaz y DTO antiguos y usa `pywraplp` sin importarlo. Hallazgo estático, sin ejecutar el derivado. | Definir alcance de mantenimiento y contrato de selección; no ampliar validación matemática por herencia. |
| LP-H03 | MaximinFallo usa `trayectoria` no definido en `aplicar` ([44](../src/lp_model/differences_solver_estrategias.py#L362)); firma recibe dos trayectorias. Hallazgo estático. | Confirmar contrato antes de corregir; requiere cambio fuente autorizado aparte. |
| LP-H04 | MaximizarAcierto describe pisos y pesos decrecientes que no están activos; Custom sustituye la trayectoria recibida y no aplica el piso de fallo. | Determinar si código o intención documental es el contrato aprobado. No cambiar estrategias por inferencia. |
| LP-H05 | EsperadoConProbabilidades dice transformar umbral positivo a pérdida negativa, pero aplica piso positivo directo ([141](../src/lp_model/solver_trips_estrategias.py#L141)). Caso umbral +2 termina INFEASIBLE. | Confirmar semántica y signo del parámetro. El error observado no constituye por sí solo demostración de la causa matemática completa. |
| LP-H06 | Terminal suma y docstring dice media; CustomEstrategia no usa umbral y objetivo/pisos activos no coinciden con docstring. | Aclarar contrato de valor objetivo y papel de custom en SPEC-005B. No normalizar ni modificar restricciones aquí. |
| LP-H07 | Differences almacena `_spread`, `_lots_max`, `_pip_size`, pero sus posiciones se construyen con máximo 0.1/punto fijo; no propaga esos parámetros. | Acordar si son configurables o constantes de contrato; no corregir unidades silenciosamente. |
| LP-H08 | ResultadoSolver no conserva estado, BN inicial ni tickets; docstrings de entrada/eq0 conservan descripción anterior. Acepta FEASIBLE sin distinguirlo en DTO. | Definir trazabilidad requerida para una API futura. No afirmar optimalidad certificada por mera presencia de resultado. |
| LP-H09 | Test C2 lee C3 ([661](../tests/trips_solver/test_trips_solver.py#L661)); métodos con prefijos no test no se descubren; rutas de docstrings quedaron antiguas. | Proponer corrección/activación de tests en autorización independiente. No retocar expectativas para que pasen. |
| LP-H10 | Módulo alternativo interpreta EQd respecto de cero; Trips incorpora BN histórico. Validez económica de riesgos/pisos absolutos con historia previa no está aprobada por esa descripción. | Decisión de integración antes de aplicar estrategias nuevas con BN previo. No reinterpretar EQd. |
| LP-H11 | Validación de probabilidades no uniforme; entradas de precio/trayectoria no se validan exhaustivamente; AdaptadorLP clasifica no Buy como venta. | Proponer contratos y pruebas de entradas inválidas en tarea posterior, sin introducir defaults que oculten errores. |

No se decidieron cuestiones matemáticas o de negocio: quedan expuestas para revisión. Como mejoras opcionales, sujetas a aprobación posterior, conviene homogeneizar documentación de API, explicitar estados en resultados y consolidar configuración de imports; no son cambios realizados ni requisitos ya validados.

### 9.2 Estado local y alcance de escritura

`git rev-parse --show-toplevel` inicialmente rechazó la propiedad del repositorio bajo el usuario sandbox. Se repitió con excepción **solo por comando** `git -c safe.directory=C:/Users/jdiego/source/repos/modelo_control ...`; raíz confirmada `C:/Users/jdiego/source/repos/modelo_control`. No se cambió configuración Git global ni local.

Estado previo: eliminaciones locales de tests en rutas antiguas (`backtest_test.py`, `full_solver_test.py`, `solver_test.py`, `test_trips_solver.py`, pruebas de controlador, candle, generadores y following), modificación de `tests/tree/test_arbol.py`, carpetas nuevas sin seguimiento `tests/backtest_tree`, `tests/backtest_trip`, `tests/common`, `tests/differences_solver`, `tests/tree/following_tree`, `tests/trips_solver`, archivo nuevo `tests/tree/test_generadores_arbol.py` y `specs/005-lp_model/`. Estos cambios son previos del usuario; el árbol de trabajo no equivale a un checkout limpio del commit citado.

Único archivo creado por esta tarea: `docs/lp_model.md`. No se modificaron fuentes, tests, configuración, specs, datasets ni documentos particulares; no hubo commit ni push. La caché de Matplotlib se dirigió al directorio temporal del sistema y Python se ejecutó con `-B` para evitar bytecode en el proyecto.

### 9.3 Cobertura documental de aceptación

| Requisito | Evidencia en este documento |
|---|---|
| LP-D01 | §2: 15 módulos, clases, exportaciones, métodos y auxiliares; fuentes activas, alternativo y copias. |
| LP-D02 | §3: diagramas independientes y construcción, estrategia, resolución, extracción y ejecución. |
| LP-D03 | §4.1: posiciones, cierres, tickets, lotes, precios, PL, discretización y separación de market. |
| LP-D04 | §4.2–4.3: campos, tipos, unidades, accesos y consumidores; EQ y EQd diferenciados. |
| LP-D05 | §6: interfaces, firmas, implementadores originales/alternativos/externos, defaults y ubicación de restricciones/objetivo. |
| LP-D06 | §5: llamadas sin/con posiciones, BN independiente, ausencia de market, adaptadores y efectos de ejecución. |
| LP-D07 | §7: dependencias, backend/versiones, imports, parámetros, estados y Decimal/float. |
| LP-D08 | §8: inventario local, ejecución, helpers, métodos no descubiertos, cobertura y comandos. |
| LP-D09 | §1 y §9: commit, fecha, estado local, fuentes enlazadas, discrepancias y alcance de escritura. |

Aceptación documental cubierta para revisión; dos errores de suites permanecen abiertos. El siguiente paso requiere decidir los contratos señalados y autorizar por separado SPEC-005A/B o un plan de corrección acotado. Este trabajo no demuestra rentabilidad, corrección matemática integral, causalidad global ni estabilidad del lazo cerrado.
