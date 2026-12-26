FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY apps/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /data && chown 10001:10001 /data
COPY apps/pipeline/*.py apps/analytics/flask/analytics.py monitoring/resource_exporter.py ./
COPY monitoring/client.py monitoring/health_exporter.py monitoring/receiver.py ./
USER 10001:10001
CMD ["python", "analytics.py"]
