FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_SPACE=1 \
    PORT=7860 \
    HOME=/home/user \
    PATH="/opt/llama:/home/user/.local/bin:${PATH}" \
    LD_LIBRARY_PATH="/opt/llama"

# System libs for llama-server (libgomp) + scientific packages
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl ca-certificates tar libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install official Linux x64 llama.cpp CPU server (dynamic dispatch, zero AVX-512 crash)
RUN mkdir -p /opt/llama && \
    curl -sSL "https://github.com/ggml-org/llama.cpp/releases/download/b12864/llama-b12864-bin-ubuntu-x64.tar.gz" -o /tmp/llama.tar.gz && \
    tar -xzf /tmp/llama.tar.gz -C /tmp && \
    find /tmp -maxdepth 4 \( -name "llama-server" -o -name "*.so*" \) -exec cp -a {} /opt/llama/ \; && \
    chmod +x /opt/llama/llama-server && \
    test -x /opt/llama/llama-server && \
    rm -rf /tmp/llama.tar.gz /tmp/llama-* /tmp/build

# Create Hugging Face Spaces non-root user (UID 1000)
RUN useradd -m -u 1000 user
WORKDIR /home/user/app

# Install lean Python runtime dependencies first for optimal Docker layer caching
COPY --chown=user:user requirements-hf.txt ./
RUN pip install --no-cache-dir -r requirements-hf.txt

# Copy ATLAS codebase, precomputed ML results & SQLite seed database
COPY --chown=user:user . .

# Fix line endings and permissions on startup script
RUN sed -i 's/\r$//' scripts/hf_entrypoint.sh && \
    chmod +x scripts/hf_entrypoint.sh && \
    mkdir -p data/raw data/processed models/gguf staticfiles logs && \
    chown -R user:user /home/user/app

USER user

# Collect static assets (WhiteNoise serves all CSS, JS, 3D textures, and product photos)
RUN python manage.py collectstatic --noinput

EXPOSE 7860

CMD ["bash", "scripts/hf_entrypoint.sh"]
