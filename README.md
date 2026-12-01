# Airport ETL Pipeline

## Purpose

This is a small ETL pipeline that runs in Docker. It takes two files from the OurAirports open data (airports and countries), cleans them, joins them, and counts how many large, medium and small airports each country has.

![Architecture diagram](assets/architecture.svg)

## Data source

- **OurAirports** (public domain): https://ourairports.com/data/
  I use two files, `airports.csv` and `countries.csv`. They are also mirrored at https://github.com/davidmegginson/ourairports-data. I downloaded them on December 1, 2026.
- The `data/` folder holds a small sample taken from the real files. It has 15 real airport rows, plus 3 rows I added to test bad data: a copy of a real row, a row with no country, and a row with a country code that doesn't exist (`ZZ`). The countries sample has 7 real rows. I left out one real row that OurAirports itself marks as a duplicate.
- The full files aren't in this repo because `airports.csv` is about 12 MB.

## What the pipeline does

1. **Extract:** reads both CSV files as plain text and checks that the columns it needs are there.
2. **Transform:**
   - trims spaces and makes country codes upper case
   - rejects rows with no id, no country, or a country that isn't in the countries file
   - removes duplicate airport ids
   - keeps only large, medium and small airports (this drops closed airports, heliports, seaplane bases and so on)
   - adds the country name
   - counts airports by country and type
3. **Load:** writes the summary, the rejected rows and the run metrics to `output/`.

## How to run it

You only need Docker.

```
docker build -t airport-etl .
docker run --rm -v "$(pwd)/data:/app/data" -v "$(pwd)/output:/app/output" airport-etl
```

On Windows PowerShell, use `${PWD}` instead of `$(pwd)`.

## Run the published image (no build)

The image is on the GitHub Container Registry as `v1.0.0` (also tagged `latest`). It works on Intel (amd64) and Apple silicon (arm64).

```
mkdir -p output
docker run --rm -v "$(pwd)/output:/app/output" ghcr.io/uva-ben-chapuis/airport-etl:v1.0.0
```

The sample data is already inside the image, so you only need to mount the output folder. Your results will show up in `output/`. Package page: https://github.com/uva-ben-chapuis?tab=packages

## Run the tests

```
docker run --rm airport-etl python -m pytest
```

If any test fails, the command exits with a non-zero code.

## Configuration

| Variable        | Default                     | What it does              |
| --------------- | --------------------------- | ------------------------- |
| `AIRPORTS_CSV`  | `data/airports_sample.csv`  | airports input file       |
| `COUNTRIES_CSV` | `data/countries_sample.csv` | countries input file      |
| `OUTPUT_DIR`    | `output`                    | where the results go      |

There's an example in `.env.example`. To run on the full files, download them into `data/` and add `-e AIRPORTS_CSV=data/airports.csv -e COUNTRIES_CSV=data/countries.csv` to the `docker run` command.

## Output

Because `output/` is mounted from your computer, the files are still there after the container stops:

- `airports_by_country.csv`: the summary
- `rejected_airports.csv`: rows that failed the checks, with a `reject_reason` column
- `run_metrics.json`: how many records were read, rejected and written, plus how long the run took

This is the expected summary for the sample data (also saved in `expected/airports_by_country.csv`):

| country_code | country_name   | large_airports | medium_airports | small_airports | total_airports |
| ------------ | -------------- | -------------- | --------------- | -------------- | -------------- |
| US           | United States  | 2              | 1               | 2              | 5              |
| GB           | United Kingdom | 1              | 1               | 0              | 2              |
| NA           | Namibia        | 1              | 0               | 1              | 2              |
| AU           | Australia      | 0              | 0               | 1              | 1              |
| CA           | Canada         | 0              | 0               | 1              | 1              |
| DE           | Germany        | 0              | 1               | 0              | 1              |

Expected metrics for the sample: 18 read, 2 rejected, 1 duplicate removed, 3 removed by type, 12 airports counted, 6 summary rows written.

One thing to watch for: Namibia's country code is `NA`, and pandas will treat that as a missing value if you let it guess. That's why the pipeline reads everything as text.

## Cloud run (AWS EC2)

I also ran the published image on an AWS EC2 instance (Amazon Linux 2023, us-east-1) with Docker. The screenshot shows the image from the GitHub Container Registry, the pipeline logs and metrics, the server's hostname, and the summary output.

![Pipeline running on EC2](assets/ec2-run.png)

## Credits

- Data: OurAirports (https://ourairports.com), public domain.
- Code: Ben Chapuis, 2026.

## License

This project uses the MIT License (see the `LICENSE` file). In plain terms: anyone can use, copy, change and share this code, including for their own projects, as long as they keep the copyright notice (© 2026 Ben Chapuis) with it. The code comes with no warranty. The OurAirports data is public domain and isn't covered by this license.
