# Hugging Face Space (Docker SDK). Secrets to set on the Space: DATABASE_URL, PHOIBLE_ADMIN_PASSWORD.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    NEON_WS_BRIDGE=1 \
    PORT=7860

# Hugging Face runs the container as uid 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH
WORKDIR /home/user/app

COPY --chown=user requirements-render.txt ./
RUN pip install --user -r requirements-render.txt

COPY --chown=user . .
RUN pip install --user --no-deps -e . && chmod +x docker/entrypoint.sh

EXPOSE 7860
CMD ["./docker/entrypoint.sh"]
