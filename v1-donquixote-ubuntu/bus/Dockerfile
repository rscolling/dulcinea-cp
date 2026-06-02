FROM python:3.12-slim

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

# Audit DB lives on a mounted volume so the trail survives restarts.
ENV CP_BUS_DB=/data/cp_bus.sqlite
VOLUME ["/data"]

EXPOSE 8120

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8120"]
