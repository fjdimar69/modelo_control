# EstrategiaMaxFallo

## Finalidad y contrato aprobado

`EstrategiaMaxFallo` exige un suelo de equity de acierto y maximiza la suma
ponderada del equity de fallo, dando mayor peso a los fallos cercanos.
Deriva de [SolverEstrategia](../src/lp_model/differences_solver_estrategias.py), se implementa en
[differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py) y se exporta desde
`lp_model`. No tiene parámetros de constructor ni modos seleccionables.

La formulación fue aprobada por el propietario: desigualdad `>=` en el suelo,
pesos decrecientes N,...,1, Ta obligatoria, Tf ignorada y validación en
DifferencesSolver y FullDifferencesSolver. Se siguió la skill
[create-differences-strategy](../.agents/skills/create-differences-strategy/SKILL.md).

```python
EstrategiaMaxFallo()

aplicar(self, lp, EQ, N, trayectoria_acierto, trayectoria_fallo,
        has_posiciones_pasadas) -> pywraplp.Variable
```

`escenario_trayectoria` devuelve `'a'`; `uso_trayectorias` devuelve
`{'a': 'suelo', 'f': 'ignorada'}`. La estrategia añade sus propias filas al
modelo y devuelve una variable objetivo continua libre, ligada mediante una
igualdad a la expresión ponderada y maximizada con `lp.Maximize`.

## Notación y unidades

- N cuenta instantes futuros; k=0 es la raíz actual.
- `EQ[(k,'a')]` es el equity de acierto y `EQ[(k,'f')]` el de fallo.
- Ta y Tf son trayectorias de límites de equity, no árboles de precios.
- `Ta[k-1]` corresponde al instante k. La trayectoria no incluye k=0.
- Se conservan las unidades actuales de EQ: puntos de cotización multiplicados
  por lotes. No se presupone divisa de cuenta ni se modifica la escala.

El nodo de fallo k representa el fallo tras el prefijo de aciertos 1,...,k-1.
Los nodos de fallo no constituyen una cadena de fallos consecutivos.

## Restricciones y objetivo

| ID | Ecuación | Instantes y condiciones |
|---|---|---|
| R01 | `EQ[(k,'a')] >= Ta[k-1]` | k=1,...,N. Incluye primer y último acierto. |
| R02 | `EQ[(k,'a')] >= EQ[(k,'f')]` | k=2,...,N. Excluye k=1 y raíz. |
| O01 | Maximizar `sum((N-k+1)*EQ[(k,'f')])` | k=1,...,N; pesos N,N-1,...,1, sin normalización. |

Por ejemplo, con N=3 se maximiza `3*EQ[1,f] + 2*EQ[2,f] + EQ[3,f]`.
Los pesos expresan prioridad temporal, no probabilidades. Para N=1 el objetivo
es `EQ[1,f]` y solo se añade R01, sin comparación entre escenarios.

No se añaden suelos en fallo, restricciones en raíz, monotonía, positividad,
mínimos incrementales ni términos de equity de acierto en el objetivo.
Los valores negativos de Ta son válidos y se conservan. Se permite igualdad
en R01 y R02: no se introduce una separación epsilon.

Las ecuaciones base de PL, BN y EQ, aperturas/cierres, discretización de lotes,
disponibilidad y liquidación por camino permanecen intactas. Véase la
[documentación de DifferencesSolver](differences_solver.md).

## Trayectorias y validaciones

Ta debe ser una secuencia de exactamente N números `numbers.Real`, sin
booleanos, todos representables como `float` finitos. Se aceptan listas y
tuplas, incluidos valores cero o negativos. Se rechazan textos, bytes,
diccionarios, iteradores, elementos None, complejos, NaN, infinitos y enteros
que desbordan float. Decimal no implementa Real: como en la estrategia existente
de suelo de fallo, no es un elemento admitido directamente. Los
[generadores de acierto](success_trajectories.md) aceptan Decimal como entrada
y devuelven listas float compatibles.

N debe ser un entero positivo, excluyendo booleanos. Todas las infracciones
del contrato anterior producen `ValueError` antes de añadir variables o filas
propias. Ta=None se rechaza explícitamente; `[0,...,0]` es un suelo real cero,
no ausencia de trayectoria. El solver construye su modelo base antes de llamar
a la estrategia; errores de precios pueden ocurrir antes de estas validaciones.

