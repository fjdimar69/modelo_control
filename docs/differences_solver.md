# DifferencesSolver: formulación y evidencia de Fase A

## 1. Problema, finalidad y límites

Ejecución documental de [SPEC-005A](../specs/005-lp_model/spec-differences_solver.md), **Fase A**, con el protocolo de [SPEC-005 §4](../specs/005-lp_model/spec-lp_model.md). Fecha: **18/12/2026**. Describe la implementación local de `DifferencesSolver`, sus estrategias y las decisiones de apertura/cierre condicionadas por escenario. La [arquitectura general](lp_model.md) sirve de mapa de componentes.

Resultado: los diez problemas pequeños enumerados exhaustivamente coinciden con OR-Tools en factibilidad y objetivo. La suite existente tiene un test que pasa y otro que termina con error. `EstrategiaMaximinFallo` falla antes de resolver en ambas modalidades. **El modelo no queda validado integralmente**: persisten errores, contratos contradictorios y huecos. No se modificaron código, estrategias ni tests; las pruebas adicionales se proponen, sin crearlas.

Se distingue en todo el documento: ecuación **implementada**, intención **declarada** en comentarios/docstrings y comportamiento **pendiente** de decisión. No se arregla una discrepancia sustituyendo una fórmula por la que parezca preferible. Los derivados Full/Multi se examinan solo cuando afectan al contrato y a los tests existentes.

## 2. API, clases auxiliares y fuentes

