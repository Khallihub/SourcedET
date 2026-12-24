FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /bin/uv
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 EMBED_MODEL_DIR=/models/e5-small
# The embedding model is baked in, so a restart never waits for a download.
ADD https://huggingface.co/Xenova/multilingual-e5-small/resolve/main/tokenizer.json /models/e5-small/tokenizer.json
ADD https://huggingface.co/Xenova/multilingual-e5-small/resolve/main/onnx/model_int8.onnx /models/e5-small/onnx/model_int8.onnx
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY app ./app
CMD ["sh", "-c", "uv run --no-sync uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
