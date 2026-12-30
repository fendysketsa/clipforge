FROM node:24-bookworm-slim AS node-runtime
FROM denoland/deno:bin-2.5.5@sha256:12b891f1c027b011d844f8e6ad44aba552c925f366bc7c0597ee35a0ffb718bf AS deno-runtime

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LD_LIBRARY_PATH=/usr/local/lib/python3.12/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.12/site-packages/nvidia/cudnn/lib \
    IMAGEIO_FFMPEG_EXE=/usr/bin/ffmpeg \
    FFMPEG_BINARY=/usr/bin/ffmpeg \
    PYTHON_SUBPROCESS_FILE=/usr/local/lib/python3.12/subprocess.py \
    PYTHON_SUBPROCESS_BACKUP=/opt/python-stdlib-backup/subprocess.py

WORKDIR /app

COPY build_download.py /usr/local/bin/clipforge-build-download.py
COPY build_wheel_cache.py /usr/local/bin/clipforge-build-wheel-cache.py

COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node-runtime /usr/local/lib/node_modules /usr/local/lib/node_modules
COPY --from=deno-runtime /deno /usr/local/bin/deno
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && node --version \
    && npm --version \
    && deno --version

# The local Docker/BuildKit snapshot has previously contained a raw 0xA0 byte
# in subprocess.py. Repair that byte before pip (which imports subprocess), then
# keep the verified file as the runtime recovery source.
RUN stdlib_repaired="${PYTHON_SUBPROCESS_FILE}.repaired" \
    && LC_ALL=C tr '\240' ' ' < "$PYTHON_SUBPROCESS_FILE" > "$stdlib_repaired" \
    && mv "$stdlib_repaired" "$PYTHON_SUBPROCESS_FILE" \
    && python -m py_compile "$PYTHON_SUBPROCESS_FILE" \
    && python -c "import subprocess; print(f'Python subprocess runtime repaired: {subprocess.__file__}')" \
    && mkdir -p /opt/python-stdlib-backup \
    && cp "$PYTHON_SUBPROCESS_FILE" "$PYTHON_SUBPROCESS_BACKUP" \
    && chmod 0444 "$PYTHON_SUBPROCESS_BACKUP" \
    && python -m py_compile "$PYTHON_SUBPROCESS_BACKUP"

