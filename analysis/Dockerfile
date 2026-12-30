# Spark on one computer. The official image has Python 3.10, too old for PySpark 4.3
FROM python:3.12-slim-trixie

RUN apt-get update && apt-get install -y --no-install-recommends openjdk-21-jre-headless procps \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home spark
RUN pip install --no-cache-dir pyspark==4.3.0 "PyMySQL[rsa]==1.2.4"
USER spark
WORKDIR /project
ENTRYPOINT ["python", "-m", "analysis.history"]
