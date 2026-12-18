"""Comparación de cotizaciones Forex mediante bid y ask de Decimal."""

from decimal import Decimal

from common.price import Price


class ComparadorPrecios:
    """Dos precios coinciden cuando bid y ask difieren como máximo en tolerancia.

    Por defecto la tolerancia es cero: coincidencia exacta de la cotización.
    La tolerancia se expresa en unidades de precio, no en pips.
    No elige el precio más próximo: esa decisión pertenece al seguidor.
    """

    def __init__(self, tolerancia: Decimal = Decimal("0")) -> None:
        if not isinstance(tolerancia, Decimal):
            raise TypeError("La tolerancia debe ser Decimal.")
        if not tolerancia.is_finite() or tolerancia < 0:
            raise ValueError("La tolerancia debe ser finita y >= 0.")
        self._tolerancia = tolerancia

    @property
    def tolerancia(self) -> Decimal:
        return self._tolerancia

    def coinciden(self, esperado: Price, observado: Price) -> bool:
        if not isinstance(esperado, Price) or not isinstance(observado, Price):
            raise TypeError("Se esperan dos objetos common.price.Price.")
        for valor in (esperado.bid, esperado.ask, observado.bid, observado.ask):
            if not isinstance(valor, Decimal) or not valor.is_finite():
                raise ValueError("Bid y ask deben ser Decimal finitos.")
        return (abs(esperado.bid - observado.bid) <= self._tolerancia
                and abs(esperado.ask - observado.ask) <= self._tolerancia)
