"""ZTE C300. Coleta somente leitura e simulação sem transporte."""
from .collector import collect
from .driver import DeviceError, TransportError
from .plans import PROTECTED, TEMPLATES, simulate
from .simulator import fixture

__all__ = ("collect", "simulate", "fixture", "DeviceError", "TransportError", "PROTECTED", "TEMPLATES")
