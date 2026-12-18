# Paquete `tree`

Referencia de la implementación inspeccionada el 18/12/2026, para [SPEC-004](../specs/004-tree/spec-tree.md), TREE-D01 a TREE-D10. Describe las estructuras, generación y seguimiento de escenarios que pueden consumir los controladores y solvers del proyecto.

## 1. Finalidad e inventario

`tree` construye árboles de historias de estados, conserva sus cotizaciones bid/ask y permite seguir una historia mediante precios observados. No obtiene datos, predice probabilidades, calcula el radio de incertidumbre, optimiza ni ejecuta operaciones. Una rama no es una orden y un camino no es una posición financiera.

Se han revisado íntegramente estos **20 módulos Python**, además del [README de following](../src/tree/following/README.md):

| Archivo en src/tree | Responsabilidad |
|---|---|
| [__init__.py](../src/tree/__init__.py) | Docstring del paquete; no reexporta clases ni define `__all__`. |
| [nodo.py](../src/tree/nodo.py) | `Nodo`: estado identificado, instante relativo, etiqueta y cotización opcional. |
| [rama.py](../src/tree/rama.py) | `Rama`: transición y probabilidad condicional opcional. |
| [camino.py](../src/tree/camino.py) | `Camino`: secuencia coherente de nodos y ramas. |
| [arbol.py](../src/tree/arbol.py) | `Arbol`: construcción mutable, consultas, validación y recorridos. |
| [datos_generacion_arbol.py](../src/tree/datos_generacion_arbol.py) | `DatosGeneracionArbol`: valida el precio inicial. |
| [datos_aciertos_fallos.py](../src/tree/datos_aciertos_fallos.py) | `DatosAciertosFallos`: secuencia no vacía de aciertos previstos. |
| [datos_multitrip.py](../src/tree/datos_multitrip.py) | `DatosMultitrip`: horizonte e incremento. |
| [generador_arbol.py](../src/tree/generador_arbol.py) | `GeneradorArbol[T_Datos]`: contrato abstracto Strategy. |
| [generador_aciertos_fallos.py](../src/tree/generador_aciertos_fallos.py) | `GeneradorAciertosFallos`: aciertos sucesivos con fallo terminal por nivel. |
| [generador_multitrip.py](../src/tree/generador_multitrip.py) | `GeneradorMultitrip`: árbol binario completo sin fusionar historias. |
| [servicio_generacion_arbol.py](../src/tree/servicio_generacion_arbol.py) | `ServicioGeneracionArbol`: adapta un contexto a los parámetros del generador. |
| [following/__init__.py](../src/tree/following/__init__.py) | Docstring del subpaquete; sin reexportaciones ni `__all__`. |
| [following/comparador_precios.py](../src/tree/following/comparador_precios.py) | `ComparadorPrecios`: igualdad bid/ask con tolerancia. |
| [following/estado_seguimiento.py](../src/tree/following/estado_seguimiento.py) | `EstadoSeguimiento`: enum de estados de sesión. |
| [following/resultado_seguimiento.py](../src/tree/following/resultado_seguimiento.py) | `ResultadoSeguimiento`: resultado informativo de inicio/avance. |
| [following/politica_seguimiento.py](../src/tree/following/politica_seguimiento.py) | `PoliticaSeguimiento`: contrato abstracto de reoptimización. |
| [following/politica_aciertos_fallos.py](../src/tree/following/politica_aciertos_fallos.py) | `PoliticaAciertosFallos`: continuar aciertos intermedios. |
| [following/politica_multitrip.py](../src/tree/following/politica_multitrip.py) | `PoliticaMultitrip`: reoptimizar en cada paso o al llegar a hoja. |
| [following/seguidor_arbol.py](../src/tree/following/seguidor_arbol.py) | `SeguidorArbol`: sesión mutable que identifica el hijo alcanzado. |

## 2. Arquitectura e imports

```mermaid
classDiagram
    DatosGeneracionArbol <|-- DatosMultitrip
    DatosGeneracionArbol <|-- DatosAciertosFallos
    GeneradorArbol <|-- GeneradorMultitrip
    GeneradorArbol <|-- GeneradorAciertosFallos
    ServicioGeneracionArbol o-- GeneradorArbol : delega
    GeneradorArbol ..> Arbol : produce
    Arbol *-- Nodo
    Arbol *-- Rama
    Arbol ..> Camino : consulta
    Camino o-- Nodo
    Camino o-- Rama
    Nodo o-- Price : common
    SeguidorArbol o-- Arbol
    SeguidorArbol o-- ComparadorPrecios
    SeguidorArbol o-- PoliticaSeguimiento
    PoliticaSeguimiento <|-- PoliticaMultitrip
    PoliticaSeguimiento <|-- PoliticaAciertosFallos
    SeguidorArbol ..> ResultadoSeguimiento
    ResultadoSeguimiento --> EstadoSeguimiento
```

Dependencias directas: biblioteca estándar (`dataclasses`, `decimal`, `typing`, `collections`, `itertools`, `abc`, `enum`) y `common.price.Price`. No hay imports de Market, controladores, dibujo ni OR-Tools dentro de `tree`. Existe dependencia indirecta de `pandas`: importar `common.price` ejecuta [common/__init__.py](../src/common/__init__.py), que importa `Candle`.

Importar clases desde sus módulos, por ejemplo `from tree.arbol import Arbol`; `from tree import Arbol` no está publicado por el inicializador. Mantener el mismo espacio de nombres `tree.*` y `common.*` en toda la aplicación para preservar la identidad de clases usada en `isinstance`.

