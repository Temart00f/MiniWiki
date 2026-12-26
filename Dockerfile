FROM python:3.12-slim
WORKDIR /wiki
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home wiki && install -d -o wiki -g wiki -m 700 /data
COPY app ./app
COPY scripts/boot.py ./scripts/boot.py
USER wiki
EXPOSE 8000
CMD ["python", "scripts/boot.py"]
