# Estrategias de DifferencesSolver

## Ubicación única

La base, sus seis estrategias de producción y el enum asociado se definen en
[src/lp_model/differences_solver_estrategias.py](../src/lp_model/differences_solver_estrategias.py).
La reorganización aprobada conserva las definiciones y sus comentarios, firmas,
validaciones, restricciones y objetivos. No es una corrección matemática.

| Clase o enum | Localización en el módulo |
|---|---|
| `SolverEstrategia` | [Base abstracta](../src/lp_model/differences_solver_estrategias.py#L25) |
| `EstrategiaCustom` | [Estrategia personalizada existente](../src/lp_model/differences_solver_estrategias.py#L106) |
| `EstrategiaMaximizarAcierto` | [Suma de equity de acierto](../src/lp_model/differences_solver_estrategias.py#L233) |
| `EstrategiaMaximinFallo` | [Maximin existente, con defecto previo conocido](../src/lp_model/differences_solver_estrategias.py#L326) |
| `ObjetivoEquity` | [FINAL, SUMA y SUMA_PONDERADA](../src/lp_model/differences_solver_estrategias.py#L377) |
| `EstrategiaMaximizarEquityConTrayectoriaFallo` | [Equity de acierto con suelo de fallo](../src/lp_model/differences_solver_estrategias.py#L385) |
| `EstrategiaMaxFallo` | [Suma ponderada de fallo con suelo de acierto](../src/lp_model/differences_solver_estrategias.py#L477) |
| `EstrategiaCustomKbyK` | [Fallo inicial con suelos opcionales de ambas ramas](estrategia_custom_kbyk.md) |

`MockStrategy` sigue en su test: no es una estrategia de producción.
La familia `TripsSolverEstrategia` pertenece a otro contrato y no se ha movido.

## Importaciones

Con `src` en PYTHONPATH, se puede importar toda la jerarquía desde un solo lugar:

```python
from lp_model.differences_solver_estrategias import (
    SolverEstrategia,
    EstrategiaCustom,
    EstrategiaMaximizarAcierto,
    EstrategiaMaximinFallo,
    ObjetivoEquity,
    EstrategiaMaximizarEquityConTrayectoriaFallo,
    EstrategiaMaxFallo,
    EstrategiaCustomKbyK,
)

estrategia = EstrategiaMaxFallo()
assert isinstance(estrategia, SolverEstrategia)
```

Las exportaciones anteriores de `lp_model` siguen disponibles y apuntan a las
mismas clases del módulo central. El enum conserva su identidad al importarlo
desde el paquete o desde el módulo. No se crean clases duplicadas ni envoltorios.

Se retiraron los módulos `solver_estrategia.py`, `estrategia_custom.py`,
`estrategia_maximizar_acierto.py`, `estrategia_maximin_fallo.py`,
`estrategia_maximizar_equity_con_trayectoria_fallo.py` y `estrategia_max_fallo.py`.
Las importaciones de esos módulos antiguos deben cambiarse al módulo central;
no se mantienen alias de módulo. Se actualizaron los consumidores encontrados
en src, tests y dos scripts experimentales. En esos consumidores solo cambiaron
las rutas de importación; no se ejecutaron backtests ni experimentos.

El atributo `__module__` de las clases es ahora
`lp_model.differences_solver_estrategias`. Cualquier consumidor externo o
serialización que dependiera de las rutas anteriores requiere adaptación.

## Documentación de comportamiento

- [Familia de modelos](differences_solver_models.md): inventario y antecedentes.
- [DifferencesSolver](differences_solver.md): ecuaciones y restricciones comunes.
- [Equity de acierto con suelo de fallo](estrategia_maximizar_equity_con_trayectoria_fallo.md).
- [EstrategiaMaxFallo](estrategia_max_fallo.md).
- [EstrategiaCustomKbyK](estrategia_custom_kbyk.md): máximo de EQ(1,f) y suelos opcionales Ta/Tf.
- [Trayectorias de acierto](success_trajectories.md) y [de fallo](failure_trajectories.md):
  generadores independientes, sin cambios.

Los documentos antiguos pueden describir contratos históricos. Prevalece el
código activo para el comportamiento implementado. En particular, no se ha
corregido el nombre `trayectoria` indefinido de `EstrategiaMaximinFallo`, ni la
incompatibilidad de MultiDifferencesSolver con la interfaz de dos trayectorias.

## Verificación de la reorganización

Se compararon las representaciones AST de las siete definiciones antes y después:
son idénticas, incluidos docstrings, firmas, decoradores y cuerpos de métodos.
Los consumidores se compararon al cambiar únicamente los módulos de sus
importaciones, antes de escribir los archivos. No se añadieron dependencias,
parches de sys.path ni cambios de lógica para resolver la estructura.

La selección de regresión incluye los 13 tests de EstrategiaMaxFallo, las suites
de equivalencia, transporte de trayectorias y configuración numérica, y los
casos de API, horizonte y restricciones exactas de la estrategia existente de
suelo de fallo. Usa el entorno local env311 y los tests ya existentes.

```powershell
$env:PYTHONPATH="$PWD/src;$PWD/tests/differences_solver"
& ./env311/Scripts/python.exe -B -m unittest test_estrategia_max_fallo test_equivalencia_modelos test_contrato_trayectorias_drawing test_configuracion_numerica_solver test_estrategia_maximizar_equity_con_trayectoria_fallo.TestEstrategiaEquity.test_api_y_seleccion_explicita test_estrategia_maximizar_equity_con_trayectoria_fallo.TestEstrategiaEquity.test_horizonte_invalido_y_secuencia_valida test_estrategia_maximizar_equity_con_trayectoria_fallo.TestEstrategiaEquity.test_restricciones_exactas_y_equity_decreciente -v
```

Resultado del 2026-12-22: **32 tests en 168.947 s; 31 correctos y un fallo**,
código de salida 1. El fallo previo conocido sigue en
`test_restricciones_exactas_y_equity_decreciente`: espera cuatro restricciones,
pero la estrategia de suelo de fallo añade seis (`AssertionError: 6 != 4`).
Se conserva el test y la formulación, sin alterar sus expectativas para hacer
pasar la reorganización. Los 13 tests de EstrategiaMaxFallo pasan.

Además se verificaron las importaciones de DifferencesSolver,
FullDifferencesSolver, MultiDifferencesSolver, ControladorMPC y
ControladorAciertoFallo, la identidad de clases/enum desde el paquete y el
módulo, las cinco subclases de producción y el ejemplo completo de este
documento. Todas esas comprobaciones finalizaron correctamente. Importar
Multi no certifica que su método solve sea compatible: mantiene el defecto
de interfaz indicado antes.

La selección no pretende ejecutar la suite global ni repetir todos los oráculos
exhaustivos ya registrados. La validación no certifica el backtest ni modifica
los defectos previos. No se hizo commit ni push.
