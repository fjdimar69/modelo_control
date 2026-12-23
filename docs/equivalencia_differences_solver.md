# Equivalencia de DifferencesSolver y FullDifferencesSolver

## 1. Contrato aprobado y alcance

Implementación de [SPEC-006A v0.1](../specs/006-differences-strategies/spec-equivalencia-modelos.md), tras auditoría y autorización del propietario en esta conversación. Fecha: **19/12/2026**. Se aplican [AGENTS.md](../AGENTS.md) y los antecedentes [lp_model](lp_model.md), [formulación base](differences_solver.md), [auditoría de la familia](differences_solver_models.md) y [contabilidad de mercado](market.md).

**Actualización posterior aprobada:** §9 documenta la corrección numérica descubierta al ejecutar SPEC-006B. Amplía la autorización inicial exclusivamente para configurar SCIP en la construcción común de DifferencesSolver. Las secciones 2–8 conservan la evidencia de la entrega inicial; sus conteos, archivos modificados y afirmaciones de base intacta corresponden a esa entrega. Las ecuaciones, API y definición de EQC continúan vigentes.

Aclaraciones aprobadas posteriores al texto inicial de la especificación:

- En la aprobación inicial: **No modificar DifferencesSolver.** La ampliación posterior de §9 autoriza únicamente su configuración numérica de SCIP. Se mantienen los límites sobre estrategias existentes, DTO, Market, backtest y otros modelos.
- EQC debe existir como **variable dentro del LP de Full**, ligada por su definición, disponible para una posible ampliación futura. Actualmente no se utiliza como límite de protección ni en el objetivo.
- Para problemas comparables se exige el mismo valor óptimo, dentro de tolerancia. Se admiten decisiones y BN/PL/EQ distintos entre modelos cuando son óptimos alternativos: cada solución debe satisfacer el modelo común y su propia contabilidad en todos los nodos. No se añade desempate artificial.

No se declara equivalencia de objetivos por el solo hecho de que dos llamadas devuelvan resultados o errores. Se comparan estados reales, factibilidad, objetivo y contabilidad. MaximinFallo conserva un defecto independiente y no queda validada (§8).

## 2. Auditoría previa y diferencias corregidas

