"""Recorrido causal nuevo, independiente del BackTest de referencia."""

class BackTestTracking:
    def __init__(self, serie, controlador, n_historico=10):
        if type(n_historico) is not int or n_historico < 1:
            raise ValueError('Histórico entero positivo requerido.')
        self._serie, self._controlador = serie, controlador
        self._n_historico = n_historico
        self._iniciado = False

    @property
    def registros(self):
        return self._controlador.registros

    def ejecutar(self):
        if self._iniciado or self._controlador.registros:
            raise RuntimeError('El backtest requiere una ejecución nueva e independiente.')
        self._iniciado = True
        velas = self._serie.velas()
        for i in range(self._n_historico, len(velas) - self._controlador.n_horizonte):
            self._controlador.ejecutar(
                instante=i, precio_actual=velas[i - 1].close,
                timestamp=velas[i].timestamp,
                historial=velas[i - self._n_historico:i],
            )
        return self.registros
