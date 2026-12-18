"""Núcleo numérico: velas -> range bars ancladas a la rejilla de múltiplos de R.

Reglas (acordadas en el diseño)
-------------------------------
* Precios en pips enteros (int64): comparaciones exactas, sin errores de float.
* Rejilla: los niveles son múltiplos de R. Una barra abre en un nivel L y
  cierra al TOCAR L+R (alcista) o L-R (bajista). open y close son siempre
  niveles de la rejilla y |close - open| == R.
* Recorrido intravela (política (a)):
      vela alcista (close >= open): prev_close -> O -> L -> H -> C
      vela bajista (close <  open): prev_close -> O -> H -> L -> C
  El tramo prev_close -> O une la vela con la anterior.
* Hora de apertura de cada barra: interpolación lineal sobre la longitud del
  recorrido de la vela:  t_vela + duración * distancia_recorrida / D.
* Volumen: se reparte en proporción a la distancia recorrida dentro de cada
  barra. El salto de precio de un gap no recibe volumen (no hubo negociación).
* Gap: si t[i] - t[i-1] > gap_threshold, la barra abierta que atraviesa el
  gap y las barras que nacen en el salto prev_close -> O se marcan gap=1.
* La primera barra anclada es incompleta (no se sabe cuándo abrió de verdad):
  se descarta y nunca se emite.
* La barra en curso no se emite: queda en el estado.

El estado vive en dos arrays (``si`` int64 y ``sf`` float64) para que el
proceso pueda continuar bloque a bloque (CSV por chunks hoy, tiempo real
mañana) con resultados idénticos a procesarlo todo de una vez.
"""
from __future__ import annotations

import numpy as np
from numba import njit

# Índices del estado entero ``si``
HAS_PREV = 0       # 1 si ya se ha procesado alguna vela
PREV_CLOSE = 1     # cierre (pips) de la última vela = precio actual
PREV_T = 2         # hora (ns) de la última vela
ANCHORED = 3       # 1 si el precio ya ha tocado algún nivel de la rejilla
LEVEL = 4          # nivel (pips) de apertura de la barra en curso
BAR_T = 5          # hora (ns) de apertura de la barra en curso
BAR_GAP = 6        # flag gap de la barra en curso
FIRST_PENDING = 7  # 1 mientras la barra en curso sea la primera (incompleta)
STATE_INT_SIZE = 8
# Índices del estado float ``sf``
BAR_VOL = 0
STATE_FLOAT_SIZE = 1


def new_state() -> tuple[np.ndarray, np.ndarray]:
    return np.zeros(STATE_INT_SIZE, np.int64), np.zeros(STATE_FLOAT_SIZE, np.float64)


@njit(cache=True, nogil=True)
def path_length(o, h, l, c, prev_close, has_prev):
    """Longitud total (pips) del recorrido de un bloque. Sirve para acotar el
    número máximo de barras: entre dos cierres el precio recorre al menos R."""
    total = 0
    prev = prev_close
    hp = has_prev
    for i in range(len(o)):
        start = prev if hp else o[i]
        total += abs(o[i] - start) + (h[i] - l[i])
        if c[i] >= o[i]:
            total += (o[i] - l[i]) + (h[i] - c[i])
        else:
            total += (h[i] - o[i]) + (c[i] - l[i])
        prev = c[i]
        hp = 1
    return total


@njit(cache=True, nogil=True)
def build_range_bars(t, o, h, l, c, v, R, dur_ns, gap_ns, si, sf,
                     out_t, out_open, out_close, out_vol, out_gap):
    """Procesa un bloque de velas. Escribe las barras COMPLETADAS en los
    arrays ``out_*`` (prerreservados) y devuelve cuántas ha escrito.
    Actualiza el estado ``si``/``sf`` in situ."""
    has_prev = si[HAS_PREV]
    prev_close = si[PREV_CLOSE]
    prev_t = si[PREV_T]
    anchored = si[ANCHORED]
    L = si[LEVEL]
    bar_t = si[BAR_T]
    bar_gap = si[BAR_GAP]
    first_pending = si[FIRST_PENDING]
    bar_vol = sf[BAR_VOL]

    n_out = 0
    pts = np.empty(5, np.int64)

    for i in range(len(t)):
        ti = t[i]
        oi = o[i]
        ci = c[i]
        is_gap = has_prev == 1 and (ti - prev_t) > gap_ns
        if is_gap and anchored == 1:
            bar_gap = 1  # la barra en curso atraviesa el gap

        start = prev_close if has_prev == 1 else oi
        pts[0] = start
        pts[1] = oi
        if ci >= oi:
            pts[2] = l[i]
            pts[3] = h[i]
        else:
            pts[2] = h[i]
            pts[3] = l[i]
        pts[4] = ci

        D = 0
        for s in range(4):
            D += abs(pts[s + 1] - pts[s])
        gap_len = abs(oi - start) if is_gap else 0
        d_trade = D - gap_len
        rate = v[i] / d_trade if d_trade > 0 else 0.0

        last_trade = 0  # distancia negociada al último cierre/anclaje en esta vela
        if anchored == 0 and start % R == 0:
            anchored = 1
            L = start
            bar_t = ti
            bar_vol = 0.0
            bar_gap = 0
            first_pending = 1

        cum = 0        # distancia total recorrida en la vela
        trade_cum = 0  # distancia negociada (excluye el salto del gap)
        for s in range(4):
            a = pts[s]
            b = pts[s + 1]
            if a == b:
                continue
            trade_seg = not (s == 0 and is_gap)
            seg_gap = 0 if trade_seg else 1
            up = b > a

            if anchored == 0:
                if up:
                    x = ((a + R - 1) // R) * R
                    hit = x <= b
                else:
                    x = (a // R) * R
                    hit = x >= b
                if hit:
                    dx = abs(x - a)
                    anchored = 1
                    L = x
                    bar_t = ti + (dur_ns * (cum + dx)) // D
                    bar_vol = 0.0
                    bar_gap = seg_gap
                    first_pending = 1
                    last_trade = trade_cum + (dx if trade_seg else 0)

            if anchored == 1:
                step = R if up else -R
                while (up and L + R <= b) or ((not up) and L - R >= b):
                    x = L + step
                    dx = abs(x - a)
                    tr = trade_cum + (dx if trade_seg else 0)
                    bar_vol += rate * (tr - last_trade)
                    last_trade = tr
                    if first_pending == 1:
                        first_pending = 0  # la primera barra es incompleta: se descarta
                    else:
                        out_t[n_out] = bar_t
                        out_open[n_out] = L
                        out_close[n_out] = x
                        out_vol[n_out] = bar_vol
                        out_gap[n_out] = bar_gap
                        n_out += 1
                    L = x
                    bar_t = ti + (dur_ns * (cum + dx)) // D
                    bar_vol = 0.0
                    bar_gap = seg_gap

            seg_len = abs(b - a)
            cum += seg_len
            if trade_seg:
                trade_cum += seg_len

        if anchored == 1:
            if d_trade > 0:
                bar_vol += rate * (d_trade - last_trade)
            else:
                bar_vol += v[i]

        prev_close = ci
        prev_t = ti
        has_prev = 1

    si[HAS_PREV] = has_prev
    si[PREV_CLOSE] = prev_close
    si[PREV_T] = prev_t
    si[ANCHORED] = anchored
    si[LEVEL] = L
    si[BAR_T] = bar_t
    si[BAR_GAP] = bar_gap
    si[FIRST_PENDING] = first_pending
    sf[BAR_VOL] = bar_vol
    return n_out
