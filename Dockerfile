FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY tests/ tests/
COPY data/ data/
COPY expected/ expected/
COPY pytest.ini .

CMD ["python", "-m", "src.etl"]
