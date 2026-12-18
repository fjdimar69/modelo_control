from decimal import Decimal

from back_test.backtest import BackTest
from back_test.serie_velas_aleatoria import SerieVelasAleatoria
from mcpa.controlador import ControladorMPC
from mcpa.trayectoria_acierto import TrayectoriaAcierto
from mcpa.trayectoria_acierto import TrayectoriaAcierto
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from predict_ia.predictor_simple import PredictorSimple
from lp_model import EstrategiaMaximinFallo, EstrategiaMaximizarAcierto, EstrategiaCustom

from drawing.serie_drawing import SerieDrawing


def ejecutar_backtest(
    p0: Decimal = Decimal('1.25000'),
    n: int = 100,
    spread: Decimal = Decimal('0.00012'),
    step: Decimal = Decimal('0.00100'),
    semilla: int = 42,
    escalon: float = 0.88,
    n_horizonte: int = 5,
    lots_max: float = 0.1,
    n_historico: int = 10,
) -> BackTest:

    # Crea una serie de velas aleatorias
    serie = SerieVelasAleatoria(
        p0=p0, n=n, spread=spread, step=step, semilla=semilla,
    )

    # Dibujar la serie de velas generada
    # SerieDrawing().draw(
    #     serie=serie,
    #     titulo='Serie aleatoria generada',
    #     mostrar=True,
    #     guardar_en=None,
    # )
    
    # Decide cálculo de trayectoria
    #calcular_trayectoria = TrayectoriaAcierto(escalon_base=escalon, escalon_min=0.1, escalon_max=2.0, factor_subida=1.2, factor_bajada=0.8)
    #calcular_trayectoria = TrayectoriaEquity(escalon=6.0)
    calcular_trayectoria_acierto = TrayectoriaAcierto()
    calcular_trayectoria_fallo = TrayectoriaFalloPropuesta(escalon_user=6.0, gamma=0.25, lotes_max=0.1, range_price=0.00100, spread=0.00012, pip_size=0.00001, escenario='f')

    # Decide estrategia del modelo de optimización 
    #estrategia_optimizacion = EstrategiaMaximizarAcierto()
    #estrategia_optimizacion = EstrategiaMaximinFallo()   # Probar esta
    estrategia_optimizacion = EstrategiaCustom()

    # Crea el controlador del MPC con predictor simple y estrategia de fallo
    controlador = ControladorMPC(
        predictor=PredictorSimple(spread=spread, step=step),
        calculador_trayectoria_acierto=calcular_trayectoria_acierto,
        calculador_trayectoria_fallo=calcular_trayectoria_fallo,
        estrategia=estrategia_optimizacion,
        n_horizonte=n_horizonte,
        spread=spread,
        lots_max=lots_max,
    )

    # Crea el backtest sobre el controlador y las velas generadas.
    bt = BackTest(
        serie=serie,
        controlador=controlador,
        n_historico=n_historico,
        debug=False,
    )

    registros = bt.ejecutar()

    return bt

def range_bars_from_M1():
    """
    Lee un fichero de velas M1 y genera un fichero de range bars.
    """
    from rangebars import range_bars_from_csv, range_bars_to_csv
    df = range_bars_from_csv("data\\EURUSD_M1_velas2426.csv", r_pips=200, digits=5)
    print(df.head(10))
   
    range_bars_to_csv(df, "data\\EURUSD_200_rangebars2426.csv", digits=5)
    i=9

def range_bars_from_ticks():
    """
    Lee un fichero de ticks y genera un fichero de range bars.
    """
    from rangebars import range_bars_from_ticks_csv, range_bars_to_csv

    df = range_bars_from_ticks_csv("data\\ticks\\ticks_EURUSD_2020a2025.csv", r_pips=100, digits=5)
    print(df.head(10))
   
    range_bars_to_csv(df, "data\\ticks\\range_bars_EURUSD_2020a2025.csv", digits=5)
    i=9

if __name__ == "__main__":
    #ejecutar_backtest()
    #range_bars_from_M1()
    range_bars_from_ticks()

