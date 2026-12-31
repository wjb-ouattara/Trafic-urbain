# Airflow, and next to it two other Pythons, for the simulator with the training and for the drift report (Evidently):
# their packages cannot disturb each other
FROM apache/airflow:slim-3.4.1-python3.12

USER root
# libgomp1: LightGBM; the others: SUMO, which needs them even without a window
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 libatomic1 libgl1 libx11-6 libxext6 libxrender1 \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/traffic /opt/monitoring /project /opt/airflow/state && chown airflow:0 /opt/traffic /opt/monitoring /project /opt/airflow/state
USER airflow

COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/traffic && /opt/traffic/bin/pip install --no-cache-dir -r /tmp/requirements.txt
# an incomplete image is refused here rather than during a run
RUN /opt/traffic/bin/python -c "import libsumo, sumolib, lightgbm, pandas, pandera.pandas, pyproj" && /opt/traffic/bin/duarouter --version
COPY monitoring.txt /tmp/monitoring.txt
RUN python -m venv /opt/monitoring && /opt/monitoring/bin/pip install --no-cache-dir -r /tmp/monitoring.txt \
    && /opt/monitoring/bin/python -c "import evidently, lightgbm, sumolib"
COPY start.sh /start.sh
WORKDIR /project
CMD ["bash", "/start.sh"]
