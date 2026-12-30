# One image for the API, the worker and the UI; docker-compose.yml picks the command.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core libcairo2 \
 && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 vinyl
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[app]"

ENV VINYLVERSE_DATA=/data \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    NUMBA_CACHE_DIR=/tmp/numba
RUN mkdir -p /data && chown vinyl:vinyl /data
USER vinyl
VOLUME /data

EXPOSE 8000 8501
CMD ["vinylverse", "serve", "--host", "0.0.0.0"]