El Full anterior reconstruía la formulación dentro de `solve` y conservaba la API de una trayectoria. La auditoría se conserva como evidencia histórica en [differences_solver_models §4 y §10](differences_solver_models.md#4-fulldifferencessolver-formulación-diferencial-y-equityonclose); sus descripciones del código anterior no representan esta nueva implementación.

| Discrepancia anterior | Resolución implementada |
|---|---|
| Full recibía `trayectoria`, pero ABC y base reciben dos vectores. | Full recibe `trayectoria_acierto` y `trayectoria_fallo`, con los mismos defaults de BN/verbose que la base; ambos vectores llegan a la estrategia y al DTO. |
| Aplicación de estrategia y construcción de ProblemaSolver con keyword antiguo. | Se utiliza la firma vigente, sin conversión implícita de una trayectoria en dos. |
| Full omitía restricciones que anulan aperturas en todas las hojas. | Se reutiliza `_build_model` de la base, incluyendo esas restricciones. No se copia ni modifica su formulación. |
| Extracción duplicada: helper `_posicion_resultado` ausente y typo `instancia_apertura`. | Se llama a `_construir_resultado` de la base y se amplían exclusivamente las magnitudes `eq_close` del DTO devuelto. |
| Fallo al crear backend daba None en Full y RuntimeError en base. | La construcción heredada conserva el RuntimeError de la base. |
| Validación de longitud del único vector en Full. | Desaparece esa validación obsoleta; no se introducen validaciones nuevas de trayectorias que la base no imponga. |

Se reprodujo antes de editar el error del test Full: `TypeError: EstrategiaMaximizarAcierto.aplicar() got an unexpected keyword argument 'trayectoria'`. La suite previa dio **2 tests, 1 pasado y 1 error, .641 s**, salida 1.

## 3. Implementación, API y ciclo de vida

Código: [FullModelContext:11](../src/lp_model/full_differences_solver.py#L11), [construcción:26](../src/lp_model/full_differences_solver.py#L26), [solve:39](../src/lp_model/full_differences_solver.py#L39).

`FullModelContext` es una dataclass derivada de `ModelContext` que añade `EQC: Dict[Tuple[int,str], pywraplp.Variable]`. No se añade ningún campo a la clase base ni a sus DTO. El contexto conserva el mismo backend, variables, helpers y restricciones comunes; añade sus propias variables/igualdades EQC.

Full hereda constructor, setters y carga de posiciones. Su API pública es:

```python
solve(trayectoria_acierto: List[float], trayectoria_fallo: List[float],
      bn_acumulado: float = 0.0, verbose: bool = False)
```

Devuelve `(ProblemaSolver, ResultadoSolver)` para OPTIMAL/FEASIBLE y None para otros estados. Las excepciones de construcción o estrategia se propagan. FEASIBLE se conserva por compatibilidad de API, pero no se acepta como prueba de equivalencia óptima.

Secuencia:

1. `Full._build_model` llama a `super()._build_model(B, verbose)` y añade EQC antes de aplicar estrategia o resolver.
2. `solve` entrega a la estrategia el mismo LP, EQ, N, dos vectores y `bool(posiciones_pasadas)` que la base.
3. Resuelve y examina el status real, con la misma política de aceptación de la base.
4. Construye el DTO de entrada de dos trayectorias y utiliza la extracción común de la base.
5. Mediante `dataclasses.replace`, incorpora el valor resuelto/redondeado de EQC en las magnitudes de acierto. En fallo conserva None. Posiciones, cierres y restantes magnitudes son los de la extracción común.

Solo se mantiene en Full la pequeña coordinación de resolución/extracción necesaria para transportar su contexto EQC local. No se modifica la firma de extracción base; la extracción de Full utiliza el diccionario EQC del contexto, sin buscar variables por nombre ni almacenar el contexto en estado mutable de la instancia. Cada llamada crea un LP nuevo, incluidas sus EQC. Construcción matemática y extracción de posiciones tienen una fuente de verdad: DifferencesSolver.

Ejemplo de uso con datos preparados por el consumidor:

```python
solver = FullDifferencesSolver(spread=spread, estrategia=estrategia)
solver.set_precio_inicial(precio_actual)
solver.set_precios(precios_acierto, precios_fallo)
# Omitir esta carga si no hay posiciones pendientes.
solver.add_posiciones_pasadas(posiciones_lp)
par = solver.solve(trayectoria_acierto, trayectoria_fallo,
                   bn_acumulado=bn_anterior)
# Si hay resultado: par[1].eq_on_close(k, 'a').
```

No hay fallback al keyword antiguo `trayectoria`. El test Full existente se migra pasando explícitamente su vector original a ambos argumentos; su estrategia ignora esos valores. Se mantienen sus precios, nombre y aserciones. MockStrategy, auxiliar antigua no utilizada por ese test, no se adapta ni sustituye a la estrategia productiva.

### 3.1 Acceso a EQC desde las estrategias

**Las estrategias pueden acceder a las variables EQC mediante el argumento `lp` de `SolverEstrategia.aplicar`.** No reciben directamente el diccionario `FullModelContext.EQC`: la firma de la interfaz sigue siendo la misma. Full crea las variables antes de invocar `aplicar`, por lo que la estrategia puede localizarlas con `lp.LookupVariable(f'EQC{k}a')` y utilizarlas en expresiones o restricciones antes de resolver.

Los nombres son `EQC1a`, …, `EQCNa`, solo para nodos de acierto con k=1…N. No hay variable EQC de raíz ni de fallo. En el modelo base DifferencesSolver no existen estas variables y la búsqueda devuelve `None`. Por ello, una estrategia que necesite EQC debe tratar explícitamente su ausencia; no debe omitir silenciosamente una restricción obligatoria.

Ejemplo ilustrativo dentro de `aplicar`, con k y piso definidos por la estrategia; no se incorpora a ninguna estrategia actual:

```python
eqc = lp.LookupVariable(f'EQC{k}a')
if eqc is None:
    raise ValueError('Esta estrategia requiere una variable EQC de FullDifferencesSolver.')
lp.Add(eqc >= piso)
```

Se utiliza la **variable LP**, no `eq_close` del DTO ni `solution_value()` antes de resolver. El acceso por nombre depende de los nombres documentados; el solver Full utiliza su diccionario de contexto para la extracción.

Actualmente ninguna estrategia productiva encontrada utiliza EQC para añadir límites o modificar el objetivo. Si una estrategia futura lo hace, puede cambiar la región factible y el valor óptimo respecto a DifferencesSolver: la equivalencia demostrada en §4 corresponde al caso sin esas restricciones u objetivos adicionales.

## 4. Formulación común, EQC y proyección

Se conserva íntegramente [la formulación base](differences_solver.md#4-formulación-base-implementada): aperturas/cierres, discretización, disponibilidades mediante balances por ruta, contabilidad raíz/futura y aperturas terminales nulas. No se cambian signos, escala o límites. Las anomalías compartidas de propagación de `spread/lots_max/pip_size` permanecen fuera del alcance.

Con B como BN realizado antes de raíz y π(k,s) como ruta de aciertos previos hasta el nodo:

\[
EQ_0=B+BN_0+PL_0,\qquad
EQ_{k,s}=B+BN_0+\sum_{u\in\pi(k,s)}BN_u+PL_{k,s}.
\]

Para cada acierto k=1…N se añade una variable continua libre:

\[
EQC_{k,a}\in\mathbb R,\qquad
EQC_{k,a}=EQ_{k,a}-C_{k,a}.pl(P_{k,a})-V_{k,a}.pl(P_{k,a}).
\tag{EQC}
\]

Los dos términos excluidos son el PL de las nuevas aperturas del propio nodo, calculados por las mismas clases de posiciones. Algebraicamente, EQC conserva B, BN0, realizado de la ruta y PL remanente de aperturas anteriores. No obliga a cerrar remanentes ni traslada PL a BN. Sus unidades son las de EQ: lotes × puntos internos. No se calcula en raíz ni fallos.

En acierto final las aperturas nuevas son cero, por lo que EQC=EQ. En aciertos intermedios con nuevas aperturas y spread positivo, EQC>EQ. No debe calcularse a partir del DTO ya redondeado: la igualdad utiliza variables y expresiones LP originales y se extrae su valor resuelto.

Sean x todas las variables comunes y F su conjunto factible con una estrategia que respeta el contrato común. Full construye:

\[
F_{Full}=\{(x,z):x\in F,\ z=h(x)\},\qquad J_{Full}(x,z)=J(x).
\]

Cada x factible admite una extensión única z=h(x), sin cotas finitas adicionales sobre z. Recíprocamente, toda solución Full satisface las mismas restricciones comunes. En consecuencia `proj_x(F_Full)=F`, con igual factibilidad y valor óptimo cuando este existe. Las estrategias actuales invocables A/Custom no utilizan EQC en su objetivo o límites; sus funciones permanecen intactas.

Esta justificación es estructural, no una inferencia de una batería finita. No cubre futuras estrategias que utilicen EQC para restringir el modelo o cambiar el objetivo: esa ampliación podría romper la equivalencia por decisión explícita. El contexto EQC permite dicha ampliación sin fingir que sus variables son medidas calculadas únicamente después de resolver.

## 5. Trayectorias y operaciones anteriores

Se transmiten ambos vectores sin alterarlos ni añadir pisos nuevos. MaximizarAcierto ignora sus valores y maximiza suma simple EQa; Custom sustituye localmente acierto por piso constante 1 y maximiza suma simple EQf. Ninguna usa el flag de posiciones en su cuerpo activo. La propiedad `escenario_trayectoria` no introduce restricciones por sí sola. El comportamiento efectivo de estrategias se mantiene, aunque difiera de comentarios antiguos.

Previas BUY/SELL conservan ticket, apertura original y lote pendiente. El [adaptador](../src/mcpa/adaptador_lp.py#L23) utiliza `lots_open`; un cierre histórico ya está reflejado en ese remanente y en B, no se carga como un cierre futuro adicional. El fixture P2 contiene BUY .02 a 1.24950, SELL .03 a 1.25050 y B=.30, equivalente al estado pendiente descrito en [D03](differences_solver.md#62-con-operaciones-anteriores-y-cierres-parciales-históricos). No se repite aquí una nueva prueba de Market/Adaptador: se comprueba la resolución con esos datos de entrada.

Cada ruta concilia `L_i=cierre_raíz+sum(cierres_futuros_de_la_ruta)` por posición. La auditoría por eventos verifica cierre disponible, inventario terminal, beneficios al precio real de cada evento y no doble contabilización. Sin previas y B≠0, la bandera sigue siendo False. Dos resoluciones sin nueva carga conservan posiciones/B y crean contextos independientes. Se mantiene la semántica acumulativa de `add_posiciones_pasadas`: llamar de nuevo para cargar la misma posición la duplica; no se introduce deduplicación silenciosa.

## 6. Pruebas ejecutadas y oráculos

Archivo nuevo: [test_equivalencia_modelos.py](../tests/differences_solver/test_equivalencia_modelos.py). Cada comparación crea cotizaciones, posiciones, instancia de estrategia y modelo independientes. Los wrappers observan el contexto, variable objetivo y retorno real de Solve de la API pública: no sustituyen el cálculo del backend ni la estrategia.

El oráculo N=1 enumera en Decimal todas las cantidades raíz .00… .10 y cierres previos .00…L. Las hojas quedan determinadas por balance. Evalúa independientemente beneficios bid/ask y desigualdades efectivas A/Custom, y conserva todos los calendarios óptimos. No llama al constructor, `Posicion.pl` ni a Solve para producir expectativas.

El auditor de cada solución reconstruye rutas y eventos desde cantidades recuperadas, con cotizaciones y beneficios Decimal independientes. Comprueba límites, rejilla, disponibilidad, cierre terminal, cada PL/BN/EQ sin redondear, desigualdades de estrategia y objetivo. Verifica además posiciones/cierres del DTO, lados bid/ask y redondeo de magnitudes. Para Full contrasta EQC contra esa contabilidad excluyendo las aperturas propias.

Tolerancias: absoluta **1e-6** en magnitudes/objetivo/cota, **1e-8 lotes**, y 1e-6 unidades de .01 al comprobar rejilla. Son pequeñas frente al paso de decisión y escala de estos fixtures, manteniendo margen sobre residuos binarios. DTO: redondeo de la variable resuelta a dos decimales y distancia al oráculo ≤.005+1e-6 para EQC. No se elevan tolerancias para ocultar divergencias.

| Método nuevo | Datos y finalidad | Resultado |
|---|---|---|
| `test_optimos_n1_con_oraculo_exhaustivo_y_alternativas` | A/Custom, sin previas B=0/3 y con P2 B=.30. Enumera óptimo y conjunto de calendarios; cada solución devuelta debe pertenecer al conjunto óptimo. P2/Custom tiene tres calendarios, no se exige uno concreto. | Pasó, ambos modelos en todas las modalidades. |
| `test_horizonte_dos_y_eqc_con_aperturas_intermedias` | A/Custom, N=2, sin previas y con P1 BUY/SELL .01, B=.30. Comprueba todas las rutas; EQC intermedio no trivial, terminal igual a EQ y coeficiente objetivo de cada EQC cero. | Pasó. |
| `test_infactibilidad_con_status_real` | Custom con raíz/hojas planas y spread .00012; A con BUY previa .015 no representable en rejilla .01. | Ambos modelos: status 2 INFEASIBLE y None en los dos casos. |
| `test_trayectorias_y_bandera_se_transmiten_sin_cambios` | Ta=[123], Tf=[-456], A, B=3, sin/con previas. Observa argumentos y DTO; verifica flag False sin inventario pese a B≠0. | Pasó. |
| `test_repeticion_con_contextos_independientes` | Dos resoluciones consecutivas por modelo, A, N=2, P2, B=.30. Misma carga; distinto LP, mismo número de variables/restricciones, objetivo y datos pendientes intactos. | Pasó. |
| `test_optimos_alternativos_sin_spread` | N=1, todos los bid/ask iguales a 1.25, A, sin previas/B=0. Las 121 parejas raíz son óptimas de valor cero; se audita la elegida sin exigir vector concreto. | Ambos OPTIMAL, objetivo 0 y contabilidad válida. |
| `test_eqc_es_variable_ligada_antes_de_resolver` | N=1 A: en el contexto de prueba se añade EQC1a≤0 antes de Solve. Objetivo resultante 0 y EQC=EQ terminal prueban variable ligada disponible para restricciones. | Pasó. Esta restricción solo existe en el test, no en la implementación productiva. |
| `test_maximin_conserva_el_error_conocido_sin_parchear_estrategia` | N=1 Maximin, sin/con previas, ambas clases. | Caracterización pasada: NameError por `trayectoria`. **No es validación funcional de Maximin.** |

Datos comunes de los casos direccionales: raíz 1.25000/1.25012; acierto 1.25100 y fallo 1.24900, ask=bid+.00012. Para N=2: acierto 1.25200 y fallo 1.25000. Sin aleatoriedad en datos ni muestreo; no se configura semilla interna del backend.

| Modalidad | A: óptimo base = Full | Custom: óptimo base = Full | Evidencia independiente |
|---|---:|---:|---|
| N=1, sin previas, B=0 | 8.80 | -2.24 | Enumeración actual completa, 121 calendarios cada caso. |
| N=1, sin previas, B=3 | 11.80 | 3.00 | Enumeración actual completa, 121 calendarios cada caso. |
| N=1, P2, B=.30 | 13.24 | 2.44 | Enumeración actual completa, 1452 calendarios cada caso; tres óptimos Custom. |
| N=2, sin previas, B=0 | 33.68 | -1.48 | Objetivos de enumeración histórica SPEC-005A; ahora status OPTIMAL, cota coincidente y auditoría independiente por eventos en ambas clases. |
| N=2, P1, B=.30 | 39.80 | 1.36 | Mismo alcance: referencia histórica + comprobación actual de solución/cota. No se repite enumeración global N=2. |

En todas las resoluciones factibles auditadas se exige status **0 OPTIMAL** y coincidencia objetivo/BestBound a tolerancia. No se interpreta el redondeo del DTO como certificado. La igualdad de objetivo se acompaña de la prueba de proyección y factibilidad/contabilidad de cada plan; no se asume que los vectores elegidos por el backend sean idénticos.

Regresión existente: el test Full conserva sus aserciones y ahora pasa con la API de dos trayectorias; el test base de cinco pasos pasa sin modificación. El caso Full registra EQ1a=8.80, EQC1a=8.80 y EQ1f=-11.20, eq_close de fallo None. Su fixture original tiene spread raíz .00812 y cotizaciones float; no se corrigen ni normalizan esos datos en esta tarea.

## 7. Comandos, entorno y revisión

Referencia Git: rama `main`, HEAD **5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18**, con cambios previos del usuario, incluidos movimientos de tests y documentos/specs sin seguimiento. Raíz verificada con excepción safe.directory solo por comando, sin reconfigurar Git.

Entorno consultado y ejecutado: Windows, `env311/Scripts/python.exe`, Python **3.11.2**, OR-Tools **9.15.6755**, SCIP **10.0.0**, SoPlex **8.0.0**. No se instala ninguna dependencia ni se conecta a cuentas reales.

Desde la raíz, PowerShell:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH=Join-Path (Get-Location) 'src'
$env:MPLBACKEND='Agg'
$env:MPLCONFIGDIR=Join-Path $env:TEMP 'modelo-control-mpl'
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p '*test*.py' -v
```

El patrón incluye los archivos antiguos terminados en `_test.py` y el nuevo `test_equivalencia_modelos.py`. Resultado final: **10 tests en 3.053 s, OK, salida 0** (2 existentes + 8 nuevos; los métodos parametrizados internamente ejecutan múltiples modalidades). Primera ejecución tras implementación: 10 en 3.069 s, OK; se reforzó después la auditoría con cotas de cantidades/cierres y se repitió la suite. El aviso `FigureCanvasAgg is non-interactive` del test existente no produce fallo ni ventana; no se guarda imagen.

Solo cambian cuatro archivos: Full, la invocación del test Full, el nuevo test de equivalencia y este informe. La comparación con la instantánea SHA-256 previa de fuentes/tests/specs/docs confirma **126 archivos existentes intactos**, incluido DifferencesSolver: únicamente cambian Full y la invocación del test Full y se crean los dos archivos acordados. Se revisan diff y whitespace de los cambios, incluidos archivos nuevos sin seguimiento; solo aparecen avisos de conversión LF/CRLF. No se modifican otros informes históricos ni la especificación, no hay commits/push/tags.

## 8. Estado de requisitos y pendientes

| ID | Estado y evidencia |
|---|---|
| EQV-01 | Implementado: misma firma de dos trayectorias y mismo constructor heredado, argumentos/DTO comprobados; no soporte del keyword antiguo. |
| EQV-02 | Implementado: `_build_model` común, restricciones terminales incluidas, base intacta y auditoría por eventos. |
| EQV-03 | Implementado: EQC en el LP, igualdades de definición, salida solo en aciertos; demostración de proyección y pruebas numéricas, incluido uso de variable antes de Solve. |
| EQV-04 | Comprobado en casos aprobados: BUY/SELL previas, remanentes, B, cierre raíz/futuro y repetición sin recarga. No se cambia el contrato acumulativo de carga ni se revalida todo Market. |
| EQV-05 | API común implementada; A/Custom ejecutadas sin alteración. **Pendiente funcional para MaximinFallo**, cuyo defecto preexistente se conserva según el límite de no modificar estrategias. MockStrategy antigua sigue siendo auxiliar incompatible y no utilizada. |
| EQV-06 | Estados reales OPTIMAL/INFEASIBLE comprobados; objetivo, cota, contabilidad, lotes y DTO auditados para cada solución, admitiendo alternativas. FEASIBLE y otros estados no se generan artificialmente ni se declaran validados. |
| EQV-07 | Suite de 10 métodos pasada: regresión, óptimos independientes N=1, sin/con previas, B no cero, infactibles, alternativas, EQC y persistencia. |
| EQV-08 | Este informe conserva contrato aprobado, auditoría, ecuaciones, comandos, resultados y límites. No se afirma equivalencia universal por pruebas finitas. |

La implementación de Full queda entregada bajo el contrato aprobado. No se declara cerrado íntegramente SPEC-006A mientras Maximin siga pendiente de decisión/corrección independiente o excepción explícitamente aprobada. No se modifica su nombre indefinido, no se inyecta un global para evitarlo y no se cambian sus objetivos o pisos. Tampoco se deduce validación completa del backtest, causalidad, rentabilidad o estabilidad formal.

## 9. Corrección numérica aprobada al ejecutar SPEC-006B

### 9.1 Alcance y diagnóstico

El propietario autorizó investigar la incidencia y después aprobó el plan concreto: impedir la multiagregación de SCIP, fijar ambos límites de gap a cero en la construcción común, rechazar explícitamente una configuración no admitida, añadir regresión y actualizar estos informes. Fecha: **19/12/2026**. Requisitos afectados: EQV-06/07/08 y E1-04/06/08 de [SPEC-006B](../specs/006-differences-strategies/spec-estrategia-01.md); se preservan EQV-01–05 y las estrategias existentes.

Dos incidencias independientes quedaron demostradas:

1. **Suboptimalidad:** N=1, sin previas/B=0 y piso −5.6 devuelve .96 con el backend predeterminado, frente al óptimo independiente 4.40. Fijar compra .05 y venta 0 produce un plan factible superior. El error se reproduce sin código del proyecto en dos variables continuas con selección binaria de lotes; impedir multiagregación recupera 4.40. No se identifica todavía la línea interna exacta responsable: la medida evita la ruta problemática observada.
2. **Parada por gap:** Base N=2 con previas alcanza los objetivos correctos 14.34 y 27.02, pero conserva distancias objetivo/cota superiores a 1e-6. OR-Tools v9.15 usa un gap relativo predeterminado de 1e-4 y traduce `SCIP_STATUS_GAPLIMIT` a `OPTIMAL`. Esto explica esos dos fallos de certificación; no son evidencia de planes subóptimos. Fuentes primarias: [valor predeterminado de OR-Tools](https://github.com/google/or-tools/blob/v9.15/ortools/linear_solver/linear_solver.cc#L1863) y [traducción de estados SCIP](https://github.com/google/or-tools/blob/v9.15/ortools/linear_solver/scip_interface.cc#L773).

Reproductor matemático mínimo, con x/y en lotes y cotizaciones del fixture:

```text
x,y ∈ {0,.01,…,.10}, representados por selectores binarios de suma uno
maximizar 88*x − 112*y
sujeto a −112*x + 88*y ≥ −5.6
```

La enumeración Decimal de las 121 parejas encuentra un único óptimo: x=.05, y=0, objetivo 4.40. Con valores predeterminados se obtiene x=.10, y=.07, objetivo .96. Desactivar todo el presolve también recupera 4.40, pero la corrección aprobada conserva las demás fases y solo impide multiagregación. Cambiar la discretización a un entero funciona en el diagnóstico, pero se descarta para esta entrega: no hace falta cambiar la formulación común.

### 9.2 Implementación y contratos preservados

Único cambio productivo de esta ampliación: [DifferencesSolver._build_model](../src/lp_model/differences_solver.py#L95), inmediatamente después de crear el backend y antes de crear variables. Se detecta el backend efectivo mediante `lp.SolverVersion().startswith('SCIP ')` y se aplica:

```text
presolving/donotmultaggr = TRUE
limits/gap = 0
limits/absgap = 0
```

Se comprueba el retorno de `SetSolverSpecificParametersAsString`: si es False se lanza `RuntimeError('No se pudo aplicar la configuración numérica de SCIP.')`, sin resolver ni continuar con valores predeterminados. Otros backends no reciben estos parámetros. Full hereda la configuración porque su construcción llama a la base; no se modifica su fuente ni se duplica la política en `solve`.

Los parámetros específicos se reaplican después de los parámetros comunes de MPSolver al resolver, por lo que gap=0 no queda sobrescrito por el predeterminado 1e-4: [orden de aplicación en OR-Tools v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/linear_solver/scip_interface.cc#L703). Se solicita cerrar la brecha sin cambiar tolerancias de factibilidad, coeficientes o pesos ni introducir límites de tiempo/nodos. No se altera la política pública existente OPTIMAL/FEASIBLE/None.

Las comparaciones de `MPModelProto` con y sin configuración son idénticas para ambos modelos, los tres objetivos y sin/con previas. En el fixture N=2 con previas hay 310 variables/104 restricciones en Base y 312/106 en Full. Las únicas dos variables/igualdades diferenciales siguen siendo EQC1a/EQC2a. Las configuraciones del backend no forman parte del modelo matemático exportado; esta comprobación se acompaña de oráculos y auditoría de las soluciones, no se usa como prueba aislada de corrección numérica.

### 9.3 Pruebas y resultados

Nuevo archivo: [test_configuracion_numerica_solver.py](../tests/differences_solver/test_configuracion_numerica_solver.py). Sus cuatro métodos comprueban:

| Método | Evidencia |
|---|---|
| `test_caso_minimo_con_oraculo_decimal` | Ambos modelos y tres modos; enumera 121 parejas, exige objetivo 4.40, compra .05/venta 0, piso activo −5.6, cota y contabilidad común/EQC. |
| `test_configuracion_rechazada_falla_antes_de_resolver` | Simula exclusivamente rechazo de parámetros; exige RuntimeError y ninguna llamada a Solve, en ambos modelos. |
| `test_otro_backend_no_recibe_parametros_scip` | CBC disponible en el entorno: ambos modelos alcanzan 4.40 y el setter específico no se invoca. No se declara validación general de CBC; en instalaciones sin CBC, el caso informa skip. |
| `test_configuracion_conserva_el_modelo_matematico` | Compara todos los campos de MPModelProto entre construcción configurada y construcción sin aplicación efectiva de parámetros; ambos modelos/modos, sin/con previas. No se resuelve el modelo sin configuración en esta prueba. |

Antes de cambiar código se ejecutó el nuevo archivo: **4 métodos en .413 s; 8 subtests fallidos; salida 1**. Se reprodujeron los seis objetivos .96 frente a 4.40 y las dos ausencias de RuntimeError. Después del cambio: **4 métodos en .357 s, OK, salida 0, sin skips**.

El diagnóstico anterior en memoria había recorrido los 21 métodos: 20 pasados y un error de Tcl en el test gráfico, en 228.985 s. Al repetir ese método con `MPLBACKEND=Agg` pasó en 1.700 s. Son datos diagnósticos; la entrega se contrasta ejecutando el código modificado sin parches en los métodos productivos y con Agg desde el principio.

Entorno y referencia: HEAD **5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18**, con cambios locales previos; Python 3.11.2, OR-Tools 9.15.6755, SCIP 10.0.0 y SoPlex 8.0.0. Se conserva el comando de §7 con patrón `*test*.py`, `PYTHONPATH=src`, `-B`, `PYTHONDONTWRITEBYTECODE=1`, Agg y configuración Matplotlib en TEMP. Incluye los 10 métodos anteriores, los 11 de estrategia y los 4 de configuración: 25 métodos parametrizados.

**Resultado integrado del código modificado: 25 métodos en 121.344 s, OK, salida 0; cero fallos, errores o skips.** Se ejecuta:

```powershell
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p '*test*.py' -v
```

El caso mínimo obtiene 4.40 en ambos modelos y los tres modos. Para N=2, pisos [−5.6,−2.24], FINAL/SUMA/PONDERADA alcanzan **10.28/14.56/18.84** sin previas y **14.34/20.68/27.02** con previas .01/.01 y B=.30. Se comprueba cada solución contra los conjuntos óptimos independientes y la contabilidad por eventos, incluidas las dos soluciones cuya auditoría se detenía antes por la cota. Full conserva sus comprobaciones EQC. Los casos que distinguen modos, infactibles, independencia de acierto, ausencia de restricciones adicionales y repetición pasan también.

No se amplía la tolerancia de 1e-6 para objetivos/cotas/magnitudes ni la de 1e-8 para lotes. La extracción del DTO sigue redondeando a dos decimales; la auditoría utiliza primero los valores no redondeados. El aviso gráfico de Agg no produce fallo ni ventana.

### 9.4 Alcance de la corrección y límites

EQV-06 queda contrastado en los casos ampliados: estados, óptimos independientes, contabilidad y equivalencia con/sin previas para los tres modos. EQV-07 incorpora la suite de 25 métodos pasada. EQV-08 incorpora diagnóstico, configuración efectiva, pruebas antes/después, entorno y limitaciones. Los requisitos E1-04/06/08 inicialmente pendientes quedan comprobados para SPEC-006B; su matriz completa se registra en [el informe de estrategia §9](estrategia_maximizar_equity_con_trayectoria_fallo.md#9-corrección-aprobada-y-aceptación-actual).

La política evita la incidencia reproducida en SCIP 10.0.0 y solicita continuar la búsqueda sin parada por gap. No es una demostración de corrección universal del backend ni una resolución del defecto interno de SCIP. Puede aumentar el trabajo del solver y cambiar la elección entre óptimos alternativos; las ecuaciones y objetivos de las estrategias existentes se conservan. Ante una actualización del entorno deberán repetirse los oráculos y la regresión.

La ampliación solo cambia la configuración en la base, añade el test citado y actualiza este informe y el de la estrategia. No se modifican posiciones, discretización, estrategias, Full, DTO, Market, backtest, especificaciones o dependencias. Se preservan los cambios previos del propietario; sin commits, push ni tags. El NameError de MaximinFallo sigue fuera de alcance y no permite declarar cerrada íntegramente SPEC-006A; la equivalencia funcional aquí auditada cubre A/Custom y la nueva estrategia, con las limitaciones señaladas.

Revisión final frente a la instantánea SHA-256 tomada al iniciar esta ampliación: **131 de 134 archivos existentes bajo src/tests/docs/specs intactos**. Cambian exclusivamente DifferencesSolver y los dos informes; se crea un único archivo, el test de configuración. Se revisan el diff productivo, la sintaxis AST de los dos archivos Python afectados, los enlaces locales de ambos informes y los espacios finales; no se introducen problemas de esos tipos. Se conserva el espacio final preexistente en la línea 103 de la base y su estilo original sin salto final. `git diff --check` sale 0, con avisos de conversión LF/CRLF en archivos del workspace. No se repiten pruebas tras los ajustes documentales y de comentario porque no cambian instrucciones ejecutables.
