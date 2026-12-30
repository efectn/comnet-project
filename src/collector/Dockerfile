FROM python:3.13.9-alpine3.22
RUN pip install --no-cache-dir paho-mqtt==2.1.0
WORKDIR /app
CMD ["python", "-u", "/app/collector.py"]
