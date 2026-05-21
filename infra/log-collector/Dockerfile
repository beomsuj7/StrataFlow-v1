FROM python:3.11-alpine

RUN pip install --no-cache-dir docker

ENV PYTHONUNBUFFERED=1
ENV ERROR_LOG_DIR=/app/logs

WORKDIR /app

RUN mkdir -p /app/logs

COPY scripts/collect_docker_errors.py /app/collect_docker_errors.py

# Runs as root: requires docker.sock access + host volume write
# Security: read_only filesystem + minimal capabilities in docker-compose.yml

CMD ["python", "/app/collect_docker_errors.py", "--watch", "--interval", "300", "--json", "--since", "10m"]
