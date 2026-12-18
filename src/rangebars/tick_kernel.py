"""Núcleo numérico: ticks -> range bars ancladas a la rejilla de múltiplos de R.

Mismas reglas de rejilla que con velas (abre en L, cierra al tocar L±R), pero
sin suposiciones intravela: el recorrido del precio es la secuencia real de ticks.

Reglas específicas de ticks
---------------------------
* Precio: bid, ask o mid. El mid se maneja en "medios pips" (bid+ask) con R
  doble, así todo sigue siendo entero y exacto.
* Un nivel se toca cuando un tick llega a él o lo sobrepasa.
* Si un tick salta varios niveles (mercado rápido o gap), el ÚLTIMO nivel
  cruzado abre con la hora exacta del tick; los intermedios se interpolan
  linealmente entre el tick anterior y el actual y se marcan synthetic=1
  (no hubo ningún tick en ese nivel). En un gap la interpolación se limita al
  último segundo antes del tick, para no repartir barras por el fin de semana.
* Un tick pertenece a la barra en la que queda el precio tras el tick. Las
  barras sintéticas tienen 0 ticks; su spread es el del tick que las creó.
* volume = número de ticks de la barra. Con price_only=1 (por defecto) solo
  cuentan los ticks en los que cambia el precio usado (bid/ask/mid); con 0,
  todos (tick volume de MetaTrader). El spread se promedia sobre todos.
* Gap: t[i] - t[i-1] > gap_threshold -> la barra en curso y las nacidas en el
  salto se marcan gap=1.
* La primera barra anclada (incompleta) se descarta; la barra en curso queda
  en el estado.

Medidas intrabarra (FEATURES), calculadas con los ticks de cada barra
--------------------------------------------------------------------
Ticks de la barra: desde el tick que la abre hasta el anterior al tick que la
cierra. El recorrido va del nivel de apertura L al nivel de cierre C = L±R.
Nivel medio M = (L + C) / 2. Barras synthetic -> NaN.

  tick_imbalance       (subidas - bajadas) / (subidas + bajadas) de los movimientos
                       entre ticks, incluido el movimiento hasta el tick de cierre.
  path_efficiency      R / recorrido, con recorrido = |p_apertura - L| + sum|dp| + |C - p_último|
                       (en (0, 1]; 1 = el precio fue directo).
  max_adverse_r        máximo retroceso contra la dirección final, medido desde L, en R.
  n_mid_crossings      cambios de lado respecto a M (siempre impar: al menos 1).
  last_half_time_frac  (t_cierre - última vez que el precio alcanzó M hacia el cierre) / duración.
  tick_rate_end_ratio  ticks/s en el último 20 % de la duración / ticks/s de la barra
                       (ticks contados igual que volume, ver n_price_ticks).
  max_pause_s          mayor intervalo entre ticks contados consecutivos (incluido el
                       intervalo hasta el cierre), en segundos.
  time_upper_half_frac fracción del tiempo con el precio >= M (por encima del nivel medio).
  spread_close         spread (ask - bid) del tick de cierre, en pips.
  spread_change        spread_close - spread medio de la barra, en pips.
"""
from __future__ import annotations

import numpy as np
from numba import njit

# estado entero
HAS_PREV, PREV_P, PREV_T, ANCHORED, LEVEL, BAR_T, BAR_GAP, FIRST_PENDING, \
    BAR_SYNTH, BAR_N, BAR_SPREAD_SUM, BAR_SPREAD_MAX, BAR_V = range(13)
# acumuladores intrabarra (a partir de FEAT0 en el mismo array de estado)
F_UP, F_DOWN, F_PATH, F_MAXP, F_MINP, F_SIDEU, F_SIDED, F_CROSSU, F_CROSSD, \
    F_LASTU, F_LASTD, F_TU, F_TD, F_LT, F_LP = range(15)
FEAT0 = 13
STATE_SIZE = FEAT0 + 15

FEATURES = ("tick_imbalance", "path_efficiency", "max_adverse_r", "n_mid_crossings",
            "last_half_time_frac", "tick_rate_end_ratio", "max_pause_s",
            "time_upper_half_frac", "spread_close", "spread_change")
N_FEAT = len(FEATURES)

GAP_INTERP_NS = 1_000_000_000  # en un gap, interpolar como mucho en el último segundo

def new_state() -> np.ndarray:
    return np.zeros(STATE_SIZE, np.int64)


@njit(cache=True, nogil=True)
def max_bars(p, prev_p, has_prev, R):
    """Cota superior de barras del bloque: distancia recorrida // R + 2."""
    total = 0
    prev = prev_p if has_prev else (p[0] if len(p) else 0)
    for i in range(len(p)):
        total += abs(p[i] - prev)
        prev = p[i]
    return total // R + 2


