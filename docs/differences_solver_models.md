# Familia DifferencesSolver: modelos, estrategias y pruebas

La ubicación actual de `SolverEstrategia`, sus seis estrategias de producción
y `ObjetivoEquity` es [differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py).
Véase el [índice de clases e importaciones](differences_solver_estrategias.md).
La unificación solo cambia la organización e importaciones; los apartados
históricos siguientes conservan sus evidencias y limitaciones originales.

## Actualización: EstrategiaCustomKbyK

`EstrategiaCustomKbyK()` maximiza exclusivamente EQ(1,f). Exige
EQ(k,a)>=EQ(k,f) desde k=2; aplica Ta como suelo de acierto y Tf como suelo
de fallo en k=1..N solo cuando cada trayectoria está presente. None omite su
suelo recibido y cero explícito lo impone. Además exige EQ(2,f)>=EQ(1,f)
si N>=2 y aplica el suelo fijo de acierto `[-50, 0, 0, 0, 0]` hasta min(N,5),
independientemente de Ta. Las reglas no cambian con posiciones previas.
Compatible con DifferencesSolver y FullDifferencesSolver; Multi queda excluido
por su interfaz antigua. Véanse [formulación, API y tests](estrategia_custom_kbyk.md).

## Actualización: EstrategiaMaxFallo

Entrada añadida tras aprobar su formulación con el propietario. El cuerpo
histórico de este documento conserva la inspección de SPEC-005C; no debe
interpretarse como una descripción actualizada de FullDifferencesSolver.

| Clase | Restricciones particulares | Objetivo | Usa Ta | Usa Tf | Compatibilidad |
|---|---|---|---|---|---|
| `EstrategiaMaxFallo` | EQ(k,a)>=Ta[k-1], k=1..N; EQ(k,a)>=EQ(k,f), k=2..N | Maximizar sum((N-k+1)*EQ(k,f)), k=1..N | Obligatoria; None produce ValueError | Ignorada, admite None | DifferencesSolver y FullDifferencesSolver; Multi excluido por su interfaz antigua |

La estrategia no cambia sus reglas con operaciones anteriores ni añade suelos
en raíz. Las posiciones y BN siguen afectando a las ecuaciones base.
La formulación, API, ejemplos, validación y sus límites se documentan en
[estrategia_max_fallo.md](estrategia_max_fallo.md). Código:
[differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py); tests:
[test_estrategia_max_fallo.py](../tests/differences_solver/test_estrategia_max_fallo.py).

## 1. Finalidad, alcance y antecedentes

Ejecución **exclusivamente documental** de [SPEC-005C, versión 0.2](../specs/005-lp_model/spec-differences_solver_models.md), DM-01…DM-11. Inspección: **19/12/2026**. Se aplican [AGENTS.md](../AGENTS.md), [SPEC-005](../specs/005-lp_model/spec-lp_model.md) y, como antecedente, [SPEC-005A](../specs/005-lp_model/spec-differences_solver.md). La restricción específica de SPEC-005C excluye ejecutar los protocolos de pruebas de las dos especificaciones anteriores.

Este documento complementa [lp_model.md](lp_model.md) y [differences_solver.md](differences_solver.md). Describe el código local, las interfaces y ecuaciones que contiene y las evidencias **ya registradas**. No se ha ejecutado Python, importado el proyecto, descubierto tests mediante un runner, llamado a un solver, compilado, ejecutado ejemplos ni realizado cálculos nuevos de validación. Los bloques de invocación son ilustraciones de API sin ejecutar; los resultados numéricos proceden de informes anteriores.

| Modelo | Uso y estado constatados |
|---|---|
| `DifferencesSolver` | Referencia utilizada por `ControladorMPC` y `ControladorAciertoFallo`, además de su test directo. Base con evidencia numérica previa parcial; funciona históricamente con Custom y MaximizarAcierto en los casos registrados. No está validada integralmente. |
| `FullDifferencesSolver` | Derivado para añadir EquityOnClose. Único consumidor encontrado: su test directo. Ese test registra un error de firma anterior a `Solve`. Código con reconstrucción divergente y extracción incompatible. No consta etiqueta formal de experimental/legacy ni evidencia de resultado válido. |
| `MultiDifferencesSolver` | Derivado exportado por el paquete para orquestar estrategias. Sin instanciaciones consumidoras ni tests identificados. Sus comentarios anuncian capacidades multiobjetivo; la implementación es selección entre ejecuciones y contiene bloqueos estáticos. No consta una declaración formal de retirada o de validación. |

La referencia es HEAD `5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18`, rama `main`, **con árbol de trabajo modificado previamente por el usuario** (§11). No se asume que HEAD describa por sí solo todos los archivos locales. Las fuentes activas de los tres modelos y estrategias no presentan diff contra HEAD; sus tests están en nuevas ubicaciones locales sin seguimiento. La copia de seguridad de Differences está eliminada localmente, aunque sigue en HEAD.

