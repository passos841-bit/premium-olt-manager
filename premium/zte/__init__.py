"""ZTE C300. Coleta somente leitura e simulação sem transporte."""
from .collector import collect
from .driver import DeviceError
from .plans import PROTECTED, TEMPLATES, simulate
from .simulator import fixture

__all__ = ("collect", "simulate", "fixture", "DeviceError", "PROTECTED", "TEMPLATES")
