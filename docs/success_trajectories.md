# Generadores de trayectorias de acierto

Implementación de [SPEC-009](../specs/009-trayectorias_acierto/spec-success_trajectories.md)
en [success_trajectory.py](../src/trajectories/success_trajectory.py), con
exportaciones desde [trajectories](../src/trajectories/__init__.py).

## Finalidad y jerarquía

Una trayectoria `Ta` representa límites inferiores propuestos para el equity
de acierto en k=1..N. Si una estrategia utiliza esa entrada como suelo, el
contrato es `EQ(k,'a') >= Ta[k-1]`, donde `k-1` es el índice Python.
`Ta` es una entrada determinista: no es el equity calculado por el modelo,
una predicción ni una garantía de factibilidad.

```mermaid
classDiagram
    class SuccessTrajectory {
        <<abstract>>
        +create(horizon, lot, spread, R) list
        #_initial_floor(lot, spread, R) float
    }
    class FlatSuccessTrajectory {
        +create(horizon, lot, spread, R) list
    }
    class SteppedSuccessTrajectory {
        -float _step
        +SteppedSuccessTrajectory(step)
        +create(horizon, lot, spread, R) list
    }
    SuccessTrajectory <|-- FlatSuccessTrajectory
    SuccessTrajectory <|-- SteppedSuccessTrajectory
```

`SuccessTrajectory` usa `ABC` y `@abstractmethod`; no se puede instanciar.
`FlatSuccessTrajectory()` no necesita argumentos. El constructor de
`SteppedSuccessTrajectory(step)` exige un escalón explícito.

## Firma, parámetros y unidades

Las tres clases declaran exactamente la misma firma y anotaciones que fallo:

```python
create(self, horizon: int, lot: Numeric, spread: Numeric, R: Numeric) -> list[float]
```

| Parámetro | Significado y unidad |
|---|---|
| `horizon` | Número de instantes futuros N; `int` positivo, sin booleanos. |
| `lot` | Lotes de referencia; no presupone el lote que decidirá un modelo. |
| `spread` | Diferencia ask-bid en unidades de precio. |
| `R` | Magnitud del movimiento favorable en un paso, en unidades de precio. |
| `step` | Solo constructor de la escalonada: incremento en las unidades de equity de Ta. |

`Numeric` es el alias existente `Union[Real, Decimal]`. lot, spread, R y step
deben ser finitos y no negativos; admiten `int`, `float`, `Decimal` y mezclas.
Se convierten explícitamente a `float`. La trayectoria devuelta es una lista
nueva de N `float`, sin k=0 ni elementos `None`: índice 0 corresponde a k=1 e
índice N-1 a k=N. Las llamadas son independientes y no mutan los argumentos ni
las listas anteriores. No se redondean los resultados.

Se reutilizan `Numeric`, `_QUOTE_POINT` y las validaciones estáticas de
`FailureTrajectory` mediante delegación. Las bases son jerarquías independientes:
`SuccessTrajectory` no hereda de `FailureTrajectory` ni de sus derivadas.
No se modifica la jerarquía de fallo ni se importan solvers o mercado.
Esta reutilización interna mantiene una dependencia con las utilidades protegidas
del módulo de fallo; cualquier futura modificación de ellas deberá comprobar
ambas suites de trayectorias.

## Fórmulas y tratamiento del spread

Se usa la escala existente `q = 0.00001`, un punto de cotización (una décima
de pip convencional en EUR/USD). Las magnitudes de equity se expresan como
puntos multiplicados por lotes; no se convierten a una divisa de cuenta.
R y spread llegan en precio y no deben convertirse a puntos antes de llamar.
step ya está en equity y no recibe esa conversión.

```text
Ta[1] = ((R - spread) / q) * lot
Plana:       Ta[k] = Ta[1]
Escalonada:  Ta[k] = Ta[1] + (k-1)*step, k=1..N
```

