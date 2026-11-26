FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# 배포된 커밋을 /health 에서 보여주기 위해 빌드 시점에 받는다
ARG GIT_SHA=dev
ENV APP_VERSION=${GIT_SHA}

# fixed UID so an existing volume stays writable across image rebuilds
RUN useradd --uid 10001 --create-home appuser && mkdir -p /data && chown 10001:10001 /data
USER 10001
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

# --preload: create_app() (DB init, secret key) runs once before workers fork
CMD ["gunicorn", "--preload", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "120", "app.web:create_app()"]