Con la reorganización actual, `src` debe estar en la ruta de importación. Para ejecutar los ejemplos desde la raíz en PowerShell, basta con configurar el proceso:

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
.\env311\Scripts\python.exe -B
```

No se ha añadido una solución de empaquetado ni modificado la configuración del proyecto. El intérprete comprobado es `env311/Scripts/python.exe`, Python 3.11.2; versiones importadas: pandas 3.0.6, matplotlib 3.10.9 y ortools 9.15.6755. No se requieren matplotlib u OR-Tools para construir y seguir árboles.

## 3. Estructuras y API de navegación

### Nodo

Firma: `Nodo(id: str, instante: int, nombre_precio: str, precio: Optional[Price] = None)`. Dataclass `frozen=True, slots=True`.

- `id` identifica un estado/historia, no una cotización. `nombre_precio` es una etiqueta; ambos exigen texto no vacío tras `strip()`, pero se almacena el texto original. Incumplirlo produce `ValueError`.
- `instante` exige entero no booleano y >= 0 (`ValueError`). Es un índice relativo, sin timestamp, zona horaria o duración de vela implícitos.
- `precio` admite `common.price.Price` o `None`; otro tipo produce `TypeError`. No valida aquí Decimal, finitud, positividad ni spread.

Dos estados pueden tener la misma etiqueta y bid/ask. En Multitrip H=2, `S22_C1` y `S22_C2` comparten `P22`, pero sus padres son distintos. Fusionarlos perdería la historia de decisiones.

### Rama

Firma: `Rama(origen: str, destino: str, etiqueta: str = '', probabilidad_condicional: Optional[Decimal] = None)`. Dataclass congelada con slots.

Rechaza identificadores falsos/vacíos y origen igual a destino (`ValueError`); no comprueba explícitamente que sean strings ni valida el tipo/contenido de `etiqueta`. La existencia de los nodos se comprueba al insertar la rama en el árbol.

Si se suministra probabilidad, convierte mediante `Decimal(str(valor))`: admite también representaciones convertibles, aunque la anotación sea Decimal. Rechaza conversión inválida, no finitos y valores fuera de [0,1] con `ValueError`. La probabilidad es **P(destino | origen)**; `None` significa desconocida, no cero.

### Camino

Firma: `Camino(nodos: Tuple[Nodo, ...], ramas: Tuple[Rama, ...])`. Dataclass congelada con slots.

Exige al menos un nodo, una rama menos que nodos y correspondencia de los extremos de cada rama con los nodos consecutivos (`ValueError`). No valida por sí sola el avance temporal ni convierte automáticamente listas a tuplas: usar tuplas como indica su contrato.

| Propiedad | Resultado |
|---|---|
| `ids` | Tupla de IDs en orden. |
| `origen`, `destino` | Primer y último `Nodo`. |
| `probabilidad` | Producto Decimal de probabilidades condicionales; `None` si falta cualquiera; `Decimal(1)` para un camino sin ramas. |

### Arbol

Firma: `Arbol(raiz: Nodo, nombre: str = '')`. El constructor crea los índices internos con una única raíz. `nombre` es un atributo público mutable; no se valida explícitamente el tipo de la raíz ni de los objetos insertados como se hace en otras capas.

| API | Retorno y comportamiento |
|---|---|
| `raiz` | `Nodo` raíz. |
| `nodos`, `ramas` | Tuplas nuevas con los objetos existentes, en orden de inserción; no son copias profundas. |
| `agregar_nodo(nodo: Nodo) -> None` | Inserta nodo inicialmente desconectado; ID repetido: `ValueError`. Muta índices de nodos, hijos y padres. |
| `agregar_rama(rama: Rama) -> None` | Exige ambos nodos existentes, destino distinto de raíz, par origen/destino nuevo, destino sin padre y `instante_origen < instante_destino`; incumplirlo: `ValueError`. Muta ramas, hijos y padre después de las comprobaciones. |
| `obtener_nodo(id_nodo: str) -> Nodo` | Consulta por ID; inexistente: `KeyError`. |
| `buscar_por_precio(nombre_precio: str) -> Tuple[Nodo, ...]` | Busca por etiqueta, no por bid/ask; puede devolver varios estados o ninguno. |
| `buscar_por_cotizacion(precio: Price) -> Tuple[Nodo, ...]` | Exige Price (`TypeError`); compara bid y ask por valor y omite nodos sin precio. No usa tolerancia ni valida finitud/spread. |
| `padre(id_nodo: str) -> Optional[Nodo]` | `None` para raíz o nodo aún desconectado; ID inexistente: `KeyError`. |
| `hijos(id_nodo: str) -> Tuple[Nodo, ...]` | Sucesores en orden de inserción de ramas; ID inexistente: `KeyError`. |
| `hojas() -> Tuple[Nodo, ...]` | Todos los nodos sin hijos en orden de inserción de nodos, incluidos desconectados mientras se construye. |
| `validar() -> None` | Exige número de ramas = nodos - 1 y conectividad desde la raíz mediante BFS. Incumplirlo: `ValueError`. No muta. |
| `camino_hasta(id_nodo: str) -> Camino` | Reconstruye por padres. ID inexistente: `KeyError`; desconectado de raíz: `ValueError`. No exige que el resto del árbol esté completo. |
| `caminos_terminales() -> Tuple[Camino, ...]` | Primero valida todo el árbol y luego enumera un camino por hoja en el orden de `hojas()`. |

Un árbol de solo la raíz es válido y tiene un camino, cuya probabilidad es 1. Se permite construir por etapas con nodos desconectados; validar antes de entregar el árbol al consumidor. La raíz puede tener instante distinto de cero en construcción manual y las ramas pueden saltar índices; los generadores sí usan 0..H y pasos unitarios.

No hay API pública para eliminar/reemplazar nodos o ramas. Para cambiar probabilidades de una rama congelada, construir otro árbol con nuevas ramas; no modificar índices privados.

## 4. Precios, probabilidades, tiempo y mutabilidad

El contrato aprobado de precios del proyecto es **ask > bid**, con spread estrictamente positivo; véase [SPEC-002](../specs/002-common/spec-common.md). Las validaciones reales no son uniformes:

| Capa | Comprobación efectiva |
|---|---|
| `common.Price` | Almacena argumentos; no valida sus tipos, finitud o spread. |
| `Nodo` | Solo pertenencia a Price o None. |
| Datos de generación | Precio inicial y aciertos: Price, bid/ask Decimal finitos y ask > bid. No exige bid positivo. |
| Generadores | Exigen la clase de datos correcta; confían en los parámetros ya construidos. No revalidan todas las cotizaciones tras operaciones aritméticas. |
| `ComparadorPrecios` | Exige Price con componentes Decimal finitos, pero no comprueba ask > bid. |

`Price` expone bid/ask mediante propiedades sin setter, pero sus atributos `_bid`/`_ask` son modificables. Congelar `Nodo` o los datos no congela el objeto Price contenido. `DatosAciertosFallos` transforma su secuencia en tupla, conservando las instancias de precios. El árbol, el servicio y el seguidor mantienen referencias; no proporcionan aislamiento profundo ni seguridad frente a mutaciones concurrentes. Mantener los precios y la topología estables durante su consumo.

Las probabilidades se calculan con el contexto Decimal activo; no hay redondeo o cuantización financiera propia. Ni `Arbol.validar()` ni `Camino` comprueban que las probabilidades de los hijos sumen uno o que todos los caminos formen una distribución completa. `None` no se sustituye por probabilidad uniforme. La distribución de caminos utilizada por el controlador puede recibirse por separado: no es obligatorio que esté almacenada en las ramas.

`instante` y `horizonte` cuentan movimientos, no segundos. El paquete no almacena identificador de ciclo, instante global, origen temporal, maduración, observaciones o etiquetas futuras. Generar un escenario no significa observarlo. El llamador debe suministrar únicamente previsiones disponibles en el instante de decisión y cotizaciones ya observadas al seguidor, y conservar por separado la identidad de los ciclos solapados. No hay validación de timestamps ni garantía causal automática.

## 5. Parámetros, generadores y servicio

### Parámetros

Las tres clases son dataclasses `frozen=True`, sin slots declarados; las derivadas ejecutan la validación base.

| Constructor | Validaciones adicionales y errores |
|---|---|
| `DatosGeneracionArbol(precio_inicial: Price)` | Price y componentes Decimal: `TypeError`; componentes no finitos o ask <= bid: `ValueError`. |
| `DatosAciertosFallos(precio_inicial: Price, precios_acierto: Tuple[Price, ...])` | Convierte la secuencia a tupla; vacía: `ValueError`; cada precio aplica los mismos requisitos de tipo, finitud y spread del inicial. No exige aciertos ascendentes, distintos o equidistantes. |
| `DatosMultitrip(precio_inicial: Price, horizonte: int, incremento: Decimal)` | Horizonte entero no booleano >=1: `ValueError`; incremento no Decimal: `TypeError`; no finito o <=0: `ValueError`. No fija un máximo de horizonte. |

El incremento y la tolerancia se expresan en unidades de cotización, sin conversión a pips. No hay validación de positividad de cotizaciones generadas: con desplazamientos grandes podrían resultar bid negativos sin incumplir la comprobación de spread.

### Contrato y servicio

`GeneradorArbol[T_Datos]` es una clase abstracta genérica, con T_Datos acotado a `DatosGeneracionArbol` y método `generar(datos: T_Datos) -> Arbol`. Las implementaciones concretas rechazan datos de otra familia con `TypeError` y devuelven un árbol nuevo ya validado. La independencia topológica no implica copiar profundamente los precios iniciales/previstos.

`ServicioGeneracionArbol(generador: GeneradorArbol[T_Datos], configurador: Callable[[T_Contexto], T_Datos])` expone `generar(contexto: T_Contexto) -> Arbol`. En cada llamada ejecuta `datos = configurador(contexto)` y delega en el generador. No cachea, valida tipos explícitamente, captura excepciones ni añade metadatos de ciclo. El configurador interpreta el contexto; sus excepciones y las del generador se propagan. La mención de `ControladorMPC` en el docstring es conceptual, no un import ni una integración demostrada.

### GeneradorAciertosFallos

`generar(datos: DatosAciertosFallos) -> Arbol` crea raíz `S00`, etiqueta `P00`, instante 0 y nombre de árbol `Aciertos/Fallos`. Para cada k=1..N crea primero `S{k}f`/`P{k}f` y luego `S{k}a`/`P{k}a`, conectados al acierto anterior con etiquetas `fallo` y `acierto`.

Con b0 = bid inicial, bk = bid del acierto previsto k y s0 = ask inicial - bid inicial:

```text
bid_fallo(k) = 2 * b(k-1) - bk
ask_fallo(k) = bid_fallo(k) + s0
```

Los fallos son hojas; el último acierto también es hoja. Los Price de los aciertos y de la raíz son los objetos suministrados: sus spreads pueden diferir. El spread inicial permanece constante solo en los precios de fallo creados. Se generan `2N+1` nodos, `2N` ramas y `N+1` caminos, ordenados por fallo 1, fallo 2, ..., fallo N, éxito de N aciertos. Todos tienen probabilidad `None`; las etiquetas no cuantifican exactitud estadística.

La construcción tiene tamaño lineal en N. Materializar todos los caminos con sus prefijos repetidos ocupa un número de referencias cuadrático en N.

### GeneradorMultitrip

`generar(datos: DatosMultitrip) -> Arbol` crea nombre `Multitrip H={H}` y raíz `S00`/`P00`. H cuenta **movimientos futuros**: H=2 tiene tres instantes y cuatro caminos.

Enumera historias por nivel con U antes de D. Para una historia de longitud k con u subidas:

```text
j = k - u + 1
nombre_precio = P{k}{j}
bid = bid_inicial + incremento * (2*u - k)
ask = bid + spread_inicial
```

El ID es `S{k}{j}` si todas las direcciones coinciden; para historias mixtas añade `_C{i}`, donde i es el valor binario de la historia, U=0 y D=1. Ese sufijo identifica el prefijo de longitud k, no una probabilidad ni necesariamente el índice de un camino final en un horizonte mayor. Las etiquetas de ramas son `sube` y `baja`.

Hay `2**(H+1)-1` nodos, `2**(H+1)-2` ramas y `2**H` hojas/caminos. El número de etiquetas de precio por nivel acumuladas es `(H+1)*(H+2)//2`; una cotización puede además repetirse en niveles distintos. Los precios recombinan, los estados no. El tamaño crece exponencialmente; el procesamiento de historias y la materialización de caminos añaden un factor de longitud H. No aumentar el horizonte suponiendo que solo se almacenará un árbol de precios recombinante.

