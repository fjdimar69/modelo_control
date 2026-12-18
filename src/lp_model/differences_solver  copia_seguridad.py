from decimal import Decimal
from typing import List, Optional, Tuple, Union
from ortools.linear_solver import pywraplp

from common.price import Price
from .posiciones import Compra, Venta, CerrarCompra, CerrarVenta
from .posiciones import CompraPasada, VentaPasada
from .resultado import (
    ProblemaSolver,
    ResultadoSolver, MagnitudesEscenario, PosicionResultado, CierreResultado,
)
from lp_model.solver_estrategia import SolverEstrategia

PosicionPasada = Union[CompraPasada, VentaPasada]


class DifferencesSolver:
    """
    Resuelve el modelo LP de separación de lotes para N instantes,
    con soporte para posiciones ya abiertas en el pasado.

    Las TAREAS 5 y 6 (restricciones de trayectoria y función objetivo)
    son delegadas completamente a SolverEstrategia, lo que permite
    cambiar de estrategia sin modificar este solver.
    """

    def __init__(
        self,
        spread: Decimal,
        estrategia: SolverEstrategia,
        solver_name: str = 'SCIP',
        lots_max: float = 0.1,
        pip_size: Decimal = Decimal('0.00001'),
    ):
        self._spread = spread
        self._estrategia = estrategia
        self._solver_name = solver_name
        self._lots_max = lots_max
        self._pip_size = pip_size

        self._precio_inicial: Optional[Price] = None
        self._precios_acierto: List[Price] = []
        self._precios_fallo: List[Price] = []
        self._posiciones_pasadas: List[PosicionPasada] = []

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def set_precio_inicial(self, precio: Price) -> None:
        self._precio_inicial = precio

    def set_precios(
        self,
        precios_acierto: List[Price],
        precios_fallo: List[Price],
    ) -> None:
        if len(precios_acierto) != len(precios_fallo):
            raise ValueError(
                "precios_acierto y precios_fallo deben tener la misma longitud."
            )
        self._precios_acierto = list(precios_acierto)
        self._precios_fallo = list(precios_fallo)

    def add_posiciones_pasadas(self, posiciones: List[PosicionPasada]) -> None:
        for pos in posiciones:
            if not isinstance(pos, (CompraPasada, VentaPasada)):
                raise TypeError(
                    f"Se esperaba CompraPasada o VentaPasada, "
                    f"se recibió {type(pos).__name__}."
                )
        self._posiciones_pasadas.extend(posiciones)

    # ------------------------------------------------------------------
    # solve
    # ------------------------------------------------------------------

    def solve(
        self,
        trayectoria: List[float],
        bn_acumulado: float = 0.0,
        verbose: bool = False,
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]:
        """
        Construye y resuelve el modelo LP.

            EQ(k,s) = bn_acumulado + PL(k,s) + BN0 + Σ BN(j,sj) en la ruta

        Las TAREAS 5 y 6 (restricciones de trayectoria y función objetivo)
        son delegadas a la estrategia activa mediante self._estrategia.aplicar().

        Parameters
        ----------
        trayectoria  : [tray_1, ..., tray_N] — valores de referencia que la
                       estrategia activa usará como restricciones de piso.
                       Su semántica exacta (acierto o fallo) la define la
                       estrategia.
        bn_acumulado : Beneficio neto acumulado de iteraciones anteriores.
                       Constante que eleva todos los equities del modelo
                       al nivel real del mercado.
        verbose      : Si True, imprime modelo y activa salida del solver.
        """
        N = len(self._precios_acierto)

        if len(trayectoria) != N:
            raise ValueError(
                f"trayectoria debe tener {N} elementos, uno por instante."
            )

        lp = pywraplp.Solver.CreateSolver(self._solver_name)
        if not lp:
            return None
        if verbose:
            lp.EnableOutput()

        # ------------------------------------------------------------------
        # Helpers
        # ------------------------------------------------------------------

        def precio(k, s=None) -> Price:
            if k == 0:
                return self._precio_inicial
            return self._precios_acierto[k - 1] if s == 'a' else self._precios_fallo[k - 1]

        def path_to(k, s):
            """Nodos k=1..k en la ruta hasta (k,s)."""
            return [(j, 'a') for j in range(1, k)] + [(k, s)]

        def leaf_paths():
            """Todos los caminos hoja del árbol."""
            for k in range(1, N + 1):
                yield path_to(k, 'f')
            yield path_to(N, 'a')

        # ------------------------------------------------------------------
        # TAREA 1: Variables de compra y venta en k=0 y k=1..N
        # ------------------------------------------------------------------
        C0 = Compra(ticket=0, name='C0', open=precio(0), solver=lp)
        V0 = Venta(ticket=0,  name='V0', open=precio(0), solver=lp)

        C = {}
        V = {}
        for k in range(1, N + 1):
            for s in ('a', 'f'):
                C[(k, s)] = Compra(ticket=k, name=f'C{k}{s}', open=precio(k, s), solver=lp)
                V[(k, s)] = Venta(ticket=k,  name=f'V{k}{s}', open=precio(k, s), solver=lp)

        # ------------------------------------------------------------------
        # TAREA 2: Variables de cierre
        #
        # Posiciones pasadas: cierre en k=0 (clave sin escenario) +
        #                     cierre en cada (k,s) con k=1..N
        # C0, V0:             cierre en cada (k,s) con k=1..N
        # C(k,'a'), V(k,'a'): cierre en cada (j,s) con j > k
        # ------------------------------------------------------------------
        cC = {}
        cV = {}

        # Cierres de C0 y V0 en k=1..N
        for j in range(1, N + 1):
            for s in ('a', 'f'):
                cC[('C0', j, s)] = CerrarCompra(compra=C0, name=f'C0{j}{s}', solver=lp)
                cV[('V0', j, s)] = CerrarVenta(venta=V0,   name=f'V0{j}{s}', solver=lp)

        # Cierres de C(k,'a') y V(k,'a') en j > k
        for k in range(1, N):
            for j in range(k + 1, N + 1):
                for s in ('a', 'f'):
                    cC[('Cka', k, j, s)] = CerrarCompra(compra=C[(k, 'a')], name=f'C{k}a{j}{s}', solver=lp)
                    cV[('Vka', k, j, s)] = CerrarVenta(venta=V[(k, 'a')],   name=f'V{k}a{j}{s}', solver=lp)

        # Cierres de posiciones pasadas:
        #   clave (i, 0)      → cierre en k=0, sin escenario
        #   clave (i, j, s)   → cierre en nodo (j,s), j=1..N
        for i, pos in enumerate(self._posiciones_pasadas):
            # Cierre en k=0
            if isinstance(pos, CompraPasada):
                cC[('past', i, 0)] = CerrarCompra(compra=pos, name=f'Cpast{i}k0', solver=lp)
            else:
                cV[('past', i, 0)] = CerrarVenta(venta=pos,   name=f'Vpast{i}k0', solver=lp)
            # Cierres en k=1..N
            for j in range(1, N + 1):
                for s in ('a', 'f'):
                    if isinstance(pos, CompraPasada):
                        cC[('past', i, j, s)] = CerrarCompra(compra=pos, name=f'Cpast{i}{j}{s}', solver=lp)
                    else:
                        cV[('past', i, j, s)] = CerrarVenta(venta=pos,   name=f'Vpast{i}{j}{s}', solver=lp)

        # ------------------------------------------------------------------
        # TAREA 3: Variables de medida PL, BN, EQ
        # ------------------------------------------------------------------
        inf = lp.infinity()

        PL  = {}
        BN  = {}
        EQ  = {}

        # k=0: PL0, BN0 y EQ0
        PL[0] = lp.NumVar(-inf, inf, 'PL0')
        BN[0] = lp.NumVar(-inf, inf, 'BN0')
        EQ[0] = lp.NumVar(-inf, inf, 'EQ0')

        for k in range(1, N + 1):
            for s in ('a', 'f'):
                PL[(k, s)] = lp.NumVar(-inf, inf, f'PL{k}{s}')
                BN[(k, s)] = lp.NumVar(-inf, inf, f'BN{k}{s}')
                EQ[(k, s)] = lp.NumVar(-inf, inf, f'EQ{k}{s}')

        # ------------------------------------------------------------------
        # TAREA 3: Restricciones de magnitudes
        # ------------------------------------------------------------------

        # ── BN0: beneficio neto realizado en k=0 ──────────────────────────
        # Solo procede de los cierres de posiciones pasadas en k=0.
        # C0 y V0 se abren en k=0, no se pueden cerrar en el mismo instante.
        P0 = precio(0)
        bn0 = 0
        for i, pos in enumerate(self._posiciones_pasadas):
            if isinstance(pos, CompraPasada):
                bn0 = bn0 + cC[('past', i, 0)].pl(P0)
            else:
                bn0 = bn0 + cV[('past', i, 0)].pl(P0)
        lp.Add(BN[0] == bn0, 'BN0_def')

        # ── PL0 ───────────────────────────────────────────────────────────
        pl0 = C0.pl(P0) + V0.pl(P0)
        for i, pos in enumerate(self._posiciones_pasadas):
            if isinstance(pos, CompraPasada):
                pl0 = pl0 + pos.pl(P0) - cC[('past', i, 0)].pl(P0)
            else:
                pl0 = pl0 + pos.pl(P0) - cV[('past', i, 0)].pl(P0)
        lp.Add(PL[0] == pl0, 'PL0_def')

        # ── EQ0 = bn_acumulado + BN0 + PL0 ───────────────────────────────
        lp.Add(EQ[0] == bn_acumulado + BN[0] + PL[0], 'EQ0_def')

        # ── PL, BN, EQ para cada nodo (k,s) ──────────────────────────────
        for k in range(1, N + 1):
            for s in ('a', 'f'):
                P    = precio(k, s)
                path = path_to(k, s)

                # -- PL(k,s) --
                # C0, V0: lotes abiertos menos cierres en la ruta
                pl_c0 = C0.pl(P)
                pl_v0 = V0.pl(P)
                for j, sj in path:
                    pl_c0 = pl_c0 - cC[('C0', j, sj)].pl(P)
                    pl_v0 = pl_v0 - cV[('V0', j, sj)].pl(P)

                # C(j,'a'), V(j,'a') abiertos en nodos acierto previos
                pl_ka = 0
                for j in range(1, k):
                    contrib_c = C[(j, 'a')].pl(P)
                    contrib_v = V[(j, 'a')].pl(P)
                    for jj, ss in path:
                        if jj > j:
                            contrib_c = contrib_c - cC[('Cka', j, jj, ss)].pl(P)
                            contrib_v = contrib_v - cV[('Vka', j, jj, ss)].pl(P)
                    pl_ka = pl_ka + contrib_c + contrib_v

                # C(k,s), V(k,s): recién abiertos en este nodo, sin cierres
                pl_ks = C[(k, s)].pl(P) + V[(k, s)].pl(P)

                # Posiciones pasadas: lotes totales menos cerrados en k=0
                # y menos los cerrados en los nodos de la ruta
                pl_past = 0
                for i, pos in enumerate(self._posiciones_pasadas):
                    contrib = pos.pl(P)
                    # Descontar cierre en k=0
                    if isinstance(pos, CompraPasada):
                        contrib = contrib - cC[('past', i, 0)].pl(P)
                    else:
                        contrib = contrib - cV[('past', i, 0)].pl(P)
                    # Descontar cierres en nodos de la ruta
                    for j, sj in path:
                        if isinstance(pos, CompraPasada):
                            contrib = contrib - cC[('past', i, j, sj)].pl(P)
                        else:
                            contrib = contrib - cV[('past', i, j, sj)].pl(P)
                    pl_past = pl_past + contrib

                lp.Add(PL[(k, s)] == pl_c0 + pl_v0 + pl_ka + pl_ks + pl_past,
                       f'PL{k}{s}_def')

                # -- BN(k,s): cierres que ocurren exactamente en (k,s) --
                bn = cC[('C0', k, s)].pl(P) + cV[('V0', k, s)].pl(P)
                for j in range(1, k):
                    bn = bn + cC[('Cka', j, k, s)].pl(P) + cV[('Vka', j, k, s)].pl(P)
                for i, pos in enumerate(self._posiciones_pasadas):
                    if isinstance(pos, CompraPasada):
                        bn = bn + cC[('past', i, k, s)].pl(P)
                    else:
                        bn = bn + cV[('past', i, k, s)].pl(P)
                lp.Add(BN[(k, s)] == bn, f'BN{k}{s}_def')

                # -- EQ(k,s) = bn_acumulado + PL flotante + BN0 + Σ BN en la ruta --
                eq = bn_acumulado + PL[(k, s)] + BN[0]
                for j, sj in path:
                    eq = eq + BN[(j, sj)]
                lp.Add(EQ[(k, s)] == eq, f'EQ{k}{s}_def')

        # ------------------------------------------------------------------
        # TAREA 4: Restricciones de balance de lotes por circuito
        #
        # Para cada camino hoja, cada posición debe cerrarse totalmente:
        #   C0, V0:         Σ cierres en camino = lotes abiertos
        #   C(j,'a'):       Σ cierres en camino con índice > j = lotes
        #   pasadas:        cierre_k0 + Σ cierres en camino = lots_max
        # ------------------------------------------------------------------
        for path in leaf_paths():
            path_name = 'P0_' + '_'.join(f'P{j}{sj}' for j, sj in path)

            # Balance C0 y V0
            lp.Add(
                C0.var == lp.Sum([cC[('C0', j, sj)].var for j, sj in path]),
                f'C0_balance_{path_name}',
            )
            lp.Add(
                V0.var == lp.Sum([cV[('V0', j, sj)].var for j, sj in path]),
                f'Ve0_balance_{path_name}',
            )

            # Balance C(j,'a') y V(j,'a')
            for j, sj in path[:-1]:
                if sj != 'a':
                    continue
                lp.Add(
                    C[(j, 'a')].var == lp.Sum([cC[('Cka', j, jj, ss)].var for jj, ss in path if jj > j]),
                    f'C{j}a_balance_{path_name}',
                )
                lp.Add(
                    V[(j, 'a')].var == lp.Sum([cV[('Vka', j, jj, ss)].var for jj, ss in path if jj > j]),
                    f'V{j}a_balance_{path_name}',
                )

            # Balance posiciones pasadas: k=0 + nodos del camino
            for i, pos in enumerate(self._posiciones_pasadas):
                if isinstance(pos, CompraPasada):
                    cierre_k0    = cC[('past', i, 0)].var
                    cierres_ruta = [cC[('past', i, j, sj)].var for j, sj in path]
                    lp.Add(
                        pos.lots_max == cierre_k0 + lp.Sum(cierres_ruta),
                        f'Cpast{i}_balance_{path_name}',
                    )
                else:
                    cierre_k0    = cV[('past', i, 0)].var
                    cierres_ruta = [cV[('past', i, j, sj)].var for j, sj in path]
                    lp.Add(
                        pos.lots_max == cierre_k0 + lp.Sum(cierres_ruta),
                        f'Vpast{i}_balance_{path_name}',
                    )

        # ------------------------------------------------------------------
        # TAREAS 5 y 6: delegadas a la estrategia activa
        # ------------------------------------------------------------------
        objetivo_var = self._estrategia.aplicar(
            lp=lp,
            EQ=EQ,
            N=N,
            trayectoria=trayectoria,
            has_posiciones_pasadas=bool(self._posiciones_pasadas),
        )

        # ------------------------------------------------------------------
        # Imprimir modelo (solo en verbose) y resolver
        # ------------------------------------------------------------------
        #if verbose:
        #    self._imprimir_modelo(lp)

        status = lp.Solve()

        if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
            return None

        problema = ProblemaSolver(
            precio_inicial=self._precio_inicial,
            precios_acierto=tuple(self._precios_acierto),
            precios_fallo=tuple(self._precios_fallo),
            trayectoria=tuple(trayectoria),
            posiciones_pasadas=tuple(self._posiciones_pasadas),
        )

        resultado = self._construir_resultado(
            N, lp, objetivo_var, PL, BN, EQ, C0, V0, C, V, cC, cV, precio,
        )

        return problema, resultado

    # ------------------------------------------------------------------
    # Construcción del resultado
    # ------------------------------------------------------------------

    @staticmethod
    def _r(value: float) -> float:
        """Redondea una magnitud financiera (PL, BN, EQ, Riesgo) a 2 decimales."""
        return round(value, 2)

    def _construir_resultado(
        self, N, lp, objetivo_var, PL, BN, EQ, C0, V0, C, V, cC, cV, precio,
    ) -> ResultadoSolver:

        # Magnitudes financieras redondeadas a 2 decimales
        magnitudes = {
            (k, s): MagnitudesEscenario(
                pl=self._r(PL[(k, s)].solution_value()),
                bn=self._r(BN[(k, s)].solution_value()),
                eq=self._r(EQ[(k, s)].solution_value()),
            )
            for k in range(1, N + 1)
            for s in ('a', 'f')
        }

        posiciones = []

        # C0 y V0 — lotes sin redondear (garantizados por discretizar())
        posiciones.append(self._posicion_resultado(
            tipo='compra', instante_apertura=0, escenario_apertura=None,
            precio_apertura=precio(0).ask,
            lotes_apertura=C0.var.solution_value(),
            cierres_vars={(j, s): cC[('C0', j, s)].var for j in range(1, N + 1) for s in ('a', 'f')},
            precio_fn=lambda j, s: precio(j, s).bid,
        ))
        posiciones.append(self._posicion_resultado(
            tipo='venta', instante_apertura=0, escenario_apertura=None,
            precio_apertura=precio(0).bid,
            lotes_apertura=V0.var.solution_value(),
            cierres_vars={(j, s): cV[('V0', j, s)].var for j in range(1, N + 1) for s in ('a', 'f')},
            precio_fn=lambda j, s: precio(j, s).ask,
        ))

        # C(k,'a') y V(k,'a') intermedios
        for k in range(1, N):
            posiciones.append(self._posicion_resultado(
                tipo='compra', instante_apertura=k, escenario_apertura='a',
                precio_apertura=precio(k, 'a').ask,
                lotes_apertura=C[(k, 'a')].var.solution_value(),
                cierres_vars={(j, s): cC[('Cka', k, j, s)].var for j in range(k + 1, N + 1) for s in ('a', 'f')},
                precio_fn=lambda j, s: precio(j, s).bid,
            ))
            posiciones.append(self._posicion_resultado(
                tipo='venta', instante_apertura=k, escenario_apertura='a',
                precio_apertura=precio(k, 'a').bid,
                lotes_apertura=V[(k, 'a')].var.solution_value(),
                cierres_vars={(j, s): cV[('Vka', k, j, s)].var for j in range(k + 1, N + 1) for s in ('a', 'f')},
                precio_fn=lambda j, s: precio(j, s).ask,
            ))

        # Nodos hoja (sin cierres propios)
        for k in range(1, N + 1):
            for s in ('a', 'f') if k == N else ('f',):
                posiciones.append(PosicionResultado(
                    tipo='compra', instante_apertura=k, escenario_apertura=s,
                    precio_apertura=precio(k, s).ask,
                    lotes_apertura=C[(k, s)].var.solution_value(),
                    cierres=(),
                ))
                posiciones.append(PosicionResultado(
                    tipo='venta', instante_apertura=k, escenario_apertura=s,
                    precio_apertura=precio(k, s).bid,
                    lotes_apertura=V[(k, s)].var.solution_value(),
                    cierres=(),
                ))

        # Posiciones pasadas
        for i, pos in enumerate(self._posiciones_pasadas):
            es_compra = isinstance(pos, CompraPasada)
            var_k0   = cC[('past', i, 0)].var if es_compra else cV[('past', i, 0)].var
            lotes_k0 = var_k0.solution_value()
            cierre_k0 = (
                CierreResultado(
                    instante=0,
                    escenario=None,
                    precio_cierre=precio(0).bid if es_compra else precio(0).ask,
                    lotes=lotes_k0,
                )
            ) if lotes_k0 > 1e-9 else None

            cierres_futuros = {
                (j, s): cC[('past', i, j, s)].var if es_compra else cV[('past', i, j, s)].var
                for j in range(1, N + 1) for s in ('a', 'f')
            }

            posiciones.append(self._posicion_resultado(
                tipo='compra' if es_compra else 'venta',
                instante_apertura=-1,
                escenario_apertura=None,
                precio_apertura=pos.open,
                lotes_apertura=pos.lots_max,
                cierres_vars=cierres_futuros,
                precio_fn=(lambda j, s: precio(j, s).bid) if es_compra
                          else (lambda j, s: precio(j, s).ask),
                cierre_k0=cierre_k0,
            ))

        return ResultadoSolver(
            objetivo=self._r(objetivo_var.solution_value()),
            pl0=self._r(PL[0].solution_value()),
            bn0=self._r(BN[0].solution_value()),
            eq0=self._r(EQ[0].solution_value()),
            magnitudes=magnitudes,
            posiciones=tuple(
                p for p in posiciones
                if p.lotes_apertura > 1e-9
            ),
        )

    @staticmethod
    def _posicion_resultado(
        tipo, instante_apertura, escenario_apertura,
        precio_apertura, lotes_apertura, cierres_vars, precio_fn,
        cierre_k0=None,
    ) -> PosicionResultado:
        """Construye un PosicionResultado filtrando lotes <= 1e-9."""
        cierres = []

        # Cierre en k=0 solo si tiene lotes
        if cierre_k0 is not None and cierre_k0.lotes > 1e-9:
            cierres.append(cierre_k0)

        # Cierres futuros solo si tienen lotes
        cierres += [
            CierreResultado(
                instante=j,
                escenario=s,
                precio_cierre=precio_fn(j, s),
                lotes=var.solution_value(),
            )
            for (j, s), var in sorted(cierres_vars.items())
            if var.solution_value() > 1e-9
        ]

        return PosicionResultado(
            tipo=tipo,
            instante_apertura=instante_apertura,
            escenario_apertura=escenario_apertura,
            precio_apertura=precio_apertura,
            lotes_apertura=lotes_apertura,
            cierres=tuple(cierres),
        )

    # ------------------------------------------------------------------
    # Diagnóstico del modelo
    # ------------------------------------------------------------------

    @staticmethod
    def _imprimir_modelo(lp: pywraplp.Solver) -> None:
        INF = lp.infinity()
        print('\n' + '=' * 70)
        print(f'MODELO LP: {lp.NumVariables()} variables, {lp.NumConstraints()} restricciones')
        print('=' * 70)

        print('\n── VARIABLES ──────────────────────────────────────────────────────')
        for v in lp.variables():
            lb = f'{v.lb():.4g}' if v.lb() != -INF else '-inf'
            ub = f'{v.ub():.4g}' if v.ub() != INF  else '+inf'
            print(f'  {v.name():<20} [{lb}, {ub}]')