La fórmula inicial está centralizada en `SuccessTrajectory._initial_floor`.
Representa el PL de referencia de una posición aislada ante un movimiento
favorable R, descontando el spread una sola vez: por ejemplo, compra al ask y
valoración al bid tras una subida del bid de amplitud R, bajo spread constante.
No incorpora BN, posiciones anteriores ni comisiones adicionales.

Para lot=0.01, R=0.00100 y spread=0.00012:
`(0.00100 - 0.00012) / 0.00001 * 0.01 = 0.88`.
Con lot=0.10 el resultado es 8.80.

| step, con Ta[1]=0.88 | k=1 | k=2 | k=3 | k=4 | k=5 |
|---:|---:|---:|---:|---:|---:|
| 0.00 | 0.88 | 0.88 | 0.88 | 0.88 | 0.88 |
| 0.25 | 0.88 | 1.13 | 1.38 | 1.63 | 1.88 |
| 0.50 | 0.88 | 1.38 | 1.88 | 2.38 | 2.88 |
| 1.00 | 0.88 | 1.88 | 2.88 | 3.88 | 4.88 |

El primer incremento corresponde a k=2. No hay saturación, salto automático
a cero ni ajuste del escalón por factibilidad.

| Caso | Suelo inicial y comportamiento |
|---|---|
| R=spread | Cero; plana conserva cero y escalonada incrementa desde k=2. |
| R<spread | Negativo: el movimiento favorable no cubre el spread. Se conserva el signo. |
| R=0, spread=0.00012, lot=0.01 | -0.12. |
| lot=0, o R=spread=0 | Cero; la escalonada sigue aplicando step desde k=2. |
| step=0 | Equivale a la trayectoria plana. |

Tipos incompatibles (incluidos booleanos, cadenas, complejos y None) producen
`TypeError`. Valores negativos, NaN, infinitos, horizon no positivo y resultados
no representables como `float` finito producen `ValueError`. step se valida en
el constructor. Se conservan las convenciones de fallo, incluida la precisión
binaria de float y el rechazo de desbordamientos intermedios.

## Ejemplos completos

Desde la raíz, con `src` en `PYTHONPATH`:

```python
from decimal import Decimal
from math import isclose
from trajectories import (
    SuccessTrajectory, FlatSuccessTrajectory, SteppedSuccessTrajectory,
    FlatFailureTrajectory,
)

flat = FlatSuccessTrajectory()
ta = flat.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)
# Aproximadamente: [0.88, 0.88, 0.88, 0.88, 0.88]
assert isinstance(flat, SuccessTrajectory)
assert len(ta) == 5
assert all(isclose(v, 0.88, rel_tol=0, abs_tol=1e-12) for v in ta)

stepped = SteppedSuccessTrajectory(step=0.50)
ta = stepped.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)
# Aproximadamente: [0.88, 1.38, 1.88, 2.38, 2.88]
assert isclose(ta[-1], 2.88, rel_tol=0, abs_tol=1e-12)

ta_decimal = SteppedSuccessTrajectory(Decimal('0.25')).create(
    horizon=5, lot=Decimal('0.01'), spread=Decimal('0.00012'), R=Decimal('0.00100')
)
# Aproximadamente: [0.88, 1.13, 1.38, 1.63, 1.88]; sigue siendo list[float].
assert all(isinstance(v, float) for v in ta_decimal)
assert isclose(ta_decimal[-1], 1.88, rel_tol=0, abs_tol=1e-12)

zero_floor = flat.create(3, 0.01, 0.00012, 0.00012)
assert zero_floor == [0.0, 0.0, 0.0]
no_trajectory = None  # Decisión del llamador, no resultado del generador.
assert zero_floor is not no_trajectory

negative = flat.create(2, 0.01, 0.00012, 0.00010)
assert all(isclose(v, -0.02, rel_tol=0, abs_tol=1e-12) for v in negative)
tf = FlatFailureTrajectory().create(5, 0.01, 0.00012, 0.00100)
assert isclose(tf[0], -1.12, rel_tol=0, abs_tol=1e-12)
```

