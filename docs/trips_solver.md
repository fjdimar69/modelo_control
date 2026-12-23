# TripsSolver: formulación MILP y evidencia de Fase A

## 1. Problema, finalidad y límites

Ejecución de **Fase A** de [SPEC-005B](../specs/005-lp_model/spec-trips_solver.md), con el protocolo de [SPEC-005 §4](../specs/005-lp_model/spec-lp_model.md), inspeccionada el **18/12/2026**. Describe el modelo implementado, las estrategias originales, alternativas y externas, sus contratos con [tree](tree.md) y [market](market.md), y los resultados de cálculos independientes. La [arquitectura general](lp_model.md) sirve de mapa de componentes.

Resultado principal: **40 instancias pequeñas** de estrategias productivas coinciden con OR-Tools; cubren las 17 implementaciones localizadas en las dos modalidades y variantes del radio/piso L1. Se comprobó independientemente el problema adversario para pagos fijos y el óptimo global de políticas pequeñas. Los tests existentes siguen con **dos casos que pasan y uno que termina INFEASIBLE**. La prueba indirecta del controlador tiene un error de indentación. No se declara validación integral ni rentabilidad, causalidad global o estabilidad del lazo.

La tarea no cambia formulación, estrategias, árbol, mercado, controladores ni cálculo del radio. Los experimentos numéricos son cálculos en memoria/scratch, no nuevos tests del repositorio. Se proponen pruebas de Fase B en §8 y se espera autorización antes de crearlas.

## 2. API, árbol, datos, unidades e hipótesis

### 2.1 API y contexto

