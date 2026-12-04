# beamanim with everything it needs: TeX Live, ffmpeg, poppler, cairo/pango.
#
#   docker build -t beamanim .
#   docker run --rm -it -v "$PWD":/talk -p 8765:8765 beamanim watch --host 0.0.0.0 --no-open
#   docker run --rm -v "$PWD":/talk beamanim build
#
# Add `--user "$(id -u):$(id -g)"` so files in build/ belong to you rather than root.
FROM python:3.12-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp

RUN apt-get update && apt-get install -y --no-install-recommends \
        texlive-latex-base texlive-latex-recommended texlive-latex-extra \
        texlive-fonts-recommended texlive-lang-english texlive-luatex texlive-xetex \
        dvisvgm ffmpeg poppler-utils \
        libcairo2-dev libpango1.0-dev pkg-config gcc \
    && rm -rf /var/lib/apt/lists/*

COPY . /tmp/beamanim-src
RUN pip install /tmp/beamanim-src && rm -rf /tmp/beamanim-src

WORKDIR /talk
EXPOSE 8765
ENTRYPOINT ["beamanim"]
CMD ["--help"]