## Relación con fallo y uso de las entradas

Ambas jerarquías tienen firmas, validaciones, tipos e indexación comunes.
La diferencia está en la referencia inicial:

| Jerarquía | Suelo inicial | Datos de referencia: lot=0.01, R=0.00100, spread=0.00012 |
|---|---|---:|
| Acierto | `(R - spread) / q * lot` | 0.88 |
| Fallo | `-(R + spread) / q * lot` | -1.12 |

Ta no equivale en general a -Tf: en acierto el spread reduce el beneficio;
en fallo aumenta la magnitud de la pérdida. Véase [documentación de fallo](failure_trajectories.md).

Una trayectoria explícita con ceros expresa un suelo cero si la estrategia lo
utiliza. `None` expresa ausencia de trayectoria. El llamador decide enviar None;
los generadores siempre producen números y nunca convierten ceros en ausencia.

La convención de suelo está definida en
[SolverEstrategia.uso_trayectorias](../src/lp_model/differences_solver_estrategias.py).
La inspección de las estrategias existentes muestra límites que deben distinguirse
de los contratos de los generadores:

- `EstrategiaMaximizarAcierto` ignora ambas entradas en su código activo;
  su docstring histórico no describe ese comportamiento.
- `EstrategiaCustom` ignora las entradas recibidas y usa un suelo interno de 1.0
  para acierto.
- `EstrategiaMaximizarEquityConTrayectoriaFallo` usa el suelo de fallo e ignora Ta.
- `EstrategiaMaximinFallo` pretende usar un suelo de acierto, pero referencia
  `trayectoria`, nombre no definido, en lugar del argumento recibido. Es un
  hallazgo estático, también recogido en [docs/lp_model.md](lp_model.md).

No se ha corregido ni ejecutado ninguna de esas estrategias en esta tarea.
La compatibilidad numérica del generador no certifica que una estrategia concreta
utilice correctamente su salida.

## Tests y evidencia de ejecución

El único fichero nuevo de tests es
[test_success_trajectories.py](../tests/trayectorias/test_success_trajectories.py).
Los métodos ST-01 a ST-23 cubren abstracción, firmas, ejemplos numéricos, longitudes,
incrementos, signos, ceros, validaciones, independencia y comparación con fallo.
Otros tres métodos comprueban entradas Decimal/mixtas, desbordamientos e importación
aislada sin cargar solvers, mercado o backtest. Las comparaciones numéricas de los
ejemplos usan tolerancia absoluta 1e-12 y relativa cero, igual que fallo, para
admitir únicamente residuos de las pocas operaciones float de esos ejemplos.

Desde la raíz en PowerShell:

```powershell
$env:PYTHONPATH="$PWD/src"
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/trayectorias -p 'test_success_trajectories.py' -v
& ./env311/Scripts/python.exe -B -m unittest discover -s tests/trayectorias -p 'test_failure_trajectory.py' -v
```

Verificación realizada el 2026-12-22, en Windows con Python 3.11.2 del entorno
existente env311: **26 tests de acierto correctos** y **24 tests de fallo correctos**,
ambos comandos con código 0. La ejecución inicial de acierto, antes de crear las
clases, falló por la importación inexistente de SuccessTrajectory.
No se ejecutó la suite global: la regresión se acotó a los generadores conforme
al plan aprobado. No se instalaron dependencias.
También se ejecutó el bloque completo de ejemplos de este documento, incluidas
sus aserciones, con resultado correcto. Los hashes SHA256 del módulo y del
fichero de tests de fallo coincidieron antes y después de la implementación.

## Limitaciones

No se garantiza factibilidad, rentabilidad ni cobertura estadística. No se elige
step automáticamente. La escala es la existente de las trayectorias de fallo;
su extensión a otras escalas requiere una decisión explícita. Los generadores
no están integrados en backtest, controladores ni experimentos. No se realizaron
experimentos ni ejecuciones de solvers.