La frase histórica de [lp_model.md §1](lp_model.md#1-finalidad-y-límites) que indica que aún no existían los documentos particulares describe su momento de redacción: `differences_solver.md` sí está presente en esta inspección. No se modifica aquel documento.

## 2. Jerarquía y reutilización real

```mermaid
classDiagram
    DifferencesSolver <|-- FullDifferencesSolver
    DifferencesSolver <|-- MultiDifferencesSolver
    DifferencesSolver o-- SolverEstrategia : inyectada
    SolverEstrategia <|-- EstrategiaCustom
    SolverEstrategia <|-- EstrategiaMaximizarAcierto
    SolverEstrategia <|-- EstrategiaMaximinFallo
    SolverEstrategia <|-- MockStrategy
    DifferencesSolver ..> ModelContext : _build_model
    MultiDifferencesSolver ..> ModelContext : intenta reutilizar
    FullDifferencesSolver ..> MagnitudesEscenario : añade eq_close
    DifferencesSolver ..> ResultadoSolver : extracción común
    ResultadoSolver *-- MagnitudesEscenario
    ResultadoSolver *-- PosicionResultado
    PosicionResultado *-- CierreResultado
```

`MockStrategy` es exclusivamente auxiliar de tests. No se han encontrado derivadas indirectas de las cuatro implementaciones del diagrama, estrategias externas adicionales ni aliases que añadan otras clases (§6.1).

| Aspecto | Differences | Full | Multi |
|---|---|---|---|
| Definición | [base:39](../src/lp_model/differences_solver.py#L39) | [Full:18](../src/lp_model/full_differences_solver.py#L18), herencia directa | [Multi:7](../src/lp_model/multi_differences_solver.py#L7), herencia directa |
| Constructor/setters/carga | Propios | Heredados sin redefinición | Heredados sin redefinición; sigue exigiendo estrategia en constructor incluso si se pasa lista a `solve` |
| `solve` | Dos trayectorias, una estrategia | Una trayectoria, una estrategia | Una trayectoria, lista opcional de estrategias |
| Construcción | `_build_model(B, verbose)` | Reconstruye todo dentro de `solve`; no llama al constructor común | Intenta `_build_model` por estrategia con un keyword que este no admite |
| `ModelContext` | Lo crea y consume | No lo crea ni utiliza | Pretende consumirlo |
| Variables añadidas | Objetivo delegado | `EQC[(k,'a')]`; objetivo delegado sin recibir EQC | Ninguna variable propia; objetivos delegados por ejecución |
| Restricciones terminales | Aperturas de todas las hojas a cero | **No las reproduce** | Las heredaría al construir correctamente el contexto, pero la llamada actual se bloquea |
| Extracción | `_construir_resultado`, helper local y `_r` | Duplicada en `solve`; llama a `_posicion_resultado`, ausente en la base activa | Intenta reutilizar `_construir_resultado` |
| Selección | Una solución aceptada del backend | Una solución aceptada del backend | Mayor suma de EQ de todos los nodos futuros, sobre DTO redondeado |
| `eq_close` | `None` | Extracción prevista solo en aciertos | `None` por extracción base, si llegara a ella |
| Exportaciones | Paquete y módulo | Solo módulo, no `__all__` | Paquete y módulo |

Fuentes de exportación: [__init__.py:1](../src/lp_model/__init__.py#L1). `SolverEstrategia`, los DTO y posiciones pasadas se importan de sus módulos; las tres estrategias productivas se reexportan. La herencia de Full no garantiza reutilización ni equivalencia de su formulación: solo hereda efectivamente configuración y carga en su ruta normal. Multi pretende reutilizar implementación, pero la API desactualizada lo impide.

## 3. API, árbol, trayectorias y flujos

### 3.1 Inventario de métodos y contratos comunes

En las firmas siguientes, `B` abrevia `bn_acumulado` en las ecuaciones, no cambia el nombre real del parámetro.

| Método / definición | Firma y contrato efectivo |
|---|---|
| [Constructor:46](../src/lp_model/differences_solver.py#L46) | `__init__(spread: Decimal, estrategia: SolverEstrategia, solver_name: str='SCIP', lots_max: float=0.1, pip_size: Decimal=Decimal('0.00001'))`. Almacena argumentos; inicializa precio `None` y tres listas vacías. Sin validación explícita de estrategia, backend, máximos o finitud. Heredado por Full/Multi. |
| [Precio:68](../src/lp_model/differences_solver.py#L68) | `set_precio_inicial(precio: Price) -> None`: conserva la referencia. |
| [Escenarios:71](../src/lp_model/differences_solver.py#L71) | `set_precios(precios_acierto: List[Price], precios_fallo: List[Price]) -> None`: exige igual longitud (`ValueError`) y hace copias superficiales. N es esa longitud. |
| [Previas:83](../src/lp_model/differences_solver.py#L83) | `add_posiciones_pasadas(posiciones: List[CompraPasada|VentaPasada]) -> None`: comprueba todos los tipos antes de extender; otro tipo da `TypeError`. Acumula sin deduplicar ni reemplazar. |
| [Constructor interno:95](../src/lp_model/differences_solver.py#L95) | `_build_model(bn_acumulado: float, verbose: bool) -> ModelContext`. No recibe trayectorias ni estrategia. Crea un backend nuevo; si falla, `RuntimeError`. `verbose` habilita salida. |
| [Resolución base:331](../src/lp_model/differences_solver.py#L331) | `solve(trayectoria_acierto: List[float], trayectoria_fallo: List[float], bn_acumulado: float=0.0, verbose: bool=False) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]`. Pasa ambas trayectorias y `bool(_posiciones_pasadas)` a la estrategia. |
| [Redondeo:378](../src/lp_model/differences_solver.py#L378) | `_r(value: float) -> float`, estático: `round(value, 2)`. Heredado, utilizado por extracción base, no por el cuerpo de Full. |
| [Extracción:382](../src/lp_model/differences_solver.py#L382) | `_construir_resultado(self, N, lp, objetivo_var, PL, BN, EQ, C0, V0, C, V, cC, cV, precio) -> ResultadoSolver`. Helper **local** `_build_posicion_resultado`, no método `_posicion_resultado`. Filtra lotes/cierres ≤1e-9; no redondea lotes a dos decimales. Si objetivo es `None`, esta extracción usa 0, sin que ello constituya manejo general de errores. |
| [Resolución Full:25](../src/lp_model/full_differences_solver.py#L25) | `solve(trayectoria: List[float], bn_acumulado: float=0.0, verbose: bool=False) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]`. Exige `len(trayectoria)==N`, `ValueError` en caso contrario; backend no creado produce `None`. No recibe las dos trayectorias vigentes. |
| [Resolución Multi:15](../src/lp_model/multi_differences_solver.py#L15) | `solve(trayectoria: List[float], bn_acumulado: float=0.0, estrategias: Optional[List[SolverEstrategia]]=None, selector: str='pick_best_sum', verbose: bool=False) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]`. Sin validación de longitud, contenido de lista o selector. |

No se añaden precondiciones inexistentes: la base no comprueba anticipadamente precio inicial establecido, N positivo, valores finitos ni longitud de las trayectorias. La formulación documentada supone cotizaciones válidas y N≥1. [Differences §7.6](differences_solver.md#76-d-07-infactibilidad-y-entradas-inválidas) registra errores históricos con raíz ausente, N=0 y lotes cero/no discretizables. Full valida longitud de su único vector, pero eso no valida sus valores ni subsana el contrato de estrategias. Las anotaciones no validan tipos en tiempo de ejecución.

`spread`, `lots_max`, `pip_size` se guardan pero no se propagan a `Compra/Venta` al construir ninguno de los dos cuerpos: comparten máximo efectivo .1, paso .01 y punto interno .00001. El spread efectivo viene del bid/ask de cada cotización. En Multi esa observación corresponde al constructor heredado, cuyo acceso está bloqueado. La prueba histórica D08-P de la base confirma el defecto de propagación (§9.6); no prueba Full/Multi.

### 3.2 Árbol de aciertos y fallos

La formulación base completa y contrastada previamente está en [Differences §3–4](differences_solver.md#3-hipótesis-notación-datos-y-unidades). La lectura local de [helpers:110](../src/lp_model/differences_solver.py#L110) confirma:

\[
\mathcal V=\{0\}\cup\{(k,a),(k,f):1\le k\le N\},\qquad
\pi(k,s)=((1,a),\ldots,(k-1,a),(k,s)).
\]

La raíz tiene precio actual; los nodos `(k,a)` continúan la cadena de aciertos, `(k,f)` terminan la historia en su primer fallo. Las hojas son todos los `(k,f)` y `(N,a)`: N+1 caminos. No es un árbol binario completo con continuación tras cada fallo. El ejemplo topológico ya documentado para N=2 es `0→1f`, `0→1a→2f`, `0→1a→2a`. Una decisión en el prefijo compartido es la **misma variable** en las rutas que lo comparten; no hay una decisión anticipativa separada por hoja.

No se recibe un objeto árbol ni probabilidades en esta API: la topología se genera con N y los helpers. Las dos listas `precios_acierto/fallo[k-1]` dan la cotización bid/ask de cada nodo. Los controladores obtienen aciertos del predictor y calculan los fallos por simetría respecto al acierto anterior: `bid_f=2*bid_previo-bid_a`, ask añadiendo spread ([ControladorMPC:283](../src/mcpa/controlador.py#L283)). El solver directo acepta las listas ya preparadas; no impone esa simetría. No utiliza los generadores de `tree` para construir este modelo.

### 3.3 Las dos trayectorias de entrada

`trayectoria_acierto` y `trayectoria_fallo` son vectores **de referencias de equity**, distintos de los precios, las ramas y los caminos del árbol. El índice `[k-1]` se refiere al nivel futuro k y su escala es la de EQ: lotes × puntos. No son probabilidades, decisiones, cotizaciones ni históricos observados.

Los controladores calculan ambos vectores antes de `solve` y los guardan en el estado; la base los entrega íntegros a `aplicar` y luego los copia a tuplas del DTO. No añade por sí misma pisos de trayectoria, pesos ni reglas que obliguen a usar ambos vectores. La estrategia decide el uso. Una trayectoria ignorada sigue registrada como entrada, pero **no restringe la región factible ni cambia el objetivo** por su valor.

Los calculadores son componentes distintos de las estrategias. [TrayectoriaAcierto.calcular:44](../src/mcpa/trayectoria_acierto.py#L44) devuelve referencias absolutas `round(eq_real+k*escalon_base,2)`; [TrayectoriaFallo](../src/mcpa/trayectoria_fallo.py#L8) devuelve una sucesión desde `eq_real-escalon`, y `TrayectoriaFalloPropuesta` dispone de otro cálculo dependiente de posiciones/precios. Recibir esos valores no significa que la estrategia activa los use. La propiedad abstracta `escenario_trayectoria` declara una intención de piso `a/f`, pero los cuerpos efectivos discrepan (§6–7). La base no consulta la propiedad, y [ControladorMPC:46](../src/mcpa/controlador.py#L46) declara dejar la compatibilidad al llamador, contrario al docstring de la ABC que afirma validación en construcción.

### 3.4 Contabilidad y DTO compartidos

Con `g_i(n)` como beneficio de un lote de posición i valorado en n, `x_i` como lote nuevo (o lote pendiente constante para una previa), y `z_i,n` como cierre, se conservan las ecuaciones base:

\[
g_i(n)=\begin{cases}(bid_n-open_i)/10^{-5}&\text{BUY},\\
(open_i-ask_n)/10^{-5}&\text{SELL},\end{cases}
\]
\[
EQ_0=B+BN_0+PL_0,\qquad
EQ_{k,s}=B+BN_0+\sum_{u\in\pi(k,s)}BN_u+PL_{k,s}.
\]

`PL` es flotante **después** de operar, `BN_n` es lo realizado **en ese nodo**, y `B` lo realizado anteriormente a raíz. Los coeficientes se convierten de Decimal a float. Sin conversión de divisa, multiplicador de contrato, comisión, swap o slippage adicional. Abrir BUY usa ask y valorar/cerrar usa bid; SELL hace lo contrario. La cuantización con selectores booleanos convierte el problema en MILP aunque las cantidades principales sean continuas. No se interpreta EQ como EQd ni como rentabilidad monetaria certificada.

| Tipo y fuente | Contrato y límites |
|---|---|
| [ModelContext:22](../src/lp_model/differences_solver.py#L22) | Dataclass mutable: `lp`, N, `precio`, `path_to`, `leaf_paths`, `C0/V0`, `C/V`, `cC/cV`, `PL/BN/EQ`. No contiene EQC. `leaf_paths` está anotado como retorno lista pero implementado como generador. |
| [ProblemaSolver:13](../src/lp_model/resultado.py#L13) | Frozen: precio raíz, tuplas de precios, **dos** trayectorias y posiciones previas. `n`, `precio_acierto(k)`, `precio_fallo(k)` usan longitud/índice k-1. No contiene B, identidad de estrategia ni status. No acepta keyword `trayectoria`. |
| [MagnitudesEscenario:49](../src/lp_model/resultado.py#L49) | Frozen: `pl`, `bn`, `eq` float y `eq_close: Optional[float]=None`. Base entrega None; Full pretende extraer EQC. |
| [CierreResultado:69](../src/lp_model/resultado.py#L69) | `instante`, `escenario`, `precio_cierre: Decimal`, `lotes: float`; raíz usa k=0, escenario None; futuro usa `a/f`. |
| [PosicionResultado:87](../src/lp_model/resultado.py#L87) | Lado, instante (-1 previa, 0 raíz o futuro), escenario, apertura escalar, lotes y tupla de cierres. Sin ticket. Los cierres de ramas alternativas no se suman como operaciones simultáneas. |
| [ResultadoSolver:109](../src/lp_model/resultado.py#L109) | `objetivo/pl0/bn0/eq0`, dict de magnitudes y tupla de posiciones. `riesgo` es alias del objetivo. `pl/bn/eq(k,s)` pueden dar KeyError; `eq_on_close` retorna None si falta el nodo/campo calculado. `imprimir_operaciones` solo imprime. El dict conserva mutabilidad pese a `frozen=True`. |

La base redondea magnitudes/objetivo a dos decimales al extraer; no durante la formulación. Los cierres futuros usan la función `precio_fn` bid/ask de cada lado. El DTO no conserva status/cota/gap y no distingue una solución FEASIBLE de OPTIMAL. Estados aceptados: 0 OPTIMAL y 1 FEASIBLE; otros estados retornan None en la base/Full. Las excepciones de estrategia, DTO o extracción no se capturan. Full llega a esas ramas solo si supera sus bloqueos; Multi ni siquiera tiene import accesible de `pywraplp` para comparar estados (§5).

### 3.5 Secuencia efectiva por clase

```mermaid
sequenceDiagram
    participant C as Consumidor
    participant D as DifferencesSolver
    participant E as Estrategia
    participant L as OR-Tools
    C->>D: constructor, precios, previas opcionales
    C->>D: solve(Ta,Tf,B,verbose)
    D->>D: _build_model(B,verbose), contexto nuevo
    D->>E: aplicar(lp,EQ,N,Ta,Tf,bool(previas))
    alt Maximin con N positivo o Mock antiguo
        E-->>D: excepción; no se llama a Solve
    else estrategia invocable
        E-->>D: variable objetivo
        D->>L: Solve()
        alt OPTIMAL o FEASIBLE
            D->>D: ProblemaSolver y _construir_resultado
            D-->>C: (problema,resultado)
        else otro estado
            D-->>C: None
        end
    end
```

```mermaid
sequenceDiagram
    participant C as Consumidor
    participant F as FullDifferencesSolver
    participant E as Estrategia
    participant L as OR-Tools
    C->>F: configuración heredada y solve(T,B,verbose)
    F->>F: validar longitud, reconstruir LP y EQC
    F->>E: aplicar(...,trayectoria=T,...)
    alt estrategia productiva actual
        E-->>F: TypeError histórico antes de Solve
    else firma antigua como Mock
        E-->>F: variable objetivo
        F->>L: Solve()
        F->>F: si estado aceptado, ProblemaSolver(trayectoria=T)
        Note over F: bloqueo estático DTO; después helper ausente
    end
```

```mermaid
sequenceDiagram
    participant C as Consumidor
    participant M as MultiDifferencesSolver
    participant B as Construcción heredada
    C->>M: solve(T,B,estrategias,selector,verbose)
    M->>M: None significa estrategia del constructor
    alt lista vacía
        M-->>C: None
    else lista no vacía
        loop cada estrategia
            M->>B: _build_model(trayectoria=T,B,verbose)
            B-->>M: incompatibilidad estática de keyword
        end
        Note over M: tramo posterior no alcanzable con API actual
        M->>M: aplicar, Solve, status, DTO y extracción por candidato
        M->>M: elegir mayor suma EQ; empate conserva primero
    end
```

Los diagramas señalan las interrupciones actuales. No representan ejecuciones nuevas ni garantizan que los tramos posteriores sean alcanzables.

### 3.6 Seis ilustraciones de invocación, sin ejecutar

Solo se ilustran firmas reales con datos preparados por el consumidor; no se crean fixtures numéricos. `pares` procede de `AdaptadorLP.traducir(market.positions_open)` y contiene `(ticket, posicion_lp)`. Los tickets se conservan por separado para ejecutar después. Cada bloque usa una instancia fresca y requiere configurar precio actual y listas de escenarios. Ningún ejemplo emite órdenes.

```python
# Differences, sin posiciones pendientes. B puede ser cero o un saldo previo.
d = DifferencesSolver(spread=spread, estrategia=estrategia)
d.set_precio_inicial(precio_actual)
d.set_precios(precios_acierto, precios_fallo)
par = d.solve(trayectoria_acierto, trayectoria_fallo, bn_acumulado=B)

# Differences, con posiciones pendientes y su apertura real.
d = DifferencesSolver(spread=spread, estrategia=estrategia)
d.set_precio_inicial(precio_actual)
d.set_precios(precios_acierto, precios_fallo)
d.add_posiciones_pasadas([pos for ticket, pos in pares])
par = d.solve(trayectoria_acierto, trayectoria_fallo,
              bn_acumulado=float(market.bn_acumulado))
```

```python
# Full, sin posiciones: firma antigua; bloqueado con estrategias productivas.
f = FullDifferencesSolver(spread=spread, estrategia=estrategia)
f.set_precio_inicial(precio_actual)
f.set_precios(precios_acierto, precios_fallo)
par = f.solve(trayectoria=trayectoria, bn_acumulado=B)

# Full, con posiciones: misma incompatibilidad; no hay resultado certificado.
f = FullDifferencesSolver(spread=spread, estrategia=estrategia)
f.set_precio_inicial(precio_actual)
f.set_precios(precios_acierto, precios_fallo)
f.add_posiciones_pasadas([pos for ticket, pos in pares])
par = f.solve(trayectoria=trayectoria,
              bn_acumulado=float(market.bn_acumulado))
```

```python
# Multi, sin posiciones: una o varias estrategias; bloqueado si no está vacía.
m = MultiDifferencesSolver(spread=spread, estrategia=estrategia)
m.set_precio_inicial(precio_actual)
m.set_precios(precios_acierto, precios_fallo)
par = m.solve(trayectoria=trayectoria, bn_acumulado=B,
              estrategias=estrategias, selector='pick_best_sum')

# Multi, con posiciones: construcción heredada incompatible antes del solve.
m = MultiDifferencesSolver(spread=spread, estrategia=estrategia)
m.set_precio_inicial(precio_actual)
m.set_precios(precios_acierto, precios_fallo)
m.add_posiciones_pasadas([pos for ticket, pos in pares])
par = m.solve(trayectoria=trayectoria,
              bn_acumulado=float(market.bn_acumulado), estrategias=estrategias)
```

No existe una elección implementada para colapsar las dos trayectorias actuales en la única de Full/Multi. Estos bloques no recomiendan un vector sustituto ni prometen interoperabilidad. Para los casos numéricos ya ejecutados de la base, véase §9.6 y [Differences §6–7](differences_solver.md#6-invocaciones-adaptador-y-ciclo-de-vida).

## 4. FullDifferencesSolver: formulación diferencial y EquityOnClose

### 4.1 Qué conserva, duplica y cambia

La lectura de [Full:50](../src/lp_model/full_differences_solver.py#L50) confirma la misma `precio/path_to/leaf_paths`, creación de `Compra/Venta/CerrarCompra/CerrarVenta`, cierres de previas en raíz y futuro, ecuaciones PL/BN/EQ y balances por camino que la base. No delega ninguna de esas fases a `_build_model`. No crea un `ModelContext` ni llama a `_construir_resultado` para su salida.

| Componente | Base activa frente a Full |
|---|---|
| Cantidades y escala | Misma cota efectiva .1 por nueva apertura, paso .01 mediante booleanos y punto .00001 de [posiciones.py](../src/lp_model/posiciones.py#L8). Cierres limitados por lote de la posición origen; previas constantes con apertura real. Misma falta de propagación de parámetros. |
| Variables PL/BN/EQ | Continuas libres en raíz y dos escenarios por nivel, mismas igualdades y B en cada equity. |
| Cierres y disponibilidad | Mismas familias y balances por ruta; una previa se reparte entre raíz y nodos de esa ruta. Las aperturas anteriores al nodo siguen teniendo balance terminal. |
| Terminal | Base [301–307](../src/lp_model/differences_solver.py#L301) fuerza todas las aperturas de hojas a cero. Full pasa directamente de balances [210–249](../src/lp_model/full_differences_solver.py#L210) a estrategia [251](../src/lp_model/full_differences_solver.py#L251): **omite esas igualdades**. |
| Efecto terminal de la omisión | Full crea aperturas en fallos y acierto final sin cierres posteriores ni balance propio. Pueden conservar lotes y PL de spread en hojas; no se puede importar a Full la conclusión de la base «PL terminal=0». No se ha calculado una solución nueva para medir su efecto. |
| EQC | N variables libres adicionales solo para `(k,'a')`, definidas por igualdades; ninguna en raíz o fallo. No cambia por sí sola el objetivo ni la región proyectada sobre variables antiguas. |
| Validaciones y backend | Full exige longitud del único vector; backend inexistente retorna None. Base no exige longitudes de trayectorias y lanza RuntimeError por backend no creado. |
| Salida | Full intenta extraer directamente magnitudes/posiciones, redondea a dos decimales magnitudes/objetivo y filtra cantidades >1e-9. Mantiene DTO y helper antiguos; no alcanza salida válida documentada. |

No se han encontrado divergencias adicionales en las igualdades PL/BN/EQ o balances duplicados: comparten la fórmula descrita en §3.4 y [Differences §4](differences_solver.md#4-formulación-base-implementada). Esto es cotejo estático, no prueba de equivalencia de modelos completos.

### 4.2 Ecuación exacta de EQC y significado

En [Full:150–208](../src/lp_model/full_differences_solver.py#L150), `pl_c0`, `pl_v0`, `pl_ka`, `pl_past` valoran remanentes de aperturas anteriores, después de descontar cierres de la ruta hasta el propio nodo. `pl_ks` es el PL de las **nuevas** aperturas del nodo. Para s=a:

\[
PL_{k,a}=pl\_c0+pl\_v0+pl\_ka+pl\_past+pl\_ks,
\]
\[
EQC_{k,a}=B+BN_0+\sum_{u\in\pi(k,a)}BN_u+
pl\_c0+pl\_v0+pl\_ka+pl\_past
=EQ_{k,a}-pl\_ks.
\tag{Full-EQC}
\]

Con las fórmulas de posiciones, el término excluido es el coste de spread de las nuevas cantidades en el nodo:

\[
pl\_ks=-\frac{ask_{k,a}-bid_{k,a}}{10^{-5}}
\left(C_{k,a}.var+V_{k,a}.var\right).
\]

Estas ecuaciones transcriben y relacionan las expresiones del código; no son cálculos de validación nuevos. EQC tiene las mismas unidades que EQ. Incluye B, realizado raíz/ruta y valoración de todo remanente anterior, también de previas; excluye únicamente las aperturas propias de k. Los cierres ya contabilizados no permanecen además en PL. Con spread no negativo, EQC queda por encima o igual a EQ según las aperturas nuevas; sin ellas coinciden antes del redondeo.

El nombre «EquityOnClose» expresa una valoración de posiciones anteriores a cotización de cierre. **No impone que se cierren efectivamente** en k: no añade igualdades de liquidación ni mueve remanentes a BN. Las decisiones de cierre siguen en `cC/cV`. La diferencia puede existir también en acierto final porque Full no anula esas aperturas (§4.1). En fallos no existe EQC, con independencia de las posiciones previas o aperturas permitidas allí.

### 4.3 Uso y extracción prevista; evidencia ausente

`EQC` no se pasa a la estrategia: [Full:252](../src/lp_model/full_differences_solver.py#L252) entrega únicamente `lp`, EQ, N, `trayectoria` y bandera. Ninguna de las estrategias encontradas busca EQC en `lp`. Sus variables no entran en otros límites ni objetivos: se definen para salida. [Full:272–284](../src/lp_model/full_differences_solver.py#L272) prevé `round(EQC.solution_value(),2)` en `MagnitudesEscenario.eq_close` solo si s=a; para fallo deja None. [ResultadoSolver.eq_on_close:146](../src/lp_model/resultado.py#L146) lo devuelve mediante acceso al dict, sin recalcular.

El único test Full (§9.2, T02) permitiría que el valor acierto fuese **None**, y solo exige atributo/tipo, no la ecuación Full-EQC ni diferencia frente a EQ. Su ejecución previa se detuvo antes de `Solve`. No se han identificado casos numéricos ya resueltos de Full con nuevas aperturas, con previas, BN distinto de cero, ni validaciones de EQC en acierto/fallo. Los valores D01…D10 de la base no se presentan como evidencia de Full ni se usan para producir resultados nuevos de EQC.

Los bloqueos sucesivos son firma de estrategia → DTO con campo antiguo → helper ausente; con previas aparece además `instancia_apertura` en lugar de `instante_apertura` [354](../src/lp_model/full_differences_solver.py#L354). El primer bloqueo está registrado en ejecución, los posteriores son estáticos y no reproducidos (§10).

## 5. MultiDifferencesSolver: ejecuciones y selección

### 5.1 Qué significa «múltiple» y ciclo de vida

El cuerpo de [Multi:28–59](../src/lp_model/multi_differences_solver.py#L28) recorre estrategias en orden. `estrategias=None` crea `[self._estrategia]`; `[]` no ejecuta el bucle y retorna None, por lectura del flujo. Una lista de uno o varios elementos entra en la llamada incompatible a `_build_model(trayectoria=...)` en la primera iteración. No hay evidencia de ejecución previa de ninguno de estos casos.

El diseño escrito pide **un contexto/backend fresco por candidato**, aplicar su estrategia, resolver, guardar `(estrategia, par)` y elegir. `_build_model` heredado crea variables/restricciones locales cada vez; no almacena un LP en la instancia. Por tanto no hay acumulación de restricciones entre contextos en ese diseño. Comparte las listas de precios/previas y B de la instancia; no descuenta cierres ni cambia B entre candidatos. Las estrategias encontradas no mutan las entradas ni conservan estado propio entre llamadas. No hay aislamiento frente a una estrategia externa que mutase la instancia o sus argumentos, ni ese caso está probado.

No introduce por sí mismo un nuevo MILP conjunto, variables de compromiso, ponderaciones entre objetivos, restricciones enlazando ejecuciones, epsilon ni lexicografía. Esos términos solo aparecen en el docstring; no hay implementación ni parámetros para esos algoritmos. Cada estrategia, si fuese alcanzable, mantendría su formulación independiente sobre la base.

### 5.2 Resultados y tratamiento de errores

El tramo posterior a construcción prevé:

1. `estr.aplicar(... trayectoria=...)`, incompatible con las tres estrategias productivas actuales; Mock coincide con esa firma antigua.
2. `ctx.lp.Solve()` y comparación con `pywraplp.Solver.OPTIMAL/FEASIBLE`, pero `pywraplp` **no está importado ni definido** en el módulo. Importar `DifferencesSolver` no incorpora sus nombres globales.
3. Si el estado no es aceptado, guarda `(estr,None)` y continúa; una infactibilidad prevista no eliminaría otras soluciones. No hay `try/except`: una excepción abortaría la llamada completa, incluso si ya hubiese un candidato válido.
4. Si el estado es aceptado, construye `ProblemaSolver(trayectoria=...)`, incompatible con el DTO vigente, e intenta la extracción heredada que deja `eq_close=None`.
5. `runs` es local, no una API de historial. Al final retorna exactamente el par seleccionado, sin reconstruirlo ni copiarlo, o None si no hay candidatos válidos. La identidad de la estrategia ganadora no se exporta.

Estos comportamientos se deducen del código; actualmente el bloqueo de `_build_model` precede a todos los demás para una lista no vacía. No se afirma que se hayan observado las excepciones posteriores, soluciones parciales o casos infactibles de Multi.

### 5.3 Ecuación y sentido real del score

En [Multi:61–74](../src/lp_model/multi_differences_solver.py#L61):

\[
S_j=\sum_{v\in resultado_j.magnitudes.values()}v.eq
=\sum_{k=1}^{N}\left(\widehat{EQ}^{(j)}_{k,a}
+\widehat{EQ}^{(j)}_{k,f}\right),\qquad
j^*=\operatorname{primer\ argmax}_{j\text{ válido}} S_j.
\tag{Multi-score}
\]

El sombrero indica EQ **ya redondeado a dos decimales** por extracción. Se excluyen raíz, PL, BN, `eq_close` y `resultado.objetivo` como campos propios del criterio. La suma incluye nodos de historias alternativas y prefijos a distintas profundidades: no es P&L de una ruta realizada ni esperanza ponderada por probabilidades. El comentario que habla de promedio no corresponde a una división implementada. No hay normalización por horizonte o número de nodos.

`selector` no se lee ni valida, ni siquiera se compara con `'pick_best_sum'`: cualquier cadena recibida seguiría este mismo cuerpo. Se usa `>` estricto; un empate (también uno producido por redondeo) conserva el primer par válido en el orden de estrategias. Los objetivos propios pueden ser diferentes, pero el selector no los compara. La optimalidad eventual de cada objetivo no implicaría optimalidad conjunta ni óptimo global de este score sobre la unión de todos los planes posibles: se comparan solo los candidatos recuperados.

No se encontraron tests, ejemplos numéricos ejecutados ni resultados documentados de Multi con una o varias estrategias, lista vacía, empate, infactibilidad o posiciones anteriores. La ecuación anterior explica su código, sin añadir un ejemplo numérico ni atribuirle cobertura de ejecución.

## 6. SolverEstrategia y fichas individuales

### 6.1 Búsqueda exhaustiva e interfaz abstracta

Se buscaron nombres de las clases, imports, alias, instanciaciones, `class` y referencias a estrategias en **todo `src/`, `tests/`, `experiments/` y ambos scripts de raíz**; se incluyeron archivos con nombres de copia y se consultaron `git log --all`, `git grep` en HEAD e historia inicial, y el test eliminado. No se identificaron aliases de `SolverEstrategia`, subclases indirectas ni implementaciones adicionales: **tres productivas y una de tests**. La copia de seguridad ausente localmente, leída desde HEAD, importa la misma ABC y define otro solver, no otra estrategia. Los nombres parecidos de otras interfaces no constituyen herencia de esta ABC y quedan fuera de este documento. No se afirma inventario de implementaciones privadas fuera del repositorio o historia no disponible.

[SolverEstrategia:7](../src/lp_model/differences_solver_estrategias.py#L25) deriva de ABC y declara dos miembros abstractos:

```python
@property
def escenario_trayectoria(self) -> str: ...

def aplicar(self, lp: pywraplp.Solver, EQ: dict, N: int,
            trayectoria_acierto: List[float], trayectoria_fallo: List[float],
            has_posiciones_pasadas: bool) -> pywraplp.Variable: ...
```

La estrategia muta el LP ya construido: añade restricciones/variables, fija Maximize/Minimize y devuelve la variable cuyo `solution_value()` se usará en `ResultadoSolver.objetivo`. Recibe EQ con clave 0 y `(k,'a'/'f')`, no PL, BN, contexto, tickets, precios ni B por separado. Su información económica previa llega a través de EQ y la bandera, no de un `Market`.

La ABC no impone comprobación de firmas de sobrescritura: Mock implementa los nombres abstractos con una firma antigua. No se debe inferir interoperabilidad de esa herencia. Las tres estrategias productivas tienen la firma abstracta actual; **ninguna define constructor propio**, parámetros de configuración ni defaults propios. Mock tampoco define constructor. Ninguna añade validadores explícitos de longitud, finitud, escala o contenido de trayectorias. Conservan todas las restricciones del modelo que las invoca: no borran ni reemplazan balances/ecuaciones comunes.

La siguiente matriz se presenta antes de las fichas para distinguir entradas efectivas de declaraciones. «Ninguna» se refiere a **trayectorias recibidas**, no a ausencia de restricciones u objetivo.

### 6.2 Matriz de uso real de trayectorias

| Estrategia | trayectoria_acierto | trayectoria_fallo | Clasificación efectiva | Con/sin posiciones | Restricciones añadidas | Objetivo | escenario declarado | Código |
|---|---|---|---|---|---|---|---|---|
| MaximizarAcierto | No; no se lee | No; pisos comentados | **Ninguna** | Misma formulación, bandera ignorada | No decrecimiento de ambas series futuras | Máx. suma simple EQa | `f` | [aplicar:37](../src/lp_model/differences_solver_estrategias.py#L262) |
| Custom | No se lee el valor recibido; reasigna localmente `[1.0]*N` | No; piso comentado | **Ninguna recibida**; referencia interna fija sobre aciertos | Misma formulación; EQ1a≥EQ0 siempre | Incremento de acierto, piso 1, orden a≥f, fallo no decreciente | Máx. suma simple EQf | `f` | [aplicar:17](../src/lp_model/differences_solver_estrategias.py#L115) |
| MaximinFallo | No se lee el argumento; intenta nombre ajeno `trayectoria` | No se lee | **Uso de acierto pretendido, bloqueado**; ninguna entrada aplicada con N≥1 | Con previas, tramo posterior añadiría EQ0≥R; no alcanzado | Intenta piso en aciertos; después cotas maximin | Pretende máx. R; no retorna objetivo con N≥1 | `a` | [aplicar:31](../src/lp_model/differences_solver_estrategias.py#L349) |
| MockStrategy (test) | No recibe ese keyword | No recibe ese keyword | **Ninguna**; recibe `trayectoria` antigua e ignora su valor | Bandera ignorada | Solo dominio OBJ=[0,0], sin restricciones sobre EQ | Mín. OBJ constante cero | `a` | [mock:20](../tests/differences_solver/full_solver_test.py#L20) |

No se encontró una implementación que utilice ambas trayectorias recibidas ni un uso condicional válido de ellas según posiciones. La condición de Maximin afecta al conjunto de EQ protegidos, no convierte su nombre indefinido en una trayectoria recibida. No se inventa una vinculación para arreglar esa estrategia.

### 6.3 EstrategiaMaximizarAcierto

Nombre cualificado `lp_model.differences_solver_estrategias.EstrategiaMaximizarAcierto`, base directa `SolverEstrategia`, [clase:8](../src/lp_model/differences_solver_estrategias.py#L233). Declara `escenario_trayectoria='f'`; se inyecta en el test Full y en dos tests activos y uno deshabilitado de BackTest. `main_forex.py` la menciona como alternativa comentada; no es la selección activa. El helper de la suite base importa Maximin, pero ejecuta Custom, no esta estrategia.

Definiendo `A_k=EQ[(k,'a')]`, `F_k=EQ[(k,'f')]`, implementa:

\[
A_{k+1}\ge A_k,\quad F_{k+1}\ge F_k\quad(1\le k<N),
\qquad J_A=\sum_{k=1}^{N}A_k,\quad \max J_A.
\tag{A}
\]

`J_A` es `NumVar(-inf,inf,'ObjetivoAcierto')`, ligado por igualdad al agregado. Todos los pesos son 1; sumar equities de distintos niveles constituye el objetivo implementado, no una probabilidad ni un beneficio independiente por nivel. Para N=1 no hay desigualdades de monotonía. No introduce piso recibido de fallo, piso de acierto ni condición desde EQ0, aun con posiciones pasadas. Los pisos y ponderación N-k+1 de su docstring están comentados.

Ignora ambos argumentos de trayectoria y la bandera sin modificarlos. B está incluido en cada EQ por el modelo; con datos y restricciones restantes fijos suma N·B al objetivo y se cancela en diferencias. Las posiciones cambian contabilidad/disponibilidad del modelo, sin rama específica de la estrategia. No valida trayectorias utilizadas o ignoradas, ni configura límites propios de lotes.

Retorna la variable `ObjetivoAcierto`; el DTO recibe su valor redondeado, no una suma ponderada. Compatibilidad: base sintáctica y semánticamente conforme con (A), con resultados previos D01/D02/D04/D05/D06/D08/D09; Full falla históricamente antes de resolver; Multi está bloqueado estáticamente. Los dos tests activos indirectos de BackTest tampoco llegan a esta estrategia por el helper de trayectoria inexistente. No hay test directo activo que la resuelva con la base ni con previas (§9).

### 6.4 EstrategiaCustom

Nombre `lp_model.differences_solver_estrategias.EstrategiaCustom`, base directa, [clase:8](../src/lp_model/differences_solver_estrategias.py#L106). Estrategia de ajuste según docstring; selección activa en `main_forex.py`, test directo de la base y test indirecto de reoptimización. No admite parámetros propios; constantes dentro de `aplicar`.

\[
A_1\ge EQ_0,\quad A_{k+1}-A_k\ge1\ (1\le k<N),\quad
A_k\ge1,\quad A_k\ge F_k\ (1\le k\le N),
\]
\[
F_{k+1}\ge F_k\ (1\le k<N),\qquad
J_C=\sum_{k=1}^{N}F_k,\quad\max J_C.
\tag{C}
\]

El nombre LP de `J_C` también es `ObjetivoAcierto`, aunque agrega **fallos**. `step=1.0` es incremento en unidades de EQ. La reasignación local `trayectoria_acierto=[1.0 ...]` no modifica la lista del llamador ni usa sus valores: el piso es constante 1. `trayectoria_fallo` y `has_posiciones_pasadas` no se leen en código activo. `Kf=min(3,N)` y `step_f=.5` no introducen restricciones; sus posibles usos están comentados.

La condición A1≥EQ0 se aplica siempre, también sin previas. No hay condición F1≥EQ0, piso recibido sobre fallos, ni ponderaciones. B se cancela en diferencias, pero influye en el piso absoluto 1; por eso los casos previos D01-C/D05-C tienen decisiones distintas al cambiar B (§9.6). No hay validadores propios. Retorna `J_C` para el objetivo redondeado del DTO.

Base compatible por firma y ecuaciones, evidencia previa sin/con previas D01/D02/D04/D05/D06, D07-F y D10. Test directo T01 y reoptimización T03 pasaron en registros anteriores; T03 no certifica el óptimo matemático. No hay test directo con previas ni una batería de otras configuraciones custom. Full/Multi no pueden invocarla por sus keywords actuales; no extrapolar la evidencia base.

### 6.5 EstrategiaMaximinFallo

Nombre `lp_model.differences_solver_estrategias.EstrategiaMaximinFallo`, base directa, [clase:8](../src/lp_model/differences_solver_estrategias.py#L326). Declara escenario `a`. Es default del helper `_build_backtest` y la selección de tres métodos de integración deshabilitados; aparece importada sin utilizar en el test base y como alternativa comentada en `main_forex.py`.

El bucle [42](../src/lp_model/differences_solver_estrategias.py#L360) intenta `EQ[(k,'a')] >= trayectoria[k-1]`; **`trayectoria` no está definida**. Para N≥1 no se añade correctamente ese piso, no se crea `Riesgo`, no se llama a Solve ni se devuelve variable objetivo. [Differences §5.3](differences_solver.md#53-estrategiamaximinfallo) y §8.2 registran NameError con y sin previas. No se atribuye ese piso a `trayectoria_acierto` por similitud de nombre.

El tramo posterior escrito, inaccesible en esos casos, crearía `R=NumVar(-inf,inf,'Riesgo')`, añadiría `F_k≥R` para todo k y, **solo con posiciones pasadas**, `EQ0≥R`, para `Maximize(R)`. Su problema declarado sería:

\[
A_k\ge t_k,\qquad
\max R\text{ sujeto a }F_k\ge R\ (k=1..N),
\quad EQ_0\ge R\text{ si hay previas}.
\tag{M-declarado}
\]

`t` queda deliberadamente sin asociar a un argumento hasta decisión del propietario. El flag se basa en lista no vacía; B no cero sin posiciones no activaría la cota raíz. Esta diferencia figura en la explicación analítica condicional M-flag anterior (§9.6); no es un resultado obtenido de una estrategia reparada. Ninguna justificación adicional de negocio para la asimetría aparece en el código.

Firma actual compatible con base, semántica bloqueada; Full es incompatible por keyword antes de alcanzar su cuerpo; Multi falla antes de invocarla. Sin test directo activo propio; tres métodos de BackTest deshabilitados la escogerían si fueran invocados, pero sus contratos también están desactualizados. N=0 no constituye una modalidad validada ni una forma de evitar el defecto.

### 6.6 MockStrategy: auxiliar de prueba e interfaz histórica

Nombre local `full_solver_test.MockStrategy` en [tests/differences_solver/full_solver_test.py:20](../tests/differences_solver/full_solver_test.py#L20); antes `tests/full_solver_test.py`, misma definición histórica. Base directa `SolverEstrategia`. No define constructor, declara `a`, pero firma `aplicar(self, lp, EQ, N, trayectoria, has_posiciones_pasadas)`.

Ignora EQ, N, trayectoria y flag. Crea `OBJ=NumVar(0,0,'OBJ')`, `Minimize(OBJ)`, retorna OBJ. No añade pisos ni cambia restricciones de la base: cualquier plan factible tiene objetivo constante cero. No fija las operaciones ni afirma factibilidad para entradas arbitrarias. Mantiene unidades numéricas de objetivo cero, sin medida de riesgo o suma económica.

**No se usa en el test activo de Full**, que elige MaximizarAcierto. Sintácticamente encaja en la llamada antigua de Full, pero siguen DTO/helper y divergencias de formulación; no hay ejecución Full+Mock documentada. En la base la invocación pública con sus dos keywords produjo históricamente TypeError en ambas modalidades, según [Differences §5.4](differences_solver.md#54-mockstrategy-y-derivados). No hay test automatizado que la instancie ni prueba de ejecución en Multi. Es auxiliar obsoleto, no estrategia productiva alternativa validada.

## 7. Compatibilidad estrategia × modelo × posiciones

La matriz de uso de trayectorias está en §6.2. Aquí `S` significa firma invocable y formulación entendida por lectura estática; `H` evidencia de ejecución previa documentada; `I` incompatibilidad de firma; `B` bloqueo por defecto; `SE` sin evidencia de ejecución. «Sin/con» se refiere a posiciones pendientes, no a B cero/no cero. No se marca ninguna modalidad como no aplicable para ocultar un bloqueo.

| Estrategia | Base/origen | Differences sin previas | Differences con previas | Full sin previas | Full con previas | Multi sin previas | Multi con previas | Evidencia y observación |
|---|---|---|---|---|---|---|---|---|
| MaximizarAcierto | ABC / producción | S + H, casos A §9.6 | S + H, D02/D04/D09 | I + H: T02 TypeError | I, SE | B construcción + I estrategia, SE | B construcción + I estrategia, SE | No hay garantía sobre toda entrada; objetivos base no validan derivados. |
| Custom | ABC / producción | S + H, T01 y casos C | S + H, D02/D04 (cálculos previos, no tests directos) | I, SE | I, SE | B construcción + I estrategia, SE | B construcción + I estrategia, SE | Reoptimización T03 prueba integración, sin resultado matemático de referencia. |
| MaximinFallo | ABC / producción | Firma S; B + H NameError D01-M | Firma S; B + H NameError D02-M | I, SE | I, SE | B construcción + I estrategia, SE | B construcción + I estrategia, SE | No hay resultado LP; la formulación declarada no establece compatibilidad semántica actual. |
| MockStrategy | ABC / test | I + H TypeError por keyword de acierto | I + H mismo error | Firma antigua S; B DTO/helper, SE | Firma antigua S; B DTO/helper/typo, SE | B construcción; llamada posterior de estrategia compatible, SE | Igual, SE | Ignora trayectoria; no utilizado en T02. Coincidencia de firma no garantiza salida del modelo. |

H no significa ejecución hecha en esta tarea. Para Maximin/Mock los casos históricos no son métodos nuevos de `tests/`: son comprobaciones en memoria de Fase A, registradas separadamente en §9.6. Ningún registro prueba un Full exitoso, Multi exitoso ni objetivos múltiples enlazados.

## 8. Operaciones anteriores y conciliación

### 8.1 Datos de entrada y efectos comunes

[CompraPasada/VentaPasada](../src/lp_model/posiciones.py#L69) conservan ticket, nombre, apertura original (`open_ask` BUY, `open_bid` SELL), lote pendiente constante `lots_max`, punto .00001 y `var=None`. No son posiciones del mercado ni variables de apertura nueva. [AdaptadorLP:23](../src/mcpa/adaptador_lp.py#L23) ordena `market.positions_open` por ticket, crea ambas clases y usa **`float(pos.lots_open)`**, no lote originalmente abierto. Todo no Buy entra en rama venta, sin validación explícita de Sell. Los cierres históricos ya redujeron el lote y su realizado entra una sola vez en B.

Para cada previa i y camino terminal λ, la base y el cuerpo Full escriben:

\[
L_i=z_{i,0}+\sum_{n\in\lambda\setminus\{0\}}z_{i,n},\qquad z_{i,n}\ge0.
\tag{Previas}
\]

Se crea una variable de cierre en raíz y cada nodo futuro por entrada y lado. La no negatividad y los balances por cada extensión terminal impiden exceder el lote en un prefijo. Los cierres mantienen la apertura original para g_i(n). BUY y SELL simultáneas se gestionan por separado; no hay neteo ni préstamo entre tickets. El índice interno i distingue entradas, incluso con ticket duplicado.

En raíz, `BN0=Σg_i(0)z_i,0`; el PL de previas usa `Σg_i(0)(L_i-z_i,0)`. En futuro se resta del flotante todo lo cerrado hasta n y se añade a EQ el realizado histórico de cada cierre al precio de su nodo. No se vuelve a realizar al precio nuevo una cantidad ya cerrada. La suma de cierres se concilia **por ruta**, no sumando hojas incompatibles. [Differences §4.2–4.5](differences_solver.md#42-nodos-de-cierre-permitidos) desarrolla los balances de aperturas nuevas y contabilidad completa.

`solve` no ejecuta cierres, no consume previas, no actualiza B ni muta Market. Nueva resolución base crea LP fresco con las mismas entradas; otra carga con `add_posiciones_pasadas` **sí duplica** una entrada ya cargada. Full hereda la acumulación pero reconstruye su LP; Multi compartiría esas mismas previas/B entre candidatos, sin aplicarles resultados intermedios. No hay deduplicación, validación de ticket único ni conciliación automática con mercado externo.

### 8.2 Modalidades por modelo y estrategia

| Modalidad | Differences | Full | Multi |
|---|---|---|---|
| Sin previas, B=0 | BN0=0; PL0 solo spread de aperturas; flag False. A/C ejecutadas previamente. | Mismo cálculo inicial; flag False; EQC excluye nuevas aperturas propias; bloqueado por interfaz. | Mismos datos previstos; flag False; no pasa construcción con lista no vacía. |
| Sin previas, B≠0 | Admite argumento explícito; flag sigue False. Casos D05-A/C con B=3. | B entra en EQ/EQC; no activa por sí mismo restricciones de previas; sin resultados históricos. | B se pasaría igual a cada candidato; no se reinicia ni suma entre ellos; sin resultados históricos. |
| Con BUY/SELL pendientes y B | Balances Previas y magnitudes anteriores. Evidencia D02/D04 y adaptación D03. | Conserva esos balances/PL/BN/EQ; EQC incluye valor de remanentes previos. Sin ejemplo resuelto, extracción con errores. | Reutilizaría la misma base por estrategia; ninguna selección con inventario comprobada. |
| Diferencia de estrategia | A/C ignoran flag. M añadiría protección de EQ0 con previas si llegara al tramo posterior; falla antes. Mock ignora flag pero base no puede invocarla. | Misma intención de bandera en llamada; las productivas no admiten keyword de trayectoria. Mock sí, sin garantizar resto. | Bandera prevista por candidato; no modifica selector y no se alcanza aplicación. |

El estado de mercado es la fuente de verdad para reoptimización, no un plan anterior sin ejecutar. [ControladorMPC:229–331](../src/mcpa/controlador.py#L229) crea instancia fresca, carga las posiciones traducidas y B, luego aplica solo raíz. [ControladorAciertoFallo:223–340](../src/mcpa/controlador_acierto_fallo.py#L223) guarda plan, mapea posiciones/tickets por índice y ejecuta el nodo aplicable. La ausencia de tickets en el DTO exige conservar el orden externo. Solo estos consumidores realizan operaciones en `Market`; las ramas futuras son planes contingentes.

### 8.3 Evidencia anterior con cierres históricos y persistencia

En [Differences §6.2](differences_solver.md#62-con-operaciones-anteriores-y-cierres-parciales-históricos), D03 parte de BUY .03 a 1.24950, cierre histórico .01 a 1.24980, BN=.30 y remanente .02; SELL .03 a 1.25050 íntegra. El adaptador devuelve tickets 1/2, remanentes .02/.03 y aperturas originales. A raíz, el informe registra PL=2.14 y EQ=2.44, objetivo posterior de A=13.24 y Market sin mutación por resolver. Estos son valores **reutilizados del informe**, sin nuevo cálculo.

D09 registra BUY ticket 7, .02 a 1.24950, N=1, A, B=0: dos llamadas sin nueva carga dan 11.80; cargar de nuevo el mismo objeto da dos entradas y 14.80; instancia fresca sin previas da 8.80. Confirma la acumulación explícita en la base, no su ejecución externa ni el funcionamiento de Full/Multi.

## 9. Inventario de tests, resultados históricos y cobertura

### 9.1 Ámbito, ubicación y descubrimiento estático

La búsqueda abarcó `tests/differences_solver`, todo `tests`, fuentes consumidoras/fábricas, `experiments`, scripts de raíz, copias, documentos técnicos, nombres de logs/informes locales e historia Git disponible. Se buscaron referencias exactas a modelos y estrategias, imports de módulos y alias, herencia e invocaciones indirectas por controladores. No se localizaron aliases ocultando otro consumidor, tests de Multi ni suites adicionales de Full. Los tests de mercado/árbol no llaman a estos solvers; importaciones incidentales del paquete no son cobertura funcional. Las suites `backtest_tree` utilizan otro controlador y quedan fuera del conteo. Los dos scripts de `experiments` tampoco ejercitan esta familia.

Actualmente se identifican **5 métodos activos**: 2 directos y 3 indirectos; **4 métodos de integración deshabilitados por nombre**; **3 métodos auxiliares de trayectoria también deshabilitados**; y **1 test indirecto histórico eliminado**. Total inventariado: **13 métodos únicos**, de los cuales 10 apuntan a la familia (incluidos cuatro deshabilitados y el eliminado) y tres son auxiliares sin solver. No son trece ejecuciones. Los movimientos de ruta no se cuentan dos veces.

Las suites son `unittest`. T01/T02 residen en archivos terminados en `_test.py`, incompatibles con patrón predeterminado `test*.py` de unittest; ambos tienen `unittest.main()` para invocación directa. `backtest_test.py` también necesita patrón explícito si se descubre por archivo. T03 tiene nombre `test_*.py` y bloque principal. No se identificaron skips/decoradores ni parametrizaciones/subtests en estos archivos. Los prefijos `kk_test`/`kktest` no corresponden a skips: el runner normal no los selecciona.

No se ejecutó discovery nuevo. [lp_model §8.1](lp_model.md#81-ejecución-reproducible-y-resultados) documenta discovery previo de `tests/differences_solver` con patrón por defecto: **0 tests, salida 0**; con `*test.py`: dos tests. No se certifica descubrimiento global recursivo desde `tests` ni configuración pytest. No se encontró configuración de runner que alterase esos nombres. El parche `sys.path` de Full ahora apunta a `tests`, por lo que su ruta directa necesita el entorno de imports configurado; no se ha corregido.

Rutas anteriores en HEAD: `tests/solver_test.py`, `tests/full_solver_test.py`, `tests/backtest_test.py`, `tests/controlador_acierto_fallo/test_controlador_acierto_fallo.py`. Las actuales se enlazan a continuación. Git refleja eliminaciones previas y nuevos directorios sin seguimiento, no renombrados confirmados. `tests/test_lazo_abierto.py` fue eliminado en `5f3c8fe`; se leyó desde `40ce976`. No se encontró sustituto local de ese método.

### 9.2 Tests directos: ficha por método

| ID / archivo, clase y método | Modelo, estrategia, datos y finalidad | Aserciones, oráculo y cobertura | Estado y evidencia histórica |
|---|---|---|---|
| **T01**, [solver_test.py:93](../tests/differences_solver/solver_test.py#L93), `TestDifferencesSolver.test_sube_baja_sube_baja_sube`; antes `tests/solver_test.py` | Differences, Custom sin parámetros. N=5, raíz bid/ask 1.25000/1.25012, movimientos `[1,0,1,0,1]`, salto .00100 y spread .00012; máximo nominal .1, punto .00001, SCIP. Ambas trayectorias cero, sin previas/tickets, B=0. Helper genera aciertos/fallos simétricos. | `assertIsNotNone(par, ...)` en helper; desestructura par y dibuja con `mostrar=True`. No comprueba óptimo, lotes, EQ, balances, tipos o EQC. Oráculo del test: mera devolución de par. D10 amplía evidencia matemática en memoria, no sus aserciones. | Activo por método, requiere patrón/archivo explícito. **Pasó** en registros iniciales y en SPEC-005/005A. Último registro particular: Fase A, 18/12/2026; E3/E4 abajo. |
| **T02**, [full_solver_test.py:37](../tests/differences_solver/full_solver_test.py#L37), `TestFullDifferencesSolverBasic.test_solve_returns_result_and_eq_close_present`; antes `tests/full_solver_test.py` | Full, **MaximizarAcierto**, no Mock. N=1, namedtuple Price con floats. Raíz 1.2400/1.24812; acierto 1.24900/1.24912; fallo 1.24700/1.24712. Trayectoria única `[-20.0]`. Constructor spread=.00012, lots_max=.1, pip_size=.00001, SCIP; sin previas, B=0. El spread raíz .00812 se conserva tal cual. | Pretende no None, tipos Problema/Resultado, claves `(1,a/f)`, existencia `eq_close` en acierto, acceso None o float en acierto, None en fallo, `pl/bn/eq` floats. Imprime resumen/posiciones. **No verifica fórmula ni valor numérico EQC**, permite None en acierto. | Activo por método, mismo problema de patrón. **Error**, no llega a ninguna aserción de salida: keyword `trayectoria` incompatible con `EstrategiaMaximizarAcierto.aplicar`. E3/E4 registran TypeError en Full:252 antes de Solve, no un fallo de aserción EQC. |

Datos completos de T01 ya registrados en [Differences §7.8](differences_solver.md#78-d-10-ejemplo-del-test-existente-de-cinco-pasos): bids acierto `[1.251,1.250,1.251,1.250,1.251]`, fallo `[1.249,1.252,1.249,1.252,1.249]`, asks añadiendo .00012. Las dos trayectorias recibidas son ignoradas por Custom; su piso efectivo es 1.

Helpers directos: `TestDifferencesSolver.calcular_precios_acierto_fallo` [19](../tests/differences_solver/solver_test.py#L19) valida movimientos 0/1 y prepara cotizaciones; `solve_a_secuencia` [54](../tests/differences_solver/solver_test.py#L54) crea/resuelve/dibuja, es classmethod, no otro test; `TestFullDifferencesSolverBasic.setUp` [34](../tests/differences_solver/full_solver_test.py#L34) no hace nada. Mock es una clase auxiliar no invocada. Imports `Venta`, DTO o Maximin sin uso no aportan cobertura.

### 9.3 Tests indirectos activos y eliminado

En las fichas T04/T05, las trayectorias no llegan a calcularse en el resultado histórico porque falla su constructor helper. El fixture no precarga posiciones ni B; la intención es comenzar con Market vacío y arrastrar lo ejecutado por ciclos. No hay listas de tickets/remanentes ni objetivos obtenidos registrados para esos casos.

| ID / ruta actual y método | Datos, estrategia y alcance | Aserciones/oráculo | Resultado previo, límites y fuente |
|---|---|---|---|
| **T03**, [test_controlador_acierto_fallo.py:60](../tests/backtest_trip/test_controlador_acierto_fallo.py#L60), `TestControladorAciertoFallo.test_falla_en_k1_reoptimiza`; antes `tests/controlador_acierto_fallo/test_controlador_acierto_fallo.py` | Indirecto Differences vía controlador real, Custom. Serie aleatoria n=20, p0=1.25000, spread=.00012, paso=.00100, semilla 42, N=5, histórico 10. Predictor refleja precios reales en primera llamada para forzar fallo y después devuelve reales. Invoca instantes 10/11; no precarga operaciones/B. TrayectoriaAcierto default y TrayectoriaFalloPropuesta(escalon_user=6,gamma=.25,lotes_max=.1,range=.001,spread=.00012,pip=.00001,escenario=f). Dibujo parcheado a None, no se sustituye solver. | Dos retornos no None y `predictor.n_llamadas==2`. Verifica reoptimización por interacción, no precios/objetivos, cierres por ticket, EQC ni ecuaciones. No hay aserción de inventario entre ambas llamadas. | **Pasó** en auditoría/migración: E1/E2. E3/E4 solo lo localizaron, no lo volvieron a ejecutar. Versión de backend y valores/tickets por ciclo no registrados. |
| **T04**, [backtest_test.py:367](../tests/backtest_trip/backtest_test.py#L367), `BackTestTests.test_tres_instantes_fallo_acierto_maximizar_acierto`; antes `tests/backtest_test.py` | Integración pretendida BackTest→ControladorMPC→Differences, MaximizarAcierto. Serie `[1,0]*6`, p0=1.25000, spread=.00012, paso=.00100, N=5, histórico=10. Tres filas de bids predichos: `[1.251,1.250,1.249,1.250,1.251]`, `[1.250,1.251,1.250,1.251,1.252]`, `[1.251,1.250,1.251,1.252,1.251]`; asks +spread. TrayectoriaFallo helper desde_lots_max(.1,100,12); debug default True. | Espera tres registros, instantes `[10,11,12]` y equity después de operar no None y float. No aserta acierto/fallo realizado ni óptimo. | **Error antes de BackTest**: no existe `TrayectoriaFallo.desde_lots_max`; E1/E2. Sin cobertura efectiva del solver. Además el helper conserva `calculador_trayectoria=...`, incompatible estáticamente con constructor actual de dos calculadores, que queda detrás del primer error. |
| **T05**, [backtest_test.py:456](../tests/backtest_trip/backtest_test.py#L456), `BackTestTests.test_diez_instantes_acierto_fallo_alternado_maximizar_acierto`; antes `tests/backtest_test.py` | Mismo flujo/estrategia/escala, serie `[1,0]*12` (24 movimientos), N=5, histórico=10. Diez filas idénticas de predicción alcista `[1.251,1.252,1.253,1.254,1.255]`, ask+spread, mismo helper de trayectoria, debug False. No hay BN/posiciones previas explícitas. | Espera 10 registros, instantes `10..19`, EQ después de operar y EQ de acierto/fallo k1 no None. No limita la corrida a 10 en el cuerpo del test ni verifica resultados de órdenes/óptimo. | **Mismo error previo** desde_lots_max, E1/E2. No se infiere que el backtest haya ejecutado diez ciclos; sus expectativas de longitud siguen sin alcanzarse. |
| **T06 histórico eliminado**, `tests/test_lazo_abierto.py:22`, `TestLazoAbierto.test_siempre_acierto` | Fuente leída con `git show 40ce976:tests/test_lazo_abierto.py`, eliminado en `5f3c8fe`, sin ruta local actual. BackTest→ControladorMPC→Differences, Custom; n=20, semilla 42, p0=1.25000, spread=.00012, paso=.00100, N=5, histórico=10, máximo .1. PredictorWitcher modo siempre_acierto, conoce velas futuras; set_candles y debug True. Calculadores iguales a T03. Sin precarga de posiciones/B; tickets de ciclos no registrados. | Espera `len(serie.velas())==15`, luego cinco estados, primero instante 10 y último 14. No oracle matemático. Uso deliberado de futuro: no es prueba de causalidad. | **Fallo de aserción `20 != 15`**, después de completar simulación según E1; las tres aserciones posteriores no se ejecutan. No atribuir el fallo al optimizador. No hay prueba vigente que sustituya esta evidencia. |

T03 usa ambos calculadores, pero Custom ignora los dos vectores. T04/T05 intentan aportar una sola trayectoria al antiguo constructor de controlador, no una prueba del uso efectivo de dos trayectorias. Los nombres/descripciones de escenarios no demuestran la secuencia realizada ni la factibilidad anunciada por sus docstrings.

### 9.4 Métodos deshabilitados y auxiliares: ficha individual

Todos los siguientes pertenecen a `BackTestTests` en [backtest_test.py](../tests/backtest_trip/backtest_test.py), antes `tests/backtest_test.py`. No hay resultados de invocación documentados: **sin evidencia histórica individual**, no «nunca ejecutados». No son métodos descubiertos por unittest, no están decorados con skip y no se activaron en esta tarea.

Datos comunes de los cuatro métodos de integración: p0=1.25000, spread=.00012, paso=.00100, serie `[1,0]*6`, N=5, histórico=10, asks de predicciones =bid+spread. No precargan BUY/SELL, tickets, remanentes ni B; el helper crearía Market vacío si alcanzase su construcción. Aserciones comunes: 3 registros, instantes 10/11/12 y equity después de operar no None y float. No asertan objetivo, trayectorias efectivas, inventarios, ni EQC. Los números siguientes son fixtures existentes, no casos nuevos.

| ID / método y línea | Modelo/estrategia pretendidos, predicciones y trayectoria | Cobertura/estado |
|---|---|---|
| **D01**, [kk_test_tres_instantes_acierto_acierto:226](../tests/backtest_trip/backtest_test.py#L226) | Indirecto Differences, default MaximinFallo. Filas bids `[1.251,1.252,1.253,1.254,1.255]`, `[1.250,1.249,1.248,1.249,1.248]`, `[1.251,1.252,1.253,1.254,1.255]`. `_trayectoria_acierto(.5)` configura min .1, max 2, factores 1.2/.8. | Aserciones comunes; deshabilitado por prefijo. Constructor de trayectoria conserva parámetros; el helper de controlador es antiguo y Maximin está roto. Sin resultado registrado. |
| **D02**, [kktest_tres_instantes_fallo_fallo:261](../tests/backtest_trip/backtest_test.py#L261) | Mismo default Maximin y calculador de acierto .5. Filas `[1.249,1.250,1.249,1.250,1.251]`, `[1.252,1.251,1.250,1.251,1.252]`, `[1.249,1.250,1.251,1.252,1.251]`. | Mismas aserciones y bloqueos potenciales; deshabilitado, sin resultado registrado. |
| **D03**, [kktest_tres_instantes_acierto_fallo:296](../tests/backtest_trip/backtest_test.py#L296) | Maximin default y calculador acierto .5. Filas `[1.251,1.252,1.253,1.254,1.255]`, `[1.252,1.251,1.250,1.251,1.252]`, `[1.251,1.250,1.251,1.252,1.251]`. | Mismas aserciones/bloqueos; deshabilitado, sin resultado registrado. |
| **D04**, [kktest_tres_instantes_fallo_acierto:331](../tests/backtest_trip/backtest_test.py#L331) | MaximizarAcierto explícita y helper de fallo; mismas filas que T04. | Mismas aserciones; deshabilitado, sin resultado registrado. desde_lots_max inexistente antes de construir controlador. |
| **A01**, [kktest_trayectoria_fallo_fallo_fallo:408](../tests/backtest_trip/backtest_test.py#L408) | **Sin solver ni estrategia**: helper TrayectoriaFallo, llamadas con eq_real `0,-11.4,-20.36`, instante 0, N=5. Sin precios/spread de fixture de solver, lotes/tickets/BN no aplican. | Sin aserciones; solo asigna trayectorias y `a=0`. Deshabilitado, sin resultado registrado. Fallaría en helper ausente si se invocara; además llamadas a calcular omiten precios requeridos actualmente. |
| **A02**, [kktest_trayectoria_fallo_acierto_fallo:424](../tests/backtest_trip/backtest_test.py#L424) | Sin solver, mismo helper/llamadas, eq_real `0,5,0`, instante 0, N=5. | Misma ausencia de aserciones y bloqueos estáticos. Deshabilitado, sin resultado registrado. |
| **A03**, [kktest_trayectoria_fallo_acierto_acierto:440](../tests/backtest_trip/backtest_test.py#L440) | Sin solver, eq_real `0,5,10`, resto igual. | Misma ausencia de aserciones y bloqueos. Deshabilitado, sin resultado registrado. |

No se etiqueta a A01…A03 como tests indirectos del solver: ejercitar un calculador de entrada no resuelve el modelo. Se mantienen en el inventario porque están en la suite relacionada y podrían confundirse con cobertura matemática de estrategia.

Helpers adicionales, sin conteo de tests: `_trayectoria_acierto`, `_trayectoria_fallo`, `PredictorControlado`, `_precio`, `_predicciones_desde_bids` (valida longitud N), `_build_backtest`, `_imprimir_informe`; y `PredictorFalloK1` en T03. Dibujos, informes y helpers no constituyen aserciones nuevas.

### 9.5 Fuentes históricas, cronología y comandos registrados

Los siguientes comandos se transcriben como evidencia, **no se ejecutaron ahora**. No se ha encontrado log bruto persistente adicional (runner/JUnit/reporte) en el ámbito local inspeccionado fuera de entorno/datasets; los Markdown son la evidencia disponible. Las carpetas de logs/resultados están ignoradas por `.gitignore`; no se afirma conocer ejecuciones no conservadas ni todo el historial de la máquina. Los scripts temporales de Fase A no son archivos de tests del repositorio.

| Evidencia | Fecha/revisión y entorno que constan | Comando histórico y resultado relevante |
|---|---|---|
| **E1**, [auditoría BackTest §4](audits/auditoria-backtest-mpc-trips.md#4-tests-existentes-y-ejecución) | Incorporada al Git en `40ce976`, 18/12/2026; el informe no fija hora ni commit exacto de cada ejecución. Windows, env311 Python 3.11.2, PYTHONPATH=src, `-B`, Matplotlib Agg. No versión backend por test. | `unittest discover -s tests -p backtest_test.py -v`: 2 errores desde_lots_max (T04/T05). `... -p test_lazo_abierto.py -v`: 1 fallo 20!=15 (T06). `... -p solver_test.py -v`: 1 pasado (T01). `... -s tests\controlador_acierto_fallo -p test_controlador_acierto_fallo.py -v`: 1 pasado (T03). Prefijo Python documentado en el texto del informe. |
| **E2**, [market §9](market.md#9-pruebas-existentes-y-estado), [common §8](common.md#8-trazabilidad) | Migración documentada de 18/12/2026, referencia `40ce976` más cambios locales. Python 3.11.2, PYTHONPATH=src y PYTHONDONTWRITEBYTECODE=1. Sin hora ni versión backend por caso. | `env311/Scripts/python.exe -B -m unittest discover -s tests\controlador_acierto_fallo -p test_controlador_acierto_fallo.py -v`: T03 pasó. `... -s tests -p backtest_test.py -v`: T04/T05 errores antes de BackTest. common también registra T01 pasado en revisión previa. No son prueba actual de los archivos movidos. |
| **E3**, [lp_model §8.1](lp_model.md#81-ejecución-reproducible-y-resultados) | 18/12/2026, HEAD `5f3c8fe` más estado local; env311 y entorno descrito allí. Sin status individual guardado de las soluciones exitosas. | `env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p '*test.py' -v`: T01 pasa/T02 TypeError, salida 1. Discovery con patrón por defecto: 0 tests, salida 0. |
| **E4**, [Differences §8 y §10](differences_solver.md#8-tests-matriz-de-cobertura-y-evidencia-de-ejecución) | Fase A 18/12/2026, HEAD `5f3c8fe` con cambios locales. Python 3.11.2, OR-Tools 9.15.6755, SCIP 10.0.0, SoPlex 8.0.0, Matplotlib 3.10.9, NumPy 2.4.6. Sin aleatoriedad en datos; sin semilla interna backend especificada. | Misma selección explícita `*test.py`: **2 tests en .340 s; T01 pasa, T02 error; exit 1**. Aviso FigureCanvasAgg no interactivo, sin imagen guardada. También cálculos temporales D01…D10 y errores M/Mock, separados de tests automatizados (§9.6). |

Contexto completo del comando E4, conservado para trazabilidad, sin repetirlo en terminal:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH="$PWD/src"
$env:MPLBACKEND='Agg'
$env:MPLCONFIGDIR="$env:TEMP/modelo-control-mpl"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p '*test.py' -v
```

E3 añade `SHOW_PLOTS=0` a sus variables. E4 cita además `diff_phase_a.py` y `diff_phase_a_extra.py` ejecutados en TEMP con `-B` y PYTHONPATH=src, sin guardar tests nuevos. No consta su línea de comando completa ni hora por cada instancia; no se inventan.

E1/E2 son antecedentes anteriores a los informes de familia; E4 se presenta como continuación de SPEC-005A respecto al mapa E3. No consta una secuencia horaria completa de ejecuciones del mismo día. El último resultado disponible particular de T01/T02 es E4; para T03/T04/T05 es E1/E2, sin orden fino demostrable entre menciones. Repetir un resultado en distintos informes no demuestra que se haya repetido la ejecución. Para T06 solo E1 registra ejecución. No hay resultado nuevo ni certificación de que los tests movidos se comporten hoy igual.

Los mensajes de error históricos se conservan al nivel registrado: T02 `TypeError` por keyword inesperada `trayectoria`; Maximin `NameError` por nombre `trayectoria`; base+Mock `TypeError` por keyword `trayectoria_acierto`; T04/T05 método `desde_lots_max` ausente; T06 aserción `20 != 15`. No se inventan trazas completas ni mensajes de errores posteriores no alcanzados.

### 9.6 Casos matemáticos ya documentados, separados de los tests

Fuente única de esta subsección: [Differences §7](differences_solver.md#7-ejemplos-resueltos-y-contraste-independiente), con entorno/revisión E4. Se reproducen datos y resultados **registrados**, no se recalculan aquí. No se contabilizan como nuevos métodos de tests ni como evidencia de Full/Multi.

Datos comunes de las diez enumeraciones: raíz bid 1.25000, spread .00012 en todos los nodos; primer acierto 1.25100, primer fallo 1.24900; para N=2 se añade acierto 1.25200 y fallo 1.25000. Constructor nominal SCIP, spread .00012, máximo .1, punto .00001; paso efectivo .01. Ta=[999]*N y Tf=[-999]*N, ambas ignoradas por A/C. P2: BUY .02 a 1.24950, SELL .03 a 1.25050 y B=.30. P1: BUY .01/SELL .01 a las mismas aperturas, B=.30. Tickets de estas enumeraciones no se especifican en la tabla de origen; D03 y D09 sí los registran (§8.3).

| Caso de E4 | N / posiciones / B | Estrategia | Planes / factibles / óptimos registrados | Óptimo independiente = OR-Tools/DTO |
|---|---|---|---|---:|
| D01-A | 1 / ninguna / 0 | A | 121 / 121 / 1 | 8.80 |
| D01-C | 1 / ninguna / 0 | C | 121 / 39 / 1 | -2.24 |
| D02-A | 1 / P2 / .30 | A | 1452 / 1452 / 1 | 13.24 |
| D02-C | 1 / P2 / .30 | C | 1452 / 682 / 3 | 2.44 |
| D05-A | 1 / ninguna / 3 | A | 121 / 121 / 1 | 11.80 |
| D05-C | 1 / ninguna / 3 | C | 121 / 64 / 1 | 3.00 |
| D04-A | 2 / P1 / .30 | A | 4743684 / 783842 / 1 | 39.80 |
| D04-C | 2 / P1 / .30 | C | 4743684 / 562811 / 1 | 1.36 |
| D06-A | 2 / ninguna / 0 | A | 527076 / 86235 / 1 | 33.68 |
| D06-C | 2 / ninguna / 0 | C | 527076 / 50029 / 1 | -1.48 |

E4 registra status **0 OPTIMAL** en cada fila, BestBound coincidente dentro de 2e-14 y gap calculado cero. El auditor independiente por eventos comprobó cantidades, rejilla, disponibilidad, cierre terminal, PL/BN/EQ y desigualdades; tolerancia 1e-6, error máximo 7.91e-13. El enumerador usó cantidades discretas y puntos enteros, no el constructor OR-Tools como oráculo. Se recoge su evidencia limitada a esas instancias, sin validar otros horizontes, todas las entradas ni lazo cerrado.

Ejemplos explicativos existentes que relacionan ecuaciones y resultado:

- **Sin previas N=1 (D01/D05):** E4 escribe `EQ0=B-.12(x+y)`, `EQa=B+.88x-1.12y`, `EQf=B-1.12x+.88y` con x,y en unidades .01. A abre BUY .10 con B=0: EQ0=-1.20, EQa=8.80, EQf=-11.20; demuestra ausencia de piso de fallo. C abre BUY .02: EQa=1.76, EQ0=-.24 y objetivo -2.24 por piso 1/rejilla. Con B=3 A conserva plan, C no abre y obtiene 3. No son ecuaciones de Full.
- **Con previas N=1 (D02):** A abre BUY .10, cierra SELL .03 en raíz y mantiene BUY .02 hasta hojas; BN0=1.14, PL0=-.20, EQ0=1.24, EQ1a=13.24, EQ1f=-10.76. C tiene tres calendarios óptimos con objetivo 2.44; OR-Tools eligió cerrar todas las previas en raíz, sin nuevas aperturas. No se exige ese vector como único óptimo.
- **N=2 sin previas (D06):** A abre BUY .10 raíz y .08 en 1a, con EQ1a=7.84, EQ2a=25.84, EQ1f=-11.20, EQ2f=-10.16, objetivo 33.68. C abre BUY .02 y cierra .01 en 1a; EQ1a=1.76, EQ2a=2.76 y objetivo -1.48: incremento unitario activo. Los fallos de distintos niveles pertenecen a historias distintas.
- **N=2 con P1 (D04):** A mantiene BUY previa, cierra SELL en raíz, abre BUY .10 raíz y .09 en 1a; objetivo 39.80. C no abre, mantiene BUY previa y cierra SELL en raíz: EQ0=1.18, EQ1a=2.18, EQ2a=3.18 y objetivo 1.36. La contabilidad detallada permanece en la tabla de [§7.5 del antecedente](differences_solver.md#75-n2-magnitudes-y-restricciones-activas).
- **D10, fixture T01:** auditoría por eventos de una solución N=5 con Custom: objetivo 44.12000000000002, cota igual, gap cero y residuo máximo 1.78e-14; DTO 44.12. EQ de fallos registrada `[-11.20,-2.40,6.40,25.16,26.16]`; EQ de aciertos `[7.60,16.40,26.16,27.16,28.16]`. La suma de fallos corresponde a (C). No se enumeró N=5 íntegramente: el óptimo global lo reportó SCIP; no fue certificado de forma independiente. El test solo comprueba no None.

Otros casos ya registrados, sin repetir cálculos:

| Caso histórico / datos y fórmula relevante | Resultado documentado y alcance |
|---|---|
| D07-F: N=1 Custom, sin previas, B=0, raíz/hojas bid 1.25000, spread .00012 | EQa≤0 incompatible con piso 1: status **2 INFEASIBLE**, API None. |
| D07-Q: N=1 A, BUY previa .015 a 1.24950 | Balance del lote .015 imposible en rejilla .01: status 2, None. |
| Entradas inválidas de base | Distinta longitud de precios: ValueError; previa object: TypeError; lote cero: ValueError en construcción; raíz ausente: AttributeError de ask en None; N=0: KeyError `('C0',0,'a')`. No son pruebas de Full/Multi. |
| D08-Z: N=1 A, todas cotizaciones bid=ask=1.25, sin previas/B=0 | 121 pares raíz óptimos de valor 0; OR-Tools status 0, valor/cota 0. Ilustra óptimos alternativos, no una regla de desempate. |
| D08-P: datos D01-A, constructor spread=.99, máximo=.02, punto=.0001 | Cota observada C0=.10, punto efectivo 1e-5, objetivo/cota 8.80. Confirma parámetros no propagados en base, sin extrapolar prueba dinámica a Full. |
| D03 / D09 | Adaptación de cierres históricos y repetición/carga duplicada: datos/resultados en §8.3. |
| D01-M / D02-M: API base con Maximin sin/con P2, B correspondiente | NameError antes del backend; sin resultado, status, gap ni cota. Referencias analíticas declaradas 0 y 2.44 no son resultados LP. |
| M-flag analítico condicional de E4 §5.3 | N=1, raíz 1.25000/1.25012, acierto 1.25100/1.25112, fallo 1.25050/1.25062, BUY previa .02 a 1.24950, B=0, piso declarado 0: el antecedente enumera 363 planes y registra cota con raíz 1.00 frente a 5.80 sin ella. Solo ilustra la rama EQ0≥R **declarada**; no se ejecutó estrategia reparada. |
| Base+Mock, sin/con previas | TypeError por `trayectoria_acierto` inesperada. OBJ=0 pertenece a la formulación hipotéticamente invocable, no a una solución devuelta. |
| Full y Multi | Full T02: error previo a Solve, sin valores EQ/EQC comparables. Multi: sin pruebas identificadas ni resultados documentados de selección/empate/infactibilidad. |

No se importan como pruebas ejecutadas las propuestas de Fase B de [Differences §9.2](differences_solver.md#92-nuevos-tests-propuestos--requieren-autorización-de-fase-b): los archivos propuestos allí no están presentes en esta inspección. No se crean ni se exige ejecutarlos para cerrar esta tarea documental.

### 9.7 Resumen por clase y estrategia, sin doble conteo

La tabla por clase cuenta métodos que intentan ejercitar la familia, no llamadas al backend ni cálculos temporales. «Error/bloqueo» es resultado histórico de ejecución; los bloqueos estáticos sin ejecución no se suman como tests fallidos. Los activos son métodos actuales `test_`, no garantía de discovery por defecto. Los deshabilitados no tienen registro individual de ejecución; el eliminado conserva su resultado anterior.

| Clase | Directos actuales activos | Indirectos actuales activos | Deshabilitados de integración | Solo histórico eliminado | Únicos identificados | Con resultado histórico | Pasados | Fallos de aserción | Errores/bloqueos históricos | Sin evidencia individual |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Differences | 1 | 3 | 4 | 1 | 9 | 5 | 2 | 1 | 2 | 4 |
| Full | 1 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 0 |
| Multi | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Total familia** | **2** | **3** | **4** | **1** | **10** | **6** | **2** | **1** | **3** | **4** |

Otros **3 auxiliares** A01…A03, deshabilitados sin solver ni aserciones, elevan el inventario general a **13** y los sin evidencia individual a **7**. Ningún test omitido por skip identificado. Ningún error de carga/importación registrado para estos seis tests en las evidencias consultadas; no se extrapola a nuevos entornos.

| Estrategia real o prevista | Directos activos | Indirectos activos | Deshabilitados de integración | Histórico eliminado | Resultados históricos (tests únicos) | Sin evidencia individual |
|---|---:|---:|---:|---:|---|---:|
| Custom | 1 T01 | 1 T03 | 0 | 1 T06 | 2 pasados, 1 fallo de aserción | 0 |
| MaximizarAcierto | 1 T02 (Full) | 2 T04/T05 | 1 D04 | 0 | 3 errores antes de resolver; no hay test base directo A ejecutado | 1 |
| MaximinFallo | 0 | 0 | 3 D01…D03 | 0 | Ningún método activo propio; errores de memoria E4 no se suman como tests | 3 |
| MockStrategy | 0 | 0 | 0 | 0 | Auxiliar no utilizada; comprobaciones E4 separadas | 0 |
| Sin estrategia/solver | 0 | 0 | 3 auxiliares aparte | 0 | Ninguno | 3 |

T02 no cuenta como test de Mock y T04/T05 no se cuentan como solver ejecutado con éxito. Un test puede mencionar una clase sin alcanzarla: se conserva su cobertura **pretendida** y se señala el bloqueo. Los totales son métodos únicos conocidos; **no existe conteo completo de ejecuciones pasadas**.

Cobertura matemática constatada: base A/C con/sin previas y B no cero en cálculos E4; un test directo base mínimo; Full solo intenta existencia/tipo de EQC y se bloquea; Multi carece de tests de score, selección, empate, listas vacías, varias estrategias, varios objetivos o posiciones anteriores. Ningún test directo activo de la familia precarga posiciones anteriores. Los tests indirectos no asertan lotes previos por ticket ni objetivos matemáticos; el contraste de posiciones proviene de D02/D03/D04/D09, no de una nueva suite automatizada. No hay validación actual de estados FEASIBLE/no óptimos, estabilidad, rentabilidad ni causalidad del lazo completo.

## 10. Hallazgos, carencias y decisiones pendientes

### 10.1 Revisión DM-H01…DM-H07

| ID / estado | Evidencia local y antecedentes | Impacto, bloqueos y causa posible |
|---|---|---|
| **DM-H01 — confirmado estáticamente** | Base `solve` [331](../src/lp_model/differences_solver.py#L331) recibe Ta/Tf; Full [25](../src/lp_model/full_differences_solver.py#L25) y Multi [15](../src/lp_model/multi_differences_solver.py#L15) solo T. E3/E4 describen la discrepancia. | No son sustitutos de API: cambiar el tipo de solver conservando keywords de base no es válido. Causa compatible con migración incompleta de contratos; no se ha probado su historia de diseño. |
| **DM-H02 — confirmado estáticamente; Full confirmado por ejecución previa** | ABC [40](../src/lp_model/differences_solver_estrategias.py#L58) y tres implementaciones requieren ambas trayectorias. Full [252](../src/lp_model/full_differences_solver.py#L252) y Multi [37](../src/lp_model/multi_differences_solver.py#L37) envían `trayectoria`. T02/E3/E4 registran TypeError previo a Solve. | Full no puede aplicar estrategias productivas. Multi tiene incompatibilidad posterior a H03. Mock admite firma antigua, pero es incompatible con llamada base (TypeError E4). No se asigna a Multi un error observado que no fue ejecutado. |
| **DM-H03 — confirmado estáticamente, sin ejecución documentada** | Multi [34](../src/lp_model/multi_differences_solver.py#L34) pasa `trayectoria` a `_build_model`, cuya firma base [95](../src/lp_model/differences_solver.py#L95) solo admite B/verbose. | Primer bloqueo para cualquier lista no vacía; excepción de keyword inferida, sin traza registrada. Lista vacía evita la llamada y retorna None por flujo, no por prueba. |
| **DM-H04 — confirmado estáticamente, bloqueado antes en pruebas** | Full [264](../src/lp_model/full_differences_solver.py#L264), Multi [45](../src/lp_model/multi_differences_solver.py#L45), DTO vigente [13](../src/lp_model/resultado.py#L13). | Construyen campo inexistente `trayectoria` y omiten Ta/Tf requeridas. Full llegaría tras estrategia invocable y status aceptado; Multi además tras H03/H02/H05. No se afirma fallo de ejecución observado de esos DTO. |
| **DM-H05 — confirmado estáticamente, sin ejecución documentada** | Multi solo importa tipos, base, DTO y ABC [1–4](../src/lp_model/multi_differences_solver.py#L1); usa `pywraplp` [41](../src/lp_model/multi_differences_solver.py#L41). | Nombre no definido al evaluar estados, si se superan llamadas anteriores. No lo proporciona el import de la clase base. Posible NameError estático, sin mensaje exacto inventado. |
| **DM-H06 — confirmado estáticamente** | `selector` declarado [20](../src/lp_model/multi_differences_solver.py#L20) pero sin lectura; suma/`>` [69–72](../src/lp_model/multi_differences_solver.py#L69). | Selección fija Multi-score, primer empate, sin promedio ni métodos multiobjetivo anunciados. No hay evidencia de selección efectiva por los bloqueos precedentes. |
| **DM-H07 — confirmado estáticamente, ampliado** | Full reconstruye [36–249](../src/lp_model/full_differences_solver.py#L36), añade EQC [202](../src/lp_model/full_differences_solver.py#L202), omite igualdades terminales base y usa extracción propia incompatible. | Duplicación divergente real, no solo riesgo hipotético. Misma escala/cotas efectivas y contabilidad común, pero hojas pueden conservar nuevas aperturas; EQC solo salida. No hay prueba matemática previa de Full. |

Ninguna de las siete hipótesis iniciales se descarta en la copia local. Su confirmación estática no significa confirmación de excepción en una ejecución. La evidencia histórica directa de esta tabla se limita a Full/H02 y a Mock con base, además de los resultados recogidos de la referencia base.

### 10.2 Hallazgos adicionales y discrepancias documentales

| ID | Hallazgo / referencia | Evidencia y limitación |
|---|---|---|
| DM-H08 | Full llama `_posicion_resultado` [288](../src/lp_model/full_differences_solver.py#L288); la base activa solo define helper local [392](../src/lp_model/differences_solver.py#L392). | Confirmado estáticamente. Incluso superando estrategia/DTO, la extracción se bloquearía ya en posiciones raíz. El helper de ese nombre existe en la copia de seguridad histórica, eliminada localmente, no en la clase heredada activa. |
| DM-H09 | Full usa `instancia_apertura=-1` [354](../src/lp_model/full_differences_solver.py#L354). | Typos de interfaz frente a `instante_apertura` del DTO/helper histórico. Ruta con previas, detrás de H08; no hay ejecución documentada de este fallo. |
| DM-H10 | Maximin utiliza nombre indefinido [42](../src/lp_model/differences_solver_estrategias.py#L360); metadatos/docstrings A/C no reflejan trayectorias efectivas. | NameError base sin/con previas documentado en E4. A/C ignoran valores recibidos y tienen ecuaciones distintas de sus comentarios. No reparar fórmula ni seleccionar contrato por inferencia. |
| DM-H11 | Parámetros almacenados no propagados, DTO sin B/status/tickets y carga acumulativa. | Base confirmado estáticamente y por D08-P/D09; efectos de datos previos documentados. No equivale a aprobación de esos límites de API. |
| DM-H12 | Helper de BackTest usa método de trayectoria ausente [34](../tests/backtest_trip/backtest_test.py#L34) y keyword antiguo [147](../tests/backtest_trip/backtest_test.py#L147) frente a constructor actual [59](../src/mcpa/controlador.py#L59). | Primer error documentado T04/T05. Segundo confirmado solo estáticamente y bloqueado por el primero en esas ejecuciones. Auxiliares A01…A03 también omiten argumentos actuales de calcular. |
| DM-H13 | ABC afirma validación de escenario por controlador; este explícitamente no la hace. DTO/docstrings hablan de trayectoria única, suma ponderada y EQ0 sin B. | Lectura ABC, controlador:46 y resultado.py; el código activo usa dos trayectorias, agregado simple en A y B en EQ0. Se conserva la discrepancia sin editar otros documentos. |

Decisiones pendientes del propietario: contrato aprobado de trayectoria/pisos/objetivos frente a comentarios; vinculación correcta de Maximin; mantenimiento y API prevista de Full/Multi; semántica de aperturas en hojas de Full y uso deseado de EQC; significado/configurabilidad de escalas y límites; política real de selección Multi e identidad del ganador; trazabilidad de B/status/tickets y tratamiento de duplicados. Cualquier corrección o nueva validación requiere otra autorización. La tarea presente no decide cuestiones matemáticas ni propone una batería nueva como condición de entrega.

Carencias explícitas: sin resultados Full EQC, sin tests Multi, sin tests directos activos con previas, sin historial bruto completo de runner, sin estados/gaps por todos los tests indirectos, sin certificación de causalidad o estabilidad. Ausencia de cobertura no es fallo demostrado del problema matemático.

## 11. Aceptación documental y trazabilidad

### 11.1 Matriz DM-01…DM-11

«Documentado» significa cubierto mediante lectura/evidencia disponible o carencia consignada según §11 de SPEC-005C; no funcionamiento validado de los modelos.

| Requisito | Estado documental y referencia |
|---|---|
| DM-01 | Documentado: §1–3, inventario de métodos, diagrama de clases, herencia y reutilización efectiva. |
| DM-02 | Documentado: §3 y §8, árbol/precios frente a trayectorias, API/DTO/status, tres secuencias, seis ilustraciones de API sin ejecutar y consumidores. |
| DM-03 | Documentado con carencia de ejecución: §4, Full-EQC, dominios/cotas/escala, omisión terminal, magnitudes y extracción bloqueada; T02 no valida ecuación. |
| DM-04 | Documentado por lectura, sin prueba identificada: §5, defaults/lista vacía/contextos, score, selector ignorado, empates, status/excepciones y bloqueo. |
| DM-05 | Documentado: §6–7, ABC, cuatro derivadas encontradas, búsqueda de indirectas/alias/historia, fichas, matriz de trayectorias y compatibilidad por modalidad. |
| DM-06 | Documentado: §8 y §9.6, BUY/SELL, remanentes, B, tickets, balances por ruta y no doble contabilidad; sin prueba Full/Multi con previas. |
| DM-07 | Inventariado: §9.1–9.4 y §9.7; cinco métodos activos, cuatro integración deshabilitados, tres auxiliares y uno eliminado; sin tests Multi encontrados. |
| DM-08 | Recopilado sin ejecuciones nuevas: §9.5–9.6, fuentes E1…E4, fechas/revisiones y entorno cuando constan; desconocidos explícitos. |
| DM-09 | Recopilado: §9.6 ejemplos base; Full sin valores EQ/EQC y Multi sin casos registrados; alcance matemático parcial y propuestas históricas no implementadas separados. |
| DM-10 | Documentado: §10, DM-H01…07 y hallazgos adicionales, estáticos frente a errores observados, encadenamiento de bloqueos y decisiones pendientes. |
| DM-11 | Trazado: esta sección, raíz/rama/HEAD, estado previo, comandos de lectura, revisión del único entregable y preservación de archivos. |

### 11.2 Archivos y entorno inspeccionados

Fuentes: [AGENTS](../AGENTS.md), [SPEC-001](../specs/001-backtest/spec.md), SPEC-005/005A/005C; los documentos lp_model/differences_solver/market/common/tree y auditoría BackTest; módulos de los tres solvers, ABC, tres estrategias, posiciones, resultado y exportaciones; adaptador y dos controladores, calculadores de trayectoria, dibujo y scripts de raíz para seguir consumidores. Búsqueda transversal en tests/experiments y lectura de los cuatro archivos de suites citados; lectura histórica de la copia de seguridad y T06. No se amplía aquí documentación de otras familias de modelos.

Entorno conocido **sin ejecutar intérprete**: `env311/pyvenv.cfg` declara Python 3.11.2; metadatos de directorio local `ortools-9.15.6755.dist-info`, `matplotlib-3.10.9.dist-info`, `numpy-2.4.6.dist-info`. Las versiones SCIP 10.0.0 y SoPlex 8.0.0 proceden de E4, no de una consulta nueva al backend. `.vscode/launch.json` selecciona `env311/Scripts/python.exe`, cwd raíz y PYTHONPATH=src; `.vscode/settings.json` también configura src para análisis/terminal. No se verifica la selección interactiva actual de VS Code ni se ejecutan imports. `pyvenv.cfg` conserva una ruta de creación antigua; no se modifica ni se deduce fallo actual por esa cadena. Sin configuración de empaquetado/runner adicional identificada en la raíz inspeccionada.

### 11.3 Git, lectura permitida y revisión del entregable

La primera consulta Git produjo rechazo por propiedad distinta del usuario sandbox. Se repitió con **excepción solo por comando**, sin tocar configuración local/global:

```powershell
git -c safe.directory=C:/Users/jdiego/source/repos/modelo_control rev-parse --show-toplevel
git -c safe.directory=C:/Users/jdiego/source/repos/modelo_control branch --show-current
git -c safe.directory=C:/Users/jdiego/source/repos/modelo_control rev-parse HEAD
git -c safe.directory=C:/Users/jdiego/source/repos/modelo_control status --short
```

Raíz comprobada: `C:/Users/jdiego/source/repos/modelo_control`; rama `main`; HEAD completo citado en §1. El estado inicial contenía eliminación de la copia de seguridad, eliminaciones de tests en rutas antiguas, modificación de `tests/tree/test_arbol.py`, documentación `lp_model.md`, `differences_solver.md` y otro documento particular sin seguimiento, `specs/005-lp_model/` y carpetas de tests reorganizadas sin seguimiento. Esos cambios se preservan; no se convierten en cambios de esta tarea ni se revierte/mueve ningún archivo.

Se utilizaron exclusivamente lecturas `Get-Content -Encoding UTF8`, `rg --files`, `rg -n` (también `--no-ignore` acotado a fuentes/tests/experimentos), listado de metadatos/configuración, `git log --all`, `git grep`, `git show`, `git diff/status` y comprobaciones de integridad del propio documento/archivos. El historial de los modelos/ABC/estrategias y tests directos se remonta a `485c25b`; T06 se consultó en `40ce976`. Su eliminación está en `5f3c8fe`. No se restauró una revisión antigua ni se ejecutó su contenido. Un patrón con comodín pasado como ruta literal a rg fue rechazado por Windows; se continuó leyendo los archivos/directorios explícitos, sin discovery por importación.

Único archivo creado/actualizado en esta tarea: **`docs/differences_solver_models.md`**. La comparación de hashes SHA-256 de los **124 archivos existentes** inspeccionados en src/tests/specs/docs, capturados antes de escribir, no detectó cambios; `git status --short` solo añade este documento al estado previo. Se revisó el contenido añadido y el diff del archivo sin seguimiento con `git diff --no-index`; su variante `--check` no detectó errores de whitespace (solo aviso de conversión LF/CRLF). Se verificaron los **118 enlaces relativos**, sus destinos y referencias de línea, además de los anclajes a títulos de documentos existentes. No se modifica código, tests, specs, otros docs, configuración, entorno ni datos. No hay commits, tags ni push.

La entrega satisface el alcance documental DM-01…DM-11 con las carencias expresamente registradas. No cierra la fase de backtest ni certifica validación matemática actual de esta familia. El siguiente paso es la revisión del propietario de los contratos y decisiones de §10; cualquier actuación posterior queda fuera de esta autorización.