@njit(cache=True, nogil=True)
def _cross_time(prev_t, t, is_gap, a, b, x):
    """Hora a la que el precio cruza x entre el tick (prev_t, a) y (t, b)."""
    t0 = prev_t
    if is_gap and t - t0 > GAP_INTERP_NS:
        t0 = t - GAP_INTERP_NS
    return t0 + ((t - t0) * abs(x - a)) // abs(b - a)


@njit(cache=True, nogil=True)
def _open_bar(f, L, t_open):
    f[F_UP] = 0
    f[F_DOWN] = 0
    f[F_PATH] = 0
    f[F_MAXP] = L
    f[F_MINP] = L
    f[F_SIDEU] = 0   # en L el precio está por debajo del medio superior L+R/2
    f[F_SIDED] = 1   # y por encima del medio inferior L-R/2
    f[F_CROSSU] = 0
    f[F_CROSSD] = 0
    f[F_LASTU] = t_open
    f[F_LASTD] = t_open
    f[F_TU] = 0
    f[F_TD] = 0
    f[F_LT] = t_open
    f[F_LP] = L


@njit(cache=True, nogil=True)
def _advance(f, L, R, p, t):
    """Lleva la posición de la barra al precio p en el instante t. Se siguen
    los dos niveles medios posibles (L+R/2 y L-R/2): la dirección final no se
    conoce hasta el cierre. Comparaciones en doble unidad (exactas con R impar)."""
    up2 = 2 * L + R
    dn2 = 2 * L - R
    dt = t - f[F_LT]
    if 2 * f[F_LP] >= up2:
        f[F_TU] += dt
    if 2 * f[F_LP] > dn2:
        f[F_TD] += dt
    if p > f[F_MAXP]:
        f[F_MAXP] = p
    if p < f[F_MINP]:
        f[F_MINP] = p
    a_u = 1 if 2 * p >= up2 else 0
    if a_u != f[F_SIDEU]:
        f[F_CROSSU] += 1
        f[F_SIDEU] = a_u
        if a_u == 1:
            f[F_LASTU] = t
    a_d = 1 if 2 * p > dn2 else 0
    if a_d != f[F_SIDED]:
        f[F_CROSSD] += 1
        f[F_SIDED] = a_d
        if a_d == 0:
            f[F_LASTD] = t
    f[F_LT] = t
    f[F_LP] = p


@njit(cache=True, nogil=True)
def _close_features(f, L, R, x, tc, t_open, buf, n_cnt, s_close, s_sum, n_all, out, k):
    """Escribe las FEATURES de la barra que cierra en x a la hora tc."""
    dur = tc - t_open
    up_dir = x > L
    moves = f[F_UP] + f[F_DOWN]
    out[k, 0] = (f[F_UP] - f[F_DOWN]) / moves if moves > 0 else np.nan
    out[k, 1] = R / f[F_PATH] if f[F_PATH] > 0 else np.nan
    out[k, 2] = ((L - f[F_MINP]) if up_dir else (f[F_MAXP] - L)) / R
    out[k, 3] = f[F_CROSSU] if up_dir else f[F_CROSSD]
    last_mid = f[F_LASTU] if up_dir else f[F_LASTD]
    t_upper = f[F_TU] if up_dir else f[F_TD]
    if dur > 0:
        out[k, 4] = (tc - last_mid) / dur
        out[k, 7] = t_upper / dur
    else:
        out[k, 4] = np.nan
        out[k, 7] = np.nan
    if n_cnt > 0 and dur > 0:
        thr = tc - dur // 5
        n_end = n_cnt - np.searchsorted(buf[:n_cnt], thr)
        out[k, 5] = n_end / (0.2 * n_cnt)
    else:
        out[k, 5] = np.nan
    if n_cnt > 0:
        mp = tc - buf[n_cnt - 1]
        for j in range(1, n_cnt):
            d = buf[j] - buf[j - 1]
            if d > mp:
                mp = d
        out[k, 6] = mp / 1e9
    else:
        out[k, 6] = np.nan
    out[k, 8] = s_close
    out[k, 9] = s_close - s_sum / n_all if n_all > 0 else np.nan