Las probabilidades quedan en `None`. El orden terminal es el binario de las historias, U antes de D. Para H=2:

| Índice convencional | Historia | Camino de IDs | Bid terminal si b0=1.25000, incremento=0.00100 |
|---|---|---|---|
| C0 | UU | S00 → S11 → S21 | 1.25200 |
| C1 | UD | S00 → S11 → S22_C1 | 1.25000 |
| C2 | DU | S00 → S12 → S22_C2 | 1.25000 |
| C3 | DD | S00 → S12 → S23 | 1.24800 |

El ask de cada fila es bid + 0.00012 si ese es el spread inicial. `Camino` no tiene un campo `Cj`: esa denominación es una convención de los consumidores.

## 6. Seguimiento de una historia

### Comparador y resultado

`ComparadorPrecios(tolerancia: Decimal = Decimal('0'))` exige Decimal (`TypeError`), finito y >=0 (`ValueError`). La propiedad `tolerancia` expone el valor. `coinciden(esperado: Price, observado: Price) -> bool` exige ambos Price (`TypeError`) y sus cuatro componentes Decimal finitos (`ValueError`). Devuelve:

```text
abs(bid_esperado - bid_observado) <= tolerancia
y abs(ask_esperado - ask_observado) <= tolerancia
```

La frontera es inclusiva. No selecciona el precio más cercano ni ignora el spread. Una tolerancia amplia puede hacer coincidir varios hijos.

