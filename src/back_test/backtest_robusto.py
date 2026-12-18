from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import List, Tuple

from back_test.serie_velas_base import SerieVelasBase
from mcpa.controlador_robusto import ControladorRobusto, EstadoControladorRobusto


@dataclass(frozen=True)
class RegistroBacktestRobusto:
    """Snapshot de una ejecución del controlador robusto sobre una Range Bar."""

    instante: int
    indice_vela: int
    timestamp: object
    precio_bid: Decimal
    precio_ask: Decimal
    radio: float
    probabilidades: dict[str, float]
    q_adversaria: dict[str, float]
    eqd_por_camino: dict[str, float]
    valor_nominal_politica: float
    valor_robusto_ex_post: float
    objetivo: float
    pl_antes_operar: float
    eq_antes_operar: float
    bn_antes_operar: float
    pl_despues_operar: float
    eq_despues_operar: float
    bn_despues_operar: float
    bn_realizado_instante: float
    operaciones_raiz: Tuple[object, ...]
    posiciones_antes: Tuple[object, ...]
    posiciones_despues: Tuple[object, ...]
    ciclos_madurados: Tuple[object, ...]


class BackTestRobusto:
    """Orquesta ``ControladorRobusto`` sobre una serie ordenada de Range Bars.

    El backtest es deliberadamente causal: en el instante asociado a la vela
    ``i`` entrega al controlador únicamente el precio de apertura de esa vela
    y, como histórico, velas anteriores. No lee velas futuras para construir
    la llamada al controlador.

    A diferencia del ``BackTest`` original, no recorta el final de la serie por
    el horizonte predictivo. Los últimos ciclos pueden quedar pendientes de
    maduración, que es exactamente lo que ocurriría al detener un sistema en
    tiempo real.

    ``n_historico`` actúa como periodo de calentamiento: las primeras
    ``n_historico`` velas solo alimentan el histórico y la primera llamada al
    controlador se realiza en la vela con índice ``n_historico``. Use
    ``n_historico=0`` cuando el predictor no necesite calentamiento.
    """

    def __init__(
        self,
        serie: SerieVelasBase,
        controlador: ControladorRobusto,
        n_historico: int = 10,
        verbose: bool = False,
    ):
        if not isinstance(n_historico, int) or isinstance(n_historico, bool) or n_historico < 0:
            raise ValueError('n_historico debe ser un entero mayor o igual que cero.')
        self._serie = serie
        self._controlador = controlador
        self._n_historico = n_historico
        self._verbose = bool(verbose)
        self._registros: List[RegistroBacktestRobusto] = []

    @property
    def controlador(self) -> ControladorRobusto:
        return self._controlador

    @property
    def registros(self) -> List[RegistroBacktestRobusto]:
        return list(self._registros)

    def ejecutar(self) -> List[EstadoControladorRobusto]:
        """Ejecuta el controlador una vez por cada vela posterior al warm-up.

        El ``instante`` entregado al controlador es local al backtest y siempre
        consecutivo: 0, 1, 2, ... Esto satisface la restricción causal de
        ``ControladorRobusto`` incluso cuando existe un histórico previo usado
        solo como calentamiento.
        """
        velas = self._serie.velas()
        if self._n_historico >= len(velas):
            raise ValueError(
                'No hay velas ejecutables: n_historico debe ser menor que '
                'el número de velas de la serie.'
            )

        # Una instancia de BackTestRobusto representa una sola ejecución.
        if self._registros or self._controlador.estados:
            raise RuntimeError(
                'BackTestRobusto ya fue ejecutado o el controlador contiene estados previos. '
                'Use una nueva instancia de controlador para repetir el backtest.'
            )

        for instante, indice_vela in enumerate(range(self._n_historico, len(velas))):
            vela_actual = velas[indice_vela]
            precio_actual = vela_actual.open
            timestamp_actual = vela_actual.timestamp
            historial = velas[max(0, indice_vela - self._n_historico):indice_vela]

            if self._verbose:
                print(
                    f'BackTestRobusto: instante={instante} '
                    f'vela={indice_vela}/{len(velas) - 1} '
                    f'bid={precio_actual.bid}'
                )

            arbol, resultado, estado = self._controlador.ejecutar(
                instante=instante,
                precio_actual=precio_actual,
                timestamp=timestamp_actual,
                historial=historial,
            )

            self._registros.append(
                self._crear_registro(instante, indice_vela, estado)
            )

            if self._verbose:
                print(
                    f'  radio={estado.radio:.6f} '
                    f'EQ={estado.eq_antes_operar:+.5f}->{estado.eq_despues_operar:+.5f} '
                    f'BN={estado.bn_antes_operar:+.5f}->{estado.bn_despues_operar:+.5f} '
                    f'operaciones_raiz={len(estado.operaciones_raiz)} '
                    f'ciclos_madurados={len(estado.ciclos_madurados)}'
                )

        return self._controlador.estados

    @staticmethod
    def _crear_registro(
        instante: int,
        indice_vela: int,
        estado: EstadoControladorRobusto,
    ) -> RegistroBacktestRobusto:
        return RegistroBacktestRobusto(
            instante=instante,
            indice_vela=indice_vela,
            timestamp=estado.timestamp,
            precio_bid=estado.precio_actual.bid,
            precio_ask=estado.precio_actual.ask,
            radio=float(estado.radio),
            probabilidades=dict(estado.probabilidades),
            q_adversaria=dict(estado.q_adversaria),
            eqd_por_camino=dict(estado.eqd_por_camino),
            valor_nominal_politica=float(estado.valor_nominal_politica),
            valor_robusto_ex_post=float(estado.valor_robusto_ex_post),
            objetivo=float(estado.objetivo),
            pl_antes_operar=float(estado.pl_antes_operar),
            eq_antes_operar=float(estado.eq_antes_operar),
            bn_antes_operar=float(estado.bn_antes_operar),
            pl_despues_operar=float(estado.pl_despues_operar),
            eq_despues_operar=float(estado.eq_despues_operar),
            bn_despues_operar=float(estado.bn_despues_operar),
            bn_realizado_instante=float(estado.bn_despues_operar - estado.bn_antes_operar),
            operaciones_raiz=tuple(estado.operaciones_raiz),
            posiciones_antes=tuple(estado.posiciones_antes),
            posiciones_despues=tuple(estado.posiciones_despues),
            ciclos_madurados=tuple(estado.ciclos_madurados),
        )

    def imprimir_informe(self) -> None:
        """Imprime una tabla compacta para inspección manual del backtest."""
        print()
        print('=' * 108)
        print('  INFORME BACKTEST ROBUSTO')
        print('=' * 108)
        print(
            f'  {"k":>4} {"vela":>6} {"bid":>10} {"radio":>8} '
            f'{"EQ antes":>11} {"EQ después":>11} {"BN delta":>10} '
            f'{"ops":>5} {"mad.":>5} {"objetivo":>12}'
        )
        print('  ' + '-' * 104)
        for r in self._registros:
            print(
                f'  {r.instante:>4} {r.indice_vela:>6} {float(r.precio_bid):>10.5f} '
                f'{r.radio:>8.4f} {r.eq_antes_operar:>+11.2f} '
                f'{r.eq_despues_operar:>+11.2f} {r.bn_realizado_instante:>+10.2f} '
                f'{len(r.operaciones_raiz):>5} {len(r.ciclos_madurados):>5} '
                f'{r.objetivo:>+12.2f}'
            )
        print('=' * 108)

