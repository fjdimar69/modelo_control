# SPEC-001-BT — BackTest con ControladorMPC, TRIPS y TripsSolver

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Estado | Borrador pendiente de contraste y aprobación |
| Especificación superior | [SPEC-001](spec.md) |
| Instrucciones | [AGENTS.md](../../AGENTS.md) |

## 1. Objetivo y alcance

Definir y verificar la clase BackTest como orquestador de la simulación con ControladorMPC, problema TRIPS, TripsSolver y un predictor derivado de PredictorBase, de acuerdo con el diseño comunicado por el usuario.

Esta especificación desarrolla SPEC-001 para el itinerario concreto del código: primero validar BackTest y sus dependencias, después determinar qué contratos y pruebas son reutilizables para el backtest robusto. No supone que ambas implementaciones son idénticas. No redefine la estrategia, la formulación TRIPS, la función objetivo, restricciones, predictor ni API. Queda fuera el futuro agente adaptativo del radio.

## 2. Componentes y contratos por verificar

| Componente | Responsabilidad conceptual |
|---|---|
| BackTest | Orquestar la simulación temporal, coordinar datos, predictor, controlador, estado simulado y resultados. |
| PredictorBase | Contrato de los predictores intercambiables. Verificar entradas, salidas, disponibilidad temporal y subclases. |
| Predictor concreto | Implementar el modelo de predicción bajo ese contrato. |
| ControladorMPC | Generar decisiones de control a partir del estado y predicciones, mediante el problema TRIPS. |
| TRIPS | Representar variables, objetivo, restricciones y datos del problema. Confirmar clase y formulación real. |
| TripsSolver | Resolver TRIPS y devolver resultado y estado del solver según su interfaz. |
| Fuente de datos y estado simulado | Proporcionar precios/barras, ejecutar órdenes según contrato y mantener posiciones y contabilidad. Identificar propietario real de cada estado. |

Flujo conceptual (no secuencia de llamadas certificada):

    Datos / reloj -> BackTest <-> PredictorBase (implementación concreta)
                         |
                  ControladorMPC
                         |
                      TRIPS
                         |
                    TripsSolver
                         |
                 Decisión de control
                         |
           Mercado/estado simulado -> resultados

En la auditoría describir también la realimentación desde posiciones, órdenes y precios al controlador.

La ruta comunicada por el usuario es src/back_test/back_test.py; una lectura anterior del paquete mostró una importación de back_test.backtest.BackTest. Resolver el nombre de archivo y módulo efectivos en el repositorio local, sin renombrar ni mover nada. Los nombres de los demás componentes provienen del usuario: verificar su ubicación y cómo están cableados, sin asumir inyección de dependencias ni métodos concretos.

### Contratos a documentar con evidencias del código

1. Constructor, configuración, dependencias y estado inicial de BackTest.
2. Fuente de datos, reloj, formato de precios, barras y tratamiento del inicio/fin.
3. PredictorBase: métodos obligatorios, tipos, salida, representación de caminos, probabilidades y horizonte; momento de predicción y manejo de errores.
4. ControladorMPC: datos de entrada, estado previo, frecuencia de llamada, decisiones devueltas y momento de aplicación.
5. TRIPS y TripsSolver: creación del problema, parámetros, mapeo de resultados, status de solución, errores, precisiones, unidades y desempate.
6. Simulación de operaciones, precedencia temporal de eventos, posiciones y órdenes. Identificar propietario del estado.
7. Resultado del backtest: históricos, métricas, contabilidad, exportación y semántica de cada registro.
8. Finalización/reinicio, semillas, reutilización de instancias y ciclos/órdenes pendientes.

Describir la secuencia real de llamadas en un ciclo, y en dos ciclos solapados si se soportan, con ruta y líneas del código. No imponer un orden nuevo antes de confirmar el contrato. Si hay discrepancias, documentarlas y consultar al usuario.

## 3. Requisitos de la clase BackTest y casos de prueba objetivo

La siguiente matriz propone cobertura; NO afirma que estas pruebas existan. Los datos sintéticos, tolerancias y secuencias exactas se fijarán al confirmar los contratos. El criterio es la corrección del orquestador y de la integración, no que la estrategia obtenga ganancias.

