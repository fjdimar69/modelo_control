"""Auditor contable común de soluciones Differences, independiente de estrategia."""

from decimal import Decimal as D
from ortools.linear_solver import pywraplp
from lp_model.full_differences_solver import FullModelContext
from lp_model.posiciones import CompraPasada

TOL = 1e-6
LOT_TOL = 1e-8
POINT = D('0.00001')


def beneficio(lado, apertura, cotizacion):
    return ((cotizacion.bid - apertura) if lado == 'compra'
            else (apertura - cotizacion.ask)) / POINT


def comprobar_contabilidad(self, modelo, registro, bn):
    """Reconstruye cada ruta desde lotes, precios y eventos recuperados."""
    self.assertEqual(registro['status'], pywraplp.Solver.OPTIMAL)
    self.assertIsNotNone(registro['par'])
    ctx = registro['ctx']
    problema, resultado = registro['par']
    self.assertAlmostEqual(ctx.lp.Objective().Value(), ctx.lp.Objective().BestBound(), delta=TOL)
    self.assertAlmostEqual(registro['objetivo'].solution_value(), ctx.lp.Objective().Value(), delta=TOL)
    self.assertEqual(resultado.objetivo, round(registro['objetivo'].solution_value(), 2))

    for k in range(1, ctx.N + 1):
        for s in ('a', 'f'):
            if s == 'f' or k == ctx.N:
                self.assertAlmostEqual(ctx.C[k, s].var.solution_value(), 0, delta=LOT_TOL)
                self.assertAlmostEqual(ctx.V[k, s].var.solution_value(), 0, delta=LOT_TOL)

    entradas = []
    def agregar(lado, origen, apertura, lots, cierres):
        cantidad = D(str(lots))
        self.assertGreaterEqual(lots, -LOT_TOL)
        if origen != -1:
            self.assertLessEqual(lots, .1 + LOT_TOL)
        self.assertAlmostEqual(lots / .01, round(lots / .01), delta=1e-6)
        for v in cierres.values():
            self.assertGreaterEqual(v, -LOT_TOL)
            self.assertLessEqual(v, lots + LOT_TOL)
            self.assertAlmostEqual(v / .01, round(v / .01), delta=1e-6)
        entradas.append((lado, origen, apertura, cantidad, cierres))

    for lado, raiz, aperturas, cierres, tag0, tagk in (
        ('compra', ctx.C0, ctx.C, ctx.cC, 'C0', 'Cka'),
        ('venta', ctx.V0, ctx.V, ctx.cV, 'V0', 'Vka'),
    ):
        agregar(lado, 0, raiz.open, raiz.var.solution_value(), {
            (j, s): cierres[tag0, j, s].var.solution_value()
            for j in range(1, ctx.N + 1) for s in ('a', 'f')
        })
        for k in range(1, ctx.N):
            apertura = aperturas[k, 'a']
            agregar(lado, (k, 'a'), apertura.open, apertura.var.solution_value(), {
                (j, s): cierres[tagk, k, j, s].var.solution_value()
                for j in range(k + 1, ctx.N + 1) for s in ('a', 'f')
            })
    for i, pos in enumerate(modelo._posiciones_pasadas):
        compra = isinstance(pos, CompraPasada)
        cierres = ctx.cC if compra else ctx.cV
        agregar('compra' if compra else 'venta', -1, pos.open, pos.lots_max, {
            0: cierres['past', i, 0].var.solution_value(),
            **{(j, s): cierres['past', i, j, s].var.solution_value()
               for j in range(1, ctx.N + 1) for s in ('a', 'f')},
        })

    # Rutas generadas aquí, sin usar path_to/leaf_paths del constructor.
    hojas = [(k, 'f') for k in range(1, ctx.N + 1)] + [(ctx.N, 'a')]
    equities = {}
    for nivel, escenario in hojas:
        ruta = [0] + [(k, 'a') for k in range(1, nivel)] + [(nivel, escenario)]
        inventario = [e[3] if e[1] == -1 else D(0) for e in entradas]
        realizado = D(str(bn))
        for nodo in ruta:
            cotizacion = problema.precio_inicial if nodo == 0 else (
                problema.precios_acierto[nodo[0] - 1] if nodo[1] == 'a'
                else problema.precios_fallo[nodo[0] - 1]
            )
            delta_bn, pl_nuevo = D(0), D(0)
            for i, (lado, origen, apertura, lots, cierres) in enumerate(entradas):
                cerrado = D(str(cierres.get(nodo, 0)))
                self.assertLessEqual(float(cerrado - inventario[i]), LOT_TOL)
                inventario[i] -= cerrado
                delta_bn += cerrado * beneficio(lado, apertura, cotizacion)
                if origen == nodo:
                    inventario[i] += lots
                    pl_nuevo += lots * beneficio(lado, apertura, cotizacion)
            pl = sum((inventario[i] * beneficio(e[0], e[2], cotizacion)
                      for i, e in enumerate(entradas)), D(0))
            realizado += delta_bn
            eq = realizado + pl
            equities[nodo] = float(eq)
            for variables, esperado in ((ctx.PL, pl), (ctx.BN, delta_bn), (ctx.EQ, eq)):
                self.assertAlmostEqual(variables[nodo].solution_value(), float(esperado), delta=TOL)
            if nodo == 0:
                self.assertEqual((resultado.pl0, resultado.bn0, resultado.eq0),
                                 tuple(round(float(v), 2) for v in (pl, delta_bn, eq)))
            else:
                mag = resultado.magnitudes[nodo]
                self.assertEqual((mag.pl, mag.bn, mag.eq),
                                 tuple(round(float(v), 2) for v in (pl, delta_bn, eq)))
                if isinstance(ctx, FullModelContext) and nodo[1] == 'a':
                    eqc = float(eq - pl_nuevo)
                    self.assertAlmostEqual(ctx.EQC[nodo].solution_value(), eqc, delta=TOL)
                    self.assertAlmostEqual(mag.eq_close, eqc, delta=.005 + TOL)
                    self.assertEqual(mag.eq_close, round(ctx.EQC[nodo].solution_value(), 2))
                else:
                    self.assertIsNone(mag.eq_close)
        for pendiente in inventario:
            self.assertAlmostEqual(float(pendiente), 0, delta=LOT_TOL)

    # Los DTO deben describir exactamente las operaciones de su solución.
    def orden(item):
        i, e = item
        origen, lado = e[1], e[0]
        if origen == -1:
            return (2, i, 0)
        return (0, 0, lado == 'venta') if origen == 0 else (1, origen[0], lado == 'venta')

    esperadas = [e for _, e in sorted(enumerate(entradas), key=orden) if float(e[3]) > 1e-9]
    self.assertEqual(len(resultado.posiciones), len(esperadas))
    for pos, (lado, origen, apertura, lots, cierres) in zip(resultado.posiciones, esperadas):
        self.assertEqual(pos.tipo, lado)
        self.assertEqual(pos.precio_apertura, apertura)
        self.assertAlmostEqual(pos.lotes_apertura, float(lots), delta=LOT_TOL)
        self.assertEqual(pos.instante_apertura, origen[0] if isinstance(origen, tuple) else origen)
        self.assertEqual(pos.escenario_apertura, origen[1] if isinstance(origen, tuple) else None)
        por_nodo = {(c.instante, c.escenario): c for c in pos.cierres}
        esperados = {(0, None) if n == 0 else n: v for n, v in cierres.items() if v > 1e-9}
        self.assertEqual(set(por_nodo), set(esperados))
        for nodo, v in esperados.items():
            cierre = por_nodo[nodo]
            self.assertAlmostEqual(cierre.lotes, v, delta=LOT_TOL)
            p = problema.precio_inicial if nodo == (0, None) else (
                problema.precios_acierto[nodo[0] - 1] if nodo[1] == 'a'
                else problema.precios_fallo[nodo[0] - 1]
            )
            self.assertEqual(cierre.precio_cierre, p.bid if lado == 'compra' else p.ask)

    return equities
