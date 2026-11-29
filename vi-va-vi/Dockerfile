# Vị và Ví: ảnh chạy thật (gunicorn + whitenoise). Dựng: docker build -t vivavi .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt requirements-prod.txt ./
RUN pip install -r requirements-prod.txt

COPY . .
# Tệp .sh có thể mang dấu xuống dòng kiểu Windows nếu mã nguồn lấy từ máy Windows.
RUN sed -i 's/\r$//' deploy/*.sh && chmod +x deploy/*.sh \
    && DJANGO_DEBUG=0 DJANGO_SECRET_KEY=chi-dung-luc-dung-anh python manage.py collectstatic --noinput \
    && useradd --create-home --uid 1000 app \
    && mkdir -p /data && chown -R app:app /data /app

USER app
ENV DJANGO_DEBUG=0 \
    DJANGO_BEHIND_PROXY=1 \
    DJANGO_DB_PATH=/data/db.sqlite3
VOLUME ["/data"]
EXPOSE 8000

# Cần DJANGO_ALLOWED_HOSTS có 127.0.0.1 (docker-compose.yml đã đặt sẵn).
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz/', timeout=4)" || exit 1

ENTRYPOINT ["sh", "deploy/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "-c", "gunicorn.conf.py"]
