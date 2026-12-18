# AGENTS.md — modelo_control

## 1. Identidad, alcance y objetivo

- Proyecto de trabajo actual: `modelo_control`, proyecto Python independiente, con repositorio Git propio en su raíz.
- Trabajar desde VS Code con Codex, abriendo la raíz de `modelo_control`. No modificar archivos de otros repositorios ni introducir dependencias externas no autorizadas.
- Verificar la raíz real de Git con `git rev-parse --show-toplevel` antes de realizar cambios. Si aún no corresponde al proyecto independiente, informar al usuario; no inicializar ni reconfigurar Git por cuenta propia.
- NO confundir con Viermo, proyecto antiguo en C#.
- El framework aplica control predictivo (MPC) adaptativo y robusto a FOREX, con Range Bars, árboles/caminos probabilísticos, horizontes variables, ciclos de predicción solapados y optimización MILP.
- **Fase actual:** cerrar, depurar y validar el backtest existente, conservando el modelo de control y la calibración heurística del radio de incertidumbre. Comparar control nominal y robusto.
- **Fase posterior:** desarrollar un agente de aprendizaje para el radio de incertidumbre y compararlo con la referencia validada. No implementarlo ahora.

## 2. Estructura del proyecto

La siguiente estructura refleja la reorganización comunicada por el usuario. Confirmar nombres, contenido real y dependencias al inspeccionar el repositorio.

```text
modelo_control/
├── src/
│   ├── back_test/
│   ├── common/
│   ├── drawing/
│   ├── lp_model/
│   ├── market/
│   ├── mcpa/
│   ├── predict_ia/
│   ├── rangebars/
│   └── tree/
├── tests/
├── experiments/
├── data/
├── env311/
├── specs/
│   └── 001-backtest/
├── main_forex.py
├── recortar_csv.py
└── AGENTS.md
```

- `src/`: módulos del framework. Respetar los nombres actuales, en particular `back_test`.
- `main_forex.py` y `recortar_csv.py`: scripts actualmente en la raíz; conservar su ubicación mientras no se apruebe otro cambio.
- `tests/`: pruebas automatizadas (unitarias, integración y regresión); fuera de `src/`. Crear subcarpetas cuando sean necesarias.
- `experiments/`: configuraciones, scripts de experimentación y resultados compactos trazables; no confundir un experimento con una prueba de corrección.
- `data/`: datos de entrada y trabajo; comprobar qué datos están versionados. No moverlos ni sobrescribirlos sin autorización.
- `env311/`: entorno local existente; verificar el intérprete Python seleccionado y sus dependencias. No editar el entorno directamente ni incluirlo en Git.
- `docs/`: documentación técnica; crear cuando resulte necesario.
- `specs/`: especificaciones SDD.
- `.agents/skills/`: skills locales de Codex; crear cuando sean necesarias.
- Tras la reorganización, verificar imports, resolución de rutas, directorio de trabajo, configuración de VS Code y descubrimiento de tests. No introducir cambios de lógica para resolver problemas de estructura. Evitar parches de `sys.path` dispersos o rutas absolutas de una máquina; acordar una solución de empaquetado/imports tras inspeccionar el código.
- Mantener la raíz limpia. Verificar que `.gitignore` excluya entornos virtuales, cachés, secretos, datos masivos y resultados generados según corresponda; no borrar archivos ya versionados automáticamente.

## 3. Desarrollo dirigido por especificaciones (SDD)

La especificación inicial de esta fase es [specs/001-backtest/spec.md](specs/001-backtest/spec.md). Si conserva referencias a la organización anterior, señalarlo y proponer una actualización documental, sin alterar sus requisitos funcionales.

Flujo obligatorio para cambios funcionales:

1. Leer las instrucciones, especificaciones y documentación aplicables. Inspeccionar código, pruebas, configuración y estado de Git.
2. Contrastar el comportamiento real con la especificación. Identificar defectos con evidencia, hipótesis pendientes y mejoras opcionales por separado.
3. Proponer un plan acotado: requisitos afectados, archivos, causa, solución, pruebas y riesgos. Si aparece una decisión matemática o de negocio no especificada, solicitar aclaración.
4. Antes de editar, presentar el plan y esperar aprobación del usuario. No convertir una auditoría de solo lectura en una implementación.
5. Tras aprobación, reproducir el fallo mediante una prueba cuando sea viable, introducir el cambio mínimo, ejecutar pruebas y revisar el diff.
6. Informar de requisitos satisfechos, pruebas ejecutadas con resultados, limitaciones y pendientes. Actualizar la documentación si cambia un contrato aprobado.

No inventar nombres de archivos, interfaces o modelos. Los nombres `Market`, `ControladorRobusto`, `TripsSolver` y `CalculadorRadioCausal` son referencias del diseño discutido; verificar su existencia, responsabilidades y contratos reales.

