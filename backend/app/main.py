"""FastAPI uygulamasi: tum yanitlar JSON, hatalar {"hata": "..."} bicimindedir."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import redis as redis_kitapligi
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.ayarlar import ayarlar
from app.routers import (
    bildirimler, goruntuler, hatlar, isler, kimlik, model_surumleri, rapor,
    saglik, sonuclar,
)

# Loglar stdout'a yazilir (gereksinim 8).
logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
gunluk = logging.getLogger("kkontrol")

uygulama = FastAPI(
    title="Uretim Hatti Gorsel Kalite Kontrol API",
    description=(
        "P15 · Uretim hattindaki parca goruntulerini derin ogrenme modeliyle "
        "'saglam' ya da 'hatali' olarak siniflandiran, partileri izleyen ve hata "
        "orani yukselince partiyi durduran kalite kontrol sistemi."
    ),
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

for yonlendirici in (
    saglik.yonlendirici,
    kimlik.yonlendirici,
    hatlar.yonlendirici,
    model_surumleri.yonlendirici,
    goruntuler.yonlendirici,
    sonuclar.yonlendirici,
    rapor.yonlendirici,
    bildirimler.yonlendirici,
    isler.yonlendirici,
):
    uygulama.include_router(yonlendirici)


# Swagger UI dosyalari imajin icinde tutulur (CDN'e bagimli degildir),
# boylece /api/docs internet erisimi olmayan bir sunucuda da acilir.
STATIK_DIZIN = Path(__file__).resolve().parent / "statik"
uygulama.mount("/api/statik", StaticFiles(directory=STATIK_DIZIN), name="statik")


@uygulama.get("/api/docs", include_in_schema=False)
def api_belgesi() -> object:
    return get_swagger_ui_html(
        openapi_url="/api/openapi.json",
        title="Kalite Kontrol API · OpenAPI",
        swagger_js_url="/api/statik/swagger-ui-bundle.js",
        swagger_css_url="/api/statik/swagger-ui.css",
    )


@uygulama.get("/", include_in_schema=False)
def kok() -> RedirectResponse:
    return RedirectResponse(url="/api/docs")


# --- Hata isleyiciler ------------------------------------------------------
@uygulama.exception_handler(StarletteHTTPException)
async def http_hatasi(request: Request, istisna: StarletteHTTPException) -> JSONResponse:
    aciklama = istisna.detail if isinstance(istisna.detail, str) else str(istisna.detail)
    return JSONResponse(
        status_code=istisna.status_code,
        content={"hata": aciklama},
        headers=getattr(istisna, "headers", None),
    )


@uygulama.exception_handler(RequestValidationError)
async def dogrulama_hatasi(request: Request, istisna: RequestValidationError) -> JSONResponse:
    """Bozuk JSON govdesi 400, gecersiz alan 422 doner."""
    hatalar = istisna.errors()
    bozuk_json = any(h.get("type") in {"json_invalid", "value_error.jsondecode"} for h in hatalar)
    ilk = hatalar[0] if hatalar else {}
    alan = ".".join(str(p) for p in ilk.get("loc", ())[1:]) or "govde"
    mesaj = ilk.get("msg", "gecersiz istek")
    if bozuk_json:
        return JSONResponse(status_code=400, content={"hata": f"Bozuk JSON govdesi: {mesaj}"})
    return JSONResponse(status_code=422, content={"hata": f"{alan}: {mesaj}"})


@uygulama.exception_handler(IntegrityError)
async def butunluk_hatasi(request: Request, istisna: IntegrityError) -> JSONResponse:
    gunluk.warning("butunluk hatasi: %s", istisna)
    return JSONResponse(status_code=409, content={"hata": "Kayit cakismasi"})


@uygulama.exception_handler(OperationalError)
async def veritabani_hatasi(request: Request, istisna: OperationalError) -> JSONResponse:
    gunluk.error("veritabanina ulasilamadi: %s", istisna)
    return JSONResponse(status_code=503, content={"hata": "Veritabanina ulasilamiyor"})


@uygulama.exception_handler(redis_kitapligi.RedisError)
async def redis_hatasi(request: Request, istisna: redis_kitapligi.RedisError) -> JSONResponse:
    """Redis kesintisinde hicbir uc nokta 500 vermez (D01)."""
    gunluk.error("redis'e ulasilamadi: %s", istisna)
    return JSONResponse(status_code=503, content={"hata": "Redis'e ulasilamiyor"})


@uygulama.exception_handler(Exception)
async def beklenmeyen_hata(request: Request, istisna: Exception) -> JSONResponse:
    gunluk.exception("beklenmeyen hata: %s", istisna)
    return JSONResponse(status_code=500, content={"hata": "Sunucu hatasi"})


@uygulama.on_event("startup")
def baslangic() -> None:
    a = ayarlar()
    gunluk.info(
        "uygulama basladi surum=%s vision_modu=%s karar_esigi=%s pencere=%s "
        "hata_orani_esigi=%s onbellek_sn=%s",
        a.SURUM, a.VISION_MODU, a.KARAR_ESIGI, a.PENCERE, a.HATA_ORANI_ESIGI, a.ONBELLEK_SN,
    )