| ID | Nivel | Caso y criterio de aceptación | Relación SPEC-001 |
|---|---|---|---|
| BTM-01 | Unidad/integración | Inicialización con predictor compatible, configuración y datos mínimos válidos. Estado inicial y dependencias coinciden con el contrato; entradas inválidas se señalan. | BT-01, BT-05, BT-17 |
| BTM-02 | Unidad | Predictor determinista derivado de PredictorBase, que registra llamadas. Verificar entradas, salidas y disponibilidad de la información por instante. | BT-03–05 |
| BTM-03 | Integración | Intercambiar dos predictores compatibles; BackTest utiliza el contrato base sin depender de un predictor concreto. No exigir decisiones iguales si las predicciones difieren. | BT-04–05, BT-13 |
| BTM-04 | Unidad/integración | Serie temporal corta conocida: traza con orden, número y momentos de llamadas al predictor y controlador según contrato; no se omiten ni duplican eventos. | BT-01–04, BT-09 |
| BTM-05 | Integración | Problema TRIPS pequeño calculable de modo independiente llega a TripsSolver; comprobar datos transferidos, factibilidad, objetivo y correspondencia solución/decisión aplicada. | BT-07, BT-09 |
| BTM-06 | Unidad/integración | Forzar o reproducir resultado no óptimo, infeasible/error del solver según API. No tratarlo como una solución válida ni modificar posiciones indebidamente. | BT-07, BT-12 |
| BTM-07 | Integración | Series con prefijo idéntico y futuros diferentes; comprobar decisiones iguales en el prefijo, con estado inicial y desempate/semillas fijados, sin información futura. | BT-03 |
| BTM-08 | Integración | Ciclos solapados y horizontes variables cuando sean soportados; conservar estado, origen y horizonte de cada ciclo y evitar doble aplicación/contabilización. | BT-04, BT-09 |
| BTM-09 | Unidad/integración | Decisiones que no ejecutan órdenes y órdenes que sí se ejecutan según contrato. No confundir propuesta futura con operación ejecutada; comprobar lotes, signos y tiempo. | BT-09–10 |
| BTM-10 | Integración | Orden diferida alcanzada/no alcanzada, modificación o cancelación cuando se soporten. Comprobar cronología y ejecución única. | BT-10 |
| BTM-11 | Integración | Apertura, evolución y cierre de posición con balance de referencia independiente; reconciliar cantidad, P&L, costes y estado final conforme a las reglas existentes. | BT-11, BT-16 |
| BTM-12 | Unidad/integración | Datos vacíos o incompletos, último instante, posiciones/órdenes/ciclos pendientes; verificar finalización y tratamiento explícito conforme al contrato. | BT-12 |
| BTM-13 | Regresión | Repetir dos veces la misma corrida con configuración y semilla iguales. Resultados consistentes dentro de tolerancia; descartar estado mutable compartido o filtración entre corridas independientes. | BT-13, BT-17 |
| BTM-14 | Integración end-to-end | BackTest con ControladorMPC, TRIPS, TripsSolver real y predictor concreto compatible, sobre datos sintéticos. Verificar traza completa, resultado, operaciones y contabilidad, sin cuentas reales. | BT-03–05, BT-07, BT-09–12, BT-16–17 |
| BTM-15 | Regresión end-to-end | Corrida histórica de referencia, identificada con commit, datos, configuración y versión de solver. Probar estabilidad de resultados tras cambios autorizados; no fijar una rentabilidad objetivo como criterio de corrección. | BT-13, BT-16–18 |

Casos condicionales: la equivalencia nominal/robusta, el cálculo causal del radio, la sensibilidad a probabilidades y la estabilidad bajo reoptimización siguen perteneciendo a BT-06, BT-08, BT-14 y BT-15 de SPEC-001. Determinar si BackTest participa en esos flujos; no suponer que los implementa ni trasladar su lógica aquí. No añadir capacidades no soportadas sin aprobación.

## 4. Identificar los tests actuales (primera tarea de Codex)

