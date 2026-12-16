"""ZTE C300. Terminal somente leitura; escrita apenas contra o simulador (writer.py)."""
from .collector import collect
from .driver import DeviceError, TransportError, session
from .plans import PROTECTED, TEMPLATES, simulate
from .simulator import fixture

__all__ = ("collect", "simulate", "fixture", "DeviceError", "TransportError", "PROTECTED", "TEMPLATES",
           "session")
