
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY comun ./comun
COPY central ./central

RUN useradd --create-home --shell /usr/sbin/nologin appuser

USER appuser

EXPOSE 5001/tcp
EXPOSE 5002/tcp
EXPOSE 6000/udp

CMD ["python", "-m", "central.servidor"]
