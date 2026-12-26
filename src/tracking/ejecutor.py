"""Único traductor de operaciones de un plan a Market para todas las policies."""

from dataclasses import replace
from decimal import Decimal
from math import isfinite

from mcpa.estado import OperacionEjecutada
from tracking.contracts import Action, Event, PositionBinding, PriceSnapshot, ProposedOperation
from tracking.precios import validar_precio


LOT_TOL = Decimal('1e-8')
DTO_TOL = .005001  # ResultadoSolver redondea PL/BN/EQ a dos decimales.


def cantidad(value):
    if isinstance(value, bool) or not isfinite(float(value)) or value < 0:
        raise ValueError('Volumen no finito o negativo.')
    valor = Decimal(str(value))
    rejilla = valor.quantize(Decimal('.01'))
    if abs(valor - rejilla) > LOT_TOL:
        raise ValueError('Volumen fuera de la rejilla efectiva .01.')
    return rejilla


def conciliar(actual, esperado, nombre, tolerancia=DTO_TOL):
    if not isfinite(float(actual)) or not isfinite(float(esperado)) or abs(actual - esperado) > tolerancia:
        raise ValueError(f'Reconciliación {nombre}: real={actual}, plan={esperado}.')


class EjecutorPlan:
    def __init__(self):
        self.ultimo_plan = None
        self._nodos_intentados = set()
        self._planes_invalidos = set()

    def invalidar(self, plan_id):
        """La evidencia histórica nunca vuelve a autorizar una ejecución."""
        self._planes_invalidos.add(plan_id)

    @staticmethod
    def validar_decision(decision, contexto, clasificar):
        if not isinstance(decision.accion, Action) or not isinstance(decision.motivo, str) or not decision.motivo.strip():
            raise ValueError('Acción o motivo inválido.')
        accion, plan = decision.accion, contexto.plan
        if accion == Action.START_PLAN:
            if plan is not None or contexto.ciclo is not None or decision.nuevo_ciclo is not True:
                raise ValueError('START_PLAN requiere inicio y nuevo_ciclo=True.')
        elif accion == Action.REOPTIMIZE:
            if plan is None or type(decision.nuevo_ciclo) is not bool:
                raise ValueError('REOPTIMIZE requiere plan y elección explícita de ciclo.')
        elif accion == Action.EXECUTE_NODE:
            if (not clasificar or plan is None or contexto.observacion.evento != Event.SUCCESS
                    or type(decision.nodo) is not int or decision.nodo != contexto.observacion.k):
                raise ValueError('EXECUTE_NODE requiere el nodo de acierto observado.')
            if decision.nuevo_ciclo is not None:
                raise ValueError('EXECUTE_NODE no puede iniciar un ciclo.')
        elif accion == Action.CLOSE_AND_RESTART:
            if contexto.ciclo is None or plan is None or decision.nuevo_ciclo is not True:
                raise ValueError('CLOSE_AND_RESTART requiere ciclo activo y nuevo_ciclo=True.')
        elif accion == Action.ERROR and decision.nuevo_ciclo is not None:
            raise ValueError('ERROR no puede iniciar un ciclo.')
        if accion != Action.EXECUTE_NODE and decision.nodo is not None:
            raise ValueError('Nodo incompatible con la acción.')
        if decision.umbral is not None and (
                contexto.ciclo is None or not isinstance(decision.umbral, Decimal)
                or not decision.umbral.is_finite() or decision.umbral < 0):
            raise ValueError('Umbral de evidencia inválido o sin ciclo de referencia.')

    @staticmethod
    def vincular(plan):
        if plan.problema is None or plan.resultado is None:
            raise ValueError('No existe una solución para vincular.')
        EjecutorPlan._validar_solucion(plan)
        previas = [(j, p) for j, p in enumerate(plan.resultado.posiciones) if p.instante_apertura == -1]
        entradas = plan.problema.posiciones_pasadas
        if len(previas) != len(plan.posiciones_previas) or len(entradas) != len(previas):
            raise ValueError('Cantidad de posiciones previas incompatible.')
        vinculos = []
        for (j, virtual), real, entrada in zip(previas, plan.posiciones_previas, entradas):
            if (virtual.tipo != real.tipo or virtual.precio_apertura != real.open
                    or virtual.escenario_apertura is not None
                    or cantidad(virtual.lotes_apertura) != real.lots_open
                    or entrada.ticket != real.ticket or entrada.open != real.open
                    or abs(Decimal(str(entrada.lots_max)) - real.lots_open) > LOT_TOL):
                raise ValueError(f'Correspondencia LP/ticket inválida: {real.ticket}.')
            vinculos.append(PositionBinding(j, real.ticket))
        if len({v.ticket for v in vinculos}) != len(vinculos):
            raise ValueError('Ticket previo duplicado.')
        return replace(plan, vista=replace(plan.vista, vinculos=tuple(vinculos)))

    @staticmethod
    def _validar_solucion(plan):
        problema, resultado, vista = plan.problema, plan.resultado, plan.vista
        if (PriceSnapshot.of(problema.precio_inicial) != plan.precio_inicial
                or tuple(PriceSnapshot.of(p) for p in problema.precios_acierto) != vista.aciertos
                or tuple(PriceSnapshot.of(p) for p in problema.precios_fallo) != vista.fallos
                or problema.trayectoria_acierto != plan.trayectoria_acierto
                or problema.trayectoria_fallo != plan.trayectoria_fallo):
            raise ValueError('Problema devuelto distinto de las entradas preparadas.')
        valores = [resultado.pl0, resultado.bn0, resultado.eq0, resultado.objetivo]
        for k in range(1, vista.horizonte + 1):
            for rama in ('a', 'f'):
                mag = resultado.magnitudes[k, rama]
                valores.extend((mag.pl, mag.bn, mag.eq))
        if any(not isfinite(float(v)) for v in valores):
            raise ValueError('Solución con magnitudes no finitas.')
        aperturas = set()

        def cotizacion(k, rama):
            if k == 0:
                return plan.precio_inicial
            return (vista.aciertos if rama == 'a' else vista.fallos)[k - 1]

        for p in resultado.posiciones:
            k, rama = p.instante_apertura, p.escenario_apertura
            if (type(k) is not int or not -1 <= k <= vista.horizonte
                    or p.tipo not in ('compra', 'venta')
                    or (rama is not None if k <= 0 else rama not in ('a', 'f'))):
                raise ValueError('Origen, lado o rama de apertura inválidos.')
            cantidad(p.lotes_apertura)
            if k >= 0:
                clave = (k, rama, p.tipo)
                if clave in aperturas:
                    raise ValueError('Apertura duplicada en la solución.')
                aperturas.add(clave)
                precio = cotizacion(k, rama)
                if p.precio_apertura != (precio.ask if p.tipo == 'compra' else precio.bid):
                    raise ValueError('Precio de apertura distinto del nodo previsto.')
            for c in p.cierres:
                j, s = c.instante, c.escenario
                if (type(j) is not int or not max(0, k + 1) <= j <= vista.horizonte
                        or (s is not None if j == 0 else s not in ('a', 'f'))
                        or (k > 0 and rama == 'f')):
                    raise ValueError('Cierre fuera de su historia/nodo legal.')
                cantidad(c.lotes)
                precio = cotizacion(j, s)
                if c.precio_cierre != (precio.bid if p.tipo == 'compra' else precio.ask):
                    raise ValueError('Precio de cierre distinto del nodo previsto.')

    @staticmethod
    def _inventario(plan, market):
        reales = {p.ticket: p for p in market.positions_open}
        activos = {v.ticket: v for v in plan.vista.vinculos if v.activa}
        if set(reales) != set(activos):
            raise ValueError('Inventario de tickets diferente al plan activo.')
        for vinculo in plan.vista.vinculos:
            p = plan.resultado.posiciones[vinculo.posicion]
            restante = cantidad(p.lotes_apertura) - sum(
                (cantidad(c.lotes) for c in p.cierres
                 if c.instante in plan.vista.nodos_ejecutados
                 and c.escenario == (None if c.instante == 0 else 'a')), Decimal(0))
            if vinculo.activa != (restante > 0):
                raise ValueError('Estado de vínculo incompatible con sus cierres.')
            if vinculo.activa:
                real = reales[vinculo.ticket]
                from market.buy import Buy
                tipo = 'compra' if isinstance(real, Buy) else 'venta'
                if (tipo != p.tipo or real.open != p.precio_apertura
                        or abs(real.lots_open - restante) > LOT_TOL):
                    raise ValueError(f'Desajuste crítico de volumen/ticket {vinculo.ticket}.')

    def preparar_nodo(self, plan, k, precio, market):
        validar_precio(precio)
        vista = plan.vista
        if (vista.estado != 'activo' or plan.resultado is None or type(k) is not int
                or k != vista.k + 1 or k in vista.nodos_ejecutados or not 0 <= k <= vista.horizonte):
            raise ValueError('Plan inválido, abandonado o nodo repetido/no consecutivo.')
        esperado = plan.problema.precio_inicial if k == 0 else vista.aciertos[k - 1].to_price()
        if (precio.bid, precio.ask) != (esperado.bid, esperado.ask):
            raise ValueError('Precio distinto del nodo ejecutable.')
        self._inventario(plan, market)
        rama = None if k == 0 else 'a'
        mapa = {v.posicion: v for v in vista.vinculos}
        reales = {p.ticket: p for p in market.positions_open}
        acciones, aperturas = [], set()
        for j, p in enumerate(plan.resultado.posiciones):
            cierres = [c for c in p.cierres if c.instante == k and c.escenario == rama]
            if p.instante_apertura == k and p.escenario_apertura == rama:
                lots = cantidad(p.lotes_apertura)
                if p.tipo not in ('compra', 'venta') or p.tipo in aperturas or cierres:
                    raise ValueError('Apertura duplicada, lado o cierre simultáneo inválido.')
                aperturas.add(p.tipo)
                apertura = precio.ask if p.tipo == 'compra' else precio.bid
                if p.precio_apertura != apertura or lots > Decimal('.10'):
                    raise ValueError('Precio o volumen de apertura inválido.')
                if lots > 0:
                    acciones.append(ProposedOperation('abrir', j, None, p.tipo, lots, apertura))
            if cierres:
                vinculo = mapa.get(j)
                if vinculo is None or not vinculo.activa:
                    raise ValueError('Cierre de posición no abierta o ticket ya cerrado.')
                real = reales[vinculo.ticket]
                total = sum((cantidad(c.lotes) for c in cierres), Decimal(0))
                if total > real.lots_open:
                    raise ValueError(f'Cierre excesivo de ticket {vinculo.ticket}.')
                for cierre in cierres:
                    lots = cantidad(cierre.lotes)
                    if cierre.precio_cierre != real.close_price(precio):
                        raise ValueError('Precio de cierre diferente al plan.')
                    if lots > 0:
                        acciones.append(ProposedOperation('cerrar', j, vinculo.ticket, p.tipo,
                                                         lots, cierre.precio_cierre))
        return tuple(acciones)

    def ejecutar_nodo(self, plan, k, precio, timestamp, market, evidencia):
        clave = (plan.vista.id, k)
        if plan.vista.id in self._planes_invalidos or clave in self._nodos_intentados:
            raise ValueError('Plan invalidado o nodo ya intentado; snapshot histórico no ejecutable.')
        self.ultimo_plan = plan
        self._nodos_intentados.add(clave)
        try:
            return self._ejecutar_nodo(plan, k, precio, timestamp, market, evidencia)
        except Exception:
            self.invalidar(plan.vista.id)
            raise

    def _ejecutar_nodo(self, plan, k, precio, timestamp, market, evidencia):
        propuestas = self.preparar_nodo(plan, k, precio, market)
        evidencia.propuestas.extend(propuestas)
        antes = market.magnitudes(precio)
        vinculos = list(plan.vista.vinculos)
        for operacion in propuestas:
            ticket = self._operar(operacion, precio, timestamp, market, evidencia)
            if operacion.accion == 'abrir':
                vinculos.append(PositionBinding(operacion.posicion, ticket))
            elif not any(p.ticket == ticket for p in market.positions_open):
                vinculos = [replace(v, activa=False) if v.ticket == ticket else v for v in vinculos]
            self.ultimo_plan = replace(plan, vista=replace(plan.vista, vinculos=tuple(vinculos)))
        despues = market.magnitudes(precio)
        r = plan.resultado
        pl, bn, eq = (r.pl0, r.bn0, r.eq0) if k == 0 else (
            r.pl(k, 'a'), r.bn(k, 'a'), r.eq(k, 'a'))
        conciliar(despues.pl, pl, 'PL')
        conciliar(despues.bn_acumulado - antes.bn_acumulado, bn, 'delta BN')
        conciliar(despues.eq, eq, 'EQ')
        nuevo = replace(plan, vista=replace(
            plan.vista, k=k, vinculos=tuple(vinculos),
            nodos_ejecutados=plan.vista.nodos_ejecutados + (k,)))
        self._inventario(nuevo, market)
        self.ultimo_plan = nuevo
        return nuevo

    @staticmethod
    def _operar(op, precio, timestamp, market, evidencia):
        if op.accion == 'abrir':
            abrir = market.open_buy if op.tipo == 'compra' else market.open_sell
            pos = abrir(precio, op.lotes, timestamp)
            ticket, valor = pos.ticket, pos.open
        else:
            ticket = op.ticket
            valor = market.close_position(ticket, precio, timestamp, op.lotes).close
        evidencia.operaciones.append(OperacionEjecutada(
            op.accion, ticket, op.tipo, op.lotes, valor, timestamp))
        return ticket

    def liquidar(self, precio, timestamp, market, evidencia):
        from market.buy import Buy
        validar_precio(precio)
        antes = market.magnitudes(precio)
        propuestas = tuple(ProposedOperation(
            'cerrar', None, p.ticket, 'compra' if isinstance(p, Buy) else 'venta',
            cantidad(p.lots_open), p.close_price(precio)) for p in market.positions_open)
        evidencia.propuestas.extend(propuestas)
        for op in propuestas:
            if op.lotes <= 0:
                raise ValueError('Posición inválida durante liquidación.')
        for op in propuestas:
            self._operar(op, precio, timestamp, market, evidencia)
        despues = market.magnitudes(precio)
        if market.positions_open or despues.pl != 0:
            raise ValueError('Liquidación incompleta.')
        conciliar(despues.bn_acumulado - antes.bn_acumulado, antes.pl, 'liquidación BN', 1e-6)
        conciliar(despues.eq, antes.eq, 'liquidación EQ', 1e-6)