`ResultadoSeguimiento(nodo_anterior: Optional[Nodo], nodo_actual: Nodo, rama: Optional[Rama], estado: EstadoSeguimiento, requiere_reoptimizacion: bool)` es una dataclass congelada con slots, sin validación propia de campos. Contiene referencias a los nodos/ramas; no copia precios. Al iniciar, anterior y rama son None. En desviación, anterior y actual son el último nodo válido y rama es None.

### Políticas

`PoliticaSeguimiento` es abstracta. Su método `requiere_reoptimizacion(arbol: Arbol, rama: Rama, nodo: Nodo) -> bool` interpreta el paso ya identificado. Para implementar otra política, heredar de esta clase; el seguidor exige `isinstance`, no basta un objeto con método homónimo.

| Política | Regla y errores |
|---|---|
| `PoliticaAciertosFallos()` | True en `fallo` o nodo sin hijos; False en acierto intermedio. Etiqueta distinta de `acierto`/`fallo`: `ValueError`. |
| `PoliticaMultitrip(reoptimizar_en_cada_paso: bool = True)` | Exige bool (`TypeError`), expuesto por propiedad del mismo nombre. True en cada paso por defecto; si False, solo en hoja. Etiqueta distinta de `sube`/`baja`: `ValueError`. |

Las políticas no validan por sí solas que rama y nodo correspondan; el seguidor suministra el paso encontrado. No resuelven ni ejecutan reoptimización.

### SeguidorArbol y estados

`SeguidorArbol(politica: PoliticaSeguimiento, comparador: Optional[ComparadorPrecios] = None)` valida las clases de ambos argumentos (`TypeError`) y usa comparador exacto por defecto.

Propiedades: `estado -> EstadoSeguimiento`, `nodo_actual -> Optional[Nodo]`, `camino_recorrido -> Optional[Camino]`. Antes de iniciar: estado `NO_INICIADO`, nodo y camino None. El camino se reconstruye desde el árbol, no se conserva como log independiente de observaciones.