@njit(cache=True, nogil=True)
def build_tick_range_bars(t, p, spread, R, gap_ns, price_only, st,
                          out_t, out_open, out_close, out_n, out_vol, out_gap, out_synth,
                          out_spread_sum, out_spread_max, out_feat, buf):
    """Procesa un bloque de ticks. ``p`` precio de trabajo, ``spread`` en pips.
    Escribe barras COMPLETADAS en out_* y devuelve cuántas. Estado en ``st``."""
    has_prev = st[HAS_PREV]
    prev_p = st[PREV_P]
    prev_t = st[PREV_T]
    anchored = st[ANCHORED]
    L = st[LEVEL]
    bar_t = st[BAR_T]
    bar_gap = st[BAR_GAP]
    first_pending = st[FIRST_PENDING]
    bar_synth = st[BAR_SYNTH]
    bar_n = st[BAR_N]
    bar_v = st[BAR_V]
    s_sum = st[BAR_SPREAD_SUM]
    s_max = st[BAR_SPREAD_MAX]
    f = st[FEAT0:]  # vista: se actualiza in situ

    n_out = 0
    for i in range(len(t)):
        ti = t[i]
        pi = p[i]
        si = spread[i]
        opened_now = False
        is_gap = has_prev == 1 and ti - prev_t > gap_ns
        if is_gap and anchored == 1:
            bar_gap = 1

        if anchored == 0:
            hit = False
            x = np.int64(0)
            if has_prev == 0:
                if pi % R == 0:
                    hit = True
                    x = pi
            elif pi > prev_p:
                x = ((prev_p + R - 1) // R) * R  # primer nivel por encima
                hit = x <= pi
            elif pi < prev_p:
                x = (prev_p // R) * R            # primer nivel por debajo
                hit = x >= pi
            if hit:
                anchored = 1
                L = x
                last = has_prev == 0 or (pi > prev_p and x + R > pi) \
                    or (pi < prev_p and x - R < pi)
                bar_t = ti if last else _cross_time(prev_t, ti, is_gap, prev_p, pi, x)
                bar_gap = 1 if is_gap else 0
                bar_synth = 0 if last else 1
                first_pending = 1
                bar_n = 0
                bar_v = 0
                s_sum = 0
                s_max = 0
                _open_bar(f, L, bar_t)
                opened_now = True

        if anchored == 1 and has_prev == 1:
            up = pi > prev_p
            while (up and L + R <= pi) or ((not up) and L - R >= pi):
                x = L + R if up else L - R
                last = (up and x + R > pi) or ((not up) and x - R < pi)
                tc = ti if last else _cross_time(prev_t, ti, is_gap, prev_p, pi, x)
                if first_pending == 1:
                    first_pending = 0
                else:
                    out_t[n_out] = bar_t
                    out_open[n_out] = L
                    out_close[n_out] = x
                    out_n[n_out] = bar_n
                    out_vol[n_out] = bar_v
                    out_gap[n_out] = bar_gap
                    out_synth[n_out] = bar_synth
                    out_spread_sum[n_out] = s_sum if bar_n > 0 else si
                    out_spread_max[n_out] = s_max if bar_n > 0 else si
                    if bar_synth == 1:
                        for q in range(N_FEAT):
                            out_feat[n_out, q] = np.nan
                    else:
                        # movimiento de cierre: del último tick de la barra hasta el nivel x
                        if up:
                            f[F_UP] += 1
                        else:
                            f[F_DOWN] += 1
                        f[F_PATH] += abs(x - prev_p)
                        _advance(f, L, R, x, tc)
                        _close_features(f, L, R, x, tc, bar_t, buf, bar_v, si, s_sum, bar_n,
                                        out_feat, n_out)
                    n_out += 1
                L = x
                bar_t = tc
                bar_gap = 1 if is_gap else 0
                bar_synth = 0 if last else 1
                bar_n = 0
                bar_v = 0
                s_sum = 0
                s_max = 0
                _open_bar(f, L, bar_t)
                opened_now = True

        if anchored == 1:
            if opened_now:
                f[F_PATH] = abs(pi - L)  # sobrepaso del tick de apertura
            elif pi != prev_p:
                if pi > prev_p:
                    f[F_UP] += 1
                else:
                    f[F_DOWN] += 1
                f[F_PATH] += abs(pi - prev_p)
            _advance(f, L, R, pi, ti)
            bar_n += 1
            if price_only == 0 or has_prev == 0 or pi != prev_p:
                buf[bar_v] = ti
                bar_v += 1
            s_sum += si
            if si > s_max:
                s_max = si

        prev_p = pi
        prev_t = ti
        has_prev = 1

    st[HAS_PREV] = has_prev
    st[PREV_P] = prev_p
    st[PREV_T] = prev_t
    st[ANCHORED] = anchored
    st[LEVEL] = L
    st[BAR_T] = bar_t
    st[BAR_GAP] = bar_gap
    st[FIRST_PENDING] = first_pending
    st[BAR_SYNTH] = bar_synth
    st[BAR_N] = bar_n
    st[BAR_V] = bar_v
    st[BAR_SPREAD_SUM] = s_sum
    st[BAR_SPREAD_MAX] = s_max
    return n_out
