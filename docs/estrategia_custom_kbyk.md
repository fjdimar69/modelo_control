# EstrategiaCustomKbyK

## Finalidad e interfaz

`EstrategiaCustomKbyK()` maximiza exclusivamente el equity de fallo del primer
instante. Admite suelos opcionales e independientes de acierto y fallo. Deriva
de `SolverEstrategia` y se define en
[differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py).
No tiene parámetros de constructor ni modos de objetivo.

```python
from lp_model import EstrategiaCustomKbyK

estrategia = EstrategiaCustomKbyK()
# Contrato que invoca el solver:
# aplicar(lp, EQ, N, trayectoria_acierto, trayectoria_fallo,
#         has_posiciones_pasadas) -> pywraplp.Variable
```

Compatible con `DifferencesSolver` y `FullDifferencesSolver`, que comparten
este contrato. `MultiDifferencesSolver` conserva una interfaz antigua y queda
excluido. No se modifican los modelos, otras estrategias ni los generadores.

## Formulación aprobada

N es el horizonte positivo; k=1,...,N son instantes futuros y k=0 es la raíz.
A_k = EQ(k,a), F_k = EQ(k,f). Las listas Ta/Tf contienen exactamente N suelos,
con índice k-1 para el instante k, sin entrada de raíz. Se usan las unidades
existentes de EQ: puntos de cotización multiplicados por lotes, sin conversión
a divisa de cuenta. Los nodos de fallo son alternativas al camino de aciertos,
no una cadena de fallos consecutivos.

| ID | Expresión | Dominio y condiciones |
|---|---|---|
| R01 | A_k >= F_k | k=2,...,N; excluye k=1 y raíz. |
| R02 | A_k >= Ta[k-1] | k=1,...,N, solo si Ta no es None. |
| R03 | F_k >= Tf[k-1] | k=1,...,N, solo si Tf no es None. |
| R04 | F_k >= F_(k-1) | k=2,...,N, mediante `SolverEstrategia.restriccion_equities_fallo_crecientes(lp, EQ, N)`. |
| R05 | A_k >= [-50, 0, 0, 0, 0][k-1] | k=1,...,min(N,5), adicional a Ta. |
| O01 | Maximizar F_1 | Sin suma, pesos ni objetivo secundario. |

La variable continua libre `ObjetivoFalloInicial` se liga mediante igualdad a
F_1, se maximiza y se devuelve a través de `aplicar`. Con N=1, R01 no añade
restricciones; R02/R03 siguen aplicándose si sus trayectorias están presentes.
R04 exige crecimiento no estricto del fallo entre pasos consecutivos desde
k=1 hasta k=N, sin incluir la raíz. El método de la base es opcional: solo
añade restricciones cuando una clase derivada lo llama. R05 impone
la trayectoria de acierto fija `[-50, 0, 0, 0, 0]` en los pasos existentes
hasta k=5, incluso si Ta es None. Para N>5 no añade suelos fijos posteriores.
No se añaden suelos en raíz ni comparación A_1>=F_1.

Con y sin operaciones anteriores se aplican las mismas reglas particulares.
El flag `has_posiciones_pasadas` se conserva en la firma; las posiciones y BN
afectan a las ecuaciones base de PL/BN/EQ y balances. Esas ecuaciones, la rejilla,
las aperturas/cierres y las liquidaciones permanecen intactas. Véase
[DifferencesSolver](differences_solver.md).

## Trayectorias y validaciones

Ta y Tf pueden estar ambas ausentes, ambas presentes o solo una presente.
None omite exclusivamente el suelo recibido correspondiente; el suelo fijo
R05 sigue aplicándose. `[0,...,0]` impone un
suelo cero. También se permiten suelos negativos. No se calcula ninguna
trayectoria dentro de la estrategia ni se modifican las entradas.

N debe ser int positivo, excluyendo bool. Cada trayectoria presente debe
ser una secuencia (lista o tupla, por ejemplo) de N elementos `numbers.Real`,
sin booleanos, convertibles a float finito. Se rechazan textos, iteradores,
elementos None, Decimal, complejos, NaN, infinitos y desbordamientos. Se sigue
el contrato de las estrategias existentes; los generadores aceptan Decimal
en sus parámetros y producen listas float compatibles.

Las entradas inválidas producen ValueError antes de añadir filas o variables
propias o cambiar metadatos. Esto incluye errores en Tf después de una Ta válida.
Las trayectorias no se sustituyen silenciosamente por ceros.

`escenario_trayectoria` devuelve `'f'` como referencia histórica de un único
escenario. `uso_trayectorias` devuelve una copia del uso de la última aplicación
válida: `'suelo'` para cada trayectoria presente e `'ignorada'` cuando es None.
Antes de aplicar ambas figuran como ignoradas. Solo se conserva este metadato;
no se retienen variables ni expresiones LP entre llamadas.