Buscar en todo el repositorio, no solo en tests/. Inspeccionar tests, src/back_test, experiments y scripts de entrada. Buscar referencias directas e indirectas a BackTest, ControladorMPC, PredictorBase, TripsSolver y TRIPS. Distinguir definiciones/importaciones de llamadas reales.

Identificar el framework existente (pytest, unittest, scripts u otros), convenciones de nombres y descubrimiento de pruebas, fixtures, parametrizaciones, mocks, dependencias de datos, solver y entorno. No instalar nuevas herramientas en esta etapa.

Clasificar cada prueba encontrada:

- **Directa de BackTest:** ejercita BackTest y contiene verificaciones observables sobre su comportamiento.
- **Integración de BackTest:** ejecuta su flujo con alguno o todos sus componentes reales; indicar qué componentes son dobles de prueba.
- **Dependencia:** prueba únicamente PredictorBase/subclases, ControladorMPC, TRIPS o TripsSolver; relevante, pero no demuestra por sí sola el comportamiento de BackTest.
- **Experimento/demo:** simula, genera gráficas o imprime resultados sin aserciones o criterios de aceptación automatizados.
- **No relacionada:** no cubre este flujo.

Los tests deben identificarse por ruta y nombre exacto de función/clase/método (o identificador del runner). No inventar nombres de archivos inexistentes y no confundir un smoke test sin comprobaciones específicas con cobertura de causalidad o contabilidad.

### 4.1 Inventario de tests actuales: formato solicitado

| Archivo y test real | Categoría | Componentes reales / dobles | Qué comprueba (aserciones) | BTM / BT cubiertos | Dependencias | Estado y evidencia |
|---|---|---|---|---|---|---|
| Por completar mediante inspección | — | — | — | — | — | No evaluado |

### 4.2 Matriz de cobertura

Para cada BTM-01…BTM-15 registrar prueba(s) existente(s), cobertura completa/parcial/ausente/no aplicable propuesta/pendiente de evidencia, motivo y prueba faltante. Separar existencia de prueba, cobertura y resultado de ejecución.

### 4.3 Ejecución inicial

Primero comprobar el intérprete, imports, dependencias y runner. Si ya existe pytest y se puede usar de forma segura, una opción es python -m pytest --collect-only -p no:cacheprovider con las opciones y rutas apropiadas; evitar generar bytecode cuando corresponda. La colección importa módulos: revisar antes posibles efectos laterales. Si el proyecto utiliza otro runner, preferir su comando existente.

Ejecutar pruebas existentes relevantes solo cuando sean seguras, aisladas y no modifiquen archivos, dependencias, datos originales ni cuentas reales. Si no puede hacerse sin esos efectos, dejar estado «no ejecutado» y motivo. Registrar comando, directorio de trabajo, selección, resultados y errores; no ocultar fallos de imports tras el movimiento a src.

## 5. Entregable de la auditoría (solo lectura)

1. Ruta y API real de BackTest; diagrama de colaboración y secuencia de ejecución.
2. Inventario de tests reales y experimentos relacionados, con clasificación de la sección 4.
3. Matriz de cobertura BTM-01…BTM-15 y relación con SPEC-001.
4. Errores demostrados, dependencias no disponibles, incertidumbres del contrato y preguntas concretas.
5. Plan priorizado: P0 causalidad, cronología, aplicación de decisiones, contabilidad y manejo de errores; P1 predictores intercambiables, integración TRIPS y reproducibilidad; P2 escenarios adicionales y extensión al robusto. Adaptar prioridades a la evidencia.
6. Propuesta de archivos de pruebas a crear o adaptar, respetando convenciones del repositorio y sin crearlos todavía.

Entregar en la conversación con referencias a archivos y líneas. No modificar código, tests, documentación o configuración; no hacer commits ni push hasta aprobación.

## 6. Aceptación

El subalcance queda validado cuando se confirma el contrato real de BackTest, se identifican y ejecutan las pruebas aplicables, se cubren los BTM pendientes mediante pruebas aprobadas, se registra evidencia reproducible y se resuelven los fallos críticos. Las excepciones deben ser explícitas y aprobadas.

El cierre de SPEC-001 general sigue siendo independiente de este hito y requiere sus propias comprobaciones del backtest robusto. Un resultado negativo de P&L no implica un backtest incorrecto.