RUN apt-get -o Acquire::Retries=5 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 update \
    && apt-get -o Acquire::Retries=5 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 install -y --no-install-recommends \
      ca-certificates \
      curl \
      ffmpeg \
      libglib2.0-0 \
      libgl1 \
      libgomp1 \
      fontconfig \
      fonts-dejavu-core \
      fonts-dejavu \
      fonts-liberation \
      fonts-noto-core \
      espeak-ng \
      procps \
      dbus-bin \
      util-linux \
      unzip \
      xz-utils \
      libx11-6 \
      libxrender1 \
      libxi6 \
      libxxf86vm1 \
      libxfixes3 \
      libxkbcommon0 \
      libsm6 \
    && rm -rf /var/lib/apt/lists/*

# One production animation backend, pinned to an audited official archive.
# Installation is part of the standard image build, never a host activation step.
ARG BLENDER_VERSION=4.2.3
RUN python /usr/local/bin/clipforge-build-download.py \
      --sha256 3a64efd1982465395abab4259b4091d5c8c56054c7267e9633e4f702a71ea3f4 \
      "https://download.blender.org/release/Blender4.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz" /tmp/blender.tar.xz \
    && echo "3a64efd1982465395abab4259b4091d5c8c56054c7267e9633e4f702a71ea3f4  /tmp/blender.tar.xz" | sha256sum -c - \
    && mkdir -p /opt/blender \
    && tar -xJf /tmp/blender.tar.xz --strip-components=1 -C /opt/blender \
    && ln -s /opt/blender/blender /usr/local/bin/blender \
    && rm /tmp/blender.tar.xz \
    && blender --version

COPY requirements.txt requirements-gpu.txt ./
# Keep downloads outside image layers. Resume transiently interrupted wheels;
# never ignore a failed installation or skip the image's readiness checks.
RUN --mount=type=cache,id=clipforge-pip,target=/root/.cache/pip,sharing=locked \
    --mount=type=bind,from=dependency-cache,target=/build-download-cache,ro \
    unset PIP_NO_CACHE_DIR \
    && python /usr/local/bin/clipforge-build-wheel-cache.py /build-download-cache/.build-cache/wheels /tmp/verified-build-wheels \
    && python -m pip install --find-links=/tmp/verified-build-wheels --timeout 120 --retries 10 --upgrade pip==26.3 \
    && python -m pip install --find-links=/tmp/verified-build-wheels --timeout 120 --retries 10 --resume-retries 25 -r requirements-gpu.txt \
    && python -m pip check \
    && rm -rf /tmp/verified-build-wheels

# Free local neural tools are isolated from CTranslate2 and backend dependencies.
# Public checkpoints are cached on /app/data by normal first use, with no paid API.
COPY requirements-free-animation.txt /tmp/requirements-free-animation.txt
RUN --mount=type=cache,id=clipforge-pip,target=/root/.cache/pip,sharing=locked \
    --mount=type=bind,from=dependency-cache,target=/build-download-cache,ro \
    unset PIP_NO_CACHE_DIR \
    && python /usr/local/bin/clipforge-build-wheel-cache.py /build-download-cache/.build-cache/wheels /tmp/verified-build-wheels \
    && python -m venv /opt/free-animation \
    && /opt/free-animation/bin/pip install --find-links=/tmp/verified-build-wheels --timeout 120 --retries 10 --upgrade pip==26.3 \
    && torch_version=2.8.0 \
    && torch_package="torch==$torch_version" \
    && cached_torch="/tmp/verified-build-wheels/torch-${torch_version}+cu128-cp312-cp312-manylinux_2_28_x86_64.whl" \
    && if [ -f "$cached_torch" ]; then torch_package="$cached_torch"; fi \
    && /opt/free-animation/bin/pip install --index-url https://download.pytorch.org/whl/cu128 --find-links=/tmp/verified-build-wheels --timeout 120 --retries 10 --resume-retries 25 "$torch_package" torchvision==0.23.0 \
    && /opt/free-animation/bin/pip install --find-links=/tmp/verified-build-wheels --timeout 120 --retries 10 --resume-retries 25 -r /tmp/requirements-free-animation.txt \
    && /opt/free-animation/bin/pip check \
    && rm -rf /tmp/verified-build-wheels
ENV FREE_ANIMATION_PYTHON=/opt/free-animation/bin/python

RUN python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

RUN python -c "import cv2, sys; missing = [name for name in ('VideoCapture', 'CascadeClassifier', 'HOGDescriptor') if not hasattr(cv2, name)]; print(f'OpenCV install is incomplete, missing: {missing}' if missing else f'OpenCV {cv2.__version__} ready'); sys.exit(1 if missing else 0)"

# Hypit authors the semantic narration surface; Remotion owns visual assembly.
# Install from the audited lockfile without package lifecycle scripts. The
# renderer reuses Chromium installed by Playwright above.
COPY remotion/package.json remotion/package-lock.json ./remotion/
RUN npm ci --prefix /app/remotion --omit=dev --ignore-scripts && npm cache clean --force

# Motlab is installed with the image, never by a separate activation/setup script.
COPY motlab/package.json motlab/package-lock.json ./motlab/
RUN npm ci --prefix /app/motlab --omit=dev --ignore-scripts && npm cache clean --force

COPY cinematic/hyperframes/package.json cinematic/hyperframes/package-lock.json ./cinematic/hyperframes/
RUN npm ci --prefix /app/cinematic/hyperframes --omit=dev --ignore-scripts --no-audit --no-fund \
    && npm cache clean --force

COPY build_download.py ./
COPY cinematic/local_voice.py ./cinematic/
RUN --mount=type=cache,id=clipforge-cinematic-voice,target=/build-voice,sharing=locked \
    python -m cinematic.local_voice install /build-voice \
    && cp -a /build-voice /opt/clipforge-cinematic-voice

COPY . .

RUN cd /app/motlab \
    && node render.mjs --check \
    && node --check scene.mjs \
    && node --check facebook-scene.mjs \
    && node --check education-scene.mjs \
    && node --check story-scene.mjs \
    && node --check film-illustration.mjs \
    && node --check film-cartoon.mjs \
    && node --check film-stage.mjs

# HyperFrames doctor verifies /dev/shm; the runtime service sets shm_size 1gb,
# so give the build-only readiness probe a tmpfs as well.
RUN --mount=type=tmpfs,target=/dev/shm \
    chmod 0755 /app/docker-entrypoint.sh \
    && chmod 0755 /app/cinematic/hyperframes/chrome-local.sh \
    && mkdir -p outputs uploads data \
    && python /app/deployment_runtime.py build \
    && python -c "from facebook_film import verify_installation; print(verify_installation())" \
    && python -c "from free_animation import verify_installation; print(verify_installation())" \
    && python -c "from cinematic.audio import verify_local_voice; print(verify_local_voice())" \
    && python -c "from cinematic.local_voice import verify_installation; print(verify_installation())" \
    && python -c "from cinematic.local_capture import verify_installation; print(verify_installation()['renderReady'])" \
    && python -c "from cinematic.comic_render import verify_installation; print(verify_installation())" \
    && python -c "from cinematic.v6_preview import verify_installation; verify_installation()" \
    && python -c "from cinematic.production import verify_backend, verify_packaged_evidence; print(verify_backend()); evidence = verify_packaged_evidence(); print({'cinematic_mechanical_ready': evidence['passed'], 'cinematic_visual_accepted': evidence.get('visual_passed', False)})" \
    && python -c "from youtube_community_content import verify_artwork; verify_artwork(); print('Community illustrated artwork and typography verified')" \
    && python -c "import api; print('Backend import verified before container recreation')"

EXPOSE 8010

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["python", "-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8010"]
