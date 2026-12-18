# SPEC-004 — Documentación del paquete tree

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Tipo | Especificación de documentación del comportamiento existente |
| Alcance | Todos los módulos de `src/tree`, incluido `following` |
| Entregable | [docs/tree.md](../../docs/tree.md) |
| Estado | Documentación elaborada; pendiente de revisión del propietario |
| Fecha de inspección | 18/12/2026 |
| Revisión de código | `40ce976f606aff66a2752d6c5114b5800d7193c0` |
| Instrucciones | [AGENTS.md](../../AGENTS.md) |
| Antecedentes | [SPEC-001](../001-backtest/spec.md), [SPEC-002](../002-common/spec-common.md), [SPEC-003](../003-market/spec-market.md) |

## 1. Objetivo

Proporcionar una referencia verificable para usar y extender `tree` desde el resto del proyecto: estructuras de escenarios, generación de topología y cotizaciones, navegación por historias y señalización de reoptimización. Documentar lo implementado y distinguirlo de contratos aprobados, comentarios, supuestos de consumidores y decisiones pendientes.

La tarea autoriza crear esta especificación y `docs/tree.md`. No autoriza cambios funcionales, correcciones de tests, imports, configuración, dependencias, modelo financiero, probabilidades, radio, predictor, controlador o solver. No implica cerrar la fase de validación del backtest.

## 2. Inventario obligatorio

Revisar íntegramente los 20 módulos Python actuales y el README de seguimiento. Si cambia el inventario, actualizar su cobertura documental.

| Grupo | Archivos relativos a `src/tree/` |
|---|---|
| API del paquete | `__init__.py` |
| Estructuras | `nodo.py`, `rama.py`, `camino.py`, `arbol.py` |
| Parámetros | `datos_generacion_arbol.py`, `datos_aciertos_fallos.py`, `datos_multitrip.py` |
| Generación | `generador_arbol.py`, `generador_aciertos_fallos.py`, `generador_multitrip.py`, `servicio_generacion_arbol.py` |
| API de seguimiento | `following/__init__.py` |
| Seguimiento | `following/comparador_precios.py`, `following/estado_seguimiento.py`, `following/resultado_seguimiento.py`, `following/politica_seguimiento.py`, `following/politica_aciertos_fallos.py`, `following/politica_multitrip.py`, `following/seguidor_arbol.py` |
| Documentación previa | `following/README.md` |

## 3. Requisitos y criterios de aceptación

| ID | Requisito | Criterio observable en docs/tree.md |
|---|---|---|
| TREE-D01 | Inventario y arquitectura | Cada script figura con responsabilidad y enlace. Describir exportaciones reales, dependencias directas e indirectas y separación respecto a predictor, controlador, solver y Market. Incluir diagrama de relaciones. |
| TREE-D02 | Estructuras y API | Enumerar constructores, campos, propiedades y métodos públicos de Nodo, Rama, Camino y Arbol, con retornos, errores, mutaciones e invariantes efectivos. Diferenciar identidad del estado, etiqueta de precio y cotización. |
| TREE-D03 | Contratos numéricos y temporales | Precisar Decimal, ask > bid, finitud, validaciones según capa, mutabilidad superficial, significado de instante y horizonte. No convertir anotaciones de tipos en validaciones ni atribuir timestamps/ciclos al árbol. |
| TREE-D04 | Parámetros y generación | Documentar las tres clases de datos, Strategy, ambos generadores y servicio; firmas, fórmulas, nomenclatura, número de estados/ramas/caminos, spread, orden y costes de crecimiento. |
| TREE-D05 | Probabilidades | Distinguir probabilidades condicionales de ramas y de caminos, producto, caso None y camino sin ramas. Confirmar que no se inventan probabilidades ni se valida normalización conjunta. Explicar el orden requerido por consumidores. |
| TREE-D06 | Seguimiento | Documentar todos los componentes de following, comparación bid/ask y tolerancia, transiciones de estado, resultado, políticas y comportamiento ante desviación, ambigüedad, reinicio y errores. La petición de reoptimización debe distinguirse de su ejecución. |
| TREE-D07 | Integración y consumidores | Buscar usos en src, tests, experiments y scripts raíz. Identificar consumidores reales y API usada; separar integración existente de ejemplos propuestos. Explicar responsabilidades causales que conserva el llamador. |
| TREE-D08 | Ejemplos reproducibles | Incluir construcción manual con probabilidades, Multitrip H=2, aciertos/fallos, servicio y seguimiento. Usar imports reales y Decimal desde texto; dar resultados calculables y comprobar los ejemplos sin cambiar el código. |
| TREE-D09 | Pruebas y reorganización | Inventariar pruebas directas/indirectas, con nombres y aserciones representativas. Registrar comandos, intérprete, resultados y errores reales; distinguir bloqueos de importación, entorno gráfico y fallos funcionales. Identificar huecos sin crear tests nuevos. |
| TREE-D10 | Trazabilidad y límites | Registrar fecha, commit y estado local; enlazar fuentes y requisitos a secciones. Separar hallazgos demostrados, riesgos y decisiones pendientes. Confirmar que solo se añaden los dos entregables autorizados. |

