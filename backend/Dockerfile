FROM python:3.11-slim

WORKDIR /srv/app

# gcc/libpq-dev — сборка psycopg2; fonts-dejavu-core — кириллический TTF-шрифт
# для PDF-отчётов (встроенные шрифты reportlab кириллицу не содержат)
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc libpq-dev fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
