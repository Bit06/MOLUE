# One small image for every device: depot, bus, receivers, schools, dashboard and planner.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# Packages come from PyPI. If a wheels/ folder exists (for example, made with pip download on a
# computer whose antivirus re-signs HTTPS), they are installed from it without going online.
RUN --mount=type=bind,source=.,target=/ctx \
    if ls /ctx/wheels/*.whl >/dev/null 2>&1; \
      then pip install --no-cache-dir --no-index --find-links /ctx/wheels "numpy>=2,<3" "cryptography>=44,<52"; \
      else pip install --no-cache-dir "numpy>=2,<3" "cryptography>=44,<52"; fi
COPY molue/ molue/
COPY data/road.json data/road.json
RUN useradd --create-home molue && mkdir /plan /data && chown molue /plan /data
USER molue
CMD ["python", "-m", "molue.net.node"]
