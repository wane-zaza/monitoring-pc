"""Monitoring PC : fermer un programme gourmand pour rendre de la mémoire à Windows.

Fermeture « polie » seulement (comme la croix de sa fenêtre : il peut demander d'enregistrer) ; jamais de fermeture forcée, jamais un programme
de Windows ni d'un autre compte. On ne « vide » pas la mémoire des programmes : ils la rechargeraient aussitôt depuis le disque, en plus lent."""
from __future__ import annotations

import asyncio
import getpass
import os
import subprocess

import psutil

SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Windows et ce dont Monitoring PC a besoin : jamais proposés, même lancés sous le compte de l'utilisateur
PROTEGES = {n.lower() for n in ("explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "smss.exe", "wininit.exe", "svchost.exe", "sihost.exe",
            "taskhostw.exe", "ctfmon.exe", "fontdrvhost.exe", "runtimebroker.exe", "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
            "textinputhost.exe", "conhost.exe", "dllhost.exe", "registry", "memory compression", "system", "msmpeng.exe", "securityhealthsystray.exe",
            "python.exe", "pythonw.exe", "vmmem", "vmmemwsl", "wslservice.exe", "audiodg.exe", "lockapp.exe", "applicationframehost.exe", "widgets.exe")}


def _moi() -> str:
    return getpass.getuser().lower()


def proprietaire(nom_compte: str | None) -> bool:
    return bool(nom_compte) and nom_compte.lower().rsplit("\\", 1)[-1] == _moi()


def fermable(nom: str, tous_a_moi: bool) -> bool:
    return tous_a_moi and nom.lower() not in PROTEGES


def _cibles(nom: str) -> list[psutil.Process]:
    moi, res = {os.getpid(), *(p.pid for p in psutil.Process().parents())}, []
    for p in psutil.process_iter(["name", "username"]):
        if (p.info["name"] or "").lower() == nom.lower() and p.pid not in moi:
            if not proprietaire(p.info["username"]):
                raise ValueError(f"{nom} tourne aussi pour Windows ou un autre compte : ferme-le toi-même.")
            res.append(p)
    return res


async def fermer(nom: str) -> dict:
    """Demande à toutes les fenêtres de ce programme de se fermer. -> {"ok", "message", "gain_go"}."""
    if not isinstance(nom, str) or not nom or nom.lower() in PROTEGES:
        raise ValueError("Ce programme fait partie de Windows : il ne se ferme pas d'ici.")
    cibles = _cibles(nom)
    if not cibles:
        raise ValueError(f"{nom} ne tourne plus.")
    avant = psutil.virtual_memory().available
    args = ["taskkill"] + [x for p in cibles for x in ("/PID", str(p.pid))]
    p = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, creationflags=SANS_FENETRE)
    await asyncio.wait_for(p.wait(), timeout=20)
    for _ in range(10):                                  # laisse le temps de fermer (et d'enregistrer)
        await asyncio.sleep(1)
        if not any(c.is_running() for c in cibles):
            break
    reste = [c for c in cibles if c.is_running()]
    gain = max(0.0, (psutil.virtual_memory().available - avant) / 1024**3)
    if len(reste) == len(cibles):
        return {"ok": False, "gain_go": 0, "message": f"{nom} ne s'est pas fermé : il n'a pas de fenêtre, ou il attend une réponse (enregistrer ?). Ferme-le depuis son icône."}
    return {"ok": True, "gain_go": round(gain, 1), "message": f"{nom} fermé : {str(round(gain, 1)).replace('.', ',')} Go rendus à Windows." + (f" {len(reste)} morceau(x) tournent encore." if reste else "")}
