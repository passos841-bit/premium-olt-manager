"""ZTE C300. Terminal somente leitura; escrita apenas contra o simulador (writer.py)."""
from .collector import collect
from .driver import DeviceError, Preempted, TransportError, session
from .plans import TEMPLATES, simulate
from .simulator import fixture

__all__ = ("collect", "simulate", "fixture", "DeviceError", "Preempted", "TransportError", "TEMPLATES",
           "session")
