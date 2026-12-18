from typing import List, Optional, Tuple, Union, Dict
from decimal import Decimal
from ortools.linear_solver import pywraplp

from common.price import Price
from .differences_solver import DifferencesSolver
from .posiciones import Compra, Venta, CerrarCompra, CerrarVenta
from .posiciones import CompraPasada, VentaPasada
from .resultado import (
    ProblemaSolver,
    ResultadoSolver, MagnitudesEscenario, PosicionResultado, CierreResultado,
)
from lp_model.solver_estrategia import SolverEstrategia

PosicionPasada = Union[CompraPasada, VentaPasada]


class FullDifferencesSolver(DifferencesSolver):
    """
    Subclase de DifferencesSolver que redefine únicamente `solve()`.
    Añade variables EQC[(k,'a')] (EquityOnClose) y devuelve ResultadoSolver
    que incorpora `eq_close` dentro de `MagnitudesEscenario`.
    """

    def solve(
        self,
        trayectoria: List[float],
        bn_acumulado: float = 0.0,
        verbose: bool = False,
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]:
        """
        Implementación adaptada del solve original con la adición de EQC[(k,'a')].
        Devuelve (ProblemaSolver, ResultadoSolver).
        """

        N = len(self._precios_acierto)

        if len(trayectoria) != N:
            raise ValueError(f"trayectoria debe tener {N} elementos, uno por instante.")

        lp = pywraplp.Solver.CreateSolver(self._solver_name)
        if not lp:
            return None
        if verbose:
            lp.EnableOutput()

        # ------------------------------------------------------------------
        # Helpers (idénticos a DifferencesSolver)
        # ------------------------------------------------------------------
        def precio(k, s=None) -> Price:
            if k == 0:
                return self._precio_inicial
            return self._precios_acierto[k - 1] if s == 'a' else self._precios_fallo[k - 1]

        def path_to(k, s):
            return [(j, 'a') for j in range(1, k)] + [(k, s)]

        def leaf_paths():
            for k in range(1, N + 1):
                yield path_to(k, 'f')
            yield path_to(N, 'a')

        # ------------------------------------------------------------------
        # Variables de aperturas y cierres (idénticas)
        # ------------------------------------------------------------------
        C0 = Compra(ticket=0, name='C0', open=precio(0), solver=lp)
        V0 = Venta(ticket=0,  name='V0', open=precio(0), solver=lp)

        C = {}
        V = {}
        for k in range(1, N + 1):
            for s in ('a', 'f'):
                C[(k, s)] = Compra(ticket=k, name=f'C{k}{s}', open=precio(k, s), solver=lp)
                V[(k, s)] = Venta(ticket=k,  name=f'V{k}{s}', open=precio(k, s), solver=lp)

        cC = {}
        cV = {}

        for j in range(1, N + 1):
            for s in ('a', 'f'):
                cC[('C0', j, s)] = CerrarCompra(compra=C0, name=f'C0{j}{s}', solver=lp)
                cV[('V0', j, s)] = CerrarVenta(venta=V0,   name=f'V0{j}{s}', solver=lp)

        for k in range(1, N):
            for j in range(k + 1, N + 1):
                for s in ('a', 'f'):
                    cC[('Cka', k, j, s)] = CerrarCompra(compra=C[(k, 'a')], name=f'C{k}a{j}{s}', solver=lp)
                    cV[('Vka', k, j, s)] = CerrarVenta(venta=V[(k, 'a')],   name=f'V{k}a{j}{s}', solver=lp)

        for i, pos in enumerate(self._posiciones_pasadas):
            if isinstance(pos, CompraPasada):
                cC[('past', i, 0)] = CerrarCompra(compra=pos, name=f'Cpast{i}k0', solver=lp)
            else:
                cV[('past', i, 0)] = CerrarVenta(venta=pos,   name=f'Vpast{i}k0', solver=lp)
            for j in range(1, N + 1):
                for s in ('a', 'f'):
                    if isinstance(pos, CompraPasada):
                        cC[('past', i, j, s)] = CerrarCompra(compra=pos, name=f'Cpast{i}{j}{s}', solver=lp)
                    else:
                        cV[('past', i, j, s)] = CerrarVenta(venta=pos,   name=f'Vpast{i}{j}{s}', solver=lp)

        # ------------------------------------------------------------------
        # PL, BN, EQ + EQC (nuevo)
        # ------------------------------------------------------------------
        inf = lp.infinity()

        PL  = {}
        BN  = {}
        EQ  = {}
        EQC = {}

        PL[0] = lp.NumVar(-inf, inf, 'PL0')
        BN[0] = lp.NumVar(-inf, inf, 'BN0')
        EQ[0] = lp.NumVar(-inf, inf, 'EQ0')

        for k in range(1, N + 1):
            for s in ('a', 'f'):
                PL[(k, s)] = lp.NumVar(-inf, inf, f'PL{k}{s}')
                BN[(k, s)] = lp.NumVar(-inf, inf, f'BN{k}{s}')
                EQ[(k, s)] = lp.NumVar(-inf, inf, f'EQ{k}{s}')
                if s == 'a':
                    EQC[(k, s)] = lp.NumVar(-inf, inf, f'EQC{k}{s}')

        # BN0
        P0 = precio(0)
        bn0 = 0
        for i, pos in enumerate(self._posiciones_pasadas):
            if isinstance(pos, CompraPasada):
                bn0 = bn0 + cC[('past', i, 0)].pl(P0)
            else:
                bn0 = bn0 + cV[('past', i, 0)].pl(P0)
        lp.Add(BN[0] == bn0, 'BN0_def')

        # PL0
        pl0 = C0.pl(P0) + V0.pl(P0)
        for i, pos in enumerate(self._posiciones_pasadas):
            if isinstance(pos, CompraPasada):
                pl0 = pl0 + pos.pl(P0) - cC[('past', i, 0)].pl(P0)
            else:
                pl0 = pl0 + pos.pl(P0) - cV[('past', i, 0)].pl(P0)
        lp.Add(PL[0] == pl0, 'PL0_def')

        lp.Add(EQ[0] == bn_acumulado + BN[0] + PL[0], 'EQ0_def')

        for k in range(1, N + 1):
            for s in ('a', 'f'):
                P    = precio(k, s)
                path = path_to(k, s)

                pl_c0 = C0.pl(P)
                pl_v0 = V0.pl(P)
                for j, sj in path:
                    pl_c0 = pl_c0 - cC[('C0', j, sj)].pl(P)
                    pl_v0 = pl_v0 - cV[('V0', j, sj)].pl(P)

                pl_ka = 0
                for j in range(1, k):
                    contrib_c = C[(j, 'a')].pl(P)
                    contrib_v = V[(j, 'a')].pl(P)
                    for jj, ss in path:
                        if jj > j:
                            contrib_c = contrib_c - cC[('Cka', j, jj, ss)].pl(P)
                            contrib_v = contrib_v - cV[('Vka', j, jj, ss)].pl(P)
                    pl_ka = pl_ka + contrib_c + contrib_v

                pl_ks = C[(k, s)].pl(P) + V[(k, s)].pl(P)

                pl_past = 0
                for i, pos in enumerate(self._posiciones_pasadas):
                    contrib = pos.pl(P)
                    if isinstance(pos, CompraPasada):
                        contrib = contrib - cC[('past', i, 0)].pl(P)
                    else:
                        contrib = contrib - cV[('past', i, 0)].pl(P)
                    for j, sj in path:
                        if isinstance(pos, CompraPasada):
                            contrib = contrib - cC[('past', i, j, sj)].pl(P)
                        else:
                            contrib = contrib - cV[('past', i, j, sj)].pl(P)
                    pl_past = pl_past + contrib

                lp.Add(PL[(k, s)] == pl_c0 + pl_v0 + pl_ka + pl_ks + pl_past,
                       f'PL{k}{s}_def')

                # BN(k,s)
                bn = cC[('C0', k, s)].pl(P) + cV[('V0', k, s)].pl(P)
                for j in range(1, k):
                    bn = bn + cC[('Cka', j, k, s)].pl(P) + cV[('Vka', j, k, s)].pl(P)
                for i, pos in enumerate(self._posiciones_pasadas):
                    if isinstance(pos, CompraPasada):
                        bn = bn + cC[('past', i, k, s)].pl(P)
                    else:
                        bn = bn + cV[('past', i, k, s)].pl(P)
                lp.Add(BN[(k, s)] == bn, f'BN{k}{s}_def')

                # EQ(k,s)
                eq = bn_acumulado + PL[(k, s)] + BN[0]
                for j, sj in path:
                    eq = eq + BN[(j, sj)]
                lp.Add(EQ[(k, s)] == eq, f'EQ{k}{s}_def')

                # EQC(k,'a'): equity if close (excluye aperturas nuevas pl_ks)
                if s == 'a':
                    pl_without_new = pl_c0 + pl_v0 + pl_ka + pl_past
                    eq_close_expr = bn_acumulado + pl_without_new + BN[0]
                    for j, sj in path:
                        eq_close_expr = eq_close_expr + BN[(j, sj)]
                    lp.Add(EQC[(k, s)] == eq_close_expr, f'EQC{k}{s}_def')

        # Balance por circuito (idéntico)
        for path in leaf_paths():
            path_name = 'P0_' + '_'.join(f'P{j}{sj}' for j, sj in path)

            lp.Add(
                C0.var == lp.Sum([cC[('C0', j, sj)].var for j, sj in path]),
                f'C0_balance_{path_name}',
            )
            lp.Add(
                V0.var == lp.Sum([cV[('V0', j, sj)].var for j, sj in path]),
                f'Ve0_balance_{path_name}',
            )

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

        # Delegar tareas 5 y 6
        objetivo_var = self._estrategia.aplicar(
            lp=lp,
            EQ=EQ,
            N=N,
            trayectoria=trayectoria,
            has_posiciones_pasadas=bool(self._posiciones_pasadas),
        )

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

        # Construcción de magnitudes incluyendo eq_close dentro de MagnitudesEscenario
        magnitudes: Dict[Tuple[int, str], MagnitudesEscenario] = {}
        for k in range(1, N + 1):
            for s in ('a', 'f'):
                pl_val = round(PL[(k, s)].solution_value(), 2)
                bn_val = round(BN[(k, s)].solution_value(), 2)
                eq_val = round(EQ[(k, s)].solution_value(), 2)
                eq_close_val = None
                if s == 'a' and (k, s) in EQC:
                    eq_close_val = round(EQC[(k, s)].solution_value(), 2)
                magnitudes[(k, s)] = MagnitudesEscenario(
                    pl=pl_val, bn=bn_val, eq=eq_val, eq_close=eq_close_val
                )

        posiciones = []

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
                instancia_apertura=-1,
                escenario_apertura=None,
                precio_apertura=pos.open,
                lotes_apertura=pos.lots_max,
                cierres_vars=cierres_futuros,
                precio_fn=(lambda j, s: precio(j, s).bid) if es_compra
                          else (lambda j, s: precio(j, s).ask),
                cierre_k0=cierre_k0,
            ))

        resultado = ResultadoSolver(
            objetivo=round(objetivo_var.solution_value(), 2),
            pl0=round(PL[0].solution_value(), 2),
            bn0=round(BN[0].solution_value(), 2),
            eq0=round(EQ[0].solution_value(), 2),
            magnitudes=magnitudes,
            posiciones=tuple(p for p in posiciones if p.lotes_apertura > 1e-9),
        )

        return problema, resultado