Si código y especificación discrepan, no decidir automáticamente que uno es correcto: documentar la discrepancia y solicitar decisión si tiene consecuencias funcionales o matemáticas.

## 4. Invariantes y límites técnicos

- Mantener la separación entre predictor, controlador, solver, simulación de mercado/ejecución y evaluación.
- Preservar la formulación matemática, los signos, unidades, escalas, restricciones, objetivo y semántica de EQd (según su definición aprobada en el proyecto). No reinterpretarlos sin aprobación.
- Respetar causalidad: ninguna decisión puede utilizar precios, caminos observados, etiquetas o errores que todavía no estén disponibles en el instante de decisión.
- Los ciclos solapados deben conservar su identidad, origen, horizonte y momento de maduración. No tratarlos automáticamente como observaciones estadísticamente independientes.
- La calibración del radio seguirá siendo heurística y causal; Brier no equivale por sí mismo a una distancia L1 ni certifica cobertura distribucional. Verificar la fórmula, límites y actualización existentes antes de tocar nada.
- Distinguir robustez de valor objetivo, robustez de las decisiones, estabilidad temporal y estabilidad de lazo cerrado. Ninguna implica automáticamente las otras.
- El MILP ya es suficientemente rápido y busca el óptimo. Comprobar estado del solver y validez de la solución. No priorizar aceleración, parada anticipada ni latencia salvo petición explícita y beneficio demostrado.
- Preservar la semántica de órdenes diferidas: distinguir creación, activación, modificación, cancelación, ejecución y expiración según el modelo existente. Respetar la cronología y los datos realmente disponibles.
- No añadir penalizaciones por cambios de órdenes, histéresis, modelos de aprendizaje o nuevas estrategias en esta fase.
- No conectar el backtest a cuentas reales ni emitir órdenes reales. No exponer credenciales o datos privados en logs o Git.

## 5. Pruebas y evidencia

- Descubrir primero el entorno de ejecución, versiones, dependencias, solver, comandos y pruebas existentes. No asumir herramientas, versiones o detalles de implementación no verificados.
- Preferir pruebas pequeñas, deterministas y con resultado calculable a mano, además de pruebas de integración y regresión end-to-end.
- Mantener separada la simulación del mercado de las métricas de evaluación.
- Comparar controladores bajo datos, estado inicial, costes, modelo de ejecución, horizonte y configuración equivalentes; variar únicamente los factores del experimento.
- Registrar versión de código, configuración efectiva, identificador de datos, intervalo, semillas cuando proceda y resultados.
- No validar únicamente por P&L. Medir también EQd según contrato, drawdown, costes, cambios de órdenes, variaciones de lotes, sensibilidad a probabilidades y errores de predicción.
- Separar entrenamiento/calibración y validación fuera de muestra; impedir cruces de horizontes y fugas de información entre bloques cuando corresponda.
- No afirmar que una prueba ha pasado si no se ejecutó. No afirmar rentabilidad, garantías estadísticas o estabilidad formal sin evidencia suficiente.
- Ante errores del solver, datos inválidos o incertidumbre en la ejecución, informar explícitamente; no ocultar fallos mediante valores por defecto o excepciones genéricas.

## 6. Código, documentación y Git

- Respetar convenciones existentes; cambios mínimos, legibles y verificables. No realizar refactorizaciones masivas ni introducir dependencias innecesarias.
- Mantener documentación técnica en `docs/` y especificaciones en `specs/`. Crear esas carpetas solo cuando sean necesarias.
- Las skills reutilizables se ubicarán en `.agents/skills/<nombre>/SKILL.md`; añadirlas cuando el procedimiento esté claro y evitar duplicar reglas permanentes.
- Evitar duplicar la verdad técnica: las normas generales pertenecen aquí; los requisitos verificables, a la especificación; las decisiones matemáticas y contratos, a la documentación pertinente; los procedimientos repetibles, a skills.
- Revisar `git status` antes de editar. Preservar cambios existentes del usuario. No revertir, borrar, hacer commit, push ni crear tags sin autorización.
- Guardar configuraciones y resultados compactos de referencia de forma reproducible. No incorporar datasets masivos, secretos ni artefactos generados a Git.
- No declarar terminada la fase 1 hasta cumplir los criterios de aceptación de su especificación o registrar excepciones explícitamente aprobadas por el usuario.

## 7. Formato de entrega de Codex

Responder en español, con referencias a archivos y líneas cuando sean útiles. Para cada revisión o cambio indicar:
- objetivo y requisitos (IDs) afectados;
- hallazgos demostrados y dudas;
- archivos leídos o modificados y motivo;
- comandos de prueba, resultado y evidencia;
- riesgos residuales y siguiente paso.

El primer trabajo es una auditoría de solo lectura del backtest, incluyendo la verificación de la reorganización del código, y la elaboración de su plan de verificación.
