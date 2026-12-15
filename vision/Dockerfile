FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /uygulama

ARG PIP_EK=""
ARG PIP_VEKIL=""

COPY requirements.txt .
RUN HTTPS_PROXY="${PIP_VEKIL}" pip install --no-cache-dir ${PIP_EK} -r requirements.txt

COPY main.py .
COPY model_indir.sh /model_indir.sh
COPY giris.sh /giris.sh
RUN sed -i 's/\r$//' /model_indir.sh /giris.sh \
    && chmod +x /model_indir.sh /giris.sh \
    && mkdir -p /modeller

# Model dosyasi git deposuna commit EDILMEZ; imaj olusturulurken indirilir
# ya da /veri/modeller volume'unden okunur.
ARG MODEL_URL=""
RUN MODEL_URL="${MODEL_URL}" /model_indir.sh || echo "[model] indirilmedi; volume'den okunacak"

EXPOSE 9000
ENTRYPOINT ["/giris.sh"]
CMD ["uvicorn", "main:uygulama", "--host", "0.0.0.0", "--port", "9000", "--workers", "1"]
