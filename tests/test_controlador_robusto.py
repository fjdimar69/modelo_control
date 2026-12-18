"""Colocar en modelo_control/unit_test (o unit_tests).
Ejecutar desde modelo_control: python unit_test/test_controlador_robusto.py
Sin gráficos; puntos de ruptura sugeridos en ejecutar() y aplicar().
"""
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.price import Price
from market.market import Market
from lp_model.trips_solver import OperacionTrip
from mcpa.controlador_robusto import (
    ControladorRobusto, CalculadorRadioCausal, distribucion_adversaria,
)


INCREMENTO = Decimal('0.00100')
P0 = Price(Decimal('1.25000'), Decimal('1.25012'))
P1 = Price(P0.bid + INCREMENTO, P0.ask + INCREMENTO)
T0 = datetime(2026, 12, 3, 9)


class TestControladorRobusto(unittest.TestCase):
    def test_01_distribucion_adversaria(self):
        """
        OBJETIVO DE LA PRUEBA
        ====================

        Comprobar que la función distribucion_adversaria() calcula
        correctamente la distribución de probabilidades que produce
        el menor valor esperado de EQd, para un conjunto de caminos
        con probabilidades nominales y valores de EQd conocidos.

        Esta prueba es exclusivamente matemática. No intervienen
        TripsSolver, el predictor, el árbol de precios ni el mercado.

        Los valores de EQd son fijos. Por tanto, no estamos optimizando
        las decisiones de apertura y cierre de posiciones, sino
        calculando la peor distribución de probabilidades posible
        para unas determinadas consecuencias económicas.


        1. DATOS INICIALES
        ==================

        Se consideran cuatro caminos posibles:

        Camino     Probabilidad p     EQd
        ----------------------------------
        C0              0.40          10.0
        C1              0.30           2.0
        C2              0.20           0.0
        C3              0.10          -5.0
        ----------------------------------
        Total           1.00

        El vector p representa las probabilidades nominales que,
        en el controlador real, proporcionaría el predictor.

        El vector e representa los valores de EQd terminales que,
        en el controlador real, calcularía el optimizador para
        una determinada política de apertura y cierre de posiciones.


        2. CÁLCULO DEL VALOR ESPERADO NOMINAL
        ====================================

        Si consideramos que las probabilidades p son correctas,
        el valor esperado de EQd se calcula como:

            V_nominal = SUMA(p[j] * EQd[j])

        Sustituyendo los valores:

            V_nominal = 0.40 * 10
                      + 0.30 * 2
                      + 0.20 * 0
                      + 0.10 * (-5)

            V_nominal = 4.10

        Este es el valor esperado que utilizaríamos si no
        considerásemos incertidumbre en las probabilidades.


        3. INCERTIDUMBRE EN LAS PROBABILIDADES
        =====================================

        El predictor proporciona una estimación de las probabilidades,
        pero no conocemos las probabilidades reales.

        Para introducir esta incertidumbre, definimos un conjunto
        de distribuciones alternativas q alrededor de p.

        Las distribuciones q deben satisfacer tres restricciones:

            1. q[j] >= 0 para todos los caminos.

            2. SUMA(q[j]) = 1.

            3. SUMA(abs(q[j] - p[j])) <= radio.

        La tercera restricción corresponde a la distancia L1
        entre las distribuciones p y q.

        El radio determina cuánto permitimos que se modifiquen
        las probabilidades nominales.

        Cuanto mayor sea el radio, mayor será el conjunto de
        distribuciones alternativas que consideramos.


        4. CÁLCULO DE LA DISTRIBUCIÓN ADVERSARIA
        =======================================

        La distribución adversaria q es aquella distribución
        permitida que minimiza el valor esperado de EQd:

            Minimizar SUMA(q[j] * EQd[j])

        respetando las tres restricciones anteriores.

        En esta prueba se utiliza un radio de incertidumbre:

            radio = 0.20

        Hay que tener en cuenta que la cantidad máxima de
        probabilidad que se puede trasladar entre caminos es:

            masa_transferible = radio / 2

            masa_transferible = 0.20 / 2 = 0.10

        Esto se debe a que, cuando quitamos una cantidad de
        probabilidad de un camino y la añadimos a otro, la
        distancia L1 contabiliza ambas modificaciones.

        Por ejemplo:

            Quitamos 0.10 de C0.
            Añadimos 0.10 a C3.

            Distancia L1 = 0.10 + 0.10 = 0.20.


        5. SELECCIÓN DE LOS CAMINOS
        ===========================

        Para minimizar el valor esperado de EQd, debemos quitar
        probabilidad a los caminos con mayor EQd y añadirla
        a los caminos con menor EQd.

        Ordenamos los caminos de menor a mayor EQd:

            C3: EQd = -5
            C2: EQd =  0
            C1: EQd =  2
            C0: EQd = 10

        El camino más favorable es C0.
        El camino más desfavorable es C3.

        Por tanto, trasladamos 0.10 de probabilidad desde C0
        hasta C3.

        El resultado es:

        Camino       p         q       EQd
        ------------------------------------
        C0          0.40      0.30     10.0
        C1          0.30      0.30      2.0
        C2          0.20      0.20      0.0
        C3          0.10      0.20     -5.0
        ------------------------------------
        Total       1.00      1.00

        La distribución adversaria obtenida es:

            q = (0.30, 0.30, 0.20, 0.20)

        Comprobamos matemáticamente que esta distribución
        cumple las restricciones del conjunto de incertidumbre.

        Todas las probabilidades son positivas.

        La suma de probabilidades es:

            0.30 + 0.30 + 0.20 + 0.20 = 1.00

        La distancia L1 es:

            abs(0.30 - 0.40)
          + abs(0.30 - 0.30)
          + abs(0.20 - 0.20)
          + abs(0.20 - 0.10)

            = 0.10 + 0 + 0 + 0.10
            = 0.20

        Por tanto, q pertenece al conjunto de incertidumbre
        definido por p y el radio.


        6. CÁLCULO DEL VALOR ESPERADO ADVERSARIO
        ======================================

        Una vez calculada la distribución q, obtenemos el
        valor esperado de EQd en el peor caso:

            V_robusto = SUMA(q[j] * EQd[j])

            V_robusto = 0.30 * 10
                      + 0.30 * 2
                      + 0.20 * 0
                      + 0.20 * (-5)

            V_robusto = 3.00 + 0.60 + 0.00 - 1.00

            V_robusto = 2.60

        Comparando ambos resultados:

            Valor esperado nominal:    4.10
            Valor esperado adversario: 2.60

        La pérdida de valor esperado debida a la incertidumbre
        considerada es:

            4.10 - 2.60 = 1.50

        También podemos calcular esta diferencia directamente:

            Masa transferida = 0.10
            Diferencia entre EQd = 10 - (-5) = 15

            Reducción del valor esperado = 0.10 * 15 = 1.50

        Este resultado no significa que vayamos a perder 1.50
        en el mercado real. Significa que el valor esperado de
        esta política disminuye en 1.50 bajo la distribución
        más desfavorable permitida.


        7. CASO EXTREMO: RADIO IGUAL A CERO
        =================================

        Cuando el radio es cero, no existe incertidumbre
        considerada en las probabilidades nominales.

            radio = 0

        La única distribución q permitida es la propia p:

            q = p

            q = (0.40, 0.30, 0.20, 0.10)

        Por tanto:

            V_robusto = V_nominal = 4.10

        Esta comprobación es importante porque demuestra,
        para este ejemplo, que el cálculo robusto recupera
        el cálculo nominal cuando eliminamos la incertidumbre.


        8. CASO EXTREMO: RADIO IGUAL A DOS
        =================================

        La distancia L1 máxima posible entre dos distribuciones
        de probabilidades es 2.

        Cuando utilizamos:

            radio = 2

        estamos permitiendo cualquier distribución de
        probabilidades válida sobre los cuatro caminos.

        La distribución más desfavorable consiste en concentrar
        toda la probabilidad en el camino con menor EQd.

        En nuestro ejemplo, este camino es C3.

            q = (0.00, 0.00, 0.00, 1.00)

        El valor esperado adversario será:

            V_robusto = 1.00 * (-5)

            V_robusto = -5.00

        En este caso, el cálculo robusto equivale a seleccionar
        directamente el menor valor de EQd entre los caminos.

        No es necesario consumir todo el radio disponible.
        En este ejemplo, la distancia L1 realmente utilizada
        es 1.80, suficiente para concentrar toda la probabilidad
        en C3.


        9. COMPROBACIONES AUTOMÁTICAS DEL TEST
        ======================================

        El test verifica cinco resultados mediante assertAlmostEqual:

            1. q['C0'] = 0.30 para radio = 0.20.
            2. q['C3'] = 0.20 para radio = 0.20.
            3. V_robusto = 2.60 para radio = 0.20.
            4. V_robusto = 4.10 para radio = 0.
            5. V_robusto = -5.00 para radio = 2.

        Se utiliza assertAlmostEqual en lugar de assertEqual
        porque los cálculos se realizan con números en coma
        flotante y pueden existir pequeños errores de precisión.

        Aunque se ha explicado la validez matemática de q,
        este test no comprueba explícitamente todas sus
        componentes, su normalización ni su distancia L1.
        Estas comprobaciones podrían añadirse posteriormente.


        10. RELACIÓN CON EL CONTROLADOR ROBUSTO
        ======================================

        Dentro del controlador robusto se distinguen dos problemas:

            PROBLEMA EXTERNO:
                Seleccionar los lotes que se deben abrir y cerrar
                para maximizar el valor esperado en el peor caso.

            PROBLEMA INTERNO:
                Para unas determinadas decisiones de apertura
                y cierre, encontrar la distribución q que
                minimiza su valor esperado de EQd.

        El presente test comprueba únicamente el cálculo
        correspondiente al problema interno para unos valores
        de EQd fijos y conocidos.

        En TripsSolver, la optimización robusta completa se
        realiza mediante la reformulación dual del problema
        interno, incorporada en MaximizarEQdRobustoL1.

        La función distribucion_adversaria() permite calcular
        posteriormente la distribución q y verificar de forma
        independiente que el valor objetivo obtenido por el
        optimizador robusto es correcto.

        La distribución q no representa una nueva predicción
        del mercado ni una estimación de sus probabilidades
        reales. Es la distribución más desfavorable para
        una determinada política dentro del conjunto de
        incertidumbre considerado.
        """

        p = dict(zip(('C0', 'C1', 'C2', 'C3'), (.4, .3, .2, .1)))
        e = dict(zip(p, (10., 2., 0., -5.)))
        q, valor = distribucion_adversaria(p, e, .20)
        self.assertAlmostEqual(q['C0'], .30)
        self.assertAlmostEqual(q['C3'], .20)
        self.assertAlmostEqual(valor, 2.60)
        self.assertAlmostEqual(distribucion_adversaria(p, e, 0)[1], 4.10)
        self.assertAlmostEqual(distribucion_adversaria(p, e, 2)[1], -5.)

    def test_02_nominal_y_robusto(self):
        """
        OBJETIVO DE LA PRUEBA
        ====================

        Validar el funcionamiento completo de ControladorRobusto
        mediante la comparación entre una optimización nominal
        y una optimización bajo incertidumbre.

        Se crean dos instancias independientes de ControladorRobusto
        con las mismas condiciones iniciales:

            - Mismo árbol multitrayectoria.
            - Mismo precio inicial.
            - Mismo horizonte de predicción.
            - Mismas probabilidades nominales.
            - Mismas restricciones de apertura y cierre de posiciones.
            - Mercados independientes e inicialmente vacíos.

        La única diferencia entre ambos controladores es el radio
        de incertidumbre:

            Controlador nominal: radio = 0.
            Controlador robusto: radio = 0.20.

        Ambos utilizan TripsSolver y la estrategia
        MaximizarEQdRobustoL1.

        Cuando el radio es cero, la estrategia maximiza directamente
        la EQd esperada utilizando las probabilidades nominales p.

        Cuando el radio es mayor que cero, la estrategia maximiza
        la EQd esperada bajo la distribución de probabilidades más
        desfavorable permitida por el conjunto de incertidumbre.

        Denominamos:

            x_N = política óptima nominal.
            x_R = política óptima robusta.

            V_N(x) = valoración nominal de una política x.
            V_R(x) = valoración robusta de una política x.

        La prueba comprueba las siguientes propiedades:

            1. V_R(x) <= V_N(x)

               La valoración robusta de una política no puede
               superar su valoración nominal.

            2. V_N(x_N) >= V_R(x_R)

               El valor objetivo óptimo nominal no puede ser
               inferior al valor objetivo óptimo robusto.

            3. V_N(x_N) >= V_N(x_R)

               Las decisiones nominales deben proporcionar
               una valoración nominal mayor o igual que las
               decisiones robustas.

        Adicionalmente, la prueba verifica:

            - La correcta construcción del árbol de precios.
            - Las probabilidades nominales del predictor.
            - La validez de la distribución adversaria q.
            - El cumplimiento del radio de incertidumbre L1.
            - La coincidencia entre el objetivo del MILP y el
              cálculo independiente de distribucion_adversaria().
            - La coherencia entre la EQd de la raíz del árbol
              y la equity real del mercado después de operar.
            - Que el número de posiciones abiertas corresponde
              a las aperturas decididas en el nodo raíz.

        Esta prueba permite aislar el efecto de la robustez
        distribucional sin introducir diferencias entre los
        modelos matemáticos de los optimizadores.

        No se utiliza DifferencesSolver ni ControladorMPC.

        LIMITACIONES:

        La prueba no verifica todavía la siguiente propiedad
        utilizando un radio de incertidumbre común a ambas políticas:

            V_R(x_R) >= V_R(x_N)

        Tampoco verifica la estabilidad temporal del controlador,
        la sensibilidad de las decisiones ante perturbaciones
        de las probabilidades ni la adaptación dinámica del radio.

        Se trata de una prueba de integración y consistencia
        matemática de la optimización robusta en un único instante.
        """
        resultados = []
        for radio in (0., .20):
            # Mercados independientes e idéntico predictor.
            controlador = ControladorRobusto(n_horizonte=2, incremento=INCREMENTO,
                                             radio_fijo=radio)
            arbol, resultado, estado = controlador.ejecutar(0, P0, T0, [])
            
            """
            print('\n\nRadio:', estado.radio, '\np:', estado.probabilidades,
                  '\nq:', estado.q_adversaria, '\nEQd:', estado.eqd_por_camino,
                  '\nobjetivo:', estado.objetivo, '\nraíz:', estado.operaciones_raiz)
            """
            print(
                '\n\nRadio:', f'{estado.radio:.2f}',
                '\np:', {k: f'{v:.2f}' for k, v in estado.probabilidades.items()},
                '\nq:', {k: f'{v:.2f}' for k, v in estado.q_adversaria.items()},
                '\nEQd:', {k: f'{v:.2f}' for k, v in estado.eqd_por_camino.items()},
                '\nobjetivo:', f'{estado.objetivo:.2f}',
                '\noperacion raíz:', estado.operaciones_raiz
            )




            self.assertEqual(len(arbol.nodos), 7)
            self.assertEqual(len(resultado.caminos), 4)
            for j, esperado in {'C0': .4, 'C1': .3, 'C2': .2, 'C3': .1}.items():
                self.assertAlmostEqual(estado.probabilidades[j], esperado)
            self.assertAlmostEqual(sum(estado.q_adversaria.values()), 1.)
            self.assertTrue(all(v >= -1e-10 for v in estado.q_adversaria.values()))
            distancia = sum(abs(estado.probabilidades[j] - estado.q_adversaria[j])
                            for j in estado.probabilidades)
            self.assertLessEqual(distancia, radio + 1e-8)
            self.assertAlmostEqual(estado.objetivo, estado.valor_robusto_ex_post, places=5)
            self.assertLessEqual(estado.valor_robusto_ex_post,
                                 estado.valor_nominal_politica + 1e-5)
            raiz = resultado.nodos[arbol.raiz.id]
            self.assertAlmostEqual(float(controlador.market.eq_real(P0)), raiz.magnitudes['EQd'], places=5)
            # Ninguna apertura de nodos futuros fue ejecutada.
            self.assertEqual(len(controlador.market.positions_open),
                             sum(op.tipo.startswith('ABRIR_') for op in raiz.operaciones))
            resultados.append(estado)
        self.assertGreaterEqual(resultados[0].objetivo + 1e-5, resultados[1].objetivo)
        self.assertGreaterEqual(resultados[0].objetivo + 1e-5,
                                resultados[1].valor_nominal_politica)

    def test_03_cierre_ticket(self):
        # Prueba determinista del adaptador de ejecución, no fuerza el MILP.

        """
        OBJETIVO DE LA PRUEBA
        ====================

        Comprobar que ControladorRobusto gestiona correctamente las
        posiciones previamente abiertas en el mercado, tanto durante
        la ejecución de operaciones como durante la construcción y
        resolución de un nuevo problema de optimización.

        A diferencia de la prueba test_02_nominal_y_robusto, en esta
        prueba no partimos de un mercado vacío.

        La prueba se divide en dos partes:

            1. Comprobar la ejecución de un cierre parcial mediante
               el ticket de una posición existente.

            2. Comprobar la optimización robusta cuando existen
               posiciones abiertas y un beneficio acumulado
               distinto de cero.


        1. CONFIGURACIÓN INICIAL DEL MERCADO
        ===================================

        Se crea una instancia de Market y se abre manualmente una
        posición de compra con las siguientes características:

            Tipo:               BUY
            Lotes:              0.10
            Bid inicial:        1.25000
            Ask inicial:        1.25012
            Precio de apertura: 1.25012
            BN acumulado:       0.00

        Posteriormente, se crea una instancia de ControladorRobusto
        a la que se proporciona este mercado.

        El controlador debe trabajar sobre el mercado recibido,
        conservando sus posiciones abiertas y su beneficio acumulado.


        2. EVOLUCIÓN DEL PRECIO
        ======================

        Se simula una subida del precio equivalente a una Range Bar:

            Incremento = 0.00100

        Los nuevos precios son:

            Bid = 1.25100
            Ask = 1.25112

        Como la posición existente es de compra, el incremento
        del precio genera un beneficio latente.

        El beneficio latente se calcula como:

            PL = (Bid actual - Precio apertura) / pip_size * lotes

            PL = (1.25100 - 1.25012) / 0.00001 * 0.10

            PL = 8.80

        Por tanto, las magnitudes del mercado antes de realizar
        el cierre son:

            BN = 0.00
            PL = 8.80
            EQ = 8.80


        3. CREACIÓN MANUAL DE UNA OPERACIÓN DE CIERRE
        ============================================

        Se crea manualmente una instancia de OperacionTrip que
        representa la decisión de cerrar parcialmente la posición
        existente.

        La operación contiene:

            tipo     = CERRAR_BUY
            posicion = pasada:<ticket>
            lotes    = 0.04
            precio   = 1.25100

        El formato pasada:<ticket> es el utilizado por TripsSolver
        para identificar las posiciones que ya existían en el
        mercado antes de iniciar la optimización.

        En esta parte de la prueba no interviene TripsSolver.

        La operación de cierre se crea manualmente para garantizar
        que se comprueba esta funcionalidad, independientemente de
        las decisiones que pudiera tomar el optimizador.


        4. EJECUCIÓN DEL CIERRE PARCIAL
        ==============================

        Se llama directamente al método _aplicar_raiz() de
        ControladorRobusto.

        Este método forma parte del flujo normal del controlador
        y tiene como responsabilidad trasladar las decisiones
        correspondientes a la raíz del árbol al mercado.

        Para realizar el cierre, el controlador debe:

            - Interpretar el tipo de operación.
            - Extraer el ticket de la posición.
            - Identificar la posición existente en Market.
            - Validar la operación de cierre.
            - Ejecutar el cierre mediante Market.close_position().

        Con esta llamada se comprueba que el controlador puede
        interpretar y ejecutar correctamente una operación en
        el formato utilizado por TripsSolver.


        5. COMPROBACIÓN DE LOS LOTES RESTANTES
        =====================================

        Inicialmente, la posición tiene 0.10 lotes abiertos.

        Como se cierran 0.04 lotes, deben permanecer abiertos:

            Lotes restantes = 0.10 - 0.04

            Lotes restantes = 0.06

        La prueba comprueba que la posición continúa abierta
        y que su cantidad de lotes se ha actualizado correctamente.

        No se debe eliminar completamente la posición, puesto
        que únicamente se ha realizado un cierre parcial.


        6. COMPROBACIÓN DEL BENEFICIO REALIZADO
        ======================================

        El cierre de 0.04 lotes transforma parte del beneficio
        latente en beneficio realizado.

        El beneficio realizado se calcula como:

            BN = (1.25100 - 1.25012) / 0.00001 * 0.04

            BN = 88 * 0.04

            BN = 3.52

        La prueba comprueba que el beneficio acumulado de Market
        es exactamente 3.52.

        Los 0.06 lotes restantes mantienen un beneficio latente:

            PL = (1.25100 - 1.25012) / 0.00001 * 0.06

            PL = 88 * 0.06

            PL = 5.28

        Por tanto, las magnitudes esperadas del mercado son:

            Magnitud     Antes cierre     Después cierre
            ---------------------------------------------
            Lotes            0.10               0.06
            BN               0.00               3.52
            PL               8.80               5.28
            EQ               8.80               8.80

        Obsérvese que la equity no cambia como consecuencia del
        cierre parcial:

            EQ = BN + PL

            EQ = 3.52 + 5.28 = 8.80

        Esta propiedad se cumple porque el cierre se realiza al
        mismo precio utilizado para valorar el beneficio latente
        y no existen costes adicionales de cierre.

        El cierre únicamente transforma beneficio latente en
        beneficio realizado.


        7. EJECUCIÓN COMPLETA DEL CONTROLADOR ROBUSTO
        ===========================================

        Una vez comprobado el cierre parcial, se llama al método
        ejecutar() de ControladorRobusto.

        A partir de este momento se ejecuta el flujo completo
        del controlador:

            1. Actualizar los ciclos de predicción anteriores.
            2. Calcular el radio de incertidumbre.
            3. Generar el árbol multitrayectoria.
            4. Obtener las probabilidades nominales p.
            5. Construir y resolver el MILP mediante TripsSolver
               y la estrategia de optimización robusta.
            6. Calcular la distribución adversaria q.
            7. Verificar el valor objetivo robusto.
            8. Ejecutar las operaciones correspondientes a la raíz.
            9. Guardar el estado del controlador.

        TripsSolver debe construir el problema de optimización
        teniendo en cuenta las condiciones actuales del mercado:

            Posiciones existentes:
                Una posición BUY de 0.06 lotes.
                Precio de apertura: 1.25012.

            Magnitudes iniciales:
                BN = 3.52
                PL = 5.28
                EQ = 8.80

        El optimizador tiene libertad para decidir, dentro de
        las restricciones del modelo:

            - Mantener la posición existente.
            - Cerrarla parcialmente.
            - Cerrarla completamente.
            - Abrir nuevas posiciones de compra.
            - Abrir nuevas posiciones de venta.

        La prueba no impone qué decisiones debe tomar el optimizador.

        Su finalidad es verificar que las posiciones existentes
        y el beneficio acumulado se incorporan correctamente
        al problema de optimización.


        8. COMPROBACIÓN DE LA EQUITY ANTES DE OPERAR
        ==========================================

        Se comprueba que la equity almacenada en el estado del
        controlador antes de ejecutar las nuevas operaciones es:

            estado.eq_antes_operar = 8.80

        Esta comprobación permite verificar que el controlador
        ha leído correctamente el estado inicial del mercado.

        El beneficio realizado procedente de operaciones anteriores
        y el beneficio latente de las posiciones que permanecen
        abiertas deben conservarse al comenzar cada nuevo ciclo
        de optimización.

        No se deben reiniciar estas magnitudes cada vez que se
        llama al método ejecutar().


        9. COMPROBACIÓN DE LA EQUITY DESPUÉS DE OPERAR
        ============================================

        Una vez resuelto el problema de optimización, TripsSolver
        proporciona las decisiones de apertura y cierre de todos
        los nodos del árbol.

        El controlador ejecuta exclusivamente las operaciones
        correspondientes al nodo raíz.

        Después de ejecutar estas operaciones, se comprueba que
        la equity real del mercado coincide con la magnitud EQd
        calculada por TripsSolver para dicho nodo:

            EQ_Market_despues = EQd_raiz

        Es decir:

            estado.eq_despues_operar
                ==
            resultado.nodos[arbol.raiz.id].magnitudes['EQd']

        Esta comprobación permite detectar inconsistencias entre
        el modelo matemático y la ejecución de sus decisiones
        sobre el mercado simulado.

        La coherencia entre ambas magnitudes es necesaria porque
        el estado resultante del mercado constituirá el punto
        de partida del siguiente ciclo de control MPC.


        10. ALCANCE DE LA PRUEBA
        =======================

        La prueba comprende dos niveles de validación:

        A) PRUEBA DEL ADAPTADOR DE OPERACIONES:

            - Identificación de una posición mediante su ticket.
            - Interpretación de una operación de cierre.
            - Ejecución de un cierre parcial de compra.
            - Actualización de los lotes restantes.
            - Actualización del beneficio acumulado.

        B) PRUEBA DE INTEGRACIÓN DEL CONTROLADOR:

            - Optimización con posiciones previamente abiertas.
            - Optimización con beneficio acumulado distinto de cero.
            - Conservación del estado económico inicial del mercado.
            - Ejecución de las decisiones del optimizador.
            - Coherencia entre las magnitudes económicas calculadas
              por TripsSolver y las obtenidas en Market.


        11. LIMITACIONES Y AMPLIACIONES FUTURAS
        ======================================

        La prueba no comprueba explícitamente los siguientes casos:

            - Cierre parcial de una posición SELL.
            - Cierre total de una posición.
            - Cierre simultáneo de varios tickets.
            - Gestión simultánea de posiciones BUY y SELL existentes.
            - Cierre de posiciones con pérdidas.
            - Intento de cierre de un ticket inexistente.
            - Intento de cierre de una cantidad superior a los
              lotes disponibles.
            - Conservación de posiciones durante numerosos ciclos
              consecutivos de optimización.

        Tampoco pretende demostrar que el controlador robusto sea
        más estable que el nominal.

        La optimización bajo incertidumbre interviene en la segunda
        parte de la prueba, pero no constituye su objetivo principal.


        12. CONCLUSIÓN
        ==============

        Esta prueba tiene como finalidad garantizar la continuidad
        y coherencia del estado operativo y económico del mercado
        entre los problemas de optimización.

        En un sistema MPC, cada nueva optimización debe tener en
        cuenta las consecuencias de las decisiones ejecutadas
        anteriormente.

        El mercado no puede reiniciarse en cada ciclo de control.

        Las posiciones abiertas, los lotes restantes, los precios
        de apertura y el beneficio acumulado forman parte del
        estado del sistema controlado.

        La correcta conservación de este estado es imprescindible
        para el funcionamiento de ControladorRobusto durante un
        backtest prolongado y constituye una condición necesaria
        para su futura integración en tiempo real.
        """




        market = Market()
        posicion = market.open_buy(P0, Decimal('.10'), T0)
        controlador = ControladorRobusto(market=market)
        op = OperacionTrip('CERRAR_BUY', f'pasada:{posicion.ticket}', .04, P1.bid)
        controlador._aplicar_raiz([op], P1, T0 + timedelta(minutes=1))
        self.assertEqual(posicion.lots_open, Decimal('.06'))
        self.assertEqual(market.bn_acumulado, Decimal('3.52'))
        # Ahora el solver recibe la posición previa real con .06 lotes.
        arbol, resultado, estado = controlador.ejecutar(0, P1, T0 + timedelta(minutes=1), [])
        self.assertAlmostEqual(estado.eq_antes_operar, 8.8, places=6)
        self.assertAlmostEqual(estado.eq_despues_operar,
                               resultado.nodos[arbol.raiz.id].magnitudes['EQd'], places=5)

    def test_04_radio_causal(self):

                """
        OBJETIVO DE LA PRUEBA
        ====================

        Comprobar que ControladorRobusto adapta correctamente el
        radio de incertidumbre en función de los errores de las
        predicciones anteriores, utilizando exclusivamente
        información disponible en el instante actual.

        Esta prueba introduce la dimensión temporal del controlador
        y verifica el funcionamiento conjunto de:

            - Los ciclos de predicción solapados.
            - La conservación de las probabilidades originales.
            - La maduración de los ciclos de predicción.
            - La identificación del camino realmente observado.
            - El cálculo del error de predicción.
            - La actualización causal del radio de incertidumbre.

        A diferencia de las pruebas anteriores, se realizan varias
        llamadas consecutivas al método ejecutar() utilizando la
        misma instancia de ControladorRobusto y el mismo mercado.


        1. CONFIGURACIÓN DEL CALCULADOR DEL RADIO
        ========================================

        Se crea una instancia de CalculadorRadioCausal con los
        siguientes parámetros:

            radio_fijo = None
            radio_min  = 0.05
            radio_max  = 0.60
            beta       = 0.25
            ventana    = 30 (valor por defecto)

        El parámetro radio_fijo = None activa el funcionamiento
        adaptativo del calculador.

        El radio de incertidumbre se calcula mediante:

            radio = min(radio_max, radio_min + beta * Brier_medio)

        Donde Brier_medio representa la media de los errores
        Brier de los ciclos de predicción ya madurados que tienen
        el mismo horizonte que el nuevo problema de optimización.

        Los errores se almacenan en una ventana móvil independiente
        para cada horizonte.

        La ventana tiene una capacidad máxima de 30 errores.

        Cuando todavía no existen ciclos madurados para un
        determinado horizonte:

            Brier_medio = 0

        Por tanto:

            radio = radio_min = 0.05

        Esta fórmula constituye una primera heurística de adaptación
        del radio de incertidumbre y no una calibración estadística
        demostrada del conjunto de incertidumbre L1.


        2. CONFIGURACIÓN DEL CONTROLADOR
        ================================

        Se crea una instancia de ControladorRobusto utilizando
        el calculador de radio adaptativo.

        El horizonte de predicción es:

            n_horizonte = 2

        En nuestra implementación, n_horizonte representa el
        número de transiciones futuras del árbol.

        Por tanto, cada ciclo de predicción contiene:

            Número de transiciones = 2
            Número de instantes    = 3
            Número de nodos        = 7
            Número de caminos      = 4

        Los caminos posibles son:

            C0 = UU (subida, subida)
            C1 = UD (subida, bajada)
            C2 = DU (bajada, subida)
            C3 = DD (bajada, bajada)

        Se utiliza el PredictorProbabilidadesDeterminista, que
        proporciona probabilidades reproducibles en función del
        instante y del horizonte de predicción.

        El predictor no utiliza información futura del mercado.


        3. EVOLUCIÓN SIMULADA DEL MERCADO
        ================================

        Se realizan tres llamadas consecutivas al método ejecutar()
        con los siguientes precios:

            Instante       Bid          Ask
            ---------------------------------
                0        1.25000      1.25012
                1        1.25100      1.25112
                2        1.25000      1.25012

        El incremento de cada Range Bar es 0.00100.

        La evolución observada del precio es:

            P0 -> P1 -> P0

            Subida -> Bajada

        Por tanto, el camino realmente recorrido por el mercado
        durante el primer ciclo de predicción es:

            Camino real = UD = C1

        En cada instante se ejecuta el flujo completo del
        controlador robusto.

        Las posiciones abiertas, el beneficio acumulado, las
        observaciones del mercado y los ciclos pendientes se
        conservan entre las sucesivas llamadas.


        4. CICLOS DE PREDICCIÓN SOLAPADOS
        =================================

        En cada llamada al método ejecutar() se genera un nuevo
        ciclo de predicción.

        Cada ciclo conserva:

            - Su instante de nacimiento.
            - Su horizonte de predicción.
            - Las probabilidades originales de todos sus caminos.

        El ciclo permanece pendiente hasta que el mercado haya
        recorrido todas las transiciones de su horizonte.

        La condición de maduración de un ciclo es:

            instante_actual >= instante_nacimiento + horizonte

        En esta prueba se generan los siguientes ciclos:

            Ciclo     Nacimiento     Maduración
            -----------------------------------
              0            0              2
              1            1              3
              2            2              4

        Los ciclos se solapan temporalmente.

        En el instante 2 únicamente ha terminado el ciclo 0.

        Los ciclos 1 y 2 todavía no pueden evaluarse, puesto
        que no se conoce su camino real completo.


        5. EJECUCIÓN EN EL INSTANTE 0
        ============================

        En el instante inicial, el predictor proporciona:

            Camino       Probabilidad
            ---------------------------
              C0             0.40
              C1             0.30
              C2             0.20
              C3             0.10

        Todavía no existen ciclos anteriores de predicción.

        Por tanto:

            Número de ciclos madurados = 0

            Brier_medio = 0

        El radio de incertidumbre utilizado es:

            radio_0 = min(0.60, 0.05 + 0.25 * 0)

            radio_0 = 0.05

        El controlador resuelve el problema de optimización
        robusta utilizando dicho radio.

        Después de resolver el problema y ejecutar las decisiones
        correspondientes a la raíz, almacena el ciclo 0 como
        pendiente de evaluación.

        La prueba comprueba:

            estados[0].radio == 0.05

            len(estados[0].ciclos_madurados) == 0


        6. EJECUCIÓN EN EL INSTANTE 1
        ============================

        El mercado ha experimentado una subida de una Range Bar:

            P0 = 1.25000
            P1 = 1.25100

        Ya conocemos la primera transición del ciclo 0:

            U

        Sin embargo, todavía no conocemos la segunda transición.

        El camino final podría ser:

            C0 = UU

        o bien:

            C1 = UD

        Como el horizonte de predicción es de dos transiciones,
        el ciclo 0 todavía no ha madurado.

        No se calcula ningún error Brier correspondiente a este
        ciclo ni se incorpora información parcial al cálculo
        del radio.

        Por tanto:

            Número de ciclos madurados = 0

            Brier_medio = 0

            radio_1 = 0.05

        El controlador genera y almacena un nuevo ciclo de
        predicción, correspondiente al instante 1.

        En este momento existen dos ciclos pendientes.

        La prueba comprueba:

            estados[1].radio == 0.05

            len(estados[1].ciclos_madurados) == 0

        Esta comprobación es importante para garantizar que el
        radio no se actualiza prematuramente, utilizando ciclos
        cuyo resultado todavía no se conoce completamente.


        7. EJECUCIÓN EN EL INSTANTE 2
        ============================

        El mercado ha experimentado una bajada de una Range Bar:

            P1 = 1.25100
            P2 = 1.25000

        Ahora conocemos las dos transiciones correspondientes
        al ciclo de predicción nacido en el instante 0:

            Primera transición: U
            Segunda transición: D

        Por tanto:

            Camino real = UD = C1

        El ciclo 0 cumple la condición de maduración:

            instante_actual = instante_nacimiento + horizonte

            2 = 0 + 2

        El método _madurar() identifica el camino realmente
        recorrido utilizando los precios observados del mercado.

        Para ello, compara los precios Bid de los instantes
        consecutivos y codifica las transiciones:

            Subida = 0
            Bajada = 1

        La secuencia UD corresponde a la representación binaria:

            01

        Cuyo valor decimal es 1.

        Por tanto, el identificador del camino real es C1.

        El ciclo 0 se retira de la colección de ciclos pendientes
        y se genera un objeto CicloMadurado con su resultado.

        La prueba comprueba:

            len(estados[2].ciclos_madurados) == 1

            ciclo.camino_real == 'C1'


        8. CÁLCULO DEL ERROR BRIER
        =========================

        Una vez identificado el camino real del ciclo 0, se
        calcula el error de predicción utilizando las
        probabilidades originales de dicho ciclo.

        Es fundamental utilizar las probabilidades generadas
        en el instante de nacimiento del ciclo, no las nuevas
        probabilidades calculadas en el instante actual.

        El Brier Score multiclase se define como:

            Brier = SUMA((p[j] - y[j]) ** 2)

        Donde:

            p[j] = Probabilidad original asignada al camino j.

            y[j] = 1 si el camino j es el realmente observado.
                   0 en cualquier otro caso.

        En nuestro ejemplo, el camino observado es C1.

        Los errores correspondientes a cada camino son:

            Camino      p[j]     y[j]     Error cuadrático
            ----------------------------------------------
              C0        0.40       0            0.16
              C1        0.30       1            0.49
              C2        0.20       0            0.04
              C3        0.10       0            0.01
            ----------------------------------------------
            Total       1.00       1            0.70

        Por tanto:

            Brier = (0.40 - 0) ** 2
                  + (0.30 - 1) ** 2
                  + (0.20 - 0) ** 2
                  + (0.10 - 0) ** 2

            Brier = 0.16 + 0.49 + 0.04 + 0.01

            Brier = 0.70

        La prueba comprueba:

            ciclo.brier == 0.70

        El Brier Score mide la calidad de la predicción
        probabilística con respecto al resultado observado.

        Cuanto menor es el Brier Score, mejor es la valoración
        de la predicción para el resultado observado.

        Un único Brier Score no permite determinar cuáles eran
        las probabilidades reales del mercado ni medir directamente
        la distancia L1 entre estas y las probabilidades predichas.


        9. CÁLCULO DEL LOG LOSS
        =======================

        Adicionalmente, el controlador calcula el Log Loss
        correspondiente al ciclo madurado.

        Su expresión es:

            LogLoss = -ln(p_camino_real)

        Como el camino real es C1 y su probabilidad original
        era 0.30:

            LogLoss = -ln(0.30)

            LogLoss = 1.2039728

        El Brier Score y el Log Loss se almacenan en el objeto
        CicloMadurado.

        En la implementación actual, únicamente el Brier Score
        interviene en el cálculo adaptativo del radio.

        El Log Loss se conserva como información de diagnóstico
        para futuros análisis de calidad del predictor.

        Esta prueba no contiene una comprobación explícita
        del valor del Log Loss.


        10. ACTUALIZACIÓN DEL RADIO DE INCERTIDUMBRE
        ===========================================

        Una vez calculado el Brier Score del ciclo madurado,
        el controlador llama a:

            self._radio.actualizar(madurado)

        El calculador incorpora el error Brier a la ventana
        correspondiente al horizonte de dicho ciclo.

        Como el horizonte es de dos transiciones, el error
        queda almacenado en la colección asociada al horizonte 2.

        En este momento existe un único error almacenado:

            Errores Brier = [0.70]

        Por tanto:

            Brier_medio = 0.70

        A continuación, se calcula el radio que se utilizará
        en el nuevo problema de optimización:

            radio_2 = min(0.60, 0.05 + 0.25 * 0.70)

            radio_2 = min(0.60, 0.225)

            radio_2 = 0.225

        La prueba comprueba:

            estados[2].radio == 0.225

        El incremento del radio amplía el conjunto de
        incertidumbre de las probabilidades.

        En el instante inicial, con radio 0.05, el optimizador
        puede considerar un desplazamiento máximo de masa
        probabilística igual a:

            masa_transferible = 0.05 / 2 = 0.025

        En el instante 2, con radio 0.225:

            masa_transferible = 0.225 / 2 = 0.1125

        Por tanto, el nuevo problema de optimización permite
        considerar desviaciones mayores respecto a las
        probabilidades nominales.

        Esto no implica necesariamente que las decisiones de
        apertura y cierre de posiciones deban cambiar.


        11. CAUSALIDAD DEL CONTROLADOR
        ==============================

        La causalidad significa que el controlador únicamente
        utiliza información disponible hasta el instante
        actual de ejecución.

        El orden de ejecución de los componentes es fundamental:

            1. Recibir el precio actual.

            2. Almacenar la nueva observación del mercado.

            3. Identificar los ciclos que han madurado.

            4. Calcular sus errores de predicción utilizando
               las probabilidades originales.

            5. Actualizar el calculador del radio.

            6. Calcular el radio de incertidumbre aplicable
               al nuevo horizonte.

            7. Generar el nuevo árbol multitrayectoria.

            8. Obtener las nuevas probabilidades nominales.

            9. Resolver el problema de optimización robusta
               mediante TripsSolver.

           10. Calcular la distribución adversaria y verificar
               el valor objetivo robusto.

           11. Ejecutar las decisiones del nodo raíz.

           12. Almacenar el estado del controlador y registrar
               el nuevo ciclo de predicción como pendiente.

        Es importante que la maduración de ciclos anteriores
        y la actualización del radio se realicen antes de
        resolver el nuevo problema de optimización.

        De esta forma, el error conocido en el instante 2
        influye inmediatamente en la optimización del instante 2.

        No es necesario esperar al siguiente instante.

        Tampoco se utiliza información de instantes futuros
        para calcular el radio actual.


        12. RESUMEN DE LOS RESULTADOS ESPERADOS
        =====================================

            Instante    Ciclos madurados    Radio
            --------------------------------------
                0              0             0.050
                1              0             0.050
                2              1             0.225

        En el instante 2 se espera obtener:

            Camino real del ciclo 0 = C1
            Brier Score             = 0.70
            Log Loss                = 1.2039728
            Radio actualizado       = 0.225

        Las comprobaciones explícitas realizadas por el test
        son:

            1. Radio inicial igual a 0.05.

            2. Radio en el instante 1 igual a 0.05.

            3. Ningún ciclo madurado en el instante 0.

            4. Ningún ciclo madurado en el instante 1.

            5. Exactamente un ciclo madurado en el instante 2.

            6. Identificación del camino real como C1.

            7. Brier Score igual a 0.70.

            8. Radio actualizado igual a 0.225.


        13. ALCANCE DE LA PRUEBA
        ========================

        Esta prueba constituye una primera validación del
        funcionamiento temporal y adaptativo del controlador.

        Permite comprobar:

            - La ejecución consecutiva de ciclos de control.

            - La existencia de ciclos de predicción solapados.

            - La evaluación de ciclos en el momento adecuado.

            - La ausencia de una actualización prematura del
              radio antes de conocer el camino real completo.

            - La identificación del camino realmente observado.

            - El cálculo del error probabilístico de una
              predicción anterior.

            - La incorporación del error de predicción al
              calculador del radio.

            - La utilización del nuevo radio en el flujo
              normal de optimización robusta.


        14. LIMITACIONES Y AMPLIACIONES FUTURAS
        ======================================

        La prueba utiliza únicamente un ciclo madurado y un
        horizonte de predicción constante.

        Queda pendiente comprobar:

            - Maduración de varios ciclos consecutivos.

            - Maduración simultánea de ciclos correspondientes
              a diferentes horizontes.

            - Cálculo de la media de múltiples errores Brier.

            - Funcionamiento de la ventana móvil de errores.

            - Eliminación de los errores más antiguos.

            - Independencia de las ventanas de errores asociadas
              a diferentes horizontes.

            - Saturación del radio cuando se alcanza radio_max.

            - Disminución del radio cuando mejora la calidad
              de las predicciones.

            - Evaluación parcial de los ciclos todavía pendientes.

            - Verificación explícita del Log Loss.

            - Comparación de diferentes métodos de adaptación
              del radio.

            - Influencia del radio sobre las decisiones de
              apertura y cierre de posiciones.

            - Relación entre el radio de incertidumbre y el
              radio de estabilidad de las decisiones.

        La fórmula de adaptación del radio basada en el Brier
        Score es provisional.

        El Brier Score mide la calidad de las predicciones
        probabilísticas, pero no representa directamente la
        distancia entre las probabilidades estimadas y las
        probabilidades reales.

        Por tanto, superar esta prueba no demuestra que el
        radio calculado sea estadísticamente óptimo.

        Tampoco demuestra que aumentar el radio produzca
        necesariamente decisiones más estables.


        15. CONCLUSIÓN
        ==============

        Esta prueba verifica el mecanismo básico de adaptación
        causal del radio de incertidumbre de ControladorRobusto.

        El controlador genera predicciones, espera a conocer
        sus resultados, evalúa los errores cometidos y utiliza
        esa información para adaptar la incertidumbre de los
        siguientes problemas de optimización.

        Se establece así un mecanismo de realimentación entre
        la calidad de las predicciones y la optimización robusta.

        Este mecanismo constituye una de las bases del
        controlador MPC adaptativo y robusto.

        Su correcta implementación es una condición necesaria
        para estudiar posteriormente la estabilidad del
        controlador y su comportamiento durante un backtest
        prolongado o ante cambios de régimen del mercado.
        """

        radio = CalculadorRadioCausal(radio_fijo=None, radio_min=.05,
                                     radio_max=.60, beta=.25)
        controlador = ControladorRobusto(n_horizonte=2, calculador_radio=radio)
        estados = []
        for k, precio in enumerate((P0, P1, P0)):
            _, _, estado = controlador.ejecutar(k, precio, T0 + timedelta(minutes=k), [])
            estados.append(estado)
        self.assertAlmostEqual(estados[0].radio, .05)
        self.assertAlmostEqual(estados[1].radio, .05)
        self.assertEqual(len(estados[0].ciclos_madurados), 0)
        self.assertEqual(len(estados[1].ciclos_madurados), 0)
        self.assertEqual(len(estados[2].ciclos_madurados), 1)
        ciclo = estados[2].ciclos_madurados[0]
        self.assertEqual(ciclo.camino_real, 'C1')
        self.assertAlmostEqual(ciclo.brier, .70)
        self.assertAlmostEqual(estados[2].radio, .225)


if __name__ == '__main__':
    unittest.main(verbosity=2)
