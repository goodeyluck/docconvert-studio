FROM python:3.12-slim

# Install Korean font (NanumGothic) and minimal system libraries for Pillow/PyMuPDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-nanum \
    fontconfig \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -fv

WORKDIR /app

# Install Python dependencies first (better Docker layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app source
COPY server ./server
COPY frontend ./frontend

# Create runtime directories
RUN mkdir -p server/data server/tmp_uploads server/tmp_outputs

ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["sh", "-c", "uvicorn server.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
