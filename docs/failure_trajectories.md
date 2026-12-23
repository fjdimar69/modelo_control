# Generadores de trayectorias de fallo

Implementación de [SPEC-08](../specs/008-trayectorias_fallo/spec-failure_trajectories.md),
en [failure_trajectory.py](../src/trajectories/failure_trajectory.py), con exportaciones
públicas desde `trajectories`. Solo depende de la biblioteca estándar de Python.

## Trayectoria del controlador relativa al equity actual

`mcpa.trayectoria_fallo.TrayectoriaFalloPropuesta` implementa desde el
2026-12-23 el contrato aprobado `Tf[k-1] = round(eq_real + b[k-1], 4)`:
`b = [-1.12, -0.24, 0, 0, 0]`. Para horizontes menores usa el prefijo;
desde k=3 mantiene `eq_real`, también para horizontes mayores que cinco.
Con horizonte no positivo devuelve `[]`, como antes.

`eq_real` incluye beneficio realizado y flotante actual. La fórmula es la
misma con posiciones abiertas: no vuelve a valorarlas ni añade su PL.
Los precios y el instante no intervienen. No se modifican las entradas.
Los argumentos históricos `escalon_user`, `gamma`, `lotes_max`, `range_price`,
`spread` y `pip_size` siguen aceptándose para conservar los llamadores,
con sus conversiones y validación de gamma anteriores, pero ya no calibran
los desplazamientos. Estos son fijos en las unidades de equity del proyecto.

Pruebas: `tests/trayectorias/test_trayectoria_fallo_propuesta.py` contiene
7 tests de referencia, traslación positiva/negativa, horizontes, posiciones,
independencia de precios, compatibilidad del constructor y precisión.
También se ejecuta la regresión del controlador
`tests/backtest_trip/test_controlador_acierto_fallo.py`.
La fórmula no garantiza factibilidad con inventario ni valida un backtest
completo. No configura por sí misma la estrategia ni su modo de objetivo.

## Clases y parámetros

| Clase | Construcción | Comportamiento |
|---|---|---|
| `FailureTrajectory` | Abstracta, no instanciable | Declara `create` y centraliza validaciones y cálculo del suelo inicial. |
| `FlatFailureTrajectory` | `FlatFailureTrajectory()` | Repite el suelo inicial durante todo el horizonte. |
| `SteppedFailureTrajectory` | `SteppedFailureTrajectory(step)` | Incrementa el suelo con un escalón constante desde k=2. |

Las tres clases declaran la misma firma:

```python
create(horizon, lot, spread, R) -> list[float]
```

| Parámetro | Unidad y contrato |
|---|---|
| `horizon` | Número de instantes futuros N; `int` positivo, sin booleanos. |
| `lot` | Lotes de referencia; finito y no negativo. No supone una decisión del solver. |
| `spread` | Diferencia ask-bid en unidades de precio; finita y no negativa. |
| `R` | Magnitud del movimiento adverso en un paso, en precio; finita y no negativa. |
| `step` | Solo constructor de la escalonada: incremento en unidades de equity; obligatorio, finito y no negativo. |

Los parámetros numéricos aceptan `numbers.Real` (incluidos `int` y `float`) y
`decimal.Decimal`, también combinados. Se convierten explícitamente a `float`.
Se rechazan booleanos, cadenas, complejos y otros tipos incompatibles mediante
`TypeError`. Se usa `ValueError` para valores negativos, no finitos, horizontes
no positivos o cálculos que excedan el rango finito de `float`.
Los ceros son entradas válidas, sin sustituciones por valores predeterminados.

## Unidades y fórmulas

El proyecto utiliza puntos de cotización multiplicados por lotes para estas
magnitudes de equity. Un punto es `q = 0.00001` unidades de precio, una décima
de pip convencional en EUR/USD. No se expresa aquí una conversión a euros,
dólares ni otra divisa de cuenta.

`common.Price` conserva cotizaciones `Decimal`, pero `common` no ofrece una
función de conversión de precio a equity. Según el plan aprobado, el nuevo módulo
centraliza la escala en `_QUOTE_POINT` y el cálculo en `_initial_floor`, con la
misma operación que las posiciones de [lp_model](../src/lp_model/posiciones.py).
No importa esas posiciones ni depende de sus solvers. No cambia `common`.

```text
loss_reference = ((R + spread) / q) * lot
Tf[1] = -loss_reference

Plana:       Tf[k] = Tf[1]
Escalonada:  Tf[k] = Tf[1] + (k - 1) * step
             k = 1, ..., N
```

`spread` y `R` siempre entran en precio; no deben convertirse a puntos antes de
llamar a `create`. `step` ya está en equity y no se divide por `q`.
Con `R=0.00100`, `spread=0.00012`, el suelo inicial es `-11.20` para `lot=0.10`
y `-1.12` para `lot=0.01`.

