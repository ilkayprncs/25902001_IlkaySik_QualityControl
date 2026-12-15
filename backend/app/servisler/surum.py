"""Calisan surumun belirlenmesi.

Oncelik sirasi:
1. SURUM ortam degiskeni (CD dagitiminda commit SHA ile doldurulur).
2. Depodan okunan commit SHA: compose, depo kokundeki .git dizinini
   konteynere salt okunur baglar. Boylece temiz bir klonda, hicbir ek adim
   gerekmeden /saglik yaniti gercek commit SHA'sini gosterir (Yonerge O02).
3. Hicbiri yoksa "bilinmiyor".

git komutu kullanilmaz; .git dizini dogrudan okunur, boylece imaja git
kurmak gerekmez.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

ORTAM_DISI = {"", "yerel", "bilinmiyor"}


def _git_dizininden_sha(kok: Path) -> str | None:
    try:
        bas = (kok / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None

    if not bas.startswith("ref:"):
        return bas[:7] if len(bas) >= 7 else None

    referans = bas.split(" ", 1)[1].strip()

    dogrudan = kok / referans
    try:
        return dogrudan.read_text(encoding="utf-8").strip()[:7]
    except OSError:
        pass

    # Dal paketlenmis olabilir (git gc sonrasi): packed-refs dosyasina bak.
    try:
        for satir in (kok / "packed-refs").read_text(encoding="utf-8").splitlines():
            if satir.startswith("#") or not satir.strip():
                continue
            parcalar = satir.split(" ", 1)
            if len(parcalar) == 2 and parcalar[1].strip() == referans:
                return parcalar[0].strip()[:7]
    except OSError:
        pass
    return None


@lru_cache(maxsize=1)
def surum() -> str:
    ortam = os.getenv("SURUM", "").strip()
    if ortam.lower() not in ORTAM_DISI:
        return ortam

    kok = Path(os.getenv("DEPO_GIT_DIZINI", "/depo-git"))
    sha = _git_dizininden_sha(kok)
    if sha:
        return sha

    return ortam or "bilinmiyor"
