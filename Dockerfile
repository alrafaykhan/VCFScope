# VCFScope for a laboratory server:
#   docker build -t vcfscope .
#   docker run -d -p 8502:8502 -v vcfscope-data:/data --name vcfscope vcfscope
# then open http://SERVER:8502. History, lab settings and cached gene positions are kept in /data.
# VCFScope has no user accounts: put it behind your institution's login (e.g. a reverse proxy with authentication).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 VCFSCOPE_HOME=/data
WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE Terms_of_use.txt ./
COPY vcfscope ./vcfscope
COPY examples ./examples
RUN pip install .
RUN useradd --create-home --uid 1000 vcfscope && mkdir -p /data && chown vcfscope /data
USER vcfscope
VOLUME /data
EXPOSE 8502
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8502/_stcore/health')" || exit 1
CMD ["vcfscope", "app", "--no-browser", "--address", "0.0.0.0", "--port", "8502"]