Tf se ignora completamente dentro de `aplicar`: no se indexa, valida ni modifica,
y puede ser None. El solver conserva en su DTO las trayectorias recibidas,
convirtiendo a tupla las presentes; eso no equivale a usarlas como restricción
ni amplía el contrato público a objetos no iterables.

La estrategia no calcula una Ta sustitutiva. El llamador suministra el suelo,
directamente o mediante los generadores existentes. Cada llamada usa el modelo
recibido y no guarda variables LP o trayectorias entre ejecuciones.

## Operaciones anteriores y modelos compatibles

Las reglas R01/R02/O01 son idénticas con y sin operaciones anteriores.
`has_posiciones_pasadas` conserva la firma pero no introduce condiciones.
Las operaciones pendientes y BN acumulado sí afectan a PL/BN/EQ y a los
balances del modelo base: no se eliminan ni se sustituyen por operaciones
ficticias. Al repetir resoluciones no se vuelven a cargar las mismas posiciones,
pues `add_posiciones_pasadas` acumula las recibidas.

La compatibilidad se verifica para DifferencesSolver y FullDifferencesSolver.
Full añade sus definiciones EQC; esta estrategia no las utiliza. Las pruebas
comparan objetivos y reconstruyen magnitudes comunes, permitiendo calendarios
alternativos. No exigen igualdad de variables exclusivas.

MultiDifferencesSolver queda fuera: su llamada con `trayectoria` no coincide
con la interfaz actual. No se ha modificado ni validado Multi ni TripsSolver.

## Ejemplo reproducible

Desde la raíz, con `src` en PYTHONPATH. Usa cotizaciones sintéticas, horizonte
de un instante y una instancia nueva por comparación; no conecta con mercado real.

```python
from decimal import Decimal
from common import Price
from lp_model import DifferencesSolver, EstrategiaMaxFallo
from lp_model.full_differences_solver import FullDifferencesSolver
from lp_model.posiciones import CompraPasada, VentaPasada
from trajectories import FlatSuccessTrajectory

spread = Decimal('0.00012')

def precio(bid):
    bid = Decimal(bid)
    return Price(bid, bid + spread)

ta = FlatSuccessTrajectory().create(1, 0.01, spread, Decimal('0.00100'))
for clase in (DifferencesSolver, FullDifferencesSolver):
    for con_previas in (False, True):
        modelo = clase(spread=spread, estrategia=EstrategiaMaxFallo())
        modelo.set_precio_inicial(precio('1.25000'))
        modelo.set_precios([precio('1.25100')], [precio('1.24900')])
        bn = 0.0
        if con_previas:
            modelo.add_posiciones_pasadas([
                CompraPasada(1, 'buy_previa', Decimal('1.24950'), .02),
                VentaPasada(2, 'sell_previa', Decimal('1.25050'), .03),
            ])
            bn = .30
        par = modelo.solve(ta, None, bn_acumulado=bn)
        if par is None:
            raise RuntimeError('No se obtuvo una solución admisible.')
        problema, resultado = par
        assert problema.uso_trayectorias == {'a': 'suelo', 'f': 'ignorada'}
        print(clase.__name__, con_previas, resultado.objetivo)
```

La API devuelve un par para estados OPTIMAL o FEASIBLE y None para otros
estados. El DTO no expone el status; las pruebas observan el estado real y exigen
OPTIMAL antes de leer o auditar valores. No infieren optimalidad solo de un par.

## Pruebas y trazabilidad

Archivo: [test_estrategia_max_fallo.py](../tests/differences_solver/test_estrategia_max_fallo.py).
Reutiliza los constructores y la observación de status de los tests existentes,
y el auditor contable independiente por eventos de
[auditoria_soluciones.py](../tests/differences_solver/auditoria_soluciones.py).

| Requisito | Cobertura |
|---|---|
| R01 | Coeficientes exactos, índices k=1 y k=N, igualdad y violaciones aisladas, suelos imposibles por API, ceros explícitos y validaciones sin mutación parcial. |
| R02 | Coeficientes exactos desde k=2, igualdad, infracción en cada instante, exclusión de k=1 y raíz; sin restricciones extra. |
| O01 | Pesos y signo de la definición, sentido de maximización, caso que distingue ponderación de suma simple y recomputación independiente de los EQ de fallo. |
| Integración | Ambos modelos, N=1/2/3, con y sin BUY/SELL previas y BN, estados OPTIMAL/INFEASIBLE, contextos nuevos y Tf ignorada. |

