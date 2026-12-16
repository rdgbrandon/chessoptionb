FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends stockfish \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Maia is large, so it is only part of the image if it is switched on.
ARG MAIA_ENABLED=false
ARG MAIA_MODEL=maia3-5m
RUN if [ "$MAIA_ENABLED" = "true" ]; then \
        pip install --no-cache-dir -r requirements-maia.txt \
        && pip install --no-cache-dir --no-deps -r requirements-maia-no-deps.txt; \
    fi

COPY app ./app
COPY data ./data
RUN if [ "$MAIA_ENABLED" = "true" ]; then python -m app.analysis.maia; fi

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
