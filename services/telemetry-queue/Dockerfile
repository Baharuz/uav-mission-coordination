FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY telemetry_queue.py verify.py ./
CMD ["python", "telemetry_queue.py", "consume"]
