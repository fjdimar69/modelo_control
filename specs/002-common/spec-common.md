# SPEC-002 — Documentación del paquete common

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.2 |
| Tipo | Especificación de tarea de documentación |
| Alcance | src/common |
| Entregable | docs/common.md |
| Estado | Pendiente de ejecución y revisión |
| Instrucciones | [AGENTS.md](../../AGENTS.md) |

## 1. Objetivo

Documentar de forma fiel, concisa y verificable los tipos básicos de datos definidos en common, con sus interfaces, contratos, consumidores y pruebas asociadas. Esta documentación será la base para documentar posteriormente market y tree. No cambiar el comportamiento del código ni diseñar tipos nuevos.

## 2. Alcance y punto de partida

Archivos verificados en GitHub en la rama main:
- src/common/__init__.py: exporta Price y Candle.
- src/common/price.py: Price, constructor con bid y ask anotados como Decimal; propiedades bid y ask, representación textual.
- src/common/candle.py: Candle, dataclass con slots; time anotado como pandas.Timestamp, open/high/low/close como float y volume como int.

Contrastar lo anterior con la versión local efectiva y revisar si existe algún archivo adicional. No confundir anotaciones de tipos con validación en tiempo de ejecución.

**Contrato de Price confirmado explícitamente por el propietario el 18/12/2026: ask > bid (estricto), por tanto spread = ask - bid > 0.** No se admiten como valores válidos ask igual a bid ni ask menor que bid. El constructor inspeccionado almacena los argumentos sin comprobar esta condición. Esto es una discrepancia entre el contrato aprobado y la implementación; documentarla como tal. Queda pendiente acordar cómo debe responder el constructor ante un valor inválido (tipo de excepción u otro tratamiento). No implementar validaciones ni tests nuevos en esta tarea. Para Candle, verificar si existen comprobaciones de coherencia OHLC, volumen, tiempo o conversiones en los consumidores; no atribuirlas a Candle si no las realiza.

## 3. Tareas

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| COM-D01 | Inventariar el paquete | Listar módulos, clases, exportaciones y dependencias externas reales, incluyendo Decimal, dataclasses y pandas cuando corresponda. |
| COM-D02 | Documentar Price | Constructor, propiedades, tipos, unidades si se conocen, representación bid/ask, significado del spread (ask menos bid), comportamiento realmente implementado, mutabilidad/acceso, igualdad y validaciones si existen. Distinguir las propiedades expuestas del contrato de datos. |
| COM-D03 | Documentar Candle | Campos OHLCV, tiempo, tipos, constructor, significado de dataclass y slots, mutabilidad, igualdad, validaciones y unidades/semántica temporal conocidas. No atribuir una duración fija a cada vela ni un significado de volumen no respaldado. |
| COM-D04 | Documentar contratos e invariantes | Diferenciar explícitamente lo implementado, los contratos confirmados por el usuario, lo expresado en comentarios/docstrings, lo exigido por consumidores y lo pendiente de decidir. Revisar coherencia temporal y numérica, ask/bid, OHLC, volumen y conversiones Decimal/float en las fronteras reales. |
| COM-D05 | Identificar consumidores | Buscar referencias a Price y Candle en todo src, tests y experiments (incluidos imports desde common y desde sus submódulos). Agrupar consumidores por paquete, indicar qué datos o interfaces usan y referenciar archivo/línea. No extender la documentación al funcionamiento interno de market, tree o solvers. |
| COM-D06 | Identificar tests existentes | Identificar rutas y nombres de tests, sus aserciones y si cubren directamente common o solo lo utilizan indirectamente. Indicar huecos y estado de ejecución (superado/fallo/error/no ejecutado). No inventar tests ni darlos por superados sin ejecutarlos. |
| COM-D07 | Documentar ejemplos | Incluir un ejemplo mínimo correcto de uso de cada clase, empleando los tipos y la ruta de importación actuales. Diferenciar ejemplos ilustrativos de tests ejecutados. |
| COM-D08 | Revisar el entregable | Verificar nombres, firmas, referencias al código y alcance. Registrar versión/commit inspeccionado y si había cambios locales pertinentes. Identificar decisiones pendientes sin resolverlas por cuenta propia. |

La auditoría de tests es de identificación y cobertura. Ejecutar únicamente si las pruebas existentes son seguras, sus dependencias ya están disponibles y no se modifica código, configuración ni datos; de lo contrario indicar no ejecutado y motivo.

## 4. Estructura requerida de docs/common.md

1. Finalidad y posición del paquete en modelo_control.
2. Inventario de módulos y exportaciones.
3. Clase Price: API, semántica, contratos, ejemplo.
4. Clase Candle: API, semántica, contratos, ejemplo.
5. Dependencias y consumidores, con referencias a código.
6. Tests existentes: archivo/test, cobertura directa o indirecta, aserciones relevantes y estado.
7. Discrepancias, limitaciones y decisiones pendientes.
8. Trazabilidad: versión/commit inspeccionado y referencias.

Ajustar la extensión a la dimensión real del paquete; preferir tablas breves y ejemplos mínimos. Es suficiente un único documento Markdown. Usar enlaces relativos desde docs/common.md (por ejemplo, ../src/common/price.py) y referencias a líneas cuando sean útiles.

## 5. Restricciones

- Solo crear o actualizar docs/common.md, previa autorización explícita en el prompt.
- No modificar src, tests, imports, configuración, dependencias, AGENTS.md ni otras especificaciones.
- No añadir clases, validaciones, conversiones, tests ni refactorizaciones.
- No hacer commits ni push.
- No inferir reglas de negocio ni convenciones de precios, timestamps o volumen no confirmadas por el usuario ni establecidas por el código.
- No ampliar la tarea a los paquetes market o tree; solo identificar relaciones con common.
- Si falta un contrato o existen consumidores contradictorios, formular una pregunta concreta al usuario.

## 6. Cierre

La tarea concluye cuando existe docs/common.md, quedan cubiertos COM-D01 a COM-D08, están identificados los tests y consumidores reales, las incertidumbres están marcadas y se confirma que no se han modificado archivos ajenos al entregable.

Presentar en la conversación: resumen, ruta del documento, referencias principales, discrepancias relevantes y decisiones pendientes. No declarar aprobado un documento que aún debe revisar el usuario.
