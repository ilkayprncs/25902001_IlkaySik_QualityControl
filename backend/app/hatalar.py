"""Tek bicimli hata yanitlari: {"hata": "aciklama"}."""
from fastapi import HTTPException


def hata(durum_kodu: int, aciklama: str) -> HTTPException:
    return HTTPException(status_code=durum_kodu, detail=aciklama)
