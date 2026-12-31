FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Keep the warehouse outside the container:  docker run -v "$PWD/data:/app/data" air-quality
CMD ["python", "-m", "pipeline.run"]
