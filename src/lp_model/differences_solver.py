# Archivo modificado: se extrae la construcción del modelo a _build_model
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional, Tuple, Union, Dict, Callable

from ortools.linear_solver import pywraplp
from decimal import Decimal

from common.price import Price
from .posiciones import Compra, Venta, CerrarCompra, CerrarVenta
from .posiciones import CompraPasada, VentaPasada
from .resultado import (
    ProblemaSolver,
    ResultadoSolver, MagnitudesEscenario, PosicionResultado, CierreResultado,
)
from lp_model.differences_solver_estrategias import SolverEstrategia

PosicionPasada = Union[CompraPasada, VentaPasada]


@dataclass
class ModelContext:
    lp: pywraplp.Solver
    N: int
    precio: Callable[[int, Optional[str]], Price]
    path_to: Callable[[int, str], List[Tuple[int, str]]]
    leaf_paths: Callable[[], List[List[Tuple[int, str]]]]
    C0: Compra
    V0: Venta
    C: Dict[Tuple[int, str], Compra]
    V: Dict[Tuple[int, str], Venta]
    cC: Dict
    cV: Dict
    PL: Dict
    BN: Dict
    EQ: Dict


class DifferencesSolver:
    """
    Resuelve el modelo LP de separación de lotes para N instantes.
    La construcción del modelo se ha factorizado en _build_model para
    permitir orquestación (MultiDifferencesSolver) sin duplicar código.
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
        self._ultimo_status: Optional[int] = None
        self._ultimo_problema: Optional[ProblemaSolver] = None

    @property
    def ultimo_status(self) -> Optional[int]:
        """Status OR-Tools del último intento; None si Solve no llegó a retornar."""
        return self._ultimo_status

    @property
    def ultimo_problema(self) -> Optional[ProblemaSolver]:
        """Entrada del último solve nominal, también cuando no hay solución."""
        return self._ultimo_problema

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
    # Construcción del modelo (extraída)
    # ------------------------------------------------------------------
    def _build_model(self, bn_acumulado: float, verbose: bool) -> ModelContext:
        """
        Construye el modelo OR-Tools con todas las variables y restricciones
        comunes (PL, BN, EQ, balances de lotes, variables de apertura/cierre).
        No aplica la estrategia (restricciones de trayectoria / objetivo).
        Devuelve un ModelContext con lp y todas las estructuras necesarias.
        """
        N = len(self._precios_acierto)
        
        lp = pywraplp.Solver.CreateSolver(self._solver_name)
        if not lp:
            raise RuntimeError("No se pudo crear el solver OR-Tools")

        if lp.SolverVersion().startswith('SCIP '):
            # Evitamos la multiagregación: en el caso mínimo con piso de
            # fallo -5.6, esa ruta de presolve descarta el óptimo conocido.
            # Las demás fases del presolve permanecen disponibles y no se
            # cambia ninguna variable, restricción o función objetivo.
            #
            # OR-Tools usa por defecto un gap relativo 1e-4 y puede devolver
            # OPTIMAL al alcanzarlo. Pedimos cerrar la brecha, sin añadir
            # paradas anticipadas, sin cambiar tolerancias de factibilidad.
            configuracion_scip = (
                'presolving/donotmultaggr = TRUE\n'
                'limits/gap = 0\n'
                'limits/absgap = 0'
            )
            if not lp.SetSolverSpecificParametersAsString(configuracion_scip):
                raise RuntimeError('No se pudo aplicar la configuración numérica de SCIP.')

        if verbose:
            lp.EnableOutput()

        # Helpers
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

        # TAREA 1: aperturas
        C0 = Compra(ticket=0, name='C0', open=precio(0), solver=lp)
        V0 = Venta(ticket=0,  name='V0', open=precio(0), solver=lp)

        C = {}
        V = {}
        for k in range(1, N + 1):
            for s in ('a', 'f'):
                C[(k, s)] = Compra(ticket=k, name=f'C{k}{s}', open=precio(k, s), solver=lp)
                V[(k, s)] = Venta(ticket=k,  name=f'V{k}{s}', open=precio(k, s), solver=lp)

        # TAREA 2: cierres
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

        # TAREA 3: PL, BN, EQ
        inf = lp.infinity()

        PL  = {}
        BN  = {}
        EQ  = {}

        PL[0] = lp.NumVar(-inf, inf, 'PL0')
        BN[0] = lp.NumVar(-inf, inf, 'BN0')
        EQ[0] = lp.NumVar(-inf, inf, 'EQ0')

        for k in range(1, N + 1):
            for s in ('a', 'f'):
                PL[(k, s)] = lp.NumVar(-inf, inf, f'PL{k}{s}')
                BN[(k, s)] = lp.NumVar(-inf, inf, f'BN{k}{s}')
                EQ[(k, s)] = lp.NumVar(-inf, inf, f'EQ{k}{s}')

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

        # EQ0
        lp.Add(EQ[0] == bn_acumulado + BN[0] + PL[0], 'EQ0_def')

        # PL, BN, EQ para nodos (reproducir la lógica original)
        for k in range(1, N + 1):
            for s in ('a', 'f'):
                P    = precio(k, s)
                path = path_to(k, s)

                # -- PL(k,s) --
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

        # Balance de lotes por circuito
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

        # Nodos hoja: (k,'f') para k=1..N y (N,'a')
        for k in range(1, N + 1):
            lp.Add(C[(k, 'f')].var == 0.0, f'leaf_open_C_{k}f_zero')
            lp.Add(V[(k, 'f')].var == 0.0, f'leaf_open_V_{k}f_zero')

        lp.Add(C[(N, 'a')].var == 0.0, f'leaf_open_C_{N}a_zero')
        lp.Add(V[(N, 'a')].var == 0.0, f'leaf_open_V_{N}a_zero')

        # Construir y devolver contexto
        ctx = ModelContext(
            lp=lp,
            N=N,
            precio=precio,
            path_to=path_to,
            leaf_paths=leaf_paths,
            C0=C0,
            V0=V0,
            C=C,
            V=V,
            cC=cC,
            cV=cV,
            PL=PL,
            BN=BN,
            EQ=EQ,
        )
        return ctx

    # ------------------------------------------------------------------
    # solve: reutiliza _build_model y aplica la estrategia (hook)
    # ------------------------------------------------------------------
    def solve(
        self,
        trayectoria_acierto: Optional[List[float]],
        trayectoria_fallo: Optional[List[float]],
        bn_acumulado: float = 0.0,
        verbose: bool = False,
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]:
        self._ultimo_status = None
        self._ultimo_problema = None
        # Construir modelo común
        ctx = self._build_model(bn_acumulado=bn_acumulado, verbose=verbose)

        # Tareas 5 y 6: delegadas a la estrategia activa (hook)
        objetivo_var = self._estrategia.aplicar(
            lp=ctx.lp,
            EQ=ctx.EQ,
            N=ctx.N,
            trayectoria_acierto=trayectoria_acierto,
            trayectoria_fallo=trayectoria_fallo,
            has_posiciones_pasadas=bool(self._posiciones_pasadas),
        )

        problema = ProblemaSolver(
            precio_inicial=self._precio_inicial,
            precios_acierto=tuple(self._precios_acierto),
            precios_fallo=tuple(self._precios_fallo),
            trayectoria_acierto=None if trayectoria_acierto is None else tuple(trayectoria_acierto),
            trayectoria_fallo=None if trayectoria_fallo is None else tuple(trayectoria_fallo),
            posiciones_pasadas=tuple(self._posiciones_pasadas),
            uso_trayectorias=dict(self._estrategia.uso_trayectorias),
        )
        self._ultimo_problema = problema

        # Solo captura diagnóstica: no se altera construcción, resolución ni DTO.
        status = ctx.lp.Solve()
        self._ultimo_status = status
        if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
            return None

        resultado = self._construir_resultado(
            ctx.N, ctx.lp, objetivo_var,
            ctx.PL, ctx.BN, ctx.EQ,
            ctx.C0, ctx.V0, ctx.C, ctx.V, ctx.cC, ctx.cV,
            ctx.precio,
        )

        return problema, resultado

    # ------------------------------------------------------------------
    # Construcción del resultado (igual que antes) — sin cambios
    # ------------------------------------------------------------------
    @staticmethod
    def _r(value: float) -> float:
        """Redondea una magnitud financiera (PL, BN, EQ, Riesgo) a 2 decimales."""
        return round(value, 2)

    def _construir_resultado(
        self, N, lp, objetivo_var, PL, BN, EQ, C0, V0, C, V, cC, cV, precio,
    ) -> ResultadoSolver:
        """Construye ResultadoSolver a partir del modelo resuelto.

        Esta versión no depende de helpers externos: define un helper local
        para construir PosicionResultado y evita referencias a métodos
        inexistentes en la clase.
        """
        # Helper local para construir PosicionResultado
        def _build_posicion_resultado(
            tipo, instante_apertura, escenario_apertura,
            precio_apertura, lotes_apertura, cierres_vars, precio_fn,
            cierre_k0=None,
        ) -> PosicionResultado:
            cierres = []

            # cierre_k0 ya es un CierreResultado (o None)
            if cierre_k0 is not None and getattr(cierre_k0, "lotes", 0) > 1e-9:
                cierres.append(cierre_k0)

            # cierres futuros
            for (j, s), var in sorted(cierres_vars.items()):
                val = var.solution_value()
                if val > 1e-9:
                    precio_cierre = precio_fn(j, s)
                    cierres.append(CierreResultado(
                        instante=j,
                        escenario=s,
                        precio_cierre=precio_cierre,
                        lotes=val,
                    ))

            return PosicionResultado(
                tipo=tipo,
                instante_apertura=instante_apertura,
                escenario_apertura=escenario_apertura,
                precio_apertura=precio_apertura,
                lotes_apertura=lotes_apertura,
                cierres=tuple(cierres),
            )

        # Magnitudes (pl, bn, eq). eq_close no la calcula DifferencesSolver por defecto.
        magnitudes = {
            (k, s): MagnitudesEscenario(
                pl=self._r(PL[(k, s)].solution_value()),
                bn=self._r(BN[(k, s)].solution_value()),
                eq=self._r(EQ[(k, s)].solution_value()),
                eq_close=None,
                eq_sin_redondear=EQ[(k, s)].solution_value(),
            )
            for k in range(1, N + 1)
            for s in ('a', 'f')
        }

        posiciones = []

        # C0 y V0 — lotes sin redondear (garantizados por discretizar())
        posiciones.append(_build_posicion_resultado(
            tipo='compra', instante_apertura=0, escenario_apertura=None,
            precio_apertura=precio(0).ask,
            lotes_apertura=C0.var.solution_value(),
            cierres_vars={(j, s): cC[('C0', j, s)].var for j in range(1, N + 1) for s in ('a', 'f')},
            precio_fn=lambda j, s: precio(j, s).bid,
        ))
        posiciones.append(_build_posicion_resultado(
            tipo='venta', instante_apertura=0, escenario_apertura=None,
            precio_apertura=precio(0).bid,
            lotes_apertura=V0.var.solution_value(),
            cierres_vars={(j, s): cV[('V0', j, s)].var for j in range(1, N + 1) for s in ('a', 'f')},
            precio_fn=lambda j, s: precio(j, s).ask,
        ))

        # C(k,'a') y V(k,'a') intermedios
        for k in range(1, N):
            posiciones.append(_build_posicion_resultado(
                tipo='compra', instante_apertura=k, escenario_apertura='a',
                precio_apertura=precio(k, 'a').ask,
                lotes_apertura=C[(k, 'a')].var.solution_value(),
                cierres_vars={(j, s): cC[('Cka', k, j, s)].var for j in range(k + 1, N + 1) for s in ('a', 'f')},
                precio_fn=lambda j, s: precio(j, s).bid,
            ))
            posiciones.append(_build_posicion_resultado(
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
            var_k0 = cC[('past', i, 0)].var if es_compra else cV[('past', i, 0)].var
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

            posiciones.append(_build_posicion_resultado(
                tipo='compra' if es_compra else 'venta',
                instante_apertura=-1,
                escenario_apertura=None,
                precio_apertura=pos.open,
                lotes_apertura=pos.lots_max,
                cierres_vars=cierres_futuros,
                precio_fn=(lambda j, s: precio(j, s).bid) if es_compra else (lambda j, s: precio(j, s).ask),
                cierre_k0=cierre_k0,
            ))

        objetivo_val = self._r(objetivo_var.solution_value()) if objetivo_var is not None else 0.0

        return ResultadoSolver(
            objetivo=objetivo_val,
            pl0=self._r(PL[0].solution_value()),
            bn0=self._r(BN[0].solution_value()),
            eq0=self._r(EQ[0].solution_value()),
            magnitudes=magnitudes,
            posiciones=tuple(p for p in posiciones if p.lotes_apertura > 1e-9),
        )
