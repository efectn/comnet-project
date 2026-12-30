FROM python:3.13.9-alpine3.22
RUN apk add --no-cache iproute2 iputils \
    && pip install --no-cache-dir paho-mqtt==2.1.0
WORKDIR /app
CMD ["python", "-u", "/app/sensor.py"]
