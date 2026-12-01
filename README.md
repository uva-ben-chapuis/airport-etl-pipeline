# Airport ETL Pipeline

A small containerized ETL pipeline. It reads the OurAirports airports and countries
files, cleans and joins them, and writes the number of airports in each country by
type (large, medium, small).

![Architecture diagram](assets/architecture.svg)

## Data source
- **OurAirports** open data (public domain): https://ourairports.com/data/
  Files used: `airports.csv` and `countries.csv`, also mirrored at
  https://github.com/davidmegginson/ourairports-data (downloaded December 1, 2026).
- `data/` has a small sample cut from the real files: 15 real airport rows plus
  3 rows added on purpose (a duplicate of a real row, a row with a blank country,
  and a row with an unknown country code `ZZ`). A real row that OurAirports itself
  marks as a duplicate was left out. The countries sample has 7 real rows.
- The full files are not stored in this repo because `airports.csv` is about 12 MB.

## What the pipeline does
1. **Extract:** read both CSVs as text and check the required columns exist.
2. **Transform:**
   - strip spaces and upper-case the country codes
   - reject rows with a missing id, a missing country, or an unknown country
   - remove duplicate airport ids
   - keep only large, medium and small airports (drops closed airports, heliports,
     seaplane bases and so on)
   - add the country name
   - count airports per country and type
3. **Load:** write the summary, the rejected rows and the run metrics to `output/`.

## Run it (only Docker is needed)
```bash
docker build -t airport-etl .
docker run --rm -v "$(pwd)/data:/app/data" -v "$(pwd)/output:/app/output" airport-etl
```
On Windows PowerShell use `${PWD}` instead of `$(pwd)`.

## Run the published image (no build needed)
The image is published on the GitHub Container Registry as version `v1.0.0`
(also tagged `latest`). It works on both Intel (amd64) and Apple silicon (arm64).
```bash
mkdir -p output
docker run --rm -v "$(pwd)/output:/app/output" ghcr.io/uva-ben-chapuis/airport-etl:v1.0.0
```
The sample data is built into the image, so only the output folder needs to be
mounted. The results appear in `output/`. Package page:
https://github.com/uva-ben-chapuis?tab=packages

## Run the tests
```bash
docker run --rm airport-etl python -m pytest
```
The command exits with a non-zero code if any test fails.

## Configuration
| Variable | Default | Meaning |
|---|---|---|
| `AIRPORTS_CSV` | `data/airports_sample.csv` | airports input file |
| `COUNTRIES_CSV` | `data/countries_sample.csv` | countries input file |
| `OUTPUT_DIR` | `output` | where results are written |

See `.env.example`. To run on the full files, download them into `data/` and add
`-e AIRPORTS_CSV=data/airports.csv -e COUNTRIES_CSV=data/countries.csv` to the
`docker run` command.

## Output
The files appear in `output/` on your computer, because that folder is mounted into
the container:
- `airports_by_country.csv`: the summary
- `rejected_airports.csv`: rows that failed validation, with a `reject_reason`
- `run_metrics.json`: records read, rejected and written, plus elapsed time

Expected summary for the sample data (also saved in `expected/airports_by_country.csv`):

| country_code | country_name | large_airports | medium_airports | small_airports | total_airports |
|---|---|---|---|---|---|
| US | United States | 2 | 1 | 2 | 5 |
| GB | United Kingdom | 1 | 1 | 0 | 2 |
| NA | Namibia | 1 | 0 | 1 | 2 |
| AU | Australia | 0 | 0 | 1 | 1 |
| CA | Canada | 0 | 0 | 1 | 1 |
| DE | Germany | 0 | 1 | 0 | 1 |

Expected metrics for the sample: 18 read, 2 rejected, 1 duplicate removed, 3 removed
by type, 12 airports counted, 6 summary rows written.

## Cloud run (AWS EC2)
The published image was also run on an AWS EC2 instance (Amazon Linux 2023,
us-east-1) using Docker. The screenshot shows the image from the GitHub Container
Registry, the pipeline logs and run metrics, the server's hostname, and the summary
output.

![Pipeline running on EC2](assets/ec2-run.png)

## Credits
- Data: OurAirports (https://ourairports.com), public domain.
- Code: Ben Chapuis, 2026, MIT License.
