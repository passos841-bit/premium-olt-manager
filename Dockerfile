FROM python:3.13.18-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /opt/premium
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client openssl postgresql-client-17 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 premium && useradd -r --uid 10001 --gid premium --home-dir /nonexistent --shell /usr/sbin/nologin premium
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && pip check
COPY premium ./premium
COPY frontend ./frontend
COPY templates.json .
USER 10001:10001
CMD ["python","-m","uvicorn","premium.web:create_app","--factory","--host","0.0.0.0","--port","8443","--workers","1","--no-proxy-headers","--no-access-log","--ssl-keyfile","/run/premium/localhost.key","--ssl-certfile","/run/premium/localhost.crt"]
