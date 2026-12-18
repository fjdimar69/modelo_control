# Paquete `common`

Documento técnico conforme a [SPEC-002](../specs/002-common/spec-common.md), limitado a los tipos básicos de `src/common`.

## 1. Finalidad

`common` exporta los tipos compartidos `Price` y `Candle`. `Price` representa una cotización bid/ask y se usa principalmente en `tree`, `lp_model`, `mcpa` y como clase base de `market.Price`. No se encontró ningún consumidor de `common.Candle` fuera de su exportación.

Al importar el paquete se importan ambos módulos desde [`__init__.py`](../src/common/__init__.py#L3); por ello también se importa pandas por [`candle.py`](../src/common/candle.py#L1-L2), incluso al importar `common.price`.

## 2. Inventario y API pública

| Módulo | Tipo/exportación | Dependencias directas | API |
|---|---|---|---|
| [`common/__init__.py`](../src/common/__init__.py#L3) | `Price`, `Candle` (`__all__`) | Los dos módulos siguientes | Importación pública del paquete. |
| [`common/price.py`](../src/common/price.py#L4) | `Price` | `decimal.Decimal` | `Price(bid: Decimal, ask: Decimal)`, propiedades `bid` y `ask`, `repr`. |
| [`common/candle.py`](../src/common/candle.py#L5) | `Candle` | `dataclasses.dataclass`, `pandas` | Dataclass `slots=True` con campos `time`, `open`, `high`, `low`, `close`, `volume`. |

No se encontró un manifiesto de dependencias en la raíz al buscar los formatos habituales de requirements y pyproject. Los tipos de arriba solo documentan las dependencias observadas en los imports; esto no determina cómo se instala el entorno.

## 3. `Price`

Definición: [`Price`](../src/common/price.py#L4).

| Elemento | Contrato declarado e implementación observada |
|---|---|
| Constructor | `Price(bid: Decimal, ask: Decimal)`. Guarda los argumentos directamente en `_bid` y `_ask`; no comprueba tipos, finitud ni orden, y no convierte valores. |
| Propiedades | `bid` y `ask` devuelven los atributos almacenados. Las propiedades no tienen setter, pero los atributos internos siguen siendo reasignables. |
| Semántica | El docstring declara que `ask` es mayor que `bid`; el spread es `ask - bid`. No hay propiedad o método `spread`. |
| Representación | `repr` produce `Price(bid=..., ask=...)`. |
| Igualdad | No define igualdad por valor; dos objetos con las mismas cotizaciones no son iguales por comparación ordinaria de `Price`. |
| Unidades | No se especifica símbolo, escala, precisión de cotización ni unidad (por ejemplo, pip). `Decimal` evita conversiones binarias implícitas en esta clase, pero no se verifica su uso. |

### Ejemplo

```python
from decimal import Decimal
from common import Price

cotizacion = Price(Decimal("1.25000"), Decimal("1.25012"))
spread = cotizacion.ask - cotizacion.bid
```

Es un ejemplo ilustrativo, no un test adicional. Los valores satisfacen el contrato confirmado `ask > bid`.

## 4. `Candle`

Definición: [`Candle`](../src/common/candle.py#L5).

| Campo | Anotación | Observación |
|---|---|---|
| `time` | `pandas.Timestamp` | No se valida tipo, zona horaria, orden ni frecuencia temporal. |
| `open`, `high`, `low`, `close` | `float` | No se valida coherencia OHLC ni se convierten valores. |
| `volume` | `int` | No se valida tipo, signo ni unidad/semántica del volumen. |

`@dataclass(slots=True)` genera el constructor y la comparación por campos; las instancias siguen siendo mutables y no admiten atributos dinámicos adicionales. No hay `__post_init__` ni métodos propios. No se conoce una duración fija de vela ni una convención temporal o de volumen impuesta por esta clase.

### Ejemplo

```python
import pandas as pd
from common import Candle

vela = Candle(
    time=pd.Timestamp("2025-01-01 00:00:00"),
    open=1.2500,
    high=1.2520,
    low=1.2490,
    close=1.2510,
    volume=10,
)
```

El ejemplo muestra los tipos anotados y valores OHLC coherentes; la clase no verifica esas propiedades.

## 5. Contratos, validaciones y consumidores

### Contratos y discrepancias

| Aspecto | Evidencia y estado |
|---|---|
| Spread de `Price` | El contrato confirmado por el propietario es estricto: `ask > bid`, por tanto `ask - bid > 0`. El docstring de [`Price`](../src/common/price.py#L6-L9) coincide, pero su constructor no lo valida. Hoy acepta, entre otros, spread cero/negativo y argumentos que no sean `Decimal`. |
| Respuesta del constructor ante datos inválidos | Pendiente de decisión del propietario: tipo de excepción u otro tratamiento. No se implementa ni presupone aquí. |
| Validación de precios iniciales del árbol | [`DatosGeneracionArbol.__post_init__`](../src/tree/datos_generacion_arbol.py#L18-L25) valida clase, tipo `Decimal`, finitud y `ask > bid`. [`DatosAciertosFallos.__post_init__`](../src/tree/datos_aciertos_fallos.py#L21-L35) aplica validaciones equivalentes a sus precios de acierto. Son controles de esos consumidores, no del constructor `Price`. |
| Comparación de cotizaciones | [`ComparadorPrecios`](../src/tree/following/comparador_precios.py#L16-L32) valida que bid/ask sean `Decimal` finitos y compara sus diferencias; no valida `ask > bid`. |
| Controlador robusto | [`ControladorRobusto.ejecutar`](../src/mcpa/controlador_robusto.py#L322-L327) rechaza valores no finitos y `ask < bid`, pero permite `ask == bid`. Eso no satisface por sí solo el contrato estricto confirmado. |
| `Candle` OHLCV | La clase no comprueba consistencia OHLC, volumen, timestamp ni conversiones. No se deben atribuir a `common.Candle` validaciones que pudieran realizar otros consumidores. |
| Fronteras `Decimal`/`float` | `Price` no convierte ni valida. `Candle` solo anota `float` para OHLC. No se deduce una política global de conversión a partir de estos tipos. |

### Consumidores de `Price`

La búsqueda cubrió `src`, `tests` y `experiments`; los imports explícitos encontrados se agrupan abajo.

| Paquete/área | Uso observado |
|---|---|
| `market` | [`market.Price`](../src/market/price.py#L1-L17) hereda de `common.Price` y delega el constructor en la clase base, sin añadir validación. El paquete exporta esa subclase en [`market/__init__.py`](../src/market/__init__.py#L1-L2). |
| `tree` | Cotizaciones de nodos, árboles y entradas/generadores: [`nodo.py`](../src/tree/nodo.py#L8-L16), [`arbol.py`](../src/tree/arbol.py#L11), [`datos_generacion_arbol.py`](../src/tree/datos_generacion_arbol.py#L6-L25), [`datos_aciertos_fallos.py`](../src/tree/datos_aciertos_fallos.py#L8-L35), [`generador_aciertos_fallos.py`](../src/tree/generador_aciertos_fallos.py#L7), [`generador_multitrip.py`](../src/tree/generador_multitrip.py#L10), [`comparador_precios.py`](../src/tree/following/comparador_precios.py#L5-L32) y [`seguidor_arbol.py`](../src/tree/following/seguidor_arbol.py#L7). |
| `lp_model` | Tipado y cálculos de posiciones/resultados en [`posiciones.py`](../src/lp_model/posiciones.py#L5), [`resultado.py`](../src/lp_model/resultado.py#L5), [`differences_solver.py`](../src/lp_model/differences_solver.py#L9) y [`full_differences_solver.py`](../src/lp_model/full_differences_solver.py#L5); también aparece en la exportación de [`lp_model/__init__.py`](../src/lp_model/__init__.py#L1). Se localizó además una copia de seguridad con el mismo import: [`differences_solver  copia_seguridad.py`](<../src/lp_model/differences_solver  copia_seguridad.py#L5>). |
| `mcpa` | [`ControladorRobusto`](../src/mcpa/controlador_robusto.py#L22) recibe `common.Price`; el control del orden bid/ask se describe arriba. |
| Experimentos | [`experiments_trips_solver.py`](../experiments/experiments_trips_solver.py#L40) y [`new_experiments_trips_solver.py`](../experiments/new_experiments_trips_solver.py#L39) construyen precios para experimentos; no son pruebas automatizadas. |

### `Candle` y la clase homónima de `market`

No se encontró ningún import o uso de `common.Candle` en `src`, `tests` o `experiments`, aparte de su exportación en `common`. En cambio, [`market.Candle`](../src/market/candle.py#L7-L37) es otra clase: usa `datetime`, campos OHLC de tipo `market.Price` y `volume: float`; no hereda de `common.Candle`. Se utiliza, entre otros, en [`predictor_base.py`](../src/predict_ia/predictor_base.py#L4-L5), [`controlador.py`](../src/mcpa/controlador.py#L11) y [`serie_velas_simple.py`](../src/back_test/serie_velas_simple.py#L6-L7). No confundir ambos tipos al importar.

## 6. Tests existentes y cobertura

Los siguientes tests consumen directamente `common.Price`. Salvo cuando se indica expresamente, verifican el árbol, comparador, controlador o solver; usar `Price` como fixture no equivale a probar su constructor.

| Archivo y tests | Aserciones/comportamiento relevante | Cobertura y ejecución en esta auditoría |
|---|---|---|
| [`test_comparador_precios.py`](../tests/following_tree/test_comparador_precios.py#L14-L47): `test_coincidencia_exacta_con_instancias_distintas`, `test_se_comparan_bid_y_ask`, `test_tolerancia_decimal_en_unidades_de_precio`, `test_tolerancia_invalida`, `test_precio_tipo_incorrecto`, `test_precio_con_float_se_rechaza` | Igualdad por valores bid/ask entre instancias, tolerancia, errores de tolerancia/tipo y rechazo por el comparador de un `Price` construido con `float`. Este último test demuestra que el constructor permite ese valor, no que lo rechace. | Indirecta para `Price`; más próxima al contrato de cotización. **6 pasaron.** |
| [`test_politicas_seguimiento.py`](../tests/following_tree/test_politicas_seguimiento.py#L20-L61): `test_acierto_intermedio_no_pide_optimizar`, `test_fallo_pide_optimizar`, `test_ultimo_acierto_pide_optimizar`, `test_multitrip_mpc_reoptimiza_al_primer_paso`, `test_multitrip_hasta_hoja_no_reoptimiza_en_intermedio`, `test_multitrip_hasta_hoja_reoptimiza_en_hoja`, `test_parametros_y_rama_incorrectos` | Las cotizaciones `Price` son entradas para árboles; se comprueban decisiones booleanas de reoptimización y errores de parámetros/rama. | Uso como fixture, no valida `Price`. **7 pasaron.** |
| [`test_seguidor_arbol.py`](../tests/following_tree/test_seguidor_arbol.py#L33-L203): `test_antes_de_iniciar`, `test_iniciar_en_raiz`, `test_aciertos_intermedios_y_ultimo_acierto`, `test_fallo_primer_paso`, `test_fallo_tras_acierto`, `test_multitrip_4_circuitos_completos`, `test_historia_distingue_s22_c1_de_s22_c2`, `test_no_saltar_entre_ramas_por_cotizacion`, `test_multitrip_mpc_reoptimiza_al_llegar_a_s11`, `test_puede_reiniciarse_tras_terminar_o_desviarse`, `test_cotizaciones_decimales_distintas_instancias`, `test_tolerancia_opcional_del_comparador`, `test_coincidencias_ambiguas_se_rechazan`, `test_error_no_modifica_estado_si_hijo_carece_de_precio`, `test_estado_no_modificado_ante_tipo_incorrecto`, `test_instalacion_de_arbol_de_un_solo_nodo`, `test_tipos_constructor` | Verifican el avance/estado del seguidor, ramas e historias, detección de desvíos y ambigüedades, errores sin mutar estado y comparación de cotizaciones Decimal distintas o con tolerancia. | Uso de `Price` como cotización; dos casos ejercitan comparación por bid/ask. **17 pasaron.** |
| [`test_generadores_arbol.py`](../tests/test_generadores_arbol.py#L34-L286): `test_cinco_movimientos_son_11_nodos_6_caminos`, `test_simetria_fallo_respecto_al_acierto_previo`, `test_previsiones_de_acierto_se_conservan`, `test_nodos_de_fallo_son_terminales`, `test_spread_de_fallo_se_obtiene_de_precio_inicial`, `test_probabilidad_no_se_inventa`, `test_datos_deben_ser_correctos`, `test_h2_seis_precios_siete_estados_cuatro_caminos`, `test_h2_nombres_y_orden_circuitos`, `test_h2_cotizaciones_precisas_con_decimal`, `test_precio_recombinante_pero_dos_estados_distintos`, `test_horizontes_uno_dos_tres`, `test_h3_recombinacion_no_fusiona_historias`, `test_incremento_personalizado`, `test_cada_ejecucion_genera_arbol_independiente`, `test_probabilidades_no_se_suponen_uniformes`, `test_entradas_invalidas`, `test_misma_interfaz_con_dos_generadores`, `test_configurador_se_ejecuta_con_contexto_nuevo`, `test_dibujar_arbol_aciertos_fallos`, `test_dibujar_arbol_multitrip`, `test_guardar_dibujo_como_png`, `test_dibujador_rechaza_entradas_incorrectas` | Comprueban estructura y caminos de árboles, uso de bid/ask y `Decimal`, retención de cotizaciones originales, propagación del spread, entradas y generación; cuatro tests son del dibujador. | `Price` es dato de entrada; sí hay aserciones de bid/ask/spread generados, no del constructor. **No ejecutados**: la suite incluye pruebas gráficas que pueden mostrar ventanas (ver comentario de la suite en el archivo). |
| [`test_controlador_robusto.py`](../tests/test_controlador_robusto.py#L27-L885): `test_01_distribucion_adversaria`, `test_02_nominal_y_robusto`, `test_03_cierre_ticket`, `test_04_radio_causal` | Casos del controlador robusto con cotizaciones `Price`; aserciones sobre decisiones/resultado robusto, cierre y radio causal. | Uso como input; no prueba el constructor `Price`. **No ejecutados.** |
| [`test_trips_solver.py`](../tests/test_trips_solver.py#L98-L676): `test_3_instantes_libre_max_total_equity`, `test_3_instantes_maximizar_c0_c1_con_restriccion_c3`, `test_3_instantes_probabilidades_sesgadas` | Casos del solver TRIPS con precios `common.Price`; aserciones sobre soluciones de optimización. | Uso como fixture de solver. **No ejecutados.** |
| [`solver_test.py`](../tests/solver_test.py#L13-L93): `test_sube_baja_sube_baja_sube` | Escenario de `DifferencesSolver` con cotizaciones; comprueba el resultado del escenario, no la validación del tipo. | Uso como fixture. **1 pasó**; Matplotlib avisó que `Agg` no permite mostrar una figura, sin hacer fallar el test. |

Además, [`backtest_test.py`](../tests/backtest_test.py#L10-L11) importa `market.Price`/`market.Candle` (dos tests de `BackTest`) y [`test_controlador_acierto_fallo.py`](../tests/controlador_acierto_fallo/test_controlador_acierto_fallo.py#L12-L60) usa `market.Price` en `test_falla_en_k1_reoptimiza`; ejercitan indirectamente la subclase `market.Price`, no `common.Candle`. [`test_lazo_abierto.py`](../tests/test_lazo_abierto.py#L20-L22) y [`test_backtest_robusto.py`](../tests/test_backtest_robusto.py#L32-L33) son pruebas downstream del backtest/controlador, no pruebas de contrato de `common`.

No se encontró ningún test de `common.Candle` ni un test que exija al constructor de `Price` rechazar spread cero/negativo, argumentos no-`Decimal` o valores no finitos. [`test_arbol.py`](../tests/test_arbol.py#L18-L25) usa un `PrecioPrueba` propio, no `common.Price`; [`full_solver_test.py`](../tests/full_solver_test.py#L33-L37) usa asimismo un tipo de prueba llamado `Price`. No cuentan como cobertura de estas clases.

## 7. Discrepancias, limitaciones y decisiones pendientes

1. **Contrato aprobado no aplicado en `Price`:** el propietario exige `ask > bid`, pero el constructor almacena los argumentos sin validar. La respuesta apropiada ante entradas inválidas sigue pendiente de aprobación.
2. **Validación inconsistente en consumidores:** los datos de generación del árbol exigen spread estrictamente positivo; el comparador no valida orden, y `ControladorRobusto.ejecutar` permite igualdad. Una cotización con spread cero puede, por tanto, atravesar algunos consumidores y ser rechazada por otros.
3. **Tipos anotados frente a tipos de ejecución:** ni `Price` ni `Candle` convierten o comprueban sus argumentos. Los controles de consumidores no cambian el contrato del constructor.
4. **Dos clases `Candle`:** `common.Candle` y `market.Candle` tienen firmas y tipos incompatibles; solo la segunda se encontró en consumidores del framework.
5. **Cobertura incompleta:** no hay tests directos de `common.Candle` ni de la regla estricta de spread en `Price`. Los tests existentes de árboles/controladores/solver no sustituyen esa cobertura.
6. **Dependencia de importación:** `common.__init__` importa `Candle`, por lo que `pandas` es necesario incluso si el consumidor solo busca `Price`.

**Decisión pendiente:** acordar qué debe hacer `Price` ante argumentos inválidos (incluidos spread cero/negativo y tipos o valores no finitos). Esta documentación no recomienda ni implementa una excepción concreta.

## 8. Trazabilidad

- Especificación: [SPEC-002, versión 0.2](../specs/002-common/spec-common.md), criterios COM-D01 a COM-D08.
- Revisión de código: commit `d69a8c187fbd1560bf9d4bb06380cf1a0a029709`.
- No se observaron cambios locales en `src/common`, `src/market`, `src/tree`, `src/lp_model`, `src/mcpa` ni `tests` al realizar la auditoría. El árbol de trabajo ya contenía cambios/archivos sin seguimiento fuera de ese código —incluidos `specs/001-backtest/spec.md`, documentos bajo `docs/` y especificaciones— y se preservaron.
- Tests ejecutados en esta auditoría: comparador (6), políticas (7), seguidor (17) y `DifferencesSolver` (1); **31 pasaron**. Los demás estados se indican en la tabla. No se modificó ni ejecutó código para generar evidencia adicional fuera de esos tests.