[`TripsSolver`](../src/lp_model/trips_solver.py#L78):

```python
TripsSolver(arbol, market=None, estrategia=None, lots_max=0.1,
            lote_paso=0.01, pip_size=Decimal('0.00001'),
            solver_name='SCIP', usar_nombres_variables=True)
resultado = solver.solve(verbose=False)
```

La estrategia predeterminada es `MaximizarEQTerminal`; se selecciona con `estrategia or ...`, por lo que también sustituye un objeto falsy. No se comprueba que herede de la interfaz: basta `aplicar(contexto)`. El constructor conserva referencias al árbol y mercado; `solve` vuelve a leer sus datos y construye un LP nuevo.

[`ContextoTrips`](../src/lp_model/trips_solver.py#L44) entrega `lp`, lista `nodos` ordenada, `hojas` en orden del árbol, diccionarios `aperturas`, `cierres`, `magnitudes` e `inventario_final`. Las tres últimas cantidades de inventario/apertura/cierre están en **unidades discretas**, no directamente en lotes. La estrategia añade restricciones, variables y objetivo después de construir la base; el valor retornado por `aplicar` no se usa.

### 2.2 Identidad, topología y tiempo

El solver lee `arbol.raiz`, `arbol.nodos` (dict o iterable), `arbol.padre(id)` y `arbol.hojas()`; cada nodo aporta `id`, `instante`, `precio.bid/ask` y opcionalmente `nombre_precio`. Convierte IDs a str, reconstruye rutas y ordena por `(longitud_ruta, id)`. Comprueba raíz existente, padres, ciclos, conexión y hojas no vacías; no llama a `arbol.validar()` ni sustituye todas las comprobaciones del productor. IDs repetidos en un iterable podrían sobrescribirse al formar un dict; `tree.Arbol` sí los rechaza.

[`Arbol`](../src/tree/arbol.py#L14) tiene un padre por historia y hojas por orden de inserción. [`Nodo`](../src/tree/nodo.py#L12) no impone que números dentro del ID sean instantes. [`GeneradorMultitrip`](../src/tree/generador_multitrip.py) H=2 produce:

| Camino lógico por orden | Historia / IDs | Cotización terminal bid (raíz 1.25000, salto .00100) |
|---|---|---:|
| C0 | UU: S00→S11→S21 | 1.25200 |
| C1 | UD: S00→S11→S22_C1 | 1.25000 |
| C2 | DU: S00→S12→S22_C2 | 1.25000 |
| C3 | DD: S00→S12→S23 | 1.24800 |

S22_C1 y S22_C2 comparten precio, pero no historia ni inventario. No se fusionan. El solver no utiliza `Rama.probabilidad_condicional`; las probabilidades del objetivo se inyectan por separado. Los instantes son índices, no timestamps ni maduraciones globales.

[`IdentificadorCaminoTrips.identificar(indice_camino, hoja_terminal)`](../src/lp_model/solver_trips_estrategias.py#L13) traduce hoja/índice a etiqueta lógica. `IdentificadorCaminoPorIndice(prefijo='C')` usa exclusivamente el orden de `contexto.hojas`; coincide con `resultado.caminos`. No deduce C0 por mayor precio. Los selectores C0/C3 de §4 tienen sus propias reglas de ID/orden lexicográfico y no usan ese identificador.

### 2.3 Parámetros y fronteras numéricas

Sean h=`lote_paso`, U=`max_unidades`, δ=`pip_size`, B=BN histórico. El constructor transforma lotes a float y δ a Decimal. `_unidades(L)` calcula `round(float(L)/h)` y exige error de reconstrucción ≤**1e-7 lotes**. Comprueba h>0 y lots_max>0; no verifica expresamente δ>0 ni finitud de todos los parámetros/precios. `Decimal(pip_size)` con argumento float conserva su aproximación binaria; usar Decimal desde texto para datos exactos.

Los lotes máximos limitan **cada apertura** BUY/SELL en cada nodo; no limitan exposición agregada ni número total de posiciones previas. Los lotes previos se convierten usando el mismo h, con su propia cantidad constante. Se usan cotizaciones positivas con `ask>bid` en todos los ejemplos; el solver no certifica por sí mismo ese contrato.

Unidad de PL/BN/EQ: lotes multiplicados por diferencias de cotización medidas en δ. No hay conversión a divisa de cuenta ni capital inicial, tamaño de contrato, comisión, swap o slippage. Spread incorporado mediante lados bid/ask. El coeficiente se calcula en Decimal y se convierte a float para OR-Tools; las soluciones son float. Market usa punto fijo .00001 en Buy/Sell: si se configura otro δ, la conciliación no está garantizada. No se cambió esa escala.

## 3. Formulación base MILP, contabilidad y extracción

### 3.1 Conjuntos y variables

Sea V el conjunto de nodos, r la raíz, H las hojas, π(n) la ruta raíz→n y A(n)=π(n) sin n. S={buy,sell}. Las posiciones se distinguen por clave:

- Nueva i=(new,o,s), originada en nodo o y lado s.
- Previa i=(past,j,s), donde j es el índice en `list(market.positions_open)` convertido a str; el nombre de resultado es `pasada:ticket`.

Las previas tienen apertura escalar o_i y cantidad fija u_i en unidades h. Nuevas: o_i=ask_o para BUY y bid_o para SELL.

| Variable / expresión | Dominio / fuente |
|---|---|
| X_{n,s} | Entera, 0≤X≤U; aperturas en **todos** los nodos, incluidas hojas ([255](../src/lp_model/trips_solver.py#L255)). Lotes=hX. |
| Z_{n,i} | Entera, 0≤Z≤u_i para previa o ≤U para nueva; cierre de una previa en cualquier nodo o nueva solo en descendiente estricto de su origen ([307](../src/lp_model/trips_solver.py#L307)). |
| D_{n,i}, I_{n,i} | Expresiones de disponibilidad antes y remanente después, no nuevas variables enteras independientes. Publicadas parcialmente en `inventario_final`. |
| PLa_n, PLd_n, ΔBN_n, BN_n, EQa_n, EQd_n | Continuas libres, una de cada tipo por nodo; ligadas por igualdades ([335](../src/lp_model/trips_solver.py#L335)). |
| Auxiliares de estrategia | Continuas y, en restricción probabilística, binarias; §4. |

### 3.2 Balance por posición y ruta

Para cada previa, y para nueva con origen o∈A(n), el código forma

\[
D_{n,i}=\begin{cases}
u_i-\sum_{a\in A(n)}Z_{a,i},&i\text{ previa},\\
X_{o,s}-\sum_{a\in A(n):o\prec a}Z_{a,i},&i\text{ nueva},
\end{cases}
\]

\[
0\le Z_{n,i}\le D_{n,i},\qquad I_{n,i}=D_{n,i}-Z_{n,i}.
\tag{B}
\]

Se suman únicamente cierres existentes de esa posición en ancestros de la ruta. Para una apertura del propio nodo, I_{n,(new,n,s)}=X_{n,s}; no puede cerrarse en ese mismo nodo. La no negatividad de I se deriva de la cota de cierre. No hay transferencia de lotes entre claves distintas.

Para una hoja h e i heredada en su ruta:

\[
u_i=\sum_{n\in\pi(h)}Z_{n,i}+I_{h,i}
\quad\text{o}\quad
X_{o,s}=\sum_{n\in\pi(h):o\prec n}Z_{n,i}+I_{h,i}.
\tag{Ruta}
\]

Estas identidades se deducen de B; **no** se exige I_{h,i}=0. No hay liquidación terminal forzada ni prohibición de nuevas aperturas en hoja. Con spread positivo las últimas suelen perjudicar objetivos crecientes, pero pueden aparecer si el objetivo no las penaliza o si una igualdad particular requiere bajar una magnitud. La posibilidad matemática no equivale a ejecución.

No se implementan límites de margen/capital, exclusión BUY/SELL simultáneas, tope agregado de lotes ni penalización de cambios de órdenes. No se añaden al interpretar el modelo.

### 3.3 Coeficientes y seis magnitudes

Beneficio de **una unidad h** de la posición i en n:

\[
g_i(n)=h\begin{cases}(bid_n-o_i)/\delta,&BUY,\\(o_i-ask_n)/\delta,&SELL.\end{cases}
\tag{g}
\]

Fuente: [`_coeficiente`](../src/lp_model/trips_solver.py#L150). Sea J(n) el conjunto de posiciones heredadas válidas en n. B⁻_n=B en raíz y BN_{padre(n)} en otro nodo:

\[
PLa_n=\sum_{i\in J(n)}g_i(n)D_{n,i},
\]
\[
PLd_n=\sum_{i\in J(n)}g_i(n)I_{n,i}
       +\sum_{s\in S}g_{(new,n,s)}(n)X_{n,s},
\]
\[
\Delta BN_n=\sum_{i\in J(n)}g_i(n)Z_{n,i},\qquad
BN_n=B^-_n+\Delta BN_n,
\]
\[
EQa_n=B^-_n+PLa_n,\qquad EQd_n=BN_n+PLd_n.
\tag{M}
\]

Fuente: [contabilidad y contexto:347](../src/lp_model/trips_solver.py#L347). ΔBN es incremento del nodo; BN ya es acumulado. En una ruta no se vuelve a sumar cada BN acumulado como si fuera incremento.

**EQd significa equity después de operar**, incluyendo BN previo y el valor del inventario que sigue abierto. No es `EQa-EQd`, ni retorno realizado, ni variación de patrimonio respecto de cero. Para estas reglas de valoración se deduce:

\[
EQd_n-EQa_n=-h\,(ask_n-bid_n)/\delta\cdot(X_{n,buy}+X_{n,sell}).
\tag{Spread}
\]

Cerrar a la misma cotización traslada PL a BN sin alterar equity. Abrir añade coste de spread. Esta identidad se comprobó por eventos; no supone que todo inventario vaya a liquidarse efectivamente. En hojas, EQd incluye su valoración hipotética a bid/ask aunque no se emita cierre.

### 3.4 No anticipatividad y separación de historias

Hay una única X y un único conjunto de Z para cada nodo/historia, compartido por todas las hojas descendientes. En bifurcación, los hijos heredan el mismo inventario del padre, y sus decisiones posteriores pueden diferir. El nodo hermano no se incluye en A(n); sus cierres no restan disponibilidad. Las claves de posiciones mantienen el origen concreto, no solamente lado, precio o instante.

Enumerar caminos por separado permitiendo distintas aperturas de raíz produciría información anticipada. En el árbol estrella de §6, optimizar raíz conociendo la hoja permitiría pagos `[1.76,.76,.76,.76]`, suma 4.04; no existe una decisión raíz común que produzca ese vector. El óptimo Terminal no anticipativo comprobado es .04. Esta ilustración no afirma causalidad de la calibración/predictor: solo contrasta el conjunto de decisiones compartidas.

### 3.5 Resolución y resultados

Orden real: construir base → `estrategia.aplicar(contexto)` ([365](../src/lp_model/trips_solver.py#L365)) → `lp.Solve()` → extracción. OPTIMAL=0 y FEASIBLE=1 se aceptan; para INFEASIBLE=2, UNBOUNDED=3, ABNORMAL=4, MODEL_INVALID=5 o NOT_SOLVED=6 se lanza RuntimeError con código. Backend no disponible: RuntimeError. Las excepciones de entrada/estrategia se propagan. No se configura límite de tiempo, tolerancia del gap ni desempate por esta clase.

[`ResultadoTrips`](../src/lp_model/trips_solver.py#L36): `nodos: dict`, `caminos: list[list[str]]`, `objetivo: float`, `estado: int`. `ResultadoNodoTrip` conserva id/padre/instante/nombre, bid/ask Decimal, seis magnitudes float y lista de operaciones. `OperacionTrip` frozen contiene tipo, identificador de posición, lotes y precio Decimal. No incluye distribución adversaria, inventario completo, gap ni cota del backend.

Operaciones: ABRIR_BUY/SELL a ask/bid, CERRAR_BUY/SELL a bid/ask. Lotes=unidades·h, filtrados con tolerancia **1e-7 lotes** y redondeados a ocho decimales. Las magnitudes/objetivo no se redondean a dos decimales. La lista se construye con aperturas antes de cierres; el consumidor puede ejecutar otro orden validado. Para pasos extremadamente pequeños, el filtrado/redondeo podría perder cantidades; no se certifica aquí ese régimen.

FEASIBLE no equivale a óptimo. Para las instancias auditadas se conservaron cota y contexto con un objeto diagnóstico que **solo delega** `aplicar` a la estrategia real y guarda la referencia al contexto; no añade ni retira restricciones ni modifica estrategias.

## 4. Estrategias: formulaciones particulares

Notación común: e_h=EQd de hoja; c(h)=identificador lógico. O es lista de caminos objetivo, m_c sus pisos y p_c los pesos. Cada sección indica construcción y validación efectiva; todas fijan el objetivo mediante `contexto.lp.Maximize(...)`. Ninguna recibe bandera de posiciones previas: los efectos de inventario/B proceden de B/M y de los niveles absolutos de e_h. El objetivo se extrae de `lp.Objective().Value()`.

### 4.1 Original: MaximizarEQTerminal

[Código:42](../src/lp_model/solver_trips_estrategias.py#L42), constructor sin parámetros. Implementa `max Σ_{h∈H} e_h`. El docstring dice media, pero el cuerpo suma; el número de hojas cambia la escala del objetivo. Sin restricciones particulares ni validaciones adicionales. B desplaza el objetivo |H|·B. Ejemplos E-Terminal sin/con previas: .04/7.76 (§6).

### 4.2 Original: MaximizarEQdCaminoC0

[Código:57](../src/lp_model/solver_trips_estrategias.py#L57), `nodo_objetivo='S21'`. Si existe `(nodo_objetivo,'EQd')`, maximiza esa variable, aunque el nodo no sea hoja. En otro caso ordena hojas lexicográficamente y usa la menor; sin hojas lanza ValueError. No agrega todo el camino ni deriva probabilidades. Ejemplos E-C0: 1.76/5.44.

### 4.3 Original: MaximizarEQdCaminoC3

[Código:411](../src/lp_model/solver_trips_estrategias.py#L411), `nodo_objetivo='S23'`. Misma regla de existencia, con alternativa hoja lexicográficamente mayor. Objetivo `max EQd_n`. No garantiza que un ID arbitrario represente la historia DD. E-C3: .76/2.94.

### 4.4 Original: MaximizarEQdP22

[Código:383](../src/lp_model/solver_trips_estrategias.py#L383), `prefijo_nodo='S22'`. Selecciona **todos** los nodos con clave de magnitud EQd e ID que empiece por el prefijo, terminales o no: `max Σ_{n: id_n empieza_por prefijo} EQd_n`. Sin coincidencias: ValueError. No consulta nombre_precio ni igualdad de cotizaciones. E-P22: 0/3.36. En el árbol estrella se usan esos IDs como etiquetas independientes del nivel/precio; la selección se comprueba por ID.

### 4.5 Original: MaximizarEQdEsperadoConProbabilidades

[Código:84](../src/lp_model/solver_trips_estrategias.py#L84), constructor `(probabilidades_por_camino, identificador_camino=None, umbral_perdidas=2.0)`. Copia claves str y valores float; identificador por índice por defecto.

\[
\max\sum_{h\in H}p_{c(h)}e_h,\qquad e_h\ge u\quad\forall h,\quad u=umbral\_perdidas.
\tag{P}
\]

Rechaza peso ausente/negativo; no valida finitud ni suma uno. Un peso cero no elimina el piso de esa hoja. El cuerpo usa **piso directo**, incluso con u>0; el docstring promete interpretar un positivo como pérdida negativa y no se cumple. E-Expected usa u=-.5 y p no uniforme: 0/2.91. El test real con u=+2 es infactible (§7), no se cambió a -2 para hacerlo pasar.

### 4.6 Original: MaximizarConEQdMinimo

[Código:147](../src/lp_model/solver_trips_estrategias.py#L147), `(caminos_objetivo, eqd_minimos_por_camino, probabilidades_por_camino=None, identificador_camino=None)`; alias `MaximizarConEQdMínimo` apunta a la misma clase.

\[
\max\sum_{c\in O}w_c e_c,\quad
e_c\ge m_c\ \ (c\in\operatorname{dom}(m)),\qquad
w_c=1\text{ o }p_c.
\tag{Min}
\]

Valida O no vacía, caminos objetivo/restringidos existentes y pesos presentes/no negativos solo para objetivos. No normaliza p ni exige unicidad de la lista O; una repetición repite el término. Un identificador duplicado puede sobrescribir en el índice lógico. E-Min usa O=[C0,C1], piso C3≥-.5: 0/7.62. B afecta factibilidad de pisos, no solo el valor objetivo.

### 4.7 Original: MaximizarBeneficioRiesgoPonderado

[Código:254](../src/lp_model/solver_trips_estrategias.py#L254), `(probabilidades_por_camino, lambda_beneficio, identificador_camino=None)`. Valida λ∈[0,1], presencia/no negatividad de pesos. Crea L_c continuas:

\[
L_c\ge0,\quad L_c\ge-e_c,\qquad
\max\lambda\sum_c p_c e_c-(1-\lambda)\sum_c p_c L_c.
\tag{W}
\]

Para pesos positivos y λ<1, optimizar elimina L_c como max(-e_c,0). Con λ=1 no se exige que el auxiliar represente la pérdida mínima, pues no pesa en el objetivo. No es pérdida absoluta simétrica |e|: solo parte negativa. E-Weighted λ=.6: .2472/1.8768. B puede cambiar qué hojas tienen pérdida y la política óptima.

### 4.8 Original: CustomEstrategia

[Código:331](../src/lp_model/solver_trips_estrategias.py#L331), `(umbral, identificador_camino=None)`. Guarda umbral float, pero **no lo usa**. Requiere C0…C3; no basta con cualquier número de hojas.

\[
e_{C0}\ge.1,\quad e_{C1}\ge.1,\quad e_{C2}=e_{C3},\qquad
\max(e_{C2}+e_{C3}).
\tag{Custom}
\]

El docstring describe objetivo C0+C1 y pisos de C2/C3; están comentados. E-Custom usa umbral=999, con valores -1.24/4.36, verificando el cuerpo real. Una igualdad entre hojas no fusiona sus historias ni inventarios. La extensión admite otro `aplicar(contexto)`, pero estos resultados no validan todas las funciones custom posibles.

### 4.9 Alternativa: MaximizarEQTerminal

[Código alternativo:64](../src/lp_model/new_solver_trips_estrategias.py#L64), sin parámetros, implementa la suma de §4.1, también con docstring de media. Ejemplos EA-Terminal ejecutados por separado: .04/7.76. Es otra clase Python, no la predeterminada del solver.

### 4.10 Alternativa: MaximizarEQdEsperadoConProbabilidades

[Código alternativo:78](../src/lp_model/new_solver_trips_estrategias.py#L78), misma firma que §4.5. Cambia la construcción del piso a `u` si u≤0 y `-u` si u>0. Objetivo P, restricciones e_h≥-abs(u). Sus comprobaciones de pesos siguen siendo presencia/no negatividad. EA-Expected usa **u=+.5**, piso efectivo -.5: 0/2.91. Es una diferencia real entre implementaciones homónimas, no una normalización realizada por el solver.

### 4.11 Alternativa: MaximizarConEQdMinimo

[Código alternativo:144](../src/lp_model/new_solver_trips_estrategias.py#L144), misma firma, selección y ecuaciones Min de §4.6. Se ejecutó independientemente con O=[C0,C1], m_C3=-.5: 0/7.62. No hereda automáticamente las validaciones del helper de las estrategias nuevas.

### 4.12 Alternativa: MaximizarBeneficioRiesgoPonderado

[Código alternativo:250](../src/lp_model/new_solver_trips_estrategias.py#L250), misma firma y ecuaciones W de §4.7. EA-Weighted λ=.6: .2472/1.8768. Se trata de otra implementación inyectada expresamente, sin sustituir el import del solver.

### 4.13 Alternativa: MaximizarMediaCVaR

[Código:354](../src/lp_model/new_solver_trips_estrategias.py#L354), `(probabilidades_por_camino, alfa=.95, gamma_riesgo=1.0, identificador_camino=None)`. Valida α finito en [0,1), γ finito >0 y utiliza `_datos_caminos`: hojas, IDs únicos, probabilidades presentes/finitas en [0,1] y suma uno con tolerancia 1e-8. Entradas extra del mapping no son términos del objetivo.

\[
\eta\in\mathbb R,\quad v_c\ge0,\quad v_c\ge-e_c-\eta,
\]
\[
\max\sum_cp_ce_c-\gamma\left[\eta+\frac{\sum_cp_cv_c}{1-\alpha}\right].
\tag{CVaR}
\]

El oráculo elimina el mínimo convexo sobre η evaluando sus puntos de quiebre η=-e_c, sin discretizar un continuo arbitrariamente. EA-CVaR α=.5,γ=.5: .44/3.76. El comentario del módulo interpreta EQd como variación respecto de cero; M incorpora B. Si B se suma uniformemente a e, el valor de este objetivo cambia (1+γ)·B. Esa semántica necesita acuerdo del integrador; no se redefinió EQd.

### 4.14 Alternativa: MaximizarConRestriccionProbabilistica

[Código:393](../src/lp_model/new_solver_trips_estrategias.py#L393), `(probabilidades_por_camino, piso_eqd, probabilidad_maxima_incumplimiento, cotas_inferiores_eqd_por_camino, identificador_camino=None)`. Valida piso finito, ε finito en [0,1], distribución con `_datos_caminos` y existencia/finitud de cotas ℓ_c. **No demuestra que las cotas sean válidas**.

\[
z_c\in\{0,1\},\quad M_c=\max(0,f-\ell_c),\quad
e_c\ge f-M_cz_c,\quad\sum_cp_cz_c\le\epsilon,
\]
\[
\max\sum_cp_ce_c.
\tag{Chance}
\]

Si ℓ es una cota global válida, equivale a permitir violaciones estrictas e_c<f con masa ≤ε. En igualdad e=f no es obligatorio z=1. Cotas incorrectas pueden recortar el conjunto factible; requieren aprobación/evidencia independiente. EA-Chance usa f=-.5, ε=.3, cotas -100 válidas para todo el ejemplo: .66/3.24; la masa de violación es exactamente .3.

### 4.15 Alternativa: MaximizarPeorCamino

[Código:440](../src/lp_model/new_solver_trips_estrategias.py#L440), sin parámetros. Exige hojas, crea t continua libre y añade t≤e_h para todas; maximiza t. El oráculo evalúa min_h e_h. EA-Worst: 0/1.68. No requiere probabilidades y B desplaza su valor B.

### 4.16 Alternativa: MaximizarDROProbabilidadesIntervalo

[Código:453](../src/lp_model/new_solver_trips_estrategias.py#L453), `(probabilidades_minimas_por_camino, probabilidades_maximas_por_camino, identificador_camino=None)`. Exige hojas e IDs únicos, límites finitos 0≤ℓ_c≤u_c≤1, Σℓ≤1≤Σu con tolerancia 1e-8. La tolerancia admite pequeñas desviaciones de no vacuidad que no constituyen una prueba exacta para toda entrada.

Problema interno: `min Σ q_c e_c`, con Σq=1 y ℓ≤q≤u. Reformulación implementada:

\[
\theta\in\mathbb R,\ a_c,b_c\ge0,\quad
e_c=\theta+a_c-b_c,\qquad
\max\theta+\sum_c\ell_ca_c-\sum_cu_cb_c.
\tag{Box}
\]

Se deriva al dualizar cotas inferior/superior y la igualdad del simplex; signos coherentes con minimización interna. El oráculo enumera vértices del politopo de probabilidades: fija todas menos una coordenada a límites y recupera la restante por suma uno. EA-Interval usa ℓ=(.3,.1,.1,0), u=(.7,.4,.4,.3): 0/1.78. No se usa la misma dualización como referencia.

### 4.17 Externa: MaximizarEQdRobustoL1

[`src/mcpa/controlador_robusto.py:44`](../src/mcpa/controlador_robusto.py#L44), `(probabilidades_por_hoja, radio, piso_eqd=None)`, implementa la interfaz original. Las claves son **IDs reales de hojas**, no Cj salvo que esos sean los IDs reales.

Valida p no vacía, finita y no negativa, suma próxima a uno a tolerancia absoluta 1e-9 y relativa cero, luego normaliza por su suma. Valida r finito en [0,2], piso opcional finito y correspondencia exacta del conjunto/número de hojas con p. Un piso se impone a todas las hojas, incluso p_h=0.

Para una política x y pagos e_h(x), el problema adversario es

\[
W(e)=\min_{q\in\mathcal U(p,r)}q^Te,\quad
\mathcal U=\{q\ge0:\mathbf1^Tq=1,\ \|q-p\|_1\le r\},
\]
\[
\max_{x\text{ satisface base}}W(e(x)),\quad e_h(x)\ge f\ \forall h
\text{ si se proporciona piso }f.
\tag{L1-primal}
\]

La distancia es L1 completa; mover masa m entre dos coordenadas cuesta 2m. No es total variation r ni una estimación Brier. No se modifica la calibración heurística del radio en esta tarea.

Con r=0, el cuerpo fija directamente `max Σ p_h e_h`. Para r>0 introduce α libre, ρ≥0 y s_h libres:

\[
-\rho\le s_h\le\rho,\quad \alpha+s_h\le e_h,\qquad
\max\alpha+\sum_hp_hs_h-r\rho.
\tag{L1-dual}
\]

Derivación: se penaliza la restricción de distancia con ρ≥0 y se introduce α para la suma uno. La identidad `ρ||q-p||₁=max_{|t_h|≤ρ} tᵀ(q-p)` lleva a la condición e-α+t≥0 al minimizar sobre q≥0. Definir s=-t produce α+s≤e, término +pᵀs y -rρ. Para p en simplex, r≥0 y e finito, el politopo adversario es no vacío (contiene p) y compacto; la dualidad LP justifica igualdad del mínimo y máximo. La optimización conjunta en x y auxiliares sigue siendo MILP porque p y r son constantes y no se multiplican q variable por e variable.

Se validó con **enumeración independiente de vértices** del conjunto primal (§6.3), no resolviendo de nuevo el dual. Se contrastó además la utilidad productiva [`distribucion_adversaria`](../src/mcpa/controlador_robusto.py#L81), que mueve masa de pagos altos a bajos. Esa utilidad evalúa una política fija; **por sí sola no certifica optimalidad global de x**. La enumeración exterior de políticas de §6 sí contrasta el óptimo en las instancias pequeñas.

Ejemplos L1: sin/con previas, radios 0→.66/3.24, .2→.36/2.64, 2→0/1.68. Piso 0 con r=.2 cambia los óptimos a 0/2.46. Piso .06 con previas es activo y da 2.46; piso .10 da 2.28 y hojas mínimas .68 (holgado por cuantización); piso 10 es infactible. Son resultados de la estrategia existente, no nuevas reglas de radio.

### 4.18 EstrategiaPrueba y código histórico

[`EstrategiaPrueba(raiz_id,nodo_subida_id)`](../tests/trips_solver/test_trips_solver.py#L62), auxiliar de tests, fija X_buy_raíz=5 unidades, X_sell_raíz=0, cierre de esa compra=2 unidades en el nodo indicado y cero en los demás cierres de esa posición; delega objetivo a MaximizarEQTerminal. Con h=.01 son .05/.02 lotes, no valores universales independientes del paso. El resto de aperturas/cierres permanece libre.

Se ejecutó directamente esta clase en un **nuevo cálculo en memoria** H=1, sin activar métodos deshabilitados: pagos de compra raíz 4.40/-5.60, objetivo -1.20 sin previas; con previas de §6, objetivo 2.16. Se mantiene inventario .03 de esa compra después del cierre en la subida y .05 en bajada. La prueba comprueba precisamente que no es obligatoria la liquidación.

[`trips_solver - Copy.py`](../src/lp_model/trips_solver%20-%20Copy.py) contiene interfaz/estrategia terminal internas históricas, sin importación productiva encontrada. No se usa como referencia activa ni se certifica otra implementación por semejanza. La búsqueda en src/tests/experiments no localizó más extensiones productivas externas que RobustoL1; los identificadores de caminos son auxiliares, no estrategias.

## 5. Invocaciones, posiciones anteriores y consumidores

### 5.1 Sin posiciones anteriores: tres estados distintos

```python
from decimal import Decimal as D
from common.price import Price
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip
from market.market import Market
from lp_model.trips_solver import TripsSolver

arbol = GeneradorMultitrip().generar(DatosMultitrip(
    precio_inicial=Price(D('1.25000'), D('1.25012')),
    horizonte=1, incremento=D('0.00100')))
resultado = TripsSolver(arbol, market=None, lots_max=.02).solve()
resultado_vacio = TripsSolver(arbol, market=Market(), lots_max=.02).solve()
```

Con market=None se usan lista vacía y B=0. Con Market() fresco se leen esos mismos datos: para igual árbol, estrategia y parámetros sus conjuntos factibles/objetivos coinciden; no se exige que dos soluciones con empates tengan idéntico vector. La comprobación T01/T11 usa el árbol estrella de §6 y obtiene .04 en ambas formas y al repetir solve.

Si Market no tiene abiertas pero conserva B previo, omitirlo cambia el problema. En T04 se abrió BUY .01 a 1.24950 y cerró a bid 1.25000: B=.50. Sin posiciones abiertas, Terminal en estrella da **2.04=.04+4·.50**, raíz EQa=.50 y EQd=.26. Un Market nuevo/None da .04, EQa=0 y EQd=-.24. Las repeticiones conservaron B y listas.

### 5.2 Con BUY/SELL anteriores

```python
from datetime import datetime
from mcpa.controlador_robusto import MaximizarEQdRobustoL1

# Continuación del bloque anterior: árbol H=1, hojas S11 y S12.
def cotizacion(bid):
    b = D(bid)
    return Price(b, b + D('0.00012'))

market = Market()
timestamp = datetime(2026, 1, 1)
buy = market.open_buy(cotizacion('1.24938'), D('.03'), timestamp)
market.close_position(buy.ticket, cotizacion('1.24980'), timestamp, D('.01'))
market.open_sell(cotizacion('1.25050'), D('.01'), timestamp)
estrategia = MaximizarEQdRobustoL1({'S11': .7, 'S12': .3}, radio=.2)
solver = TripsSolver(arbol=arbol, market=market,
                     estrategia=estrategia, lots_max=.02,
                     lote_paso=.01, pip_size=D('0.00001'))
antes = [(p.ticket, p.open, p.lots_open) for p in market.positions_open]
resultado = solver.solve()
despues = [(p.ticket, p.open, p.lots_open) for p in market.positions_open]
# antes == despues; objetivo 2.24 y estado OPTIMAL en esta instancia H=1.
```

El solver lee posiciones abiertas directamente, sin adaptador externo. Reconoce lado por nombre de clase en minúsculas que contenga buy/compra o sell/venta; otro nombre produce TypeError. Copia apertura escalar con `Decimal(str(pos.open))`, cantidad **pos.lots_open**, ticket para `pasada:ticket` y B por separado. La clave past usa índice de lista, no ticket. Clases con nombre compatible pero contrato incorrecto no están protegidas por `isinstance`.

Ejemplo real de preparación en memoria T03: BUY original .03 a ask 1.24950; cierre histórico .01 a bid 1.24980 realiza .30 y deja .02. SELL .01 a bid 1.25050 queda íntegra. Root 1.25000/1.25012: PL=1.00+.38=1.38, B=.30, EQa=1.68. Entra solamente .02 de BUY; no se vuelve a cargar el cierre histórico ni se suman .30 dos veces. Las cuotas previas pueden superar el límite individual de apertura nueva si son representables; su cota de cierre sigue siendo u_i.

### 5.3 Flujo hasta ejecución

[`ControladorRobusto`](../src/mcpa/controlador_robusto.py#L320) genera árbol, asigna probabilidades a hojas reales mediante la historia de subidas/bajadas, calcula el radio existente y crea RobustoL1. Exige OPTIMAL, contrasta objetivo adversario y magnitudes raíz, y aplica **solo operaciones raíz** con [`_aplicar_raiz`](../src/mcpa/controlador_robusto.py#L284): valida ticket/lado/lotes/precio, ejecuta primero cierres y después aperturas en Market. No usa todas las ramas como ejecuciones simultáneas. Market no es transaccional; esas validaciones no se presuponen para cualquier llamador.

[`BackTestRobusto`](../src/back_test/backtest_robusto.py) orquesta el controlador y registros; [`DibujadorTrips`](../src/drawing/dibujador_trips.py) interpreta nodos, magnitudes, operaciones y caminos, sin ejecutar; [experimento original](../experiments/experiments_trips_solver.py) y [alternativo](../experiments/new_experiments_trips_solver.py) seleccionan estrategias y calculan indicadores. No se ejecutaron esos experimentos ni se generaron CSV/imágenes. La inspección del controlador se limitó al contrato de integración; no se auditó ni cambió la dinámica del radio.

## 6. Ejemplos independientes, resultados y reproducibilidad

### 6.1 Instancia E: datos y enumeración exterior completa

Árbol **estrella manual válido** con raíz R en instante 0, cuatro hijos terminales en instante 1. No se presupone que los números de sus IDs codifiquen profundidad. Bid raíz=1.25000; spread=.00012 y δ=.00001 en todos. Hojas por inserción:

| Índice / ID real / etiqueta de precio | Delta bid en puntos δ | p |
|---|---:|---:|
| C0 / S21 / L0 | +100 | .5 |
| C1 / S22_C1 / L1 | +50 | .2 |
| C2 / S22_C2 / L2 | -50 | .2 |
| C3 / S23 / L3 | -50 | .1 |

Las dos últimas hojas comparten cotización, siguen siendo estados distintos. Este fixture sirve para probar selección por IDs/caminos; no pretende ser una generación Multitrip con esas etiquetas de precio. h=.01, lots_max=.02, U=2. Modalidad vacía: market=None, B=0; modalidad previa: BUY .02 a 1.24950, SELL .01 a 1.25050 y B=.30 del cierre histórico de §5.2.

Oráculo: enumera x,y=0..2 aperturas raíz, t_b=0..2 y t_s=0..1 cierres previos raíz (solo cero sin previas), y a_h=0..4, suma de aperturas terminales BUY/SELL. Todo a_h tiene representación con ambas cantidades entre 0 y 2; no se descarta un valor económico factible. En hojas los cierres de posiciones heredadas solo transfieren PL a BN, sin afectar e_h y sin más restricciones de estrategia sobre ese inventario. Se eliminan **analíticamente**, pudiendo elegirse siempre cero. Así se enumeran exhaustivamente todas las proyecciones relevantes al objetivo/restricciones, no se presume cierre terminal obligatorio ni se ignoran aperturas terminales.

En centésimas de magnitud, con d_h la tabla de deltas:

\[
100e_h=(d_h-12)x+(-d_h-12)y-12a_h
\]

sin previas. Con previas se añade

\[
30+50t_b+(50+d_h)(2-t_b)+38t_s+(38-d_h)(1-t_s).
\]

Hay **5625** estados económicos (9·5⁴) sin previas y **33750** (9·3·2·5⁴) con previas. No son conteos de todos los vectores LP: distintas divisiones de aperturas/cierres económicamente equivalentes pueden dar la misma fila. Eliminar esos grados neutrales es exacto para estas estrategias, que usan EQd; la estrategia de prueba con cierres fijados se analiza separadamente.

Para CVaR se evalúan los puntos de quiebre del problema continuo; para Chance se comprueba directamente la masa mínima de violación; para Box se enumeran vértices de su simplex acotado y para L1 los del politopo primal. No se reutiliza el constructor de OR-Tools como oráculo.

### 6.2 Resultados de estrategias y modalidades

En cada celda numérica aparece **esperado independiente = obtenido OR-Tools**, a la precisión mostrada. En las **40 ejecuciones** status=OPTIMAL=0. La cota BestBound coincidió con valor a error ≤1e-15; gap absoluto ≤1e-15 (no se reclama cero exacto cuando difieren en el último bit). La diferencia de objetivo independiente/LP fue <2e-15.

| Caso / implementación y parámetros particulares | Sin previas | Con previas |
|---|---:|---:|
| E-Terminal, suma | .04 | 7.76 |
| E-C0, S21 | 1.76 | 5.44 |
| E-C3, S23 | .76 | 2.94 |
| E-P22, prefijo S22 | 0 | 3.36 |
| E-Expected original, p tabla, u=-.5 | 0 | 2.91 |
| E-Min original, O=[C0,C1], m_C3=-.5, pesos 1 | 0 | 7.62 |
| E-Weighted original, p tabla, λ=.6 | .2472 | 1.8768 |
| E-Custom, umbral recibido 999 | -1.24 | 4.36 |
| EA-Terminal | .04 | 7.76 |
| EA-Expected, p tabla, u=+.5→piso -.5 | 0 | 2.91 |
| EA-Min, misma O/m que E-Min | 0 | 7.62 |
| EA-Weighted, p tabla, λ=.6 | .2472 | 1.8768 |
| EA-CVaR, p tabla, α=.5, γ=.5 | .44 | 3.76 |
| EA-Chance, p tabla, f=-.5, ε=.3, ℓ=-100 | .66 | 3.24 |
| EA-Worst | 0 | 1.68 |
| EA-Interval, ℓ=(.3,.1,.1,0), u=(.7,.4,.4,.3) | 0 | 1.78 |
| EL1-0, r=0, sin piso | .66 | 3.24 |
| EL1-02, r=.2, sin piso | .36 | 2.64 |
| EL1-2, r=2, sin piso | 0 | 1.68 |
| EL1-02-F, r=.2, piso=0 | 0 | 2.46 |

Tolerancia adoptada: **1e-6 absoluta** para magnitudes/objetivo y representabilidad de unidades recuperadas. Está muy por encima del residuo binario observado y muy por debajo de un salto de .01/.02 en estos ejemplos; no es una tolerancia financiera universal. La enumeración trabaja con centésimas enteras de pagos, y productos/vértices en NumPy float, con admisibilidad de politopos a 1e-9. El auditor reconstruye inventario, cierres/aperturas y seis magnitudes de cada nodo desde operaciones recuperadas y precios, no desde igualdades del LP: **cero violaciones**, máximo residuo **8.89e-16**. Comprueba disponibilidad, paso/cotas por apertura, precios, BN una sola vez y copia de inventario por padre. Los Market usados para preparar datos conservaron sus snapshots.

Ejemplo desarrollado EL1-02:

- Sin previas: BUY raíz .02, ninguna apertura terminal, e=(1.76,.76,-1.24,-1.24). Valor nominal .66. Mover .1 de masa de C0 a cualquiera de las hojas mínimas reduce .30: peor valor .36. Raíz PLa=0, PLd=-.24, ΔBN=BN=EQa=0, EQd=-.24.
- Con previas: cierra SELL .01 en raíz (BN adicional .38), mantiene BUY previa y abre BUY .02. B pasa de .30 a BN raíz .68; PLd=.76, EQa=1.68, EQd=1.44. Pagos e=(5.44,3.44,-.56,-.56), nominal 3.24 y peor valor 2.64. La diferencia máximo-mínimo es 6, por lo que el trasvase .1 cuesta .60 de objetivo.
- Con piso 0: la política anterior queda excluida. BUY nueva .01 da e=(4.56,3.06,.06,.06) y peor valor 2.46. La enumeración confirma que no existe otra proyección factible con valor mayor.

EL1-02-F deja una sola proyección factible sin previas (sin abrir); con previas quedan 24275. Al cambiar el piso a .06, sin previas sigue infactible y con previas da **2.46**, mínimo e=.06 (activo). Piso .10: sin previas infactible, con previas **2.28** con mínimo .68 (holgado). Piso 10: infactible en ambas. Todos los infactibles terminaron con RuntimeError y estado **2**; no hay objetivo/cota/gap válido de solución.

EA-Chance con e=(1.76,.76,-1.24,-1.24) viola -.5 con masa .2+.1=.3, exactamente ε. Su esperanza=.5·1.76+.2·.76-.3·1.24=.66. EA-CVaR para ese vector tiene pérdidas (-1.76,-.76,1.24,1.24); CVaR_.5=.44 y objetivo .66-.5·.44=.44. Las cotas -100 son válidas: incluso una estimación conservadora de todos los términos de la instancia E queda por encima de -10; la enumeración completa también lo comprueba. No se extrapolan a árboles mayores.

### 6.3 Distribución adversaria fija: primal, dual y utilidad productiva

Pagos fijos e=(8,3,-2,-5), p=(.5,.2,.2,.1), IDs por orden de tabla E. Se representan las restricciones L1 como **todos** los semiespacios de signo: σᵀq≤r+σᵀp para σ∈{-1,1}⁴, más q≥0 y Σq=1. Cada vértice se obtiene activando tres desigualdades linealmente independientes junto con la suma uno y comprobando todas las restantes. No se toma una malla arbitraria del simplex.

| r / vértices únicos | q adversaria de referencia | Norma L1 | Mínimo independiente | Dual OR-Tools / utilidad `distribucion_adversaria` |
|---|---|---:|---:|---:|
| 0 / 1 | (.5,.2,.2,.1) | 0 | 3.70 | 3.70 / 3.70 |
| .2 / 12 | (.4,.2,.2,.2) | .2 | 2.40 | 2.40 / 2.40 |
| 2 / 4 | (0,0,0,1) | 1.8 | -5.00 | -5.00 / -5.00 |

En r=.2 se traslada .1 del pago 8 al pago -5: 3.70-.1·13=2.40. En r=2 no es necesario agotar el presupuesto: el punto de masa mínima está a distancia 1.8 y ya alcanza la cota inferior -5. El dual se ejecutó mediante la estrategia existente con variables EQd fijadas a esos pagos: OPTIMAL, cota=objetivo. La utilidad productiva devolvió valores iguales; sus residuos de normalización fueron del orden 1e-16. Se verificaron suma uno, no negatividad y pertenencia L1 con tolerancia 1e-9. En políticas con pagos empatados puede haber más de una q óptima; no se exige un vector único.

Esta tabla valida evaluación adversaria para pagos fijos. La tabla §6.2 añade la optimización exterior exhaustiva sobre políticas compartidas y comprueba por separado la decisión robusta global de la instancia E.

### 6.4 Ejemplos de integración y balances por historia

Se recalcularon los dos casos activos que pasan, usando el generador real H=2, salto .00100, raíz 1.25000/1.25012, sin previas/B=0 y máximo .10. Terminal produce plan sin operaciones, todas las magnitudes cero, objetivo/cota=0, status 0. La optimalidad cero también tiene argumento independiente: con ramas simétricas equiprobables, las variaciones de bid tienen esperanza condicional cero; cada apertura paga spread y los cierres solo transfieren PL a BN. La esperanza terminal no supera cero y el plan vacío lo alcanza.

Para `MaximizarConEQdMinimo(O=[C0,C1], m_C2=m_C3=-2)` se obtuvo objetivo/cota=1.76, status 0. Una solución recuperada abre BUY .01 raíz y cierra en S12; la mantiene en la rama de subida hasta terminal. Magnitudes independientes de esa solución:

| Nodo | PLa | PLd | ΔBN | BN | EQa | EQd |
|---|---:|---:|---:|---:|---:|---:|
| S00 | 0 | -.12 | 0 | 0 | 0 | -.12 |
| S11 | .88 | .88 | 0 | 0 | .88 | .88 |
| S12 | -1.12 | 0 | -1.12 | -1.12 | -1.12 | -1.12 |
| S21 | 1.88 | 1.88 | 0 | 0 | 1.88 | 1.88 |
| S22_C1 | -.12 | -.12 | 0 | 0 | -.12 | -.12 |
| S22_C2 | 0 | 0 | 0 | -1.12 | -1.12 | -1.12 |
| S23 | 0 | 0 | 0 | -1.12 | -1.12 | -1.12 |

S22_C1 y S22_C2 tienen el mismo precio y distinta historia de inventario/BN: esa distinción se conserva y es necesaria. La solución satisface los dos pisos, objetivo=1.88-.12=1.76 y conserva inventario abierto en la rama superior. Residuo máximo contra salida 4.45e-16. No se certificó por enumeración global el óptimo de esta instancia de mayor capacidad; sí se comprobó contabilidad, factibilidad y objetivo de la decisión recuperada. La optimalidad reportada es de SCIP; el contraste exterior independiente completo está en E.

El tercer test pretende piso +2 en **todas** las hojas del mismo árbol simétrico sin previas. El argumento de esperanza anterior implica media terminal≤0 para toda política no anticipativa, mientras que esos pisos exigirían media≥2. Por tanto es matemáticamente infactible bajo la formulación activa, coherente con estado 2. No es evidencia de un fallo del algoritmo MILP; sí de la discrepancia del contrato de umbral del módulo original y del escenario solicitado por el test.

### 6.5 Datos inválidos, repetición y precisiones

Ejecutado: lots_max=.015 con h=.01→ValueError; h=0→ValueError; previa .015→ValueError al leer inventario; probabilidad negativa o suma .5 en RobustoL1→ValueError; radio 2.1→ValueError; objetivo C9 ausente en Min→ValueError; prefijo P22 sin coincidencias→ValueError. No se establecieron valores por defecto para ocultar fallos.

T11 repite `solve` con None, Market vacío y mercado sin abiertas con B=.50: devuelve los mismos valores .04/.04/2.04 respectivamente y no cambia posiciones/BN. No se emiten órdenes reales. Los cierres de hojas no son únicos porque cerrar o conservar a la misma cotización produce igual e; la validación exige balances/objetivo, no un vector concreto de operaciones.

### 6.6 Núcleo reproducible del oráculo

El siguiente bloque, ejecutable por stdin con Python del entorno, reproduce los dominios/pagos de E y el óptimo robusto L1 sin importar código del proyecto ni OR-Tools. Usa NumPy ya disponible. Los demás objetivos se aplican a las mismas filas con las ecuaciones §4; CVaR se evalúa en η=-e_c y Box con vértices descritos en §4.16. No escribir este bloque como test versionado sin aprobar Fase B.

```python
import itertools as it
import numpy as np

p = np.array([.5, .2, .2, .1])
d = np.array([100, 50, -50, -50])

def pagos(previas):
    filas = []
    for x, y, tb, ts in it.product(
        range(3), range(3), range(3) if previas else (0,),
        range(2) if previas else (0,)
    ):
        base = (d-12)*x + (-d-12)*y
        if previas:
            base += 30+50*tb+(50+d)*(2-tb)+38*ts+(38-d)*(1-ts)
        for a in it.product(range(5), repeat=4):
            filas.append((base-12*np.array(a))/100)
    return np.array(filas)

def vertices_L1(p, radio):
    signos = np.array(list(it.product((-1., 1.), repeat=len(p))))
    H = np.vstack((-np.eye(len(p)), signos))
    b = np.r_[np.zeros(len(p)), radio+signos@p]
    vertices = {}
    for indices in it.combinations(range(len(b)), len(p)-1):
        M = np.vstack((np.ones(len(p)), H[list(indices)]))
        if abs(np.linalg.det(M)) < 1e-10:
            continue
        q = np.linalg.solve(M, np.r_[1., b[list(indices)]])
        if np.max(H@q-b) <= 1e-9:
            vertices[tuple(np.round(q, 10))] = q
    return np.array(list(vertices.values()))

for anteriores in (False, True):
    e = pagos(anteriores)
    for radio in (0., .2, 2.):
        vertices = vertices_L1(p, radio)
        valores = (e@vertices.T).min(axis=1)
        print(anteriores, radio, len(e), valores.max())
        if radio == .2:
            cumple = (e >= -1e-9).all(axis=1)
            print('piso 0', valores[cumple].max())
```

Salida esperada: sin previas, radios 0/.2/2→.66/.36/0, piso 0→0; con previas→3.24/2.64/1.68, piso 0→2.46. La resolución de sistemas lineales independiente tiene error numérico de float; la grilla de pagos y la enumeración de todas las combinaciones activas hacen el método verificable, sin afirmar aritmética simbólica exacta.

## 7. Tests existentes, cobertura y comandos

### 7.1 Suite directa ejecutada

Se respetó la ubicación [tests/trips_solver/test_trips_solver.py](../tests/trips_solver/test_trips_solver.py). Lectura previa confirma que el guardado de imágenes está comentado; `SHOW_PLOTS=0` usa backend Agg y cierra figuras. Comando desde raíz:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH="$PWD/src"
$env:SHOW_PLOTS='0'
$env:MPLBACKEND='Agg'
$env:MPLCONFIGDIR="$env:TEMP/modelo-control-mpl"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/trips_solver -p 'test*.py' -v
```

| Test activo | Resultado y cobertura real |
|---|---|
| [test_3_instantes_libre_max_total_equity:451](../tests/trips_solver/test_trips_solver.py#L451) | **Pasa** con MaximizarEQTerminal. Comprueba estructura, magnitudes y dibujo; docstring dice C0, pero no es su objetivo real. Algunas impresiones/gráficas se repiten con esa etiqueta. |
| [test_3_instantes_maximizar_c0_c1_con_restriccion_c3:625](../tests/trips_solver/test_trips_solver.py#L625) | **Pasa**, objetivo 1.76 y pisos reales C2/C3≥-2. Error de cobertura: `eqd_c2` lee C3, comprobando dos veces C3. Se contrastó C2 correctamente en el cálculo independiente, sin cambiar test. |
| [test_3_instantes_probabilidades_sesgadas:676](../tests/trips_solver/test_trips_solver.py#L676) | **Error RuntimeError**, estado **2 INFEASIBLE**, antes de la aserción de objetivo. p=(.5,.2,.2,.1), umbral original +2 y Market vacío. |

Resultado actual: **3 tests en .432 s; 2 pasan y 1 error; exit code 1**. No se invocaron métodos deshabilitados, no se tocaron aserciones. No se atribuyen al test resultados de estrategias no utilizadas.

Siete métodos no descubiertos por prefijo: `kktest_3_instantes`, `kkkest_4_instantes`, `kktest_5_instantes`, `kktest_3_instantes_camino_C0`, `kktest_3_instantes_caminos_S22`, `kktest_3_instantes_camino_C3`, `kktest_3_instantes_probabilidades_uniformes`. No son skips de unittest ni se activaron. Helpers: crear_arbol, resolver, resolver_con_estrategia, comprobar_estructura/magnitudes/operaciones/no_anticipatividad, comprobar_y_mostrar_graficos y comprobar_instantes. Su existencia no prueba que cada aserción se ejecute en los métodos activos.

Docstring/ruta de ejecución aún menciona `tests/test_trips_solver.py`. Su inserción `parents[1]` ahora apunta a `tests`, no raíz; PYTHONPATH explícito resuelve imports sin modificar esos parches.

### 7.2 Estrategia × modalidad y pruebas indirectas

| Estrategia / grupo de implementaciones | Suite activa directa | Evidencia sin previas | Evidencia con previas / carencia |
|---|---|---|---|
| Original Terminal | Un test pasa | E-Terminal, T01/04/11/12 | E-Terminal previa; no test directo previo. |
| Original C0/C3/P22 | Solo métodos no descubiertos | E-C0/C3/P22, óptimos enumerados | Mismos casos previos; no suite activa. |
| Original Expected | Caso sesgado infactible | E-Expected factible, test actual infactible | E-Expected previa; falta automatizar pisos/signo. |
| Original Min | Un test pasa con carencia C2 | E-Min y T12 | E-Min previa; falta suite por ticket. |
| Original Weighted/Custom | Ningún test activo | E-Weighted/Custom | Mismos previos; faltan extremos λ y otras configuraciones. |
| Cuatro alternativas homónimas | Sin tests directos encontrados | EA-Terminal/Expected/Min/Weighted | Cada implementación ejecutada con previas; no automatizada. |
| Alternativas CVaR/Chance/Worst/Interval | Sin tests directos encontrados | Cuatro EA con óptimo independiente | Cada EA previa; faltan más parámetros/validaciones y horizontes. |
| Externa RobustoL1 | Sin test directo en carpeta | EL1 r=0/.2/2 y pisos, adversario fijo | EL1 previa, piso activo/holgado/infactible; falta regresión directa. |
| EstrategiaPrueba | Solo helpers/métodos no descubiertos | Cálculo directo H=1: -1.20 | Cálculo directo H=1: 2.16; no activar casos 4/5 instantes. |

Tests indirectos localizados: [tests/backtest_tree/test_controlador_robusto.py](../tests/backtest_tree/test_controlador_robusto.py) y [test_backtest_robusto.py](../tests/backtest_tree/test_backtest_robusto.py). No se ejecutó el lazo completo. Se compiló la primera fuente con `compile(texto, ruta, 'exec')`, sin generar bytecode: **IndentationError en línea 1540**, `unindent does not match any outer indentation level`. Se reproduce así el antecedente indicado por la spec; no se afirma que toda integración haya pasado.

Mapa de escenarios: T-01→None/vacío/E; T-02→40 casos por modalidad; T-03→preparación parcial y auditor por eventos; T-04→B=.50 sin abiertas; T-05→IDs independientes de igual precio/E y S22 de T12; T-06→C0/C3/P22/Min; T-07→p no uniforme y validaciones; T-08→pisos y caso estado 2; T-09→vértices/políticas L1; T-10→rejilla, límites, empates y errores .015; T-11→snapshots/repetición; T-12→reconciliación de casos activos. La evidencia es de instancias concretas; no es cobertura universal.

## 8. Discrepancias, limitaciones y propuesta de Fase B

### 8.1 Hallazgos y decisiones pendientes

| ID | Hallazgo / evidencia | Pendiente |
|---|---|---|
| TRIP-H01 | Expected original usa piso positivo directo frente al docstring; el módulo alternativo cambia el signo positivo. Test +2 matemáticamente infactible. | El propietario debe decidir el contrato aprobado del parámetro; no cambiar código/expectativas aquí. |
| TRIP-H02 | Terminal suma y docstring dice media; Custom ignora umbral y objetivo/pisos declarados son otros. | Confirmar contrato y papel experimental de custom; no homogeneizar silenciosamente. |
| TRIP-H03 | Alternativas de riesgo comentan EQd como variación desde cero; la base incluye B histórico. | Acordar significado económico de pisos/riesgo; no reinterpretar EQd. |
| TRIP-H04 | Validación de probabilidades desigual: originales y primeras alternativas solo verifican presencia/no negatividad; helper nuevo y RobustoL1 validan más. | Definir contrato de pesos frente a probabilidades y entradas adicionales; no afirmar normalización inexistente. |
| TRIP-H05 | Coincidencia de nombre/prefijo no garantiza historia o precio; IDs por índice dependen del orden de hojas. | Probar mapeo explícito de cada consumidor; no sustituirlo por sort sin aprobación. |
| TRIP-H06 | Solver acepta FEASIBLE, controlador robusto exige OPTIMAL. DTO no expone gap/cota. | Mantener distinción y decidir trazabilidad futura; no presentar factibilidad como óptimo. |
| TRIP-H07 | Solo tres tests activos directos, sin previas; uno infactible y otro omite realmente C2. Prueba indirecta no compila. | Autorizar ampliación y plan separado para defectos de tests existentes. |
| TRIP-H08 | Parámetros δ/precios no validados exhaustivamente; Market clasificado por nombre de clase; pasos muy pequeños pueden perder operaciones al filtrar/redondear. | Delimitar dominio admitido y ensayar errores; no añadir defaults ni validaciones sin permiso. |

El objetivo robusto certificado en una instancia no implica invariancia de decisiones ante probabilidades, estabilidad temporal o estabilidad formal del lazo. Brier no certifica una bola L1 ni cobertura distribucional. No se validó la calibración del radio ni el predictor durante esta tarea.

### 8.2 Nuevos tests propuestos, sin crearlos

Todos dentro de `tests/trips_solver`, conservando los existentes. Para los casos numéricos propuestos: tolerancia de magnitud/objetivo 1e-6 y simplex/L1 1e-9; no exigir vector único si existen empates.

| Archivo nuevo propuesto | Datos/cálculo independiente y aserciones |
|---|---|
| `test_base_contabilidad.py` | E sin/con previas, T03, None/vacío/B=.50 y T11. Recalcular seis magnitudes, lotes pendientes, cierre por ticket/origen, B una vez, identidad Spread y ausencia de mutación. |
| `test_no_anticipatividad.py` | E con raíces compartidas y árbol H=2 con S22_C1/C2; evitar proyecciones con raíz distinta por hoja. Validar inventario independiente por historia y cierres sin cruzar ramas; comprobar igualdad de precio con estados diferentes. |
| `test_estrategias_originales.py` | Las ocho filas E, con ambas modalidades y oráculo enumerativo. C0/C3 fallback y objetivo interior explícito, prefijo P22 existente/ausente, lista de objetivos, pesos y Custom con umbral 999. Reflejar discrepancias como caracterización provisional, sin legitimar el contrato pendiente. |
| `test_estrategias_alternativas.py` | Ocho EA, ambas modalidades. CVaR por quiebres, Chance con masa .3 y cotas válidas verificadas, Box por vértices; incluir errores de distribuciones/cotas/IDs. |
| `test_robusto_l1.py` | Tabla de pagos fijos: r=0/.2/2, mínimos 3.70/2.40/-5; validar q simplex/L1 y objetivo dual. Enumerar política E: .66/.36/0 y 3.24/2.64/1.68. Distinguir óptimo de adversario fijo y óptimo exterior. |
| Mismo archivo, pisos L1 | E piso 0/.06/.10/10: valores de §6.2 o infactibilidad. Comprobar ámbito de todas las hojas, incluso pesos cero, y restricciones activas/holgadas. |
| `test_dominios_y_resultados.py` | .015 no representable, h=0, radio/normalización inválidos; conservar cualquier solución óptima alternativa con balances/objetivo; cuantización y redondeo de OperacionTrip. Decidir primero qué errores no explícitamente validados serán contrato. |

La corrección del test que lee C3 como C2 y del IndentationError exige aprobación específica sobre tests existentes. La autorización de Fase B para tests nuevos no autoriza modificar estrategias ni signo del umbral, ni controladores/radio. No se añadieron tests que alteren la formulación para simplificar el oráculo.

## 9. Trazabilidad, entorno y aceptación

Raíz verificada con `git -c safe.directory=C:/Users/jdiego/source/repos/modelo_control rev-parse --show-toplevel`: `C:/Users/jdiego/source/repos/modelo_control`. Safe.directory se suministró solo por comando, sin reconfigurar Git. HEAD **5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18**, con cambios previos del usuario: eliminaciones en rutas antiguas de tests, nuevas carpetas reorganizadas sin seguimiento, modificación de `tests/tree/test_arbol.py`, specs/005 y docs/lp_model/differences_solver sin seguimiento. No se equipara el árbol local con checkout limpio.

Fuentes leídas: AGENTS, SPEC-005, SPEC-005B, docs/lp_model/tree/market; TripsSolver, ambos módulos de estrategias, contrato de árbol/nodo/generación y de Market/posiciones; estrategia externa, utilidad adversaria y aplicación raíz del controlador; suite directa, fuentes de integración/consumidores señaladas. Las afirmaciones antiguas de docs/market sobre imports bloqueados son antecedentes: los imports usados aquí funcionaron. Esos documentos no se editaron.

Entorno explícito: Windows; `env311/Scripts/python.exe`; Python **3.11.2**, OR-Tools **9.15.6755**, SCIP **10.0.0**, SoPlex **8.0.0**, NumPy **2.4.6**, Matplotlib **3.10.9**. No se instalaron dependencias ni se editó env311/configuración. Datos sintéticos explícitos, sin muestreo ni semilla de datos; no se fijó otra semilla del backend ni límite de tiempo.

Cálculos ejecutados desde scratch temporal `trip_phase_a.py` y `trip_phase_a_extra.py`, con `python -B`, PYTHONPATH a src, SHOW_PLOTS=0 y caché Matplotlib fuera del repo. El primero enumera estados/polítopos y contrasta 40 resoluciones y tres adversarios; el segundo contrasta repeticiones, pisos, integración, clase de prueba e inválidos. La instrumentación de contexto solo guarda/delega `aplicar`; no parchea el modelo. El núcleo independiente de reproducción está en §6.6 y todos los datos/parámetros en §6.1–6.5.

Verificación final: se ejecutó el núcleo del oráculo extraído del propio documento y reprodujo los ocho valores L1 indicados (tres radios y un piso por modalidad). Se comprobaron los **50 enlaces** relativos y sus referencias de línea, sin destinos inexistentes. La comparación SHA-256 de **123 archivos** de src/tests/specs/docs anteriores a este documento no detectó cambios. `git status --short` conserva los cambios previos y añade únicamente `docs/trips_solver.md`; `git diff --check` no detectó errores de whitespace en el diff versionado y emitió el aviso LF/CRLF del test modificado previamente por el usuario.

| Requisito | Estado de Fase A / evidencia |
|---|---|
| TRIP-01 | Documentado y contrastado: §2 y árbol/IDs de §6. |
| TRIP-02 | Reconstruido: §3, dominios, balances, contabilidad y límites reales. |
| TRIP-03 | Diecisiete implementaciones productivas y auxiliar documentadas en §4; ejemplos por modalidad en §6. |
| TRIP-04 | Contrastado con None/vacío/B previo/BUY y SELL, parcial histórico y snapshots (§5–6). |
| TRIP-05 | Estructura no anticipativa y separación de inventarios contrastadas; causalidad global fuera de esta evidencia (§3.4,6.4). |
| TRIP-06 | Salidas/status/precisión documentados; auditor por eventos y distinción factible/óptimo (§3.5). |
| TRIP-07 | Suite actual ejecutada: 2 pasan, 1 error; métodos no descubiertos e indirecto bloqueado registrados (§7). |
| TRIP-08 | Cuarenta instancias con óptimo independiente, seis magnitudes auditadas y ejemplos T-01…T-12; no prueba exhaustiva de horizontes grandes. |
| TRIP-09 | Dual L1 y adversario primal por vértices, r=0/positivo, piso y optimización exterior separados (§4.17,6.2–6.3). |
| TRIP-10 | Propuesta concreta de Fase B, pendiente de aprobación; sin tests nuevos (§8.2). |
| TRIP-11 | Fuentes, commit, entorno, comandos, errores y alcance de escritura conservados aquí. |

Único archivo creado/actualizado en esta tarea: **docs/trips_solver.md**. No se modificaron modelo, estrategias, árbol, mercado, radio, controladores, tests, otros docs, specs, datasets ni dependencias. Sin commits/push ni operaciones reales. Fase A entrega evidencia y pendientes; no cierra validación completa mientras persistan fallos y contratos sin decidir.