## Ejemplo reproducible

Desde la raíz, configurar `PYTHONPATH` a `src`. Usar el entorno `env311`.

```python
from decimal import Decimal as D
from common import Price
from lp_model import DifferencesSolver, EstrategiaCustomKbyK

def precio(bid):
    bid = D(bid)
    return Price(bid, bid + D('0.00012'))

solver = DifferencesSolver(spread=D('0.00012'),
                           estrategia=EstrategiaCustomKbyK())
solver.set_precio_inicial(precio('1.25000'))
solver.set_precios([precio('1.25100'), precio('1.25200')],
                  [precio('1.24900'), precio('1.25000')])
solucion = solver.solve(trayectoria_acierto=[0.0, 0.88],
                       trayectoria_fallo=[-2.0, -2.0], bn_acumulado=0.0)
if solucion is not None:
    problema, resultado = solucion
    print(resultado.objetivo)  # Equity de fallo en k=1.
```

Se puede sustituir cualquiera de las listas por None para omitir sus suelos.
Para generar límites se pueden usar
[SuccessTrajectory](success_trajectories.md) y
[FailureTrajectory](failure_trajectories.md) fuera de la estrategia, pasando
su salida de `create(horizon, lot, spread, R)` a `solve`. El lote de referencia
del generador es independiente del límite de volumen del solver.

## Pruebas y límites

La incorporación de R04/R05 no se ha probado por petición del usuario.
Los resultados que siguen corresponden a la versión anterior a ese cambio.

[test_estrategia_custom_kbyk.py](../tests/differences_solver/test_estrategia_custom_kbyk.py)
vincula R01/R02/R03/O01 a comprobaciones de coeficientes, exclusión de raíz/k=1,
violación de cada restricción y aceptación de igualdad. Cubre las cuatro
combinaciones Ta/Tf, ceros frente a None, validación antes de modificar el LP,
tuplas, no mutación y llamadas independientes con cambios de metadatos.

Un problema de elección distingue O01 de una suma simple o ponderada. Un oráculo
Decimal enumera aperturas y cierres en horizonte 1 con y sin posiciones previas;
por ejemplo, sin suelos ni previas, maximizar F_1 permite vender .10 y obtener
8.8 en la fixture. La integración N=2 verifica estados, contabilidad por eventos,
suelos y objetivo en ambos modelos sin exigir calendarios idénticos ante empates.
Se comprueban también suelos imposibles en cada rama e instante.

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/differences_solver"
& ./env311/Scripts/python.exe -B -m unittest test_estrategia_custom_kbyk -v
```

Resultado del 2026-12-22, Python 3.11.2 del entorno env311: **11 tests
correctos en 18.575 s**, código 0, con el backend SCIP instalado.

Regresiones ejecutadas: los módulos `test_estrategia_max_fallo` (13 tests),
`test_equivalencia_modelos` (9), `test_contrato_trayectorias_drawing` (3) y
`test_configuracion_numerica_solver` (4) pasaron sus **29 tests**. Se ejecutó
también `TestEstrategiaEquity.test_restricciones_exactas_y_equity_decreciente`:
conserva el fallo previo `6 != 4` en la línea 256 de su archivo. No se modifica
el test ni la estrategia ajena para ocultarlo.

En la misma selección se escribió por error `test_api_y_seleccion_explicitA`,
lo que produjo un error de carga. El runner inicial registró 31 entradas en
39.122 s: 29 correctas, un fallo previo y ese error de selección. Se corrigió
la invocación, sin cambiar código, y se ejecutó:

```powershell
& ./env311/Scripts/python.exe -B -m unittest test_estrategia_maximizar_equity_con_trayectoria_fallo.TestEstrategiaEquity.test_api_y_seleccion_explicita -v
```

Resultado: **1 test correcto**, código 0. En total, los métodos reales de
regresión ejecutados suman **30 correctos y un fallo previo conocido**.
No se ejecutó la suite global ni pruebas de backtest. `git diff --check`
no detectó errores de whitespace; Git emitió avisos de conversión LF/CRLF
en archivos que ya tenían cambios locales.

Los suelos pueden causar infactibilidad. Maximizar F_1 no establece un límite
de pérdida para otros nodos ni garantiza rentabilidad. Los empates quedan al
backend: no se añade un desempate. Esta tarea no incluye experimentos, Word ni
backtest. El motor experimental actual exige una factoría para clases nuevas
no incluidas en su catálogo interno; no se modifica ese motor en esta tarea.