## 4. Contratos que deben contrastarse

- El árbol representa historias de estados con un padre por nodo distinto de la raíz; compartir precio no autoriza fusionar historias. Las ramas avanzan estrictamente en `instante`, sin exigir saltos unitarios en la estructura genérica.
- `common.price.Price` es la cotización compartida. El contrato aprobado exige ask > bid, pero las comprobaciones varían entre `Price`, `Nodo`, parámetros de generación y comparador. Documentar cada frontera real.
- Multitrip usa H movimientos futuros, instantes 0..H, `2**H` caminos, `2**(H+1)-1` estados y `2**(H+1)-2` ramas. Con u subidas en k pasos: bid = bid inicial + incremento × (2u-k), ask = bid + spread inicial.
- En aciertos/fallos, con N aciertos previstos, hay `2N+1` estados, `2N` ramas y `N+1` caminos. El fallo k refleja el bid previsto respecto al bid del acierto previo; el primer previo es la raíz. Los fallos usan el spread inicial, los aciertos conservan sus objetos y spreads.
- Los generadores dejan las probabilidades en `None`. La validación topológica no garantiza una distribución normalizada ni una calibración estadística.
- El seguimiento compara exclusivamente los hijos del estado actual. No reconstruye árboles, actualiza probabilidades/radio, resuelve MILP ni ejecuta órdenes.
- Los instantes son índices relativos; identidad, origen y maduración de ciclos solapados y disponibilidad causal de previsiones/observaciones pertenecen al llamador.

Estos puntos describen el código inspeccionado y los contratos ya aprobados del proyecto; cualquier discrepancia se registra, sin corregirla durante esta tarea.

## 5. Estructura de la documentación

1. Finalidad, límites e inventario completo.
2. Arquitectura, dependencias y forma de importar.
3. Estructuras y API de navegación.
4. Precios, probabilidades, tiempo y mutabilidad.
5. Parámetros, generadores y servicio.
6. Seguimiento, estados, políticas y errores.
7. Ejemplos ejecutables con salidas esperadas.
8. Consumidores e integración causal.
9. Pruebas, comandos, resultados y plan de verificación pendiente.
10. Hallazgos, riesgos, trazabilidad y matriz de requisitos.

Mantener los contratos detallados en `docs/tree.md`; esta spec define su cobertura y criterios. Usar enlaces relativos al código y Mermaid cuando aclare las relaciones.

## 6. Verificación y límites de ejecución

Antes de escribir: comprobar raíz real de Git y cambios existentes, leer instrucciones/especificaciones, módulos completos, pruebas y consumidores. La raíz verificada es el repositorio independiente `modelo_control`; el árbol de trabajo inicial estaba limpio.

Usar el entorno local disponible, sin instalar dependencias. Ejecutar pruebas existentes seguras y ejemplos en procesos sin bytecode; configurar `PYTHONPATH` solo para la sesión con la ruta relativa `src`, sin editar imports ni empaquetado. Desactivar ventanas cuando sea posible; registrar restricciones del backend sin presentar errores de entorno como defectos de generación. No modificar datos ni ejecutar experimentos largos o conexiones reales.

La inspección detectó imports anteriores a la reorganización en `tests/test_arbol.py` y uso forzado de `TkAgg` en `tests/test_generadores_arbol.py`. El entregable debe conservar evidencia de sus errores y separar los casos que sí se ejecutaron. Una suite con errores no se declara superada.

Revisar enlaces locales, cobertura de los 20 scripts, ejemplos, ausencia de cambios fuera del alcance y espacios del diff. Las correcciones funcionales derivadas requerirán otro plan y autorización conforme a AGENTS.md.

## 7. Condición de entrega

Existe `docs/tree.md`, se cubren TREE-D01 a TREE-D10 y se presenta evidencia reproducible con limitaciones explícitas. La entrega documental puede completarse con pruebas existentes bloqueadas siempre que sus causas y siguientes pasos estén identificados; eso no certifica el paquete ni el backtest. El documento queda pendiente de revisión del propietario, sin commit ni push.
