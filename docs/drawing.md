# ForexDrawing — contrato visual de trayectorias (SPEC-007A)

Implementación autorizada el 20/12/2026. Alcance: representación y transporte
de datos, sin cambios en restricciones, objetivos, decisiones ni parámetros
numéricos del solver. La auditoría y el plan se aprobaron antes de editar.

## Entradas, uso y precisión

`ProblemaSolver.trayectoria_acierto` y `trayectoria_fallo` pueden ser `None`
independientemente. Los modelos entregan las entradas originales a `aplicar`;
al preparar el DTO conservan `None` o copian la secuencia a tupla. No sustituyen
ausencia por ceros ni descartan valores ignorados. La estrategia decide qué
utiliza y comprueba la ausencia antes de usarlo, según su propio contrato.

La propiedad no abstracta `SolverEstrategia.uso_trayectorias` declara el uso de
las entradas para las ramas `a` y `f` en `k=1..N`:

| Declaración | Significado visual |
|---|---|
| `suelo` | Se aplica `EQ(k,s) >= T_s[k-1]`. Puede evaluarse con precisión acreditada. |
| `ignorada` | Se conserva el valor recibido, pero no se juzga su cumplimiento. |
| `desconocido` o rama no declarada | Se muestran valores y el motivo de no evaluación. |
| Otro criterio | Se muestra su descripción, sin reinterpretarlo como suelo. |

El valor por defecto declara ambas ramas desconocidas. No se infiere el uso
por el nombre de la clase, un valor cero, un color ni la propiedad histórica
`escenario_trayectoria`. Las estrategias con decisiones dinámicas pueden
devolver su uso efectivo después de `aplicar`. Los modelos copian la declaración
en `ProblemaSolver.uso_trayectorias` al obtener solución; el dibujo consume esa
copia. No se añade ningún método abstracto obligatorio a las clases existentes.

`MagnitudesEscenario.eq_sin_redondear` transporta `EQ.solution_value()` sin
redondear. El campo existente `eq` conserva sus dos decimales; PL, BN, EQC,
objetivo y operaciones mantienen su extracción anterior. Los campos nuevos
tienen valores por defecto para conservar los constructores anteriores.
Una serialización genérica de dataclasses incluye estos campos adicionales;
esta tarea no cambia la política de almacenamiento ni los informes de SPEC-006C.

## Estados y rótulos

| Datos / evidencia | Ejemplo | Estado |
|---|---|---|
| Trayectoria ausente | `EQa +7.60 · Ta - (sin trayectoria)` | Gris |
| Cero recibido e ignorado | `EQa +7.60 · Ta 0.00 (ignorada)` | Gris |
| Cero como suelo satisfecho | `EQa +7.60 >= Ta 0.00` | Verde |
| Suelo negativo satisfecho | `EQf -11.20 >= Tf -12.00` | Verde |
| Suelo incumplido | `EQa -7.60 < Ta 0.00` | Rojo |
| Uso desconocido | Valores y `no evaluable: uso desconocido` | Gris |
| Suelo conocido, solo EQ redondeada disponible | Valores y `no evaluable: EQ redondeada` | Gris |
| Criterio distinto | Valores y `no evaluable: criterio: ...` | Gris |

Los elementos `None` de una secuencia se dibujan como ausencia en ese instante.
Esto no amplía su admisión matemática: por ejemplo, la estrategia de suelo de
fallo exige una secuencia completa de números reales finitos y rechaza `None`.
Una entrada numérica no finita o de longitud distinta al horizonte produce un
error de dibujo explícito. No se presenta como una comparación satisfecha.

Las comparaciones usan EQ sin redondear y la tolerancia absoluta
`tolerancia_equity`, por defecto **1e-6**, que ya estaba documentada y utilizada
por las pruebas/experimentos del proyecto. No se modifica la tolerancia interna
de factibilidad de SCIP ni se afirma que ambas sean equivalentes.
El criterio es `eq >= piso - tolerancia`. Cuando `eq < piso` pero entra en
tolerancia, el rótulo añade `tol ...`. Un incumplimiento cuyos valores parecieran
iguales a dos decimales aumenta la precisión; para diferencias extremas se usa
notación de 17 cifras significativas. No se decide con valores redondeados.

Si una trayectoria imprescindible falta, la estrategia propaga su error y no
hay solución que dibujar. `draw(..., solucion=None)` rechaza la petición antes
de crear una figura; el dibujo no sustituye el diagnóstico del solver.

## Distribución y compatibilidad

`ForexDrawing.draw` conserva sus argumentos y devuelve una `Figure`. Ahora
siempre representa las dos filas, también cuando ambas entradas están ausentes
o ignoradas. No hay comparación de trayectoria en raíz.