El oráculo N=1 enumera 121 parejas de lotes raíz y, con previas .02/.03,
los 12 calendarios de cierre en raíz: 1452 candidatos. Usa Decimal y precios
bid/ask, sin invocar las fórmulas de producción ni el backend para obtener
expectativas. Se comprueba también pertenencia al conjunto de calendarios
óptimos, sin imponer un desempate. Referencias sin previas ni BN: con Ta=[0]
el objetivo óptimo es 0; con Ta=[0.88], -1.12. En este último caso la compra
de .01 alcanza .88 en acierto y pierde 1.12 en fallo.

Para N=2/3 con precios planos y spread cero se conoce todo el equity a mano:
las aperturas nuevas no generan PL; con BUY .02 y SELL .03 previas y BN=.30
es 2.8 en cada nodo, y sin previas es .30. El objetivo es ese equity por
`N*(N+1)/2`. Los casos direccionales N=2/3 verifican contabilidad y equivalencia
de objetivos entre modelos, sin afirmar disponer de un oráculo exhaustivo.

Se mantienen tolerancias existentes: 1e-6 en EQ/objetivo/cota y 1e-8 en lotes,
además de las comprobaciones del auditor de la rejilla y del DTO redondeado.

Comando de la suite nueva, en PowerShell desde la raíz:

```powershell
$env:PYTHONPATH="$PWD/src"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/differences_solver -p 'test_estrategia_max_fallo.py' -v
```

### Resultados de la validación nueva

El 2026-12-22 se ejecutaron **13 tests, todos correctos**, en 36.968 s y con
código de salida 0. Entorno: Windows, `env311/Scripts/python.exe`, Python 3.11.2,
OR-Tools 9.15.6755, SCIP 10.0.0 y SoPlex 8.0.0. No se instalaron dependencias.
La primera ejecución, anterior a crear la clase, falló por la importación
inexistente de EstrategiaMaxFallo.

Se ejecutó el bloque completo del ejemplo: Differences y Full devolvieron
objetivo -1.12 sin previas y 3.44 con las previas indicadas. Esos casos se
contrastan también con el oráculo Decimal de los tests; son datos sintéticos,
no resultados de una evaluación de rentabilidad.

### Regresión y defecto previo ajeno a esta clase

Se ejecutó la regresión existente con este comando:

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/differences_solver"
& ./env311/Scripts/python.exe -B -m unittest test_equivalencia_modelos test_contrato_trayectorias_drawing test_configuracion_numerica_solver test_estrategia_maximizar_equity_con_trayectoria_fallo -v
```

Resultado: **27 tests en 538.393 s; 26 correctos y un fallo**, código de salida 1.
El único fallo es el caso descrito a continuación. No se ejecutó la suite global,
los tests antiguos de gráficos con patrón `*test.py`, experimentos ni backtest.

También se ejecutó por separado el caso previamente identificado como
incompatible con la formulación activa de otra estrategia:

```powershell
& ./env311/Scripts/python.exe -B -m unittest test_estrategia_maximizar_equity_con_trayectoria_fallo.TestEstrategiaEquity.test_restricciones_exactas_y_equity_decreciente -v
```

Este caso produjo **un fallo**, código 1: espera cuatro restricciones y recibe
seis (`AssertionError: 6 != 4`, línea 256). La estrategia existente añade las
dos comparaciones EQa>=EQf para k=2,3, que el test antiguo no cuenta. Además,
su fixture fija EQa<EQf en k=2, incompatible con esa restricción activa.
No se modificaron esa estrategia ni sus tests: la corrección del contrato y
la regresión ajena queda pendiente de autorización separada.

La comprobación de hashes SHA256 de 130 archivos existentes en src/tests/docs,
excluyendo las dos rutas aprobadas de exportaciones e inventario, no detectó
cambios. Se añadieron únicamente la clase, sus tests y este documento; se
ampliaron `lp_model/__init__.py` y `docs/differences_solver_models.md`.

## Limitaciones

Maximizar una suma de equities de fallo permite compensaciones entre escenarios;
no maximiza necesariamente su mínimo ni fija una pérdida máxima. La intención
de ganar poco arriesgando poco queda expresada mediante el suelo elegido y la
prioridad del objetivo, sin garantía de rentabilidad o riesgo bajo. Un suelo Ta
excesivo puede hacer infactible el problema. No se optimiza ni calibra Ta aquí.

No se modificaron las ecuaciones de los solvers ni otras estrategias,
generadores, dibujos, controladores, experimentos o backtest. No hay integración
automática ni evaluación experimental, ni commit o push.
