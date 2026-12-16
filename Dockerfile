# VCFScope for a laboratory server:
#   docker build -t vcfscope .
#   See README.md for the required role map, OIDC configuration and key mounts.
#   History, lab settings and cached gene positions are kept in /data.
# Configure OIDC, VCFSCOPE_ROLES and a separate encryption key before sharing. See REVIEW.md.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 VCFSCOPE_HOME=/data
WORKDIR /app
COPY constraints.txt pyproject.toml README.md LICENSE NOTICE Terms_of_use.txt ./
COPY vcfscope ./vcfscope
# Optional CA bundle for managed build networks. It never enters an image layer.
RUN --mount=type=secret,id=pip_ca \
    if [ -f /run/secrets/pip_ca ]; then export PIP_CERT=/run/secrets/pip_ca; fi && \
    python -m pip install -c constraints.txt . && python -m pip check
RUN chmod -R a+rX vcfscope && useradd --create-home --uid 1000 vcfscope && mkdir -p /data && chown vcfscope /data
USER vcfscope
VOLUME /data
EXPOSE 8502
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8502/_stcore/health')" || exit 1
CMD ["vcfscope", "app", "--no-browser", "--address", "0.0.0.0", "--port", "8502"]
