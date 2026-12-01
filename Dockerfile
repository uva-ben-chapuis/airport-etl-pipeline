FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/uva-ben-chapuis/airport-etl-pipeline"
LABEL org.opencontainers.image.description="Airport ETL pipeline: counts OurAirports airports per country"
LABEL org.opencontainers.image.licenses="MIT"

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY tests/ tests/
COPY data/ data/
COPY expected/ expected/
COPY pytest.ini .

CMD ["python", "-m", "src.etl"]