Se mantienen dos paneles y este orden de ejes para el runner existente:

1. `figure.axes[0]`: árbol y magnitudes de precios.
2. `figure.axes[1]`: posiciones/cierres; se oculta si no hay posiciones activas.
3. `figure.axes[2]`: escala independiente de EQ, sus dos curvas y comparaciones.

Las filas comparten las abscisas `k=1..N` con el árbol: acierto arriba y fallo
debajo. Su altura se fija en coordenadas del eje para que cambiar la escala de
EQ no las desplace hacia las curvas. El tamaño horizontal se ajusta al ancho
real de los textos. Los rótulos de precios y magnitudes usan separación en
puntos; ante precios coincidentes, las etiquetas de ambas ramas salen en
direcciones opuestas.

Se eliminan las barras y su entrada de leyenda. Se conservan las ramas azul/rojo,
BN/PL/EQ, colores de curvas de equity, escala de precios, posiciones y cierres.
El gris neutro de las comparaciones se oscurece para ser legible sobre blanco.

El argumento histórico `escenario_trayectoria='a'/'f'` se acepta. Solo cuando el
problema carece de metadatos se interpreta como declaración explícita del
llamador de que esa entrada es un suelo; no acredita precisión de EQ. Si existen
metadatos, estos prevalecen, incluso si declaran una entrada ignorada. La rama
no declarada queda desconocida. Los productores antiguos sin evidencia no
reciben comparadores ni colores de cumplimiento por inferencia.

## Auditoría de todas las derivadas de SolverEstrategia (DR-08)

