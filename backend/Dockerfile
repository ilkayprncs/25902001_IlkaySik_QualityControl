FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /uygulama

# Sinirli ag ortamlarinda kurulum icin istege bagli (varsayilan: bos).
ARG PIP_EK=""
ARG PIP_VEKIL=""

COPY requirements.txt .
RUN HTTPS_PROXY="${PIP_VEKIL}" pip install --no-cache-dir ${PIP_EK} -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app
COPY giris.sh /giris.sh
# Depo Windows'ta klonlanip satir sonlari CRLF'e cevrilmis olsa bile calissin.
RUN sed -i 's/\r$//' /giris.sh && chmod +x /giris.sh && mkdir -p /veri

ARG SURUM=bilinmiyor
ENV SURUM=${SURUM}

EXPOSE 8000
ENTRYPOINT ["/giris.sh"]
CMD ["web"]