`iniciar(arbol: Arbol) -> ResultadoSeguimiento` permite iniciar o reiniciar desde cualquier estado. Exige Arbol (`TypeError`), topología válida y precio de raíz distinto de None (`ValueError`). No compara la raíz con un precio observado ni valida por adelantado todas las cotizaciones de los hijos. Actualiza la sesión a raíz; si no tiene hijos, termina y solicita reoptimización.

`avanzar(precio_observado: Price) -> ResultadoSeguimiento` compara exclusivamente los hijos del nodo actual. Cada llamada representa el siguiente paso de la historia, sin argumento de tiempo. No salta niveles o estados porque una cotización exista en otro lugar del árbol.

| Estado anterior/evento | Estado resultante | Señal y datos |
|---|---|---|
| Construcción del seguidor | `NO_INICIADO` (`no_iniciado`) | Sin árbol ni nodo. |
| `iniciar` con raíz no terminal | `INICIAL` (`inicial`) | Nodo raíz, sin rama, señal False. |
| `iniciar` con raíz única | `TERMINADO` (`terminado`) | Nodo raíz, señal True. |
| `INICIAL`/`EN_CURSO`, coincide un hijo no terminal | `EN_CURSO` (`en_curso`) | Avanza; señal calculada por la política. |
| `INICIAL`/`EN_CURSO`, coincide una hoja | `TERMINADO` | Avanza; ambas políticas incluidas solicitan reoptimización. |
| `INICIAL`/`EN_CURSO`, no coincide ningún hijo | `DESVIACION` (`desviacion`) | Conserva último nodo válido, rama None y señal True. |
| `avanzar` sin iniciar o tras terminado/desviación | Sin transición | `RuntimeError`; se necesita `iniciar`. |

Si cualquier hijo carece de precio, lanza `ValueError` antes de buscar candidatos. Si coinciden varios, lanza `ValueError` por ambigüedad; no decide arbitrariamente. Tipo observado incorrecto: `TypeError`; cotización numérica inválida: error del comparador. Las etiquetas incompatibles causan error de política. La política se evalúa antes de mutar nodo/estado y debe devolver bool real (`TypeError` en otro caso). Ante estos errores de configuración, la sesión conserva nodo y estado anteriores, suponiendo que la política personalizada no muta por su cuenta el árbol recibido.

La señal True en `EN_CURSO` **no termina la sesión**: se puede continuar sobre el mismo árbol si el llamador no lo sustituye. Con una política personalizada, terminar en hoja y pedir reoptimización son conceptos independientes: el estado lo determina el seguidor y la señal la política. Tras `DESVIACION`/`TERMINADO` sí se prohíbe avanzar hasta reiniciar.

## 7. Ejemplos de uso

Los cinco bloques Python siguientes son autocontenidos y se verifican con el intérprete local, con `src` en PYTHONPATH. Todos respetan ask > bid. Las aserciones expresan resultados esperados; no constituyen una suite nueva versionada.

### 7.1 Construcción manual y probabilidades

```python
from decimal import Decimal as D
from common.price import Price
from tree.arbol import Arbol
from tree.nodo import Nodo
from tree.rama import Rama

def precio(bid):
    return Price(D(bid), D(bid) + D('0.00012'))

arbol = Arbol(Nodo('r', 0, 'P0', precio('1.25000')), 'Manual')
arbol.agregar_nodo(Nodo('u', 1, 'P1u', precio('1.25100')))
arbol.agregar_nodo(Nodo('d', 1, 'P1d', precio('1.24900')))
arbol.agregar_rama(Rama('r', 'u', 'sube', D('0.7')))
arbol.agregar_rama(Rama('r', 'd', 'baja', D('0.3')))
arbol.validar()
assert [c.ids for c in arbol.caminos_terminales()] == [('r', 'u'), ('r', 'd')]
assert [c.probabilidad for c in arbol.caminos_terminales()] == [D('0.7'), D('0.3')]
assert arbol.camino_hasta('r').probabilidad == D(1)
assert arbol.buscar_por_cotizacion(precio('1.25100'))[0].id == 'u'
```

La suma uno procede de los datos del ejemplo, no de `validar`. Para dos ramas sucesivas con probabilidades 0.7 y 0.4, la probabilidad del camino es 0.28.

### 7.2 Multitrip H=2: dos historias, mismo precio

```python
from decimal import Decimal as D
from common.price import Price
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip

datos = DatosMultitrip(Price(D('1.25000'), D('1.25012')), 2, D('0.00100'))
arbol = GeneradorMultitrip().generar(datos)
assert (len(arbol.nodos), len(arbol.ramas), len(arbol.caminos_terminales())) == (7, 6, 4)
assert [c.destino.id for c in arbol.caminos_terminales()] == [
    'S21', 'S22_C1', 'S22_C2', 'S23'
]
assert [n.id for n in arbol.buscar_por_precio('P22')] == ['S22_C1', 'S22_C2']
assert arbol.padre('S22_C1').id == 'S11'
assert arbol.padre('S22_C2').id == 'S12'
assert arbol.obtener_nodo('S22_C1').precio.bid == D('1.25000')
assert all(c.probabilidad is None for c in arbol.caminos_terminales())
```

### 7.3 Aciertos/fallos y spread