| Clase y fuente | Uso efectivo y ausencia | Resultado de esta tarea |
|---|---|---|
| [EstrategiaMaximizarEquityConTrayectoriaFallo](../src/lp_model/differences_solver_estrategias.py#L412) | Ignora acierto. Valida fallo con `Sequence`, longitud N y números finitos antes de iterar. `None`, incluido un elemento, produce `ValueError`. Índice `k-1`, todos los k=1..N; sin suelo raíz. | Añadida solo declaración `a=ignorada`, `f=suelo`. `aplicar` sin cambios. |
| [EstrategiaMaximizarAcierto](../src/lp_model/differences_solver_estrategias.py#L267) | No utiliza ninguna entrada; las restricciones efectivas son de crecimiento. No necesita acceder a las entradas `None`. Difiere de su docstring histórico y de `escenario_trayectoria`. | Declara ambas ignoradas. No se activan los pisos comentados ni se cambia el objetivo. |
| [EstrategiaCustom](../src/lp_model/differences_solver_estrategias.py#L120) | Sobrescribe localmente acierto con un suelo interno 1.0; ignora ambas entradas originales. Índice interno `k-1`, k=1..N. No accede a entradas ausentes. | Declara ambas entradas ignoradas. El suelo interno no se atribuye al valor recibido. `aplicar` sin cambios. |
| [EstrategiaMaximinFallo](../src/lp_model/differences_solver_estrategias.py#L360) | Intenta indexar `trayectoria`, nombre inexistente, sin comprobar ausencia. Falla con `NameError`, también recibiendo datos numéricos; no permite validar su comportamiento matemático. | Conservada sin cambios por exclusión explícita del plan aprobado. No se fabrica un gráfico. Hereda uso desconocido. |
| [MockStrategy](../tests/differences_solver/full_solver_test.py#L20), auxiliar | No utiliza trayectorias, pero `aplicar` conserva un único argumento `trayectoria`, incompatible con la llamada actual de dos entradas. El test activo de ese archivo usa otra estrategia. | Conservada; corrección de API separada. Hereda uso desconocido. |

La búsqueda de herencia e importaciones localizó estas cuatro clases de
producción y una auxiliar. `TripsSolverEstrategia` es otra jerarquía y no se
modifica. [MultiDifferencesSolver](../src/lp_model/multi_differences_solver.py#L34)
todavía invoca construcción, estrategia y DTO con la API antigua de una sola
trayectoria; permanece fuera del cambio aprobado.

Ambos modelos transmiten ahora `None` sin fallar en `tuple(None)`, conservando
los datos numéricos ignorados. `ControladorMPC` llama activamente a `ForexDrawing`;
`BackTest.ejecutar` delega en el controlador y tiene su llamada directa al dibujo
comentada. No se cambian ambos controladores ni la simulación de mercado.

## Verificación y límites

Entorno local: Python 3.11.2, Matplotlib 3.10.9, OR-Tools 9.15.6755,
SCIP 10.0.0 / SoPlex 8.0.0. Raíz Git verificada; cambios previos del usuario
preservados. Sin instalación de dependencias, commit ni push.

Las pruebas nuevas están en [tests/drawing/test_forex_drawing.py](../tests/drawing/test_forex_drawing.py)
y [tests/differences_solver/test_contrato_trayectorias_drawing.py](../tests/differences_solver/test_contrato_trayectorias_drawing.py).
Las primeras 11 pruebas reprodujeron 36 errores/subcasos antes de implementar:
campos nuevos ausentes y `tuple(None)`. Después pasaron en 31.748 s.
Se añadieron después precisión extrema y separación con precios coincidentes.

Comando de la batería relevante (desde la raíz, PowerShell):

```powershell
$env:PYTHONPATH='src;tests/drawing;tests/differences_solver'
$env:MPLBACKEND='Agg'
env311/Scripts/python.exe -B -m unittest test_forex_drawing test_contrato_trayectorias_drawing test_equivalencia_modelos test_estrategia_maximizar_equity_con_trayectoria_fallo test_configuracion_numerica_solver full_solver_test solver_test -v
```

El runner se comprueba con `env311/Scripts/python.exe -B experiments/001-differences_solver/experimentos_max_equity_trayectoria_fallo.py --autotest`.
La única modificación del script es su fixture/prueba visual anterior, que
esperaba dos ejes sin activar trayectoria y una sola fila al activarla. No se
alteran parámetros, catálogo, almacenamiento ni generación de informes.

| Requisito | Evidencia |
|---|---|
| DR-01 | Sin barras ni leyenda obsoleta; árbol, magnitudes, curvas y posiciones comprobados por artistas y revisión visual. |
| DR-02 | Dos filas con 2N textos, abscisas correctas y acierto encima; cajas de texto separadas de curvas y panel siguiente en N=12. |
| DR-03 | Ausencia independiente, cero activo, cero ignorado y `None` por instante; transporte en ambos modelos. |
| DR-04 | Suelos negativos/cero/positivos, igualdad, incumplimiento, tolerancia y precisión extrema. Criterios desconocidos y EQ sin precisión quedan neutros. |
| DR-05 | Cuatro combinaciones de uso en fixtures explícitamente sintéticos; modelos reales con/sin previas y suelo de fallo. |
| DR-06 | Pruebas existentes, transporte y comparación de modelos LP exportados/soluciones para entradas ignoradas ausentes frente a numéricas. No se edita ninguna ecuación ni cuerpo `aplicar`. |
| DR-07 | Exportación Agg a temporales, título, leyenda, ramas y análisis de artistas. Figuras 03.1 FINAL de ambos modelos (objetivo 44.0) y fixture N=12 inspeccionados visualmente; no se regenera ningún informe. |
| DR-08 | Auditoría precedente y prueba existente que reproduce el `NameError` de Maximin. Discrepancias funcionales conservadas. |

Resultados ejecutados el 20/12/2026:

| Comprobación | Resultado real |
|---|---|
| Batería relevante con los siete módulos del comando anterior | **37 pruebas, OK, 254.820 s**. Incluye los oráculos N=1/N=2, pruebas N=3, equivalencia, infactibilidad y regresiones existentes. |
| Revisión final: `python.exe -B -m unittest test_forex_drawing -q` | **10 pruebas, OK, 7.577 s**. Incluye el caso nuevo de precios coincidentes y la precedencia de metadatos sobre el argumento histórico, añadidos durante la revisión visual. |
| Autotest del runner | **6 pruebas, OK, 16.184 s**. Exportación, informes temporales, no sobrescritura, preparaciones independientes y errores controlados. El caso fallido inyectado es parte de una prueba que pasa. |
| Ocho comprobaciones previas más las dos regresiones base/Full | **10 pruebas, OK, 13.599 s**. Ejecutadas antes del cierre de la batería completa. |
| Revisión de whitespace: `git diff --check` | Sin errores; avisos de conversión LF/CRLF en archivos que ya tenían cambios locales. |

El test existente `solver_test` conserva `mostrar=True`; Agg emite un aviso de
canvas no interactivo, sin abrir ventanas ni producir fallo. Las figuras finales
03.1 FINAL y N=12 se regeneraron e inspeccionaron después de ajustar el contraste
del gris y la separación de rótulos. Las dos variantes de 03.1 FINAL dan objetivo
44.0, con calendarios distintos permitidos por óptimos alternativos; no se
fuerza igualdad de decisiones.

No se declara validado el backtest completo, corregida Maximin ni cerrada la
fase 1 por este cambio.
Las imágenes de pruebas usan directorios temporales; no se versionan datasets,
resultados experimentales ni imágenes de regresión.