El resultado es una lista nueva de N `float`, compatible con el contrato numérico
de la estrategia consumidora actual. El índice Python 0 corresponde a k=1 y el
índice N-1 a k=N. No contiene k=0 ni `None`. Cada llamada es determinista e
independiente; modificar una lista devuelta no afecta a las llamadas posteriores.
No se redondean los resultados: pueden verse residuos de representación binaria.

## Ejemplos de uso

Con `src` en `PYTHONPATH`:

```python
from decimal import Decimal
from trajectories import FailureTrajectory, FlatFailureTrajectory, SteppedFailureTrajectory

flat = FlatFailureTrajectory()
tf = flat.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)
# Aproximadamente: [-1.12, -1.12, -1.12, -1.12, -1.12]

stepped = SteppedFailureTrajectory(step=0.50)
tf = stepped.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)
# Aproximadamente: [-1.12, -0.62, -0.12, 0.38, 0.88]

# También acepta Decimal; el resultado sigue siendo list[float].
tf = SteppedFailureTrajectory(Decimal('0.25')).create(
    horizon=5, lot=Decimal('0.01'), spread=Decimal('0.00012'), R=Decimal('0.00100')
)
# Aproximadamente: [-1.12, -0.87, -0.62, -0.37, -0.12]

assert isinstance(flat, FailureTrajectory)
assert flat.create(1, 0, 0, 0) == [0.0]
assert SteppedFailureTrajectory(0.5).create(3, 0, 0, 0) == [0.0, 0.5, 1.0]
```

| step, con Tf[1]=-1.12 | k=1 | k=2 | k=3 | k=4 | k=5 |
|---:|---:|---:|---:|---:|---:|
| 0.00 | -1.12 | -1.12 | -1.12 | -1.12 | -1.12 |
| 0.25 | -1.12 | -0.87 | -0.62 | -0.37 | -0.12 |
| 0.50 | -1.12 | -0.62 | -0.12 | 0.38 | 0.88 |
| 0.75 | -1.12 | -0.37 | 0.38 | 1.13 | 1.88 |
| 1.00 | -1.12 | -0.12 | 0.88 | 1.88 | 2.88 |

## Límites

El suelo inicial representa el negativo de una pérdida de referencia aislada,
incluido el spread. No incorpora BN previo, posiciones anteriores, comisiones
adicionales ni margen. No es una pérdida máxima garantizada, un límite global
de cartera, una predicción de EQf ni una garantía de factibilidad.

El escalón lo elige el consumidor; no se optimiza ni adapta. No hay salto
automático a cero en k=2 ni saturación al alcanzar valores positivos. Estos
generadores aún no están integrados en backtest, controladores o experimentos.
La escala fija corresponde al contrato inspeccionado; otros instrumentos o
escalas requieren una decisión explícita antes de reutilizarlos.

## Pruebas

[test_failure_trajectory.py](../tests/trayectorias/test_failure_trajectory.py)
implementa los casos FT-01 a FT-21, identificados en los nombres de los métodos.
Añade comprobaciones de entradas Decimal/mixtas, desbordamientos e importación
aislada sin cargar solvers, controladores ni simulación de mercado.
Las comparaciones de ejemplos usan tolerancia absoluta `1e-12` y relativa cero:
admite el error binario de las pocas operaciones de los ejemplos sin ocultar
errores de escala o de índice. Firmas, longitudes, tipos e independencia se
comprueban de forma exacta.

Desde la raíz, en PowerShell, con el entorno existente:

```powershell
$env:PYTHONPATH="$PWD/src"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/trayectorias -p 'test*.py' -v
```

No se necesitan datos externos, paquetes adicionales ni un backend de optimización.

### Verificación de la implementación (2026-12-22)

Entorno utilizado: Windows, `env311/Scripts/python.exe`, Python 3.11.2.
El comando anterior ejecutó **24 tests, todos correctos**, incluidos FT-01 a
FT-21. La ejecución inicial, antes de crear el paquete, falló por
`ModuleNotFoundError: No module named 'trajectories'`; la ejecución posterior
a la implementación finalizó con código 0. Se ejecutó también el bloque de uso
de este documento, incluidas sus aserciones, con resultado correcto.

Regresión acotada de pruebas existentes, sin modificar sus archivos:

```powershell
$env:PYTHONPATH="$PWD/src"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/tree/following_tree -p 'test*.py' -v
```

Resultado: **30 tests correctos**, código 0. No se ejecutó la suite global,
backtests, solvers ni experimentos de factibilidad; esta verificación no certifica
la integración futura de los generadores ni la factibilidad de sus suelos.