```python
from decimal import Decimal as D
from common.price import Price
from tree.datos_aciertos_fallos import DatosAciertosFallos
from tree.generador_aciertos_fallos import GeneradorAciertosFallos

inicial = Price(D('1.25000'), D('1.25012'))
aciertos = (Price(D('1.25100'), D('1.25120')), Price(D('1.25200'), D('1.25212')))
arbol = GeneradorAciertosFallos().generar(DatosAciertosFallos(inicial, aciertos))
assert (len(arbol.nodos), len(arbol.ramas)) == (5, 4)
assert [c.ids for c in arbol.caminos_terminales()] == [
    ('S00', 'S1f'), ('S00', 'S1a', 'S2f'), ('S00', 'S1a', 'S2a')
]
assert arbol.obtener_nodo('S1f').precio.bid == D('1.24900')
assert arbol.obtener_nodo('S2f').precio.bid == D('1.25000')
assert arbol.obtener_nodo('S1f').precio.ask == D('1.24912')
assert arbol.obtener_nodo('S1a').precio is aciertos[0]
```

### 7.4 Servicio con contexto del llamador

```python
from decimal import Decimal as D
from common.price import Price
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip
from tree.servicio_generacion_arbol import ServicioGeneracionArbol

servicio = ServicioGeneracionArbol(
    GeneradorMultitrip(),
    lambda ctx: DatosMultitrip(ctx['precio'], ctx['horizonte'], ctx['incremento']),
)
contexto = {'precio': Price(D('1.25000'), D('1.25012')),
            'horizonte': 2, 'incremento': D('0.00100')}
a = servicio.generar(contexto)
b = servicio.generar(contexto)
assert a is not b
assert a.raiz.precio is b.raiz.precio  # Precio inicial compartido, topología nueva.
```

### 7.5 Seguimiento completo y desviación

```python
from decimal import Decimal as D
from common.price import Price
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip
from tree.following.estado_seguimiento import EstadoSeguimiento as E
from tree.following.politica_multitrip import PoliticaMultitrip
from tree.following.seguidor_arbol import SeguidorArbol

def precio(bid):
    return Price(D(bid), D(bid) + D('0.00012'))

arbol = GeneradorMultitrip().generar(DatosMultitrip(precio('1.25000'), 2, D('0.00100')))
seguidor = SeguidorArbol(PoliticaMultitrip(False))
assert seguidor.iniciar(arbol).estado == E.INICIAL
r1 = seguidor.avanzar(precio('1.25100'))
assert r1.estado == E.EN_CURSO and not r1.requiere_reoptimizacion
r2 = seguidor.avanzar(precio('1.25000'))
assert r2.nodo_actual.id == 'S22_C1'
assert r2.estado == E.TERMINADO and r2.requiere_reoptimizacion
assert seguidor.camino_recorrido.ids == ('S00', 'S11', 'S22_C1')

seguidor.iniciar(arbol)
desviacion = seguidor.avanzar(precio('1.26000'))
assert desviacion.estado == E.DESVIACION
assert desviacion.nodo_actual.id == 'S00' and desviacion.rama is None
assert desviacion.requiere_reoptimizacion
# El llamador decide cuándo generar otro árbol y volver a iniciar.
```

## 8. Consumidores e integración

La búsqueda comprende `src`, `tests`, `experiments` y los scripts raíz; no se encontraron imports directos de tree en `main_forex.py` o `recortar_csv.py`.

