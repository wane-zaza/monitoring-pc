"""Carte graphique NVIDIA lue directement par le pilote (nvml.dll), sans lancer nvidia-smi à chaque mesure : ~1 ms au lieu de ~60 ms.
Si la bibliothèque manque ou refuse, lire() rend None et Monitoring PC revient à nvidia-smi."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path

_NVML: dict = {"dll": None, "poignee": None, "essaye": False}


class _Memoire(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("libre", ctypes.c_ulonglong), ("utilisee", ctypes.c_ulonglong)]


class _Charge(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memoire", ctypes.c_uint)]


def _ouvrir():
    if _NVML["essaye"]:
        return _NVML["dll"]
    _NVML["essaye"] = True
    for chemin in (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvml.dll", Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA Corporation" / "NVSMI" / "nvml.dll"):
        try:
            dll = ctypes.CDLL(str(chemin))
            if dll.nvmlInit_v2() != 0:
                continue
            h = ctypes.c_void_p()
            if dll.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(h)) != 0:
                continue
            _NVML.update(dll=dll, poignee=h)
            return dll
        except (OSError, AttributeError):
            continue
    return None


def lire() -> dict | None:
    """Mêmes champs que la lecture par nvidia-smi ; None si NVML est indisponible. Une valeur que la carte ne donne pas reste None."""
    dll = _ouvrir()
    if not dll:
        return None
    h = _NVML["poignee"]

    def entier(fonction, *avant) -> int | None:
        v = ctypes.c_uint()
        return v.value if getattr(dll, fonction)(h, *avant, ctypes.byref(v)) == 0 else None

    nom, pilote, mem, charge = ctypes.create_string_buffer(96), ctypes.create_string_buffer(80), _Memoire(), _Charge()
    if dll.nvmlDeviceGetName(h, nom, 96) != 0 or dll.nvmlDeviceGetMemoryInfo(h, ctypes.byref(mem)) != 0 or dll.nvmlDeviceGetUtilizationRates(h, ctypes.byref(charge)) != 0:
        return None
    dll.nvmlSystemGetDriverVersion(pilote, 80)
    watts = entier("nvmlDeviceGetPowerUsage")
    return {"nom": nom.value.decode(errors="replace"), "charge_pct": float(charge.gpu), "temp_c": entier("nvmlDeviceGetTemperature", ctypes.c_uint(0)),
            "vram_go": round(mem.utilisee / 1024**3, 1), "vram_totale_go": round(mem.total / 1024**3, 1), "watts": round(watts / 1000, 1) if watts is not None else None,
            "ventilo_pct": entier("nvmlDeviceGetFanSpeed"), "mhz": entier("nvmlDeviceGetClockInfo", ctypes.c_uint(0)), "pilote": pilote.value.decode(errors="replace")}
