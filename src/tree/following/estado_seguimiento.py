"""Estados posibles de una sesión de seguimiento de árbol."""

from enum import Enum


class EstadoSeguimiento(str, Enum):
    NO_INICIADO = "no_iniciado"
    INICIAL = "inicial"
    EN_CURSO = "en_curso"
    TERMINADO = "terminado"
    DESVIACION = "desviacion"
