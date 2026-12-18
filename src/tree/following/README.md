# Fase 3 — tree.following

Subsistema independiente de seguimiento de un árbol **ya generado**. No importa MPC, Market ni OR-Tools.

## Componentes

- `estado_seguimiento.py`: Enum `EstadoSeguimiento` (`NO_INICIADO`, `INICIAL`, `EN_CURSO`, `TERMINADO`, `DESVIACION`).
- `resultado_seguimiento.py`: resultado inmutable que recibe el controlador.
- `comparador_precios.py`: compara Bid/Ask de `common.price.Price` con tolerancia opcional `Decimal`.
- `politica_seguimiento.py`: Strategy abstracta.
- `politica_aciertos_fallos.py`: acierto intermedio continúa; fallo o último acierto requiere nuevo modelo.
- `politica_multitrip.py`: reoptimización MPC en cada paso (por defecto), o seguimiento hasta hoja.
- `seguidor_arbol.py`: mantiene el estado y detecta el **hijo** alcanzado, conservando la historia.

## Uso

```python
from tree.following.seguidor_arbol import SeguidorArbol
from tree.following.politica_aciertos_fallos import PoliticaAciertosFallos
from tree.following.politica_multitrip import PoliticaMultitrip

# arbol: generado por GeneradorAciertosFallos o GeneradorMultitrip
seguidor = SeguidorArbol(PoliticaAciertosFallos())
resultado_inicio = seguidor.iniciar(arbol)
resultado = seguidor.avanzar(precio_real)  # objeto common.price.Price
if resultado.requiere_reoptimizacion:
    # La reconstrucción y el solver pertenecen al ControladorMPC.
    pass

# Multitrip: True -> solicitar reoptimización en cada nueva vela.
seguidor_mpc = SeguidorArbol(PoliticaMultitrip(reoptimizar_en_cada_paso=True))
# False -> conservar el mismo árbol hasta la hoja o hasta una desviación.
seguidor_hasta_hoja = SeguidorArbol(PoliticaMultitrip(reoptimizar_en_cada_paso=False))
```

La propiedad `camino_recorrido` expone los nodos y ramas que se han observado.

## Contrato y decisiones de diseño

1. Se comprueba únicamente entre los hijos del nodo actual. `S22_C1` y `S22_C2` se distinguen por la historia.
2. Si ninguno coincide, devuelve `DESVIACION`, conserva el último nodo válido y solicita reoptimización.
3. Si coinciden **varios hijos**, se lanza `ValueError`, en lugar de elegir arbitrariamente uno.
4. Si un hijo no tiene precio, se lanza `ValueError` (árbol incompleto para seguimiento).
5. `avanzar` no ejecuta órdenes ni crea un nuevo árbol. Una petición de reoptimización en `EN_CURSO` es una señal al controlador; no termina automáticamente la sesión.
6. Tras `TERMINADO` o `DESVIACION`, usar `iniciar(nuevo_arbol)` antes de avanzar.
7. Los precios de `Price` deben ser `Decimal`; la tolerancia, si se usa, se expresa en unidades de precio, no en pips.

**Integración:** copiar solo los archivos dentro de `tree/following/` a ese mismo directorio de tu proyecto. Se necesitan las fases 1 y 2 instaladas, más `common/price.py`.