| Fuente | Contrato y responsabilidad verificados |
|---|---|
| [differences_solver.py:46](../src/lp_model/differences_solver.py#L46) | `DifferencesSolver(spread: Decimal, estrategia: SolverEstrategia, solver_name='SCIP', lots_max=0.1, pip_size=Decimal('0.00001'))`. Estrategia obligatoria. |
| [API de carga:68](../src/lp_model/differences_solver.py#L68) | `set_precio_inicial(Price)`; `set_precios(precios_acierto, precios_fallo)` copia listas y exige igual longitud; `add_posiciones_pasadas(posiciones)` valida CompraPasada/VentaPasada y **extiende** una lista interna. |
| [solve:331](../src/lp_model/differences_solver.py#L331) | `solve(trayectoria_acierto: List[float], trayectoria_fallo: List[float], bn_acumulado=0.0, verbose=False)` devuelve `(ProblemaSolver, ResultadoSolver)` o None; también puede lanzar excepciones antes del solver. |
| [ModelContext:22](../src/lp_model/differences_solver.py#L22) | `lp`, `N`, helpers `precio/path_to/leaf_paths`, aperturas `C0/V0/C/V`, cierres `cC/cV` y magnitudes `PL/BN/EQ`. Construcción en `_build_model`; extracción en `_construir_resultado`. |
| [posiciones.py](../src/lp_model/posiciones.py#L8) | Compra/Venta son objetos LP; CompraPasada/VentaPasada contienen lotes constantes y apertura escalar; los cierres admiten ambos tipos mediante sus atributos. No son `market.Position`. |
| [differences_solver_estrategias.py:58](../src/lp_model/differences_solver_estrategias.py#L58) | `aplicar(self, lp, EQ, N, trayectoria_acierto, trayectoria_fallo, has_posiciones_pasadas) -> pywraplp.Variable`; propiedad abstracta `escenario_trayectoria`. No recibe ModelContext completo. |
| [resultado.py](../src/lp_model/resultado.py#L13) | DTO de problema, posiciones, cierres y magnitudes. No contiene estado/cota/gap del solver ni BN inicial. |

No se comprobaron explícitamente en la API base precio inicial establecido, N positivo, finitud de entradas ni longitudes de trayectorias. La ausencia de validación no constituye admisión contractual de datos inválidos.

Dependencias: `common.Price`, `decimal`, dataclasses/tipos estándar y `ortools.linear_solver.pywraplp`. Las fronteras con `market`, `mcpa`, dibujo y backtest se detallan en §6. No se introdujeron dependencias.

## 3. Hipótesis, notación, datos y unidades

### 3.1 Topología e información compartida

Sea N la longitud de `precios_acierto`. Los nodos son

\[
\mathcal V=\{0\}\cup\{(k,a),(k,f):k=1,\ldots,N\}.
\]

`a` significa acierto y `f` fallo. Para alcanzar (k,s), el helper [path_to](../src/lp_model/differences_solver.py#L115) utiliza

\[
\pi(k,s)=((1,a),\ldots,(k-1,a),(k,s)).
\]

Las hojas son `(k,f)` para todo k y `(N,a)`; [leaf_paths](../src/lp_model/differences_solver.py#L118) produce N+1 rutas. La raíz se añade conceptualmente a cada ruta. El padre de (1,s) es 0 y el de (k,s), k>1, es (k-1,a). Un fallo termina la historia; no hay continuación desde ese nodo.

Ejemplo N=2: `0→1f`, `0→1a→2f`, `0→1a→2a`. Una única variable representa cada decisión de prefijo compartido. No existen copias de una decisión de 1a por hoja; esta identidad implementa la no anticipatividad estructural. Las restricciones entre EQ de fallos de distintos niveles que añaden estrategias son comparaciones entre historias distintas, no evolución de una misma ruta realizada.

Los precios futuros son escenarios preparados por el consumidor; el solver no observa el futuro real. Esta estructura compartida no demuestra por sí sola causalidad del predictor ni del backtest.

### 3.2 Símbolos y escalas

| Símbolo | Dato / dominio |
|---|---|
| b_n, a_n | Bid y ask del nodo n; apertura raíz y listas de cotizaciones suministradas. |
| δ | Punto efectivo interno: **0.00001**. |
| h | Paso efectivo: **0.01 lotes**. |
| B | `bn_acumulado`, realizado antes de raíz. Se suma una vez a cada equity. |
| I⁻ | Índices de posiciones pasadas en orden de carga; cada i tiene ticket, lado, apertura o_i y lote pendiente L_i. |
| I⁺ | Aperturas nuevas: compra/venta en raíz y en cada nodo; las aperturas en hojas están forzadas a cero. |
| x_i | Lotes abiertos de una posición nueva; para una pasada es constante L_i. |
| z_{i,n} | Lotes cerrados de i en n, solo en nodos permitidos. |
| Tᵃ_k, Tᶠ_k | Trayectorias recibidas, numéricas en la escala de EQ; uso real depende de estrategia (§5). |
| PL_n, BN_n, EQ_n | PL flotante después de operar, realizado **en ese nodo**, y equity después de operar. |

`spread`, `lots_max` y `pip_size` del constructor se almacenan, pero no se propagan a los objetos de posiciones en la construcción base. El spread efectivo procede de las cotizaciones; el máximo efectivo de cada apertura nueva es 0.1 y δ es el punto interno de posiciones. Se comprobó dinámicamente en D-08-P. Las posiciones pasadas usan su lote pendiente como máximo de cada cierre.

Beneficio de un lote de i valorado en n:

\[
g_i(n)=\begin{cases}(b_n-o_i)/\delta&\text{compra},\\(o_i-a_n)/\delta&\text{venta}.\end{cases}
\]

Apertura nueva: o_i=a_r para compra en r y o_i=b_r para venta. Los coeficientes pasan de diferencias Decimal a float. Las magnitudes son **lotes × puntos**, sin multiplicador de contrato, conversión monetaria, comisión, swap ni slippage adicional. No se presentan como euros/dólares. El spread sí queda incluido por valoración bid/ask de cada apertura/cierre.

`Market` usa el mismo δ por defecto y aritmética Decimal en `Buy/Sell`, después convierte su snapshot a float ([position.py:10](../src/market/position.py#L10), [buy.py](../src/market/buy.py), [sell.py](../src/market/sell.py)). La coincidencia observada en los ejemplos no garantiza igualdad si el llamador cree haber cambiado δ del solver mediante `pip_size`.

## 4. Formulación base implementada

### 4.1 Variables y discretización

| Código / creación | Variable y dominio efectivo |
|---|---|
| [aperturas:125](../src/lp_model/differences_solver.py#L125) | `C0,V0`, `C[(k,s)],V[(k,s)]`: continuas `NumVar(0,0.1)`, discretizadas. No enteras en lotes, aunque su proyección queda en una rejilla finita. |
| [cierres:136](../src/lp_model/differences_solver.py#L136) | `cC/cV`: continuas entre 0 y el máximo de la posición, también discretizadas. |
| [posiciones.discretizar:37](../src/lp_model/posiciones.py#L37) | Selectores binarios sin nombre, uno por división del lote; no representan una decisión de abrir/cerrar separada. |
| [magnitudes:169](../src/lp_model/differences_solver.py#L169) | `PL[0],BN[0],EQ[0]`, y `PL/BN/EQ[(k,s)]`: continuas libres, ligadas por igualdades. |
| Estrategia | Una variable objetivo continua libre: `ObjetivoAcierto` o `Riesgo` según implementación. No hay variable de inventario independiente en la clase base: el remanente es una expresión. |

Para cada variable de cantidad q con cota U>0, el código toma m=round(U/h) y crea y_0,…,y_m:

\[
0\le q\le U,\quad y_j\in\{0,1\},\quad
q=h\sum_{j=0}^{m}j y_j,\quad \sum_{j=0}^{m}y_j=1.
\tag{Q}
\]

Para U=0.1 resulta q∈{0,.01,…,.10}. `round` es el de Python aplicado a float, no una política financiera aprobada. Para U no múltiplo del paso, la cota continua sigue vigente: no se redondea L_i a una cantidad admitida. Si U≤0 se lanza ValueError al construir el cierre. La ausencia de lote cero previo no se sanea automáticamente.

### 4.2 Nodos de cierre permitidos

- Apertura raíz: cierre en cualquier (j,s), j≥1; claves `('C0',j,s)` o `('V0',j,s)`.
- Apertura en (k,a), k<N: cierre en (j,s) con j>k; claves `('Cka',k,j,s)` / `('Vka',k,j,s)`.
- Posición pasada i: cierre en raíz `('past',i,0)` y en cualquier (j,s), `('past',i,j,s)`.
- No se crea cierre de una apertura nueva en su propio nodo. No se crean cierres de aperturas de hojas: esas aperturas son cero.

Cada cierre se liga a **un origen** y a su apertura original para calcular g_i(n). No hay neteo automático de compra con venta ni préstamo de lotes entre tickets. El índice interno i, no el ticket por sí solo, diferencia las posiciones pasadas; se pueden cargar dos entradas con el mismo ticket sin rechazo (§6 y D-09).

### 4.3 Balances, disponibilidad y terminal

Para cada ruta terminal λ, [balances:260](../src/lp_model/differences_solver.py#L260):

\[
x_i=\sum_{n\in\lambda\cap D_i}z_{i,n}
\quad(i\in I^+,\ r_i\in\lambda),
\tag{B+}
\]

\[
L_i=z_{i,0}+\sum_{n\in\lambda\setminus\{0\}}z_{i,n}
\quad(i\in I^-).
\tag{B-}
\]

D_i es el conjunto permitido de cierre posterior al origen r_i. B+ se aplica a raíz y a aperturas intermedias de acierto en la ruta. Los valores de x_i son distintos por posición y lado, no un total agregado de exposición.

Las aperturas terminales satisfacen

\[
C_{k,f}=V_{k,f}=0\ (k=1..N),\qquad C_{N,a}=V_{N,a}=0.
\tag{H}
\]

No hay restricción explícita por nodo «cierre ≤ inventario» en la base. Se deduce de B+/B-, no negatividad y existencia de extensión terminal: el cierre acumulado de un prefijo no puede superar x_i o L_i porque los restantes cierres de esa ruta son no negativos. Por tanto el inventario remanente es no negativo y termina en cero. Esta deducción requiere la topología válida N≥1 que construye el código.

No están implementadas restricciones de margen, capital disponible, exposición total combinada, exclusión de compra/venta simultáneas, volumen mínimo positivo distinto de h, ni penalización por modificar órdenes. No se añaden a la formulación por suposición.

### 4.4 Contabilidad de raíz

Sea z_{i,0} el cierre previo en raíz. Las igualdades de [179–199](../src/lp_model/differences_solver.py#L179) son:

\[
BN_0=\sum_{i\in I^-}g_i(0)z_{i,0},
\]
\[
PL_0=g_{C0}(0)C_0+g_{V0}(0)V_0+
\sum_{i\in I^-}g_i(0)(L_i-z_{i,0}),
\]
\[
EQ_0=B+BN_0+PL_0.
\tag{R0}
\]

Abrir genera PL negativo del spread. Cerrar posiciones anteriores al mismo precio traslada valor de PL a BN sin duplicarlo; EQ0 incluye el B histórico y el coste de nuevas aperturas. BN0 no es el saldo histórico B.

### 4.5 PL, BN y EQ por escenario

Para n=(k,s), defínase \bar\pi(n)=(0,\pi(k,s)). Sean A_n las posiciones previas o abiertas estrictamente antes de n en esa historia, y O_n las dos aperturas propias del nodo. Para una pasada se incluye el cierre raíz; para una nueva solo cierres posteriores al origen.

\[
r_{i,n}=x_i-\sum_{u\in\bar\pi(n)\cap D_i}z_{i,u},
\]
\[
PL_n=\sum_{i\in A_n}g_i(n)r_{i,n}
       +\sum_{i\in O_n}g_i(n)x_i,
\tag{PL}
\]
\[
BN_n=\sum_{i\in A_n}g_i(n)z_{i,n},
\tag{BN}
\]
\[
EQ_n=B+BN_0+\sum_{u\in\pi(k,s)}BN_u+PL_n.
\tag{EQ}
\]

Es la forma compacta de los grupos `pl_c0`, `pl_v0`, `pl_ka`, `pl_ks`, `pl_past` ([PL:202](../src/lp_model/differences_solver.py#L202)), [BN:243](../src/lp_model/differences_solver.py#L243) y [EQ:254](../src/lp_model/differences_solver.py#L254). La suma incluye el cierre del propio nodo; las nuevas aperturas de n afectan PL, no BN_n. Un cierre parcial ya realizado no vuelve a contribuir al PL de nodos posteriores.

En hoja, B+/B-/H implican PL=0. BN de una hoja es el incremento realizado allí, mientras que su EQ incluye todo lo realizado en el camino y B. Sumar magnitudes de ramas alternativas como si fueran ejecuciones duplicaría historias; los DTO contienen un plan contingente.

### 4.6 Resolución, extracción y ejecución

`_build_model(B, verbose)` crea backend y restricciones base; `aplicar` añade estrategia y devuelve `objetivo_var`; `lp.Solve()` resuelve; `_construir_resultado` extrae [425](../src/lp_model/differences_solver.py#L425). La base no tiene un objetivo predeterminado.

Estados aceptados: OPTIMAL=0 y FEASIBLE=1. Para INFEASIBLE=2, UNBOUNDED=3, ABNORMAL=4, MODEL_INVALID=5 o NOT_SOLVED=6, `solve` retorna None. Creación de backend fallida lanza RuntimeError. Las excepciones de estrategias no se capturan. No hay políticas explícitas de desempate, límite de tiempo, tolerancia ni gap configuradas por esta clase. FEASIBLE no prueba optimalidad.

`ProblemaSolver` conserva precio raíz, listas de precios/ambas trayectorias convertidas a tuplas y posiciones previas. No conserva B, estrategia ni estado. `ResultadoSolver` contiene objetivo, pl0/bn0/eq0, `magnitudes[(k,s)]` y posiciones/cierres. `riesgo` es alias del objetivo. Accesos `pl/bn/eq(k,s)` indexan el diccionario; `eq_on_close` devuelve None en la base (también si no existe el nodo). No se calcula una variable EQC en la clase base.

Las posiciones resultantes conservan lado, instante de apertura (-1 pasada, 0 raíz, futuro), escenario, apertura escalar y lotes; cada cierre lleva instante/escenario/precio/lotes. No llevan ticket. La extracción omite aperturas/cierres ≤1e-9, conserva lotes float y redondea magnitudes/objetivo a dos decimales. Estos redondeos son de presentación: no se aplican al LP. El DTO frozen tiene inmutabilidad superficial, pues `magnitudes` es un dict mutable. Los docstrings de objetivo ponderado y eq0 sin B no describen fielmente todos los cuerpos activos.

Solo el consumidor ejecuta sobre `Market`. El solver no genera ni transmite órdenes reales.

## 5. Estrategias, ecuaciones y modalidades

Inventario mediante búsqueda de subclases en `src`, `tests` y `experiments`: tres estrategias productivas, sin otras subclases productivas externas; un `MockStrategy` auxiliar de tests. No hay parámetros propios de constructor en las tres productivas: sus constantes están en `aplicar`. Todas reciben ambas trayectorias y la bandera H_p=bool(posiciones_pasadas), no B. La propiedad `escenario_trayectoria` es metadato: la base no la usa para transformar restricciones.

### 5.1 EstrategiaMaximizarAcierto

Código [differences_solver_estrategias.py:262](../src/lp_model/differences_solver_estrategias.py#L262), escenario declarado `f`.

**Implementado:** crea J∈ℝ (`ObjetivoAcierto`), añade

\[
EQ_{k+1,f}\ge EQ_{k,f},\quad EQ_{k+1,a}\ge EQ_{k,a}\quad(k=1..N-1),
\]
\[
J=\sum_{k=1}^{N}EQ_{k,a},\qquad \max J.
\tag{A}
\]

No usa Tᵃ, Tᶠ ni H_p. Con N=1 las dos familias de desigualdades están vacías. No impone crecimiento desde EQ0 ni piso sobre fallos. Las posiciones anteriores alteran balances/contabilidad de la base, pero no activan una rama específica de esta estrategia. B suma N·B al objetivo, sin cambiar sus desigualdades de diferencias ni las decisiones óptimas, si el resto de datos es fijo.

**Declarado, no implementado:** piso EQ_{k,f}≥trayectoria y, con previas, piso EQ0; suma ponderada con pesos N-k+1. Esas instrucciones están comentadas. No se usa esa intención como oráculo.

Ejemplos D01-A y D02-A contrastan ausencia/presencia de previas; D05-A distingue B sin inventario; D06-A y D04-A hacen activas las desigualdades de horizonte 2. Las trayectorias de entrada +999/-999 no impiden sus soluciones: no son pisos implementados.

### 5.2 EstrategiaCustom

Código [differences_solver_estrategias.py:115](../src/lp_model/differences_solver_estrategias.py#L115), escenario declarado `f`.

**Implementado:**

\[
EQ_{1,a}\ge EQ_0,
\]
\[
EQ_{k+1,a}-EQ_{k,a}\ge1\quad(k=1..N-1),
\]
\[
EQ_{k,a}\ge1,\quad EQ_{k,a}\ge EQ_{k,f}\quad(k=1..N),
\]
\[
EQ_{k+1,f}\ge EQ_{k,f}\quad(k=1..N-1),
\]
\[
J=\sum_{k=1}^{N}EQ_{k,f},\qquad \max J.
\tag{C}
\]

La variable se llama `ObjetivoAcierto` aunque representa agregado de fallo. Internamente reasigna `trayectoria_acierto=[1.0]*N`; no muta la lista del llamador. El piso de fallo recibido está comentado. `step=1.0` es constante efectiva; `Kf` y `step_f` se calculan pero no aportan restricciones activas. No usa H_p: la condición EQ1a≥EQ0 se aplica siempre, haya o no posiciones previas. No añade una condición análoga para EQ1f.

B no modifica las diferencias entre equities, pero sí la posición respecto al piso absoluto 1: puede convertir el plan sin operar en factible, como D05-C. Los ejemplos no se generalizan a variantes imaginadas de custom; se comprobó esta configuración real y la secuencia del test existente.

D01-C necesita .02 buy para alcanzar el piso con cuantización; D02-C tiene tres óptimos alternativos; D06-C muestra un cierre parcial que satisface exactamente un incremento unitario. D07-F es infactible. D10 recalcula la instancia real de cinco pasos.

### 5.3 EstrategiaMaximinFallo

Código [differences_solver_estrategias.py:349](../src/lp_model/differences_solver_estrategias.py#L349), escenario declarado `a`.

**Ejecución real:** para N≥1 falla en la primera restricción porque usa `trayectoria[k-1]`, nombre no definido en el ámbito. Los argumentos se llaman `trayectoria_acierto` y `trayectoria_fallo`. No se crea `Riesgo`, no se llega a `Solve` ni se produce objetivo. Reproducido sin/con previas usando la API pública sin modificar ni parchear la estrategia.

**Intención declarada y tramo posterior del cuerpo, inaccesibles en estas invocaciones:** suponiendo un piso t_k aún por vincular al argumento aprobado,

\[
EQ_{k,a}\ge t_k\quad(k=1..N),\quad
R\in\mathbb R,\quad EQ_{k,f}\ge R\quad(k=1..N),\quad \max R.
\tag{M-declarado}
\]

Con H_p=True aparece además EQ0≥R; con H_p=False no aparece. B distinto de cero **no** activa esa rama si no hay posiciones. El docstring describe protección maximin incluyendo raíz cuando hay previas, pero no ofrece una justificación de negocio adicional para esa asimetría. No se atribuye al código una fórmula ejecutable corregida.

Ejemplo analítico condicional M-flag: N=1, raíz bid/ask 1.25000/1.25012, acierto 1.25100/1.25112, fallo 1.25050/1.25062, BUY previa .02 a 1.24950, B=0, piso declarado 0. En unidades de .01, nuevas compras x y ventas y∈{0..10}, cierre previo raíz t∈{0,1,2}:

\[
EQ_0=1-.12(x+y),
\]
\[
EQ_a=.50t+1.50(2-t)+.88x-1.12y,
\]
\[
EQ_f=.50t+1.00(2-t)+.38x-.62y.
\]

Enumerar los 363 planes con EQa≥0 da max min(EQ0,EQf)=**1.00** cuando se incluye raíz; quitando únicamente esa condición, max EQf=**5.80** con x=10,y=0,t=0. La primera cota se alcanza sin nuevas aperturas cerrando la previa en raíz; la segunda mantiene la previa. Este cálculo ilustra el posible efecto de H_p sobre el problema **declarado**, no una comparación de modalidades realmente resueltas: no se ejecutó esa estrategia corregida ni se inyectó un nombre global para eludir el error.

Sin previas, N=1 simétrico de D01, piso declarado 0: EQa=.88x-1.12y y EQf=-1.12x+.88y; el maximin declarado tiene óptimo 0 con x=y=0. Con previas del conjunto D02 y B=.30, el problema declarado con raíz tiene óptimo 2.44 cerrando todas en raíz: EQ0≤2.44 por coste de aperturas, y ese valor es alcanzable. Son referencias analíticas condicionales; el resultado obtenido de la implementación sigue siendo **NameError**, sin status/cota/gap.

### 5.4 MockStrategy y derivados

[`MockStrategy`](../tests/differences_solver/full_solver_test.py#L20) declara escenario `a`, crea variable OBJ con dominio [0,0], fija `Minimize(OBJ)` y devuelve OBJ. Matemáticamente cualquier solución factible de la base obtiene 0, con o sin previas: en los datos D01 sirve el plan sin aperturas, con todas las magnitudes cero; con P2/B=.30 sirve cerrar ambas previas en raíz, BN0=2.14 y EQ=2.44 en todos los nodos, manteniendo OBJ=0. Su firma antigua `(lp, EQ, N, trayectoria, has_posiciones_pasadas)` no admite las dos trayectorias actuales; es auxiliar no utilizado por el test activo. La invocación pública de la clase base con esta estrategia se comprobó en ambas modalidades: **TypeError**, keyword `trayectoria_acierto` inesperada, sin status ni solución del backend. No se adaptó ni se presentó como estrategia productiva validada.

[`FullDifferencesSolver.solve(trayectoria, ...)`](../src/lp_model/full_differences_solver.py#L25) repite construcción y añade EQC en acierto excluyendo nuevas aperturas del nodo. No usa el constructor común actual; llama a `aplicar(... trayectoria=...)` y construye ProblemaSolver con un campo antiguo. El test activo reproduce TypeError con MaximizarAcierto antes de resolver; la validación de EQC queda bloqueada. [`MultiDifferencesSolver.solve(trayectoria, ..., estrategias=None, selector='pick_best_sum', ...)`](../src/lp_model/multi_differences_solver.py#L15) pretende reutilizar contextos, pero pasa `trayectoria` a `_build_model`, usa firma/DTO antiguos y referencia `pywraplp` sin importarlo. `selector` no cambia la selección implementada. Estos últimos son hallazgos estáticos, sin auditoría matemática exhaustiva del derivado. Su reparación/validación merece un plan propio.

## 6. Invocaciones, adaptador y ciclo de vida

### 6.1 Sin operaciones abiertas anteriores

Ejemplo correcto de API actual, con MaximizarAcierto (no sustituye la estrategia por otra durante una resolución):

```python
from decimal import Decimal as D
from common.price import Price
from lp_model import DifferencesSolver, EstrategiaMaximizarAcierto

def precio(bid):
    b = D(bid)
    return Price(b, b + D('0.00012'))

solver = DifferencesSolver(D('0.00012'), EstrategiaMaximizarAcierto())
solver.set_precio_inicial(precio('1.25000'))
solver.set_precios([precio('1.25100')], [precio('1.24900')])
# Lista de previas vacía; no hace falta add_posiciones_pasadas([]).
par = solver.solve([0.0], [0.0], bn_acumulado=0.0)
if par is None:
    raise RuntimeError('No se devolvió una solución; revisar estado del backend')
problema, resultado = par
```

Sin previas, BN0=0 y PL0 solo contiene coste de aperturas nuevas. Si existe B previo realizado, debe pasarse aunque no haya posiciones abiertas: D05 usa B=3.0. «Sin operaciones anteriores» en la API significa sin posiciones pendientes cargadas, no historial económico necesariamente vacío. No hay parámetro `market` en DifferencesSolver.

### 6.2 Con operaciones anteriores y cierres parciales históricos

[`AdaptadorLP.traducir`](../src/mcpa/adaptador_lp.py#L23) ordena `market.positions_open` por ticket. Para Buy crea CompraPasada con `open_ask=pos.open`; para las otras posiciones crea VentaPasada con `open_bid=pos.open`. Copia **float(pos.lots_open)**, no `pos.lots` original. No transporta cierres históricos: ya redujeron lots_open y su BN está en `market.bn_acumulado`. No verifica explícitamente que todo no Buy sea Sell.

Recorrido correcto a partir de un `market` simulado y entradas preparadas:

```python
from mcpa.adaptador_lp import AdaptadorLP

pares = AdaptadorLP.traducir(market.positions_open)
tickets = [ticket for ticket, _ in pares]  # conservar para ejecución posterior
solver = DifferencesSolver(D('0.00012'), EstrategiaMaximizarAcierto())
solver.set_precio_inicial(precio_actual)
solver.set_precios(precios_acierto, precios_fallo)
solver.add_posiciones_pasadas([pos for _, pos in pares])
par = solver.solve(trayectoria_acierto, trayectoria_fallo,
                   bn_acumulado=float(market.bn_acumulado))
```

En D03 se abrió BUY original .03 a ask 1.24950; se cerró .01 a bid 1.24980, realizando .30. Quedan .02 a la apertura original. SELL .03 a bid 1.25050 sigue íntegra. A precio raíz, PL=1.00+1.14=2.14 y EQ=.30+2.14=2.44. El adaptador devuelve tickets 1 y 2, lotes .02/.03 y aperturas 1.24950/1.25050. Resolver obtiene 13.24 (A); el estado del Market usado para preparar datos permanece igual. Esta comprobación se hizo en memoria, sin broker ni archivos de datos.

No se suman otra vez los .30 del cierre histórico: ya están en B. No se permite cerrar los .03 originales de la compra, pues solo .02 entran en L_i. Las pruebas D02 auditan las restricciones por entrada y los distintos cierres en rutas alternativas.

### 6.3 Identidad, ejecución y llamadas sucesivas

`add_posiciones_pasadas` extiende y no elimina duplicados, incluso si comparten ticket/objeto. Una segunda llamada a `solve` conserva los mismos inputs y construye un LP nuevo; no descuenta de la lista los cierres que haya propuesto. D09 obtiene 11.80 dos veces con una BUY .02; cargarla otra vez produce dos entradas y objetivo 14.80. Un solver nuevo sin previas obtiene 8.80. Son los efectos reales del contrato, no una mutación espontánea al resolver.

Los consumidores crean solver nuevo por optimización: [ControladorMPC](../src/mcpa/controlador.py#L229) prepara precios, trayectorias, posiciones y B, luego `_aplicar_decisiones_k0` ([301](../src/mcpa/controlador.py#L301)) abre/cierra solo raíz. Las previas del DTO se reconocen por `instante_apertura=-1` y orden, asociándolas con tickets guardados; nuevas aperturas reciben tickets de Market. Los lotes float se convierten con `Decimal(str(round(lotes,10)))`.

[`ControladorAciertoFallo`](../src/mcpa/controlador_acierto_fallo.py#L170) guarda un plan con índices→tickets pasados/nuevos. `_aplicar_nodo_plan` ([287](../src/mcpa/controlador_acierto_fallo.py#L287)) abre en el nodo aplicable, registra nuevos tickets y aplica sus cierres. Los nodos futuros solo se ejecutan según la historia seleccionada por el consumidor. El DTO no expresa órdenes diferidas autónomas ni ejecución garantizada de todas las ramas. Las pruebas de esta Fase A no ejecutaron el lazo completo de control/backtest.

Para evitar duplicación económica en reoptimización, la fuente de verdad debe seguir siendo el estado actual de Market, no el plan anterior sin ejecutar. La pérdida de ticket en DTO y el mapeo por orden requieren revisión si se incorporaran entradas no válidas o repetidas; no se alteraron.

## 7. Ejemplos resueltos y contraste independiente

### 7.1 Método, datos comunes y tolerancias

Se ejecutaron cálculos en scripts temporales fuera del repositorio. El oráculo **no llama a OR-Tools ni al constructor del modelo**: enumera calendarios de cada lado, calcula beneficios con puntos enteros y suma compras/ventas, descartando los planes que incumplen las desigualdades de la estrategia. Los balances terminales eliminan variables de cierre determinadas de forma única; no se restringe arbitrariamente el dominio.

Para N=1, se enumeran x,y=0..10 unidades de nuevas aperturas. Cada previa de u unidades permite t0=0..u cierres en raíz; los cierres de ambas hojas son exactamente u-t0. Las nuevas aperturas cierran enteras en cada hoja; aperturas de hojas son cero. Hay 121 calendarios sin previas y 121·3·4=1452 en D02.

Para N=2, por lado nuevo se enumeran x=0..10 (raíz), c=0..x (cierre en 1a), y=0..10 (apertura 1a). Cierran x en 1f, x-c en 2a/2f, e y en 2a/2f. Son 11·Σ(x+1)=726 calendarios por lado: **527076** combinaciones sin previas. Cada previa de u unidades tiene (u+1)(u+2)/2 calendarios (t0 y cierre posterior c1a). Con una BUY .01 y SELL .01 hay **4743684** planes. Se cuentan todas las factibles y los óptimos, incluyendo calendarios distintos con la misma función objetivo. Cada selector booleano de Q queda determinado por su cantidad; no se pierde un grado de libertad de decisión.

Precios comunes (ask=bid+.00012): raíz 1.25000; N=1: acierto 1.25100, fallo 1.24900. Para N=2 se añaden acierto 1.25200 y fallo 1.25000. Constructor nominal `spread=.00012, lots_max=.1, pip_size=.00001, solver_name='SCIP'`. A significa MaximizarAcierto; C significa Custom. En las diez resoluciones se pasaron Tᵃ=[999]*N y Tᶠ=[-999]*N: ninguna se usa como piso de entrada por estos cuerpos activos.

El cómputo independiente usa enteros en centésimas de la magnitud del modelo para estos datos exactos; «centésima» no significa céntimo monetario. El auditor de soluciones reconstruye inventario y realizado mediante eventos sobre cada ruta **desde las decisiones recuperadas**, comprueba límites/rejilla, disponibilidad, cierre terminal, cada PL/BN/EQ y cada desigualdad A/C. No usa las igualdades de OR-Tools como oráculo. Se compara a tolerancia absoluta 1e-6 en magnitudes y unidades de .01 para cantidades. Se escogió porque excede ampliamente el residuo binario observado y es mucho menor que las diferencias relevantes de estas instancias; no es una tolerancia económica global aprobada. Para DTO redondeado corresponde tolerancia hasta .005 más residuo al compararlo con valor sin redondear.

En los diez casos el máximo error absoluto del auditor fue **7.91e-13** y no detectó incumplimientos. Se consultó el contexto construido para registrar status y BestBound; aparte se invocó `solve` público, cuyo objetivo redondeado coincidió con el esperado. No se parchearon estrategias para observar esos datos.

### 7.2 Resultados de enumeración exhaustiva

Previas P2: BUY .02 a 1.24950, SELL .03 a 1.25050; B=.30. Previas P1: BUY .01 y SELL .01 con las mismas aperturas; B=.30.

| Caso / escenario SPEC | N / previas / B | Estrategia | Planes / factibles / óptimos | Objetivo independiente | OR-Tools / DTO |
|---|---|---|---|---:|---:|
| D01-A / D-01 | 1 / ninguna / 0 | A | 121 / 121 / 1 | 8.80 | 8.80 |
| D01-C / D-01 | 1 / ninguna / 0 | C | 121 / 39 / 1 | -2.24 | -2.24 |
| D02-A / D-02,03 | 1 / P2 / .30 | A | 1452 / 1452 / 1 | 13.24 | 13.24 |
| D02-C / D-02,03,08 | 1 / P2 / .30 | C | 1452 / 682 / 3 | 2.44 | 2.44 |
| D05-A / D-05 | 1 / ninguna / 3 | A | 121 / 121 / 1 | 11.80 | 11.80 |
| D05-C / D-05 | 1 / ninguna / 3 | C | 121 / 64 / 1 | 3.00 | 3.00 |
| D04-A / D-04,06 | 2 / P1 / .30 | A | 4743684 / 783842 / 1 | 39.80 | 39.80 |
| D04-C / D-04,06 | 2 / P1 / .30 | C | 4743684 / 562811 / 1 | 1.36 | 1.36 |
| D06-A / D-06 | 2 / ninguna / 0 | A | 527076 / 86235 / 1 | 33.68 | 33.68 |
| D06-C / D-06 | 2 / ninguna / 0 | C | 527076 / 50029 / 1 | -1.48 | -1.48 |

En **cada fila** status=0 OPTIMAL, BestBound=objetivo dentro de 2e-14; gap relativo computado `abs(valor-cota)/max(1,abs(valor))=0`. Las diferencias valor esperado/valor LP no superaron 2e-14; el DTO dio los valores de la tabla. Veredicto: coincidencia de factibilidad y óptimo en estas instancias. Los calendarios son planes condicionados por ruta, no operaciones simultáneas.

### 7.3 Desarrollo N=1 sin previas y BN no cero

Con x,y unidades de .01, sin previas:

\[
EQ_0=B-.12(x+y),\quad EQ_a=B+.88x-1.12y,\quad EQ_f=B-1.12x+.88y.
\]

A maximiza EQa: x=10,y=0; con B=0, EQ0=-1.20, EQa=8.80, EQf=-11.20. No hay piso real sobre fallos, pese al docstring. PL de hojas=0 y BN de hojas=8.80/-11.20.

C exige EQa≥1, EQa≥EQ0 y EQa≥EQf. Para B=0 y y=0 se requiere x≥ceil(1/.88)=2; el óptimo es x=2,y=0, objetivo EQf=-2.24. EQa=1.76, EQ0=-.24. El piso no es igualdad por cuantización; no se permite x=1/.88 como lote continuo. La enumeración también descarta las demás combinaciones x,y.

Con B=3, A mantiene decisiones y objetivo sube a 11.80. C prefiere x=y=0: EQ0=EQa=EQf=3, objetivo 3; la protección absoluta 1 ya está cubierta. La bandera de posiciones sigue siendo False en ambos casos.

### 7.4 Desarrollo N=1 con BUY/SELL previas

Datos P2/B=.30. En A, óptimo: BUY nueva .10 en raíz; SELL pasada .03 cerrada en raíz; BUY pasada .02 mantenida hasta cada hoja. BN0=1.14; PL0=1.00-1.20=-.20; EQ0=.30+1.14-.20=1.24.

En acierto: BN1a=8.80+3.00=11.80, PL1a=0 y EQ1a=.30+1.14+11.80=13.24. En fallo: BN1f=-11.20-1.00=-12.20 y EQ1f=-10.76. Los saldos de cierre de cada ticket son .02 y .03 en **cada** ruta; no se suman los dos cierres alternativos de hoja.

En C, una solución óptima cierra ambas previas en raíz sin nuevas aperturas: BN0=2.14, PL0=0 y todos los EQ=2.44. Hay **tres** calendarios óptimos: mantener simultáneamente una cantidad igual de BUY y SELL previas (.00, .01 o .02) produce exposición direccional neta cero y conserva ese valor. Las posiciones ya estaban abiertas: no se paga de nuevo spread de apertura. OR-Tools eligió cerrar todas en raíz. No se exige ese vector concreto como única respuesta válida.

### 7.5 N=2: magnitudes y restricciones activas

Valores independientes auditados; los pares de cada celda son **PL / BN / EQ**, en ese orden. B no se incluye en BN0 ni en BN de las hojas.

| Nodo | D06-A sin previas | D06-C sin previas | D04-A con P1 | D04-C con P1 |
|---|---|---|---|---|
| 0 | -1.20 / 0 / -1.20 | -.24 / 0 / -.24 | -.70 / .38 / -.02 | .50 / .38 / 1.18 |
| 1a | 7.84 / 0 / 7.84 | .88 / .88 / 1.76 | 9.22 / 0 / 9.90 | 1.50 / 0 / 2.18 |
| 1f | 0 / -11.20 / -11.20 | 0 / -2.24 / -2.24 | 0 / -11.70 / -11.02 | 0 / -.50 / .18 |
| 2a | 0 / 25.84 / 25.84 | 0 / 1.88 / 2.76 | 0 / 29.22 / 29.90 | 0 / 2.50 / 3.18 |
| 2f | 0 / -10.16 / -10.16 | 0 / -.12 / .76 | 0 / -10.78 / -10.10 | 0 / .50 / 1.18 |

D06-A abre BUY .10 en raíz y .08 en 1a, manteniendo la primera hasta las hojas de nivel 2. La condición de no decrecimiento en fallos limita una apertura adicional .09: daría EQ2f=-11.28 < EQ1f=-11.20; .08 sí es factible. Objetivo=7.84+25.84=33.68. Las desigualdades no son igualdades en el óptimo por el paso discreto.

D06-C abre BUY .02 en raíz, cierra .01 en 1a y la restante .01 en cada hoja de nivel 2; en 1f cierra .02. No abre más. EQ2a-EQ1a=1 exactamente, por lo que la restricción de crecimiento está activa. Objetivo=-2.24+.76=-1.48.

D04-A cierra SELL previa .01 en raíz, mantiene BUY previa y abre BUY .10 raíz + .09 en 1a; .10 adicional en 1a violaría monotonía de fallo. D04-C cierra SELL previa en raíz y conserva BUY previa .01 hasta hojas, sin aperturas nuevas: EQ1a-EQ0=1 y EQ2a-EQ1a=1, ambas activas. El mismo B=.30 y el inventario previo permiten un plan distinto del caso sin previas; no se cambió la estrategia.

### 7.6 D-07: infactibilidad y entradas inválidas

| Caso ejecutado | Referencia independiente / esperado | Resultado observado |
|---|---|---|
| D07-F: N=1, C, raíz/hojas bid 1.25000, spread .00012, sin previas, B=0 | EQa=-.12(x+y)≤0, incompatible con EQa≥1: infactible. | Status **2 INFEASIBLE**, `solve` público None. Sin objetivo/cota/gap utilizable. |
| D07-Q: N=1, A, BUY pasada .015, apertura 1.24950 | Suma de cierres en h·ℤ no puede igualar .015 en B-: infactible. No redondear la posición para forzar factibilidad. | Status **2**, `solve` None. |
| Precios de longitudes distintas | Validador explícito. | ValueError en `set_precios`. |
| Previa de tipo object | Solo se admiten CompraPasada/VentaPasada. | TypeError en `add_posiciones_pasadas`. |
| Previa de lote cero | Discretizador exige máximo positivo. | ValueError al construir modelo. |
| Precio raíz no establecido | No hay validación anticipada dedicada. | AttributeError: None no tiene ask. |
| N=0, listas vacías | No hay contrato de horizonte cero implementado. | KeyError `('C0',0,'a')` antes de resolver. |

No se generó un estado UNBOUNDED/FEASIBLE/ABNORMAL artificial para reclamar cobertura. Están descritos por la rama de código, no validados por un caso de backend en esta auditoría.

### 7.7 D-08 y D-09: alternativas, parámetros y persistencia

D08-Z: N=1, A, raíz y hojas bid=ask=1.25, sin previas y B=0. Todos los coeficientes son cero: las 121 parejas de aperturas raíz tienen objetivo 0 y cierres forzados; OR-Tools devuelve OPTIMAL, valor/cota=0. Las distintas operaciones no invalidan la solución si se conservan cantidades y balances.

D08-P: mismo precio de D01-A, pero constructor `spread=.99, lots_max=.02, pip_size=.0001`. Cálculo con parámetros **efectivos** da 8.80; si el máximo .02 se propagara, el resultado sería distinto (1.76 con el punto interno). Se observó cota de C0=.10 y `_point=1e-5`, objetivo/cota=8.80: los tres parámetros almacenados no cambian estos coeficientes/cotas. Es una discrepancia de API, no un nuevo contrato aprobado.

D09: A, N=1, B=0, BUY previa ticket 7, .02 a 1.24950. Óptimo independiente=8.80+3.00=11.80; llamadas repetidas sin nueva carga dan 11.80 y una sola previa. Cargar el mismo objeto otra vez da dos entradas y óptimo=8.80+6.00=14.80. Solver nuevo sin previas: 8.80. Todas las resoluciones observadas tuvieron status 0 y cota=objetivo. B y el mercado externo no se actualizan por ejecutar `solve`.

### 7.8 D-10: ejemplo del test existente de cinco pasos

`solver_test.py` usa Custom, N=5, movimientos `[1,0,1,0,1]`, raíz 1.25000/1.25012, salto .00100, B=0 y ninguna previa; ambas trayectorias recibidas son cero. Bid de aciertos: `[1.251,1.250,1.251,1.250,1.251]`; bid de fallos: `[1.249,1.252,1.249,1.252,1.249]`; asks añaden .00012.

Se resolvió con contexto para extraer status: **OPTIMAL=0**, objetivo=44.12000000000002, cota igual, gap calculado cero. El auditor por eventos recalculó todas las magnitudes; residuo máximo 1.78e-14. No se enumeró íntegramente el N=5: la optimalidad global es la reportada por SCIP, **no** una certificación independiente. El contraste global independiente se limita a las instancias reducidas exhaustivas de N≤2.

Una solución observada: BUY .10 raíz; cerrar toda en 1a/1f; abrir SELL .10 en 1a y cerrar toda en 2a/2f; abrir BUY .10 en 2a y cerrar .09 en 3a o .10 en 3f; el resto .01 se cierra en 4f, 5a o 5f según ruta. SELL .02 en 3a se cierra en 4a/4f. Las aperturas no mencionadas son cero.

| Nodo | PL independiente | BN del nodo | EQ independiente = observado |
|---|---:|---:|---:|
| 0 | -1.20 | 0 | -1.20 |
| 1a | -1.20 | 8.80 | 7.60 |
| 1f | 0 | -11.20 | -11.20 |
| 2a | -1.20 | 8.80 | 16.40 |
| 2f | 0 | -11.20 | -2.40 |
| 3a | .64 | 7.92 | 26.16 |
| 3f | 0 | -11.20 | 6.40 |
| 4a | -.12 | 1.76 | 27.16 |
| 4f | 0 | -.36 | 25.16 |
| 5a | 0 | .88 | 28.16 |
| 5f | 0 | -1.12 | 26.16 |

El objetivo independiente **de esta decisión recuperada** es -11.20-2.40+6.40+25.16+26.16=44.12. Los incrementos de acierto en los últimos dos niveles son exactamente 1. No hubo exceso de disponibilidad ni inventario terminal, y no se sumó realizado de rutas incompatibles.

### 7.9 Núcleo reproducible del enumerador independiente

Este bloque reproduce los conteos/óptimos de §7.2 sin importar fuentes del proyecto ni OR-Tools. Usa NumPy ya presente en env311 para procesar vectores enteros; no instala ni modifica nada. Ejecutar mediante stdin con `python -B -`, desde cualquier directorio, sin persistir nuevos tests. Las cantidades de `previas` son unidades de .01; aperturas/precios son puntos enteros de cotización. Las columnas son EQ0, EQ1a, EQ1f, EQ2a, EQ2f (solo las tres primeras para N=1), todas en centésimas de magnitud.

```python
import numpy as np

def coef(lado, apertura, bid):
    return bid-apertura if lado == 'C' else apertura-bid-12

def calendarios(N, lado, previas):
    filas = []
    apertura0 = 125012 if lado == 'C' else 125000
    apertura1 = 125112 if lado == 'C' else 125100
    for x in range(11):
        for c in (range(x+1) if N == 2 else (0,)):
            for y in (range(11) if N == 2 else (0,)):
                e = [coef(lado, apertura0, b)*x
                     for b in (125000, 125100, 124900)]
                if N == 2:
                    e[1] += coef(lado, apertura1, 125100)*y
                    e += [coef(lado, apertura0, 125100)*c
                          + coef(lado, apertura0, b)*(x-c)
                          + coef(lado, apertura1, b)*y
                          for b in (125200, 125000)]
                filas.append(e)
    a = np.array(filas, dtype=np.int64)
    for s, apertura, u in previas:
        if s != lado:
            continue
        filas = []
        for t in range(u+1):
            for c in (range(u-t+1) if N == 2 else (0,)):
                e = [coef(lado, apertura, 125000)*u]
                e += [coef(lado, apertura, 125000)*t
                      + coef(lado, apertura, b)*(u-t)
                      for b in (125100, 124900)]
                if N == 2:
                    e += [coef(lado, apertura, 125000)*t
                          + coef(lado, apertura, 125100)*c
                          + coef(lado, apertura, b)*(u-t-c)
                          for b in (125200, 125000)]
                filas.append(e)
        a = (a[:, None, :] + np.array(filas)[None, :, :]).reshape(-1, len(e))
    return a

def enumerar(N, previas, B, estrategia):
    compras = calendarios(N, 'C', previas)
    ventas = calendarios(N, 'V', previas)
    mejor, factibles, optimos = None, 0, 0
    for compra in compras:
        e = ventas + compra + round(100*B)
        ok = np.ones(len(ventas), dtype=bool)
        if N == 2:
            ok &= (e[:, 3] >= e[:, 1]) & (e[:, 4] >= e[:, 2])
        if estrategia == 'C':
            ok &= (e[:, 1] >= e[:, 0]) & (e[:, 1] >= 100)
            ok &= e[:, 1] >= e[:, 2]
            if N == 2:
                ok &= (e[:, 3] >= e[:, 1]+100) & (e[:, 3] >= 100)
                ok &= e[:, 3] >= e[:, 4]
        j = 1 if estrategia == 'A' else 2
        valor = e[:, j] + (e[:, j+2] if N == 2 else 0)
        factibles += int(ok.sum())
        if ok.any():
            v = int(valor[ok].max())
            n = int(((valor == v) & ok).sum())
            if mejor is None or v > mejor:
                mejor, optimos = v, n
            elif v == mejor:
                optimos += n
    return (len(compras)*len(ventas), factibles, optimos,
            None if mejor is None else mejor/100)

P2 = [('C', 124950, 2), ('V', 125050, 3)]
P1 = [('C', 124950, 1), ('V', 125050, 1)]
for etiqueta, N, previas, B in [
    ('D01', 1, [], 0), ('D02', 1, P2, .30), ('D05', 1, [], 3),
    ('D04', 2, P1, .30), ('D06', 2, [], 0),
]:
    for estrategia in ('A', 'C'):
        print(etiqueta, estrategia, enumerar(N, previas, B, estrategia))
```

Para contrastar el backend sin alterar la API pública, el script temporal ejecutó la secuencia real `_build_model(B,False) → estrategia.aplicar(...) → ctx.lp.Solve()` y consultó `ctx.lp.Objective().Value()/BestBound()`. La validación independiente de PL/BN/EQ partió exclusivamente de cantidades recuperadas en `C0/V0/C/V/cC/cV` y de los precios de entrada: inventario inicial, cierres de cada evento, aperturas, marcado de inventario restante y realizado acumulado. Después se llamó por separado a `solve` público con los mismos datos, verificando el objetivo presentado. No se usó `_build_model` para enumerar o calcular expectativas.

## 8. Tests, matriz de cobertura y evidencia de ejecución

### 8.1 Suites existentes

Se conservan los dos archivos actuales de `tests/differences_solver`; no se movieron ni duplicaron. Son `unittest`, sin skips/decoradores ni métodos de test deshabilitados encontrados en esas fuentes.

| Test activo / ubicación | Qué comprueba / resultado actual |
|---|---|
| [solver_test.py:93](../tests/differences_solver/solver_test.py#L93) `TestDifferencesSolver.test_sube_baja_sube_baja_sube` | Custom, cinco pasos, B=0, sin previas; solo aserción `resultado is not None`, más dibujo. **Pasa**. Helpers `calcular_precios_acierto_fallo` y `solve_a_secuencia`. D10 amplía en memoria su evidencia contable; no cambia el test. |
| [full_solver_test.py:37](../tests/differences_solver/full_solver_test.py#L37) `TestFullDifferencesSolverBasic.test_solve_returns_result_and_eq_close_present` | Full con MaximizarAcierto, N=1, sin previas/B=0. **Error TypeError** en `Full.solve:252`, keyword `trayectoria` inesperada para `aplicar`. No alcanza validación de eq_close/tipos. Helpers `setUp`, MockStrategy no usada. |

El segundo caso utiliza namedtuple Price con floats y raíz bid/ask 1.24000/1.24812 (spread de raíz .00812), distintos de sus cotizaciones futuras. Se registra tal cual; no se corrigen ni normalizan esos datos. No hay solución numérica obtenida que recalcular, porque la firma incompatible detiene la ejecución antes de `Solve`.

Comando seguro ejecutado desde raíz:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH="$PWD/src"
$env:MPLBACKEND='Agg'
$env:MPLCONFIGDIR="$env:TEMP/modelo-control-mpl"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p '*test.py' -v
```

Resultado: **2 tests en .340 s; 1 pasa, 1 error; exit code del runner 1**. Se emitió un aviso `FigureCanvasAgg is non-interactive` porque el test base pide mostrar figura; no abrió ventana ni guardó imagen. No se instalaron dependencias. El patrón predeterminado `test*.py` no coincide con estos nombres; la selección por carpeta y patrón `*test.py` es necesaria para esta ejecución. El parche `sys.path` de Full apunta a `tests` tras reorganización, por lo que se usó PYTHONPATH explícito, sin editar ese parche.

Tests indirectos localizados: [backtest_trip/backtest_test.py](../tests/backtest_trip/backtest_test.py) y [backtest_trip/test_controlador_acierto_fallo.py](../tests/backtest_trip/test_controlador_acierto_fallo.py). No se ejecutaron aquí ni se atribuyen resultados previos a esta ejecución.

### 8.2 Estrategia × modalidad

| Estrategia / modalidad | Tests activos existentes | Cálculos ejecutados / resultado | Cobertura y carencias |
|---|---|---|---|
| A / sin previas | Solo test Full, error de firma | D01-A, D05-A, D06-A; coinciden óptimos. D08-Z/P, D07-Q/entradas, D09 complementarios. | Base N=1/2 y BN no cero cubiertos en memoria; falta regresión automatizada propia de A. |
| A / con previas | Ninguno directo | D02-A/D03 y D04-A; coincide óptimo, contabilidad auditada. | Falta suite por ticket/parcial histórico y repetición. |
| C / sin previas | Test de cinco pasos pasa | D01-C,D05-C,D06-C coinciden; D07-F infactible; D10 contabilidad coincide. | Óptimo independiente N≤2; N=5 no enumerado globalmente. |
| C / con previas | Ninguno directo | D02-C,D04-C coinciden; alternativas identificadas. | Falta automatización y más horizontes/datos. |
| M / sin previas | Ninguno directo | D01-M: NameError. Referencia declarada 0, sin resultado LP. | Bloqueado; no fingir piso/argumento corregidos. |
| M / con previas | Ninguno directo | D02-M: NameError. Referencia declarada 2.44 y ejemplo M-flag. | Rama EQ0≥R inaccesible; falta aprobación contractual y corrección separada. |
| Mock / ambas | Auxiliar no utilizada por los tests | J=0 por dominio, referencias analíticas; invocaciones públicas reproducen TypeError en ambas modalidades. | Firma incompatible; no se adapta en Fase A. |

Mapa de escenarios: D-01→D01-A/C/M; D-02→D02-A/C/M; D-03→adaptador y mismas entradas D02; D-04→D04-A/C; D-05→D05-A/C; D-06→D06/D04 y pisos/monotonía; D-07→D07-F/Q e inválidos; D-08→D02-C, D08-Z/P y rejilla de todos los casos; D-09→repetición/carga duplicada; D-10→test existente N=5. No se marca ninguna modalidad de Maximin como «no aplicable»: está bloqueada por defecto real.

## 9. Discrepancias, propuestas y decisiones pendientes

### 9.1 Hallazgos

| ID | Hallazgo y evidencia | Consecuencia / decisión pendiente |
|---|---|---|
| DIFF-H01 | Maximin usa nombre `trayectoria` inexistente; NameError reproducido con/sin previas. | Elegir argumento/piso aprobado y autorizar corrección fuente aparte. Sus ejemplos LP permanecen bloqueados. |
| DIFF-H02 | MaximizarAcierto no implementa pisos recibidos ni ponderación declarada; Custom usa piso 1 fijo y agregado de fallo. Las entradas ±999 no actúan como pisos. | El propietario debe decidir el contrato; no corregir expectativas para ajustarlas al nombre/docstring. |
| DIFF-H03 | Máximo, punto y spread del constructor no gobiernan las cantidades/coeficientes base; D08-P lo reproduce. | Confirmar configurabilidad o constantes aprobadas. No tocar escalas automáticamente. |
| DIFF-H04 | Full y Multi mantienen firmas/DTO antiguos; Full falla en suite. | Plan independiente de compatibilidad; no afirmar cobertura de EQC o multiobjetivo. |
| DIFF-H05 | API permite cargar duplicados por ticket, D09; solver no actualiza posiciones tras plan. | Documentar uso con solver fresco; decidir si validación de duplicados debe formar parte de un contrato futuro. |
| DIFF-H06 | B, tickets y status faltan en DTO de entrada/salida; FEASIBLE se acepta sin conservar distinción. | Definir trazabilidad/errores para una futura autorización; evitar inferir óptimo por resultado no nulo. |
| DIFF-H07 | Prueba base solo comprueba no None; prueba de Full ni siquiera llega a aserciones; faltan todas las modalidades previas directas. | Autorizar tests adicionales específicos, sin cambiar aserciones existentes. |
| DIFF-H08 | Interfaz SolverEstrategia dice que controlador valida compatibilidad de escenario; ControladorMPC declara y efectivamente deja esa responsabilidad al llamador. | Aclaración documental/contrato posterior. No se asumió validación inexistente. |

Riesgos pendientes: interpretación económica de pisos y objetivos, entradas inválidas/finitud no exhaustivamente ensayadas, cobertura de estados no óptimos, horizontes superiores y extracción de tickets por orden. La prueba contable de eventos no demuestra causalidad del lazo completo, estabilidad formal ni rentabilidad.

### 9.2 Nuevos tests propuestos — requieren autorización de Fase B

No se crearon archivos nuevos de tests. La siguiente propuesta usa ubicaciones nuevas dentro de la carpeta existente, sin renombrar ni activar métodos actuales. Tolerancia propuesta para estas instancias: 1e-6 sobre valores LP y exactitud de rejilla por unidad de .01; DTO como en §7.1.

| Archivo propuesto / casos | Entradas y cálculo independiente | Aserciones y aceptación |
|---|---|---|
| `tests/differences_solver/test_modelo_base.py`: D01-A/C | Datos D01, N=1; óptimos 8.80 y -2.24; 121 planes. | Objetivo, EQ0/hojas, PL terminal cero, cantidades .10/.02; contrastar contra oráculo sin exigir vector ante empate. |
| Mismo archivo: D06-A/C | N=2 sin previas; tabla §7.5, óptimos 33.68/-1.48. | Recalcular todos los PL/BN/EQ desde decisiones, disponibilidad y balances por ruta; comprobar monotonía e incremento activo de C. |
| `tests/differences_solver/test_posiciones_previas.py`: D02/D03/D04 | BUY .03 con cierre histórico .01 a 1.24980, SELL .03 a 1.25050; B=.30; y variante P1 N=2. | Adaptador usa .02, precios originales, BN histórico .30 una sola vez; óptimos 13.24/2.44 y 39.80/1.36, por-ticket/camino, Market sin mutación por solve. |
| Mismo archivo: D05/D09 | Sin previas B=3; repetición y carga doble de ticket 7. | Objetivos 11.80/3.00; repetición 11.80 sin incremento y carga explícita doble 14.80 según contrato actual, nunca simular ejecución al resolver. |
| `tests/differences_solver/test_estrategias.py`: A/C reales | Trayectorias 0 frente a ±999 con mismos datos; C piso 1/cambios de B. | Verificar formulación activa, no la comentada. Señalar expresamente carácter provisional hasta decidir DIFF-H02. |
| Mismo archivo: M sin/con previas | Datos D01/D02 y M-flag. | Antes de corregir: reproducción explícita de NameError como incidencia. Después de autorización fuente y decisión sobre piso: sustituir por casos de valor/feasibilidad aprobados; no asumir que crear tests autoriza arreglar estrategia. |
| `tests/differences_solver/test_dominios_y_errores.py`: D07 | Flat C y previa .015; longitudes, tipo, cero, raíz ausente, N=0. | Infactibles deben producir None y diagnóstico 2 si se expone el contexto; registrar excepciones actuales. Decidir qué excepciones serán contrato antes de congelarlas como API. |
| Mismo archivo: D08-Z/P | Cero spread/precios iguales; parámetros no propagados del caso P. | Aceptar cualquier óptimo entre 121; inspeccionar rejilla, cota real .10 y escala 1e-5. Tests de caracterización del defecto, sin legitimarlo como diseño final. |
| `tests/differences_solver/test_resultados.py` | Datos de tablas anteriores y caso con redondeo no trivial que se apruebe. | DTO redondeado, cierres alternativos por nodo y eq_on_close=None en base; no exigir tickets inexistentes. |

No se propone resolver el test Full modificando su aserción ni intercambiando estrategia. Su reparación exige autorización de compatibilidad de fuente/contrato; una spec acotada para Full/Multi evitaría extender automáticamente la certificación de la base.

## 10. Trazabilidad, entorno y estado de aceptación

Raíz comprobada mediante `git -c safe.directory=C:/Users/jdiego/source/repos/modelo_control rev-parse --show-toplevel`: `C:/Users/jdiego/source/repos/modelo_control`. La excepción safe.directory fue por comando, sin reconfigurar Git. HEAD: **5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18**, con cambios previos del usuario: movimientos locales de tests reflejados como eliminaciones antiguas y directorios nuevos sin seguimiento, modificación de `tests/tree/test_arbol.py`, specs/005 sin seguimiento y `docs/lp_model.md` ya existente sin seguimiento. No se trató el árbol como checkout limpio.

Entorno ejecutado explícitamente: Windows, `env311/Scripts/python.exe`, Python **3.11.2**, OR-Tools **9.15.6755**, SCIP **10.0.0**, SoPlex **8.0.0**, Matplotlib **3.10.9**, NumPy **2.4.6**. NumPy se usó como herramienta de enumeración vectorial ya disponible, no como nuevo solver. No hubo aleatoriedad en los datos ni semillas de muestreo; no se cambió la semilla interna del backend. Los parámetros no nombrados en cada ejemplo son los defaults documentados; no se suministró límite de tiempo.

Fuentes consultadas: AGENTS, SPEC-005, SPEC-005A, docs/lp_model; archivos de base, posiciones, resultados, interfaz y tres estrategias; derivados Full/Multi; adaptador, consumidores ControladorMPC/ControladorAciertoFallo, tipos/contabilidad Market/Buy/Sell/Position; ambos tests de la carpeta. La búsqueda de implementaciones externas abarcó `src`, `tests`, `experiments`. Las copias históricas identificadas en el mapa general no se usaron como formulación activa.

Se ejecutaron `diff_phase_a.py` y `diff_phase_a_extra.py` en el directorio temporal del sistema, con `-B` y PYTHONPATH a src; el primero enumera, compara LP y audita eventos y el segundo comprueba adaptación, persistencia y errores. El código reproducible del oráculo y los datos están en §7.9 y §7.2–7.8; esos scripts temporales no son nuevos tests del repositorio. La caché Matplotlib se dirigió a TEMP. Único archivo creado/actualizado en esta tarea: **docs/differences_solver.md**. No hubo commit/push ni operaciones reales.

Verificación final: se ejecutó el enumerador extraído del propio documento y reprodujo las diez filas de resultados. Se comprobaron los 40 enlaces relativos y sus referencias de línea sin destinos inexistentes. La comparación SHA-256 de **118 archivos** de `src`, `tests`, `specs` y `docs/lp_model.md`, tomada durante la auditoría y repetida después de escribir el documento, no detectó cambios. `git status --short` conserva los cambios previos y añade únicamente este documento; `git diff --check` no detectó errores de whitespace en el diff versionado (emitió aviso de conversión LF/CRLF de un test modificado previamente por el usuario).

| Requisito | Estado de Fase A / evidencia |
|---|---|
| DIFF-01 | Documentado: §2 y §6, firmas, contexto y dos invocaciones. |
| DIFF-02 | Reconstruido: §3–4, dominios y todas las restricciones comunes; contraste independiente N≤2. |
| DIFF-03 | Documentado con bloqueo: §5, tres estrategias y auxiliar; Maximin falla antes de aplicar sus ecuaciones. |
| DIFF-04 | Contrastado en ejemplos: §6, D02–D04 y D09; duplicación por carga explícita registrada. |
| DIFF-05 | Documentado/observado: §4.6, status OPTIMAL/INFEASIBLE y excepciones; otros estados solo por código. |
| DIFF-06 | Ejecutado: §8.1, 2 tests, uno pasa y uno error; organización conservada. |
| DIFF-07 | Evidencia parcial explícita: diez enumeraciones completas N≤2, contabilidad D10, bloqueo Maximin y sin óptimo independiente global N=5. |
| DIFF-08 | Propuesto: §9.2; creación de nuevos tests pendiente de aprobación de Fase B. |
| DIFF-09 | Trazado: fuentes, commit, entorno, comandos, resultados y límites en este documento. Código/tests intactos. |

La Fase A entrega la auditoría y propuestas autorizadas; no cierra la validación matemática mientras Maximin, las incompatibilidades y las decisiones de contrato sigan pendientes. El siguiente paso es revisar esas decisiones y autorizar expresamente los tests de Fase B que se deseen; corregir código requiere una autorización independiente.
