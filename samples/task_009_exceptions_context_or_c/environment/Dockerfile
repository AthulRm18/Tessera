FROM python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    build-essential \
    less \
    && rm -rf /var/lib/apt/lists/*

# Shallow fetch ONLY the pinned commit and remove remote so later upstream history is unavailable
RUN git init && \
    git remote add origin https://github.com/pallets/click && \
    git fetch --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 && \
    git checkout FETCH_HEAD && \
    git remote remove origin

# Exact pip versions pinned from Click uv.lock at cf19179 (+ flit_core build backend)
RUN pip install --no-cache-dir \
    flit_core==3.12.0 \
    iniconfig==2.3.0 \
    packaging==26.0 \
    pluggy==1.6.0 \
    pygments==2.20.0 \
    pytest==9.0.2 && \
    pip install --no-cache-dir --no-build-isolation --no-deps -e .