| Consumidor verificado | Interfaz y responsabilidad |
|---|---|
| [mcpa/controlador_robusto.py](../src/mcpa/controlador_robusto.py#L317) | `ejecutar` construye DatosMultitrip y genera un árbol nuevo. `_identificar_hojas` recorre padres y signos de cambios de bid para mapear Cj a hojas por historia, no solo por posición. Probabilidades, radio, ciclos y ejecución pertenecen al controlador. No usa ServicioGeneracionArbol ni SeguidorArbol. |
| [lp_model/trips_solver.py](../src/lp_model/trips_solver.py#L169) | Consume árbol por interfaz estructural: `nodos`, `raiz`, `padre`, `hojas` y precios. Reconstruye rutas y mantiene el orden de hojas para sus caminos. No importa directamente clases de tree. |
| [lp_model/solver_trips_estrategias.py](../src/lp_model/solver_trips_estrategias.py#L32) | `IdentificadorCaminoPorIndice` asigna C0, C1, ... por posición de hoja. Conservar ese orden al asociar distribuciones. Otras convenciones deben usar el identificador apropiado. |
| [drawing/arbol_drawing.py](../src/drawing/arbol_drawing.py#L26) | `ArbolDrawing.draw` exige Arbol, valida y consulta raíz/nodos/ramas/hojas/hijos. Dibuja estados separados aunque compartan precio. La dependencia de matplotlib pertenece al dibujo. |
| [back_test/backtest_robusto.py](../src/back_test/backtest_robusto.py#L117) | Consumidor indirecto: recibe `arbol, resultado, estado` del controlador; no es un constructor de topología de tree. |
| [experiments/experiments_trips_solver.py](../experiments/experiments_trips_solver.py#L51), [experiments/new_experiments_trips_solver.py](../experiments/new_experiments_trips_solver.py#L53) | Construyen DatosMultitrip y GeneradorMultitrip para escenarios de optimización. Son experimentos, no evidencia de corrección por sí mismos. No ejecutados en esta tarea. |
| [tests/test_generadores_arbol.py](../tests/test_generadores_arbol.py), [tests/following_tree](../tests/following_tree), [tests/test_trips_solver.py](../tests/test_trips_solver.py#L114) | Uso directo de generación, servicio, seguimiento y dibujo; integración con TripsSolver. |
| [tests/test_controlador_robusto.py](../tests/test_controlador_robusto.py), [tests/test_backtest_robusto.py](../tests/test_backtest_robusto.py) | Uso indirecto a través del controlador/backtest. No ejecutados aquí. |

El servicio y following tienen usos verificados en sus pruebas y ejemplos; la búsqueda no demuestra su incorporación al flujo de producción del controlador robusto. Usarlos en una futura integración no implica que ya estén conectados.

Para integrar un consumidor: construir parámetros con cotizaciones Decimal válidas; generar/validar el árbol; asociar cada probabilidad al camino correcto; mantener su identidad durante el cálculo; suministrar al seguidor observaciones en orden; interpretar sus señales y gestionar reconstrucción, solver y ejecución en la capa correspondiente. Reservar un seguidor por sesión si hay varias historias simultáneas. El paquete no agrega resultados de ciclos ni establece independencia estadística.

## 9. Pruebas y evidencia de ejecución

Comandos ejecutados desde la raíz, Python 3.11.2, sin crear bytecode. Las variables afectan solo al proceso de trabajo:

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
.\env311\Scripts\python.exe -B -m unittest discover -s tests/following_tree -p 'test_*.py' -v
.\env311\Scripts\python.exe -B -m unittest discover -s tests -p 'test_arbol.py' -v
$env:TREE_MOSTRAR = '0'
.\env311\Scripts\python.exe -B -m unittest discover -s tests -p 'test_generadores_arbol.py' -v
```

| Archivo/clase | Aserciones representativas | Resultado real |
|---|---|---|
| [test_comparador_precios.py](../tests/following_tree/test_comparador_precios.py), `TestComparadorPrecios` | `test_se_comparan_bid_y_ask`, `test_tolerancia_decimal_en_unidades_de_precio`, `test_precio_con_float_se_rechaza`: ambos lados, umbral inclusivo y tipos inválidos. | 6/6 superadas. |
| [test_politicas_seguimiento.py](../tests/following_tree/test_politicas_seguimiento.py), `TestPoliticasSeguimiento` | `test_acierto_intermedio_no_pide_optimizar`, `test_fallo_pide_optimizar`, `test_multitrip_hasta_hoja_reoptimiza_en_hoja`: reglas de ambas políticas y etiquetas inválidas. | 7/7 superadas. |
| [test_seguidor_arbol.py](../tests/following_tree/test_seguidor_arbol.py), `TestSeguidorArbol` | `test_multitrip_4_circuitos_completos`, `test_historia_distingue_s22_c1_de_s22_c2`, `test_no_saltar_entre_ramas_por_cotizacion`, `test_coincidencias_ambiguas_se_rechazan`: historias, estados, desviación, reinicio y errores sin mutar estado. | 17/17 superadas. Total following: 30/30, `OK`. |
| [test_generadores_arbol.py](../tests/test_generadores_arbol.py), `TestGeneradorAciertosFallos` | `test_simetria_fallo_respecto_al_acierto_previo`, `test_previsiones_de_acierto_se_conservan`, `test_probabilidad_no_se_inventa`: fórmulas, identidad, orden, entradas. | 7/7 superadas. |
| Mismo archivo, `TestGeneradorMultitrip` | `test_h2_nombres_y_orden_circuitos`, `test_horizontes_uno_dos_tres`, `test_h3_recombinacion_no_fusiona_historias`, `test_entradas_invalidas`: conteos, precios, historias y parámetros. | 10/10 superadas. |
| Mismo archivo, `TestServicioGeneracionArbol` | `test_misma_interfaz_con_dos_generadores`, `test_configurador_se_ejecuta_con_contexto_nuevo`. | 2/2 superadas. |
| Mismo archivo, `TestDibujoGeneradores` | `test_dibujador_rechaza_entradas_incorrectas` supera; `test_dibujar_arbol_aciertos_fallos`, `test_dibujar_arbol_multitrip`, `test_guardar_dibujo_como_png` fallan al crear figuras. | 1 superada, 3 errores de entorno: `_tkinter.TclError`, no encuentra `init.tcl`. Suite de generadores: **20 superadas de 23, FAILED (errors=3)**. |
| [test_arbol.py](../tests/test_arbol.py), `TestArbolGenerico` | Pretende cubrir conteos, probabilidad producto, raíz aislada, padre único, duplicados, tiempo, conectividad y Camino inconsistente. | Error al importar `common.arbol`; las 13 pruebas declaradas no se ejecutan. El cargador informa 1 error de importación, no 1 prueba funcional fallida. |
| [test_trips_solver.py](../tests/test_trips_solver.py), `TestTripsSolver` | `crear_arbol` genera H=instantes-1 y `comprobar_estructura` contrasta nodos/caminos con resultado del solver. | Inspección, no ejecutado; integración financiera fuera del alcance de esta entrega documental. |

`TREE_MOSTRAR=0` evita `show`, pero el test de generadores fuerza `matplotlib.use('TkAgg')` al importar. Crear una figura sigue requiriendo Tcl/Tk; fijar solo `MPLBACKEND=Agg` externamente no anula necesariamente esa elección explícita. Los tres errores no demuestran un fallo de generación ni un resultado satisfactorio del dibujo. No se corrigió el test ni el entorno.

Los cinco ejemplos de §7 se ejecutaron como bloques independientes: **5/5 superados**, con todas sus aserciones. Se verificaron los 51 enlaces locales de guía y spec (46 + 5), la codificación UTF-8, los bloques de código y la presencia de enlaces a los 20 módulos. No se han ejecutado suites generales del backtest, experimentos ni nuevos tests persistentes.

Para repetir la comprobación de ejemplos sin crear archivos, después de configurar PYTHONPATH como arriba:

```powershell
@'
import re
from pathlib import Path
texto = Path('docs/tree.md').read_text(encoding='utf-8')
bloques = re.findall(r'```python\n(.*?)```', texto, re.S)
assert len(bloques) == 5
for i, bloque in enumerate(bloques, 1):
    exec(compile(bloque, f'ejemplo-{i}', 'exec'), {})
    print(f'Ejemplo {i}: OK')
'@ | .\env311\Scripts\python.exe -B -
```

Plan de verificación pendiente, sujeto a autorización de cualquier cambio de código/tests:

1. Actualizar los imports históricos de `test_arbol.py` y sustituir `PrecioPrueba` por el tipo real requerido; después ejecutar sus 13 casos. Cambiar solo el import no resuelve la incompatibilidad de la fixture.
2. Acordar un backend de dibujo apto para ejecución sin ventanas y repetir sus tres casos de creación/guardado de figuras.
3. Cubrir explícitamente `buscar_por_cotizacion` en la suite mantenida, límites de spread/finitud en cada capa y propagación de errores/retornos no bool de políticas personalizadas. Los ejemplos no sustituyen esa cobertura.
4. Verificar por separado el mapeo predictor-camino-solver y la identidad/causalidad de ciclos en pruebas de integración del backtest (BT-03 a BT-05); no se certifica aquí con los tests de topología.

## 10. Hallazgos, límites y trazabilidad

| Tipo | Evidencia y consecuencia |
|---|---|
| Error demostrado de reorganización | [test_arbol.py:12](../tests/test_arbol.py#L12) importa `common.arbol`, `common.camino`, `common.nodo`, `common.rama`, inexistentes en la estructura actual. La suite no carga. |
| Incompatibilidad adicional demostrada por lectura | [PrecioPrueba](../tests/test_arbol.py#L18) es una dataclass distinta de Price; [Nodo.__post_init__](../src/tree/nodo.py#L27) exige Price. Corregir únicamente los imports dejaría errores en las fixtures. No se ha ejecutado una versión modificada del test. |
| Limitación observada del entorno gráfico | TkAgg forzado en [test_generadores_arbol.py:11](../tests/test_generadores_arbol.py#L11); tres errores Tcl/Tk con este intérprete/entorno, aunque no se muestren ventanas. |
| Documentación previa desactualizada | El docstring del test de seguimiento menciona `test/following`, pero la ruta efectiva es `tests/following_tree`. El README de following incluye instrucciones históricas de copiar fases; para este repositorio se usa el paquete ya situado bajo src. |
| Diferencia entre contrato y validación | Ask > bid es obligatorio según contrato, pero Nodo/comparador no lo comprueban. Los datos de generación sí; `Arbol.validar` solo valida topología. No se decide aquí añadir validaciones. |
| Riesgo de configuración | Aciertos previstos idénticos al precio anterior pueden crear dos hijos con la misma cotización; los parámetros lo admiten y el seguidor rechazará la ambigüedad. No hay regla aprobada que permita escoger arbitrariamente. |
| Riesgo de estado compartido | Precios referenciados y árbol mutable; evitar cambios después de entregar a solver/seguidor. No existe contrato de transacciones o congelación profunda. |
| Límite de responsabilidades | Sin normalización conjunta, asignación automática de probabilidades, ciclo global ni maduración. No inferir cobertura distribucional, rentabilidad o estabilidad de lazo cerrado a partir de este paquete. |

No queda una decisión matemática que impida describir la implementación. Queda pendiente acordar, en tareas posteriores, la política ante precios inválidos fuera de los parámetros de generación, los cambios de tests/imports y la configuración gráfica. Ninguna de esas decisiones se implementa en esta entrega.

Revisión inspeccionada: `40ce976f606aff66a2752d6c5114b5800d7193c0`. Raíz Git comprobada: `modelo_control`, repositorio independiente. Estado inicial limpio; los únicos archivos añadidos para esta tarea son esta guía y la spec. Las líneas enlazadas se refieren a esa revisión; los enlaces relativos permiten localizar las fuentes. Se consultaron las instrucciones, specs 001–003, documentación previa de common/market, todos los scripts de tree, pruebas citadas y consumidores de §8. No se modificaron código, tests, dependencias, configuración, datos ni Git.

En la comprobación final apareció además `specs/003-market/spec-candle.md` como archivo no versionado, ausente del estado inicial. Es ajeno a esta tarea y se ha preservado sin modificar.

| Requisito | Evidencia documental |
|---|---|
| TREE-D01 | §1–2: inventario completo, API de paquetes, diagrama y dependencias. |
| TREE-D02 | §3: firmas, consultas, errores e invariantes de estructuras. |
| TREE-D03 | §3–5: fronteras numéricas, tiempo y mutabilidad. |
| TREE-D04 | §5: parámetros, fórmulas, nomenclatura, generadores y servicio. |
| TREE-D05 | §3–5 y §8: probabilidad, None, orden y consumidores. |
| TREE-D06 | §6: componentes, transiciones, señales y errores de seguimiento. |
| TREE-D07 | §8: integraciones reales y responsabilidades del llamador. |
| TREE-D08 | §7: cinco ejemplos autocontenidos con aserciones. |
| TREE-D09 | §9–10: pruebas ejecutadas, bloqueos y plan pendiente. |
| TREE-D10 | §10 y spec: revisión, hallazgos, límites y trazabilidad. |

La documentación queda preparada para revisión del propietario; su entrega no equivale a aprobación del modelo ni a cierre de SPEC-001.
