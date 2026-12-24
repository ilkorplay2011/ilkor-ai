FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SERVER_HOST=0.0.0.0 \
    ILKOR_PORT=8001 \
    OLLAMA_BASE_URL=http://host.docker.internal:11434

WORKDIR /app

# Сначала зависимости для кэширования слоёв Docker
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Явно копируем только исходный код приложения (без database.db, .env, .venv, бэкапов)
COPY app.py config.py /app/
COPY backend /app/backend
COPY static /app/static
COPY scripts /app/scripts

# Каталог для volume dataset/feedback.jsonl и непривилегированный пользователь
RUN mkdir -p /app/dataset \
    && useradd --create-home --shell /usr/sbin/nologin ilkor \
    && chown -R ilkor:ilkor /app

USER ilkor

EXPOSE 8001

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8001"]
