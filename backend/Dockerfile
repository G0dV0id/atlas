# Atlas backend — production image.
#
# We use python:3.12-slim rather than a full python:3.12 image to keep
# the final image smaller — the app doesn't need a full OS toolchain at
# runtime, only at build time (for compiling any C extensions that
# tree-sitter's Python packages may need).

FROM python:3.12-slim

WORKDIR /app

# System dependencies:
#   git      — GitPython shells out to the real `git` binary to clone
#              repos; it does not implement git itself, so this is a
#              hard runtime dependency, not just a build-time one.
#   build-essential — needed to build tree-sitter's C-extension wheels
#              on some platforms if a prebuilt wheel isn't available for
#              the target architecture. Kept in the final image (rather
#              than a multi-stage build stripping it out) because it's a
#              small size cost and avoids multi-stage complexity for a
#              solo/small-team deployment. Revisit with a multi-stage
#              build if image size becomes a real concern.
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Where cloned repos land during ingestion before being deleted post-parse
# (see app/pipeline.py's finally block). Created explicitly so the
# container doesn't need write access to create it at runtime under a
# restrictive filesystem policy.
RUN mkdir -p /tmp/atlas_clones

EXPOSE 8000

# --workers is left at uvicorn's default (1) deliberately: the
# BackgroundTasks-based ingestion/embedding pipelines (see api.py's
# module docstring) are in-process and per-worker. Running multiple
# workers would mean a background task and the request that triggered it
# could land on different worker processes, breaking the whole
# poll-for-status flow. Scale via a real task queue (Celery) before
# scaling via multiple uvicorn workers — see README "Known limitations".
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
