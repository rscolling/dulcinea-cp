FROM python:3.12-slim

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

ENV CP_BUS_URL=http://cp-bus:8120

EXPOSE 8121

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8121"]
