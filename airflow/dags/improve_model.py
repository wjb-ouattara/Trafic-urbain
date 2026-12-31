"""One more simulated day, then a new model, put in use only if it is better."""
from datetime import datetime, timedelta

from airflow.sdk import DAG
from airflow.providers.standard.operators.bash import BashOperator

SCHEDULE = None               # started by hand. Every night at 2:00: "0 2 * * *"
PYTHON = "/opt/traffic/bin/python -m"
MONITORING = "/opt/monitoring/bin/python -m"        # Evidently needs older packages
DAY = "{{ ti.xcom_pull(task_ids='choose_day') }}"

with DAG(
    "improve_model",
    description="Nouvelle journée simulée, contrôle, entraînement, puis remplacement du modèle s'il est battu",
    schedule=SCHEDULE,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,        # two runs would write the same files
    default_args={"cwd": "/project", "retries": 1, "retry_delay": timedelta(seconds=30),
                  "execution_timeout": timedelta(hours=1)},
    tags=["traffic"],
):
    # its last printed line, the number of the day, is kept for the next steps: a retry simulates the same day
    choose_day = BashOperator(task_id="choose_day", bash_command=f"{PYTHON} simulator.check_day --next")
    simulate_day = BashOperator(
        task_id="simulate_day", bash_command=f"{PYTHON} simulator.dataset --days 1 --first {DAY} --workers 1")
    # a refused day is set aside: trying again would change nothing
    check_day = BashOperator(task_id="check_day", retries=0, bash_command=f"{PYTHON} simulator.check_day {DAY}")
    build_table = BashOperator(task_id="build_table", bash_command=f"{PYTHON} prediction.build_table")
    check_table = BashOperator(task_id="check_table", retries=0, bash_command=f"{PYTHON} prediction.data_rules")
    # An alarm, not a gate: red when the traffic or the errors have changed, and the training goes on, since it is the answer.
    # First in the queue, to judge the model in use before it is replaced.
    check_drift = BashOperator(
        task_id="check_drift", retries=0, priority_weight=100, bash_command=f"{MONITORING} prediction.drift")
    train_model = BashOperator(task_id="train_model", bash_command=f"{PYTHON} prediction.train")
    compare_models = BashOperator(task_id="compare_models", bash_command=f"{PYTHON} prediction.release compare")
    # shown as skipped when the model in use is kept
    replace_model = BashOperator(
        task_id="replace_model", bash_command=f"{PYTHON} prediction.release replace", skip_on_exit_code=99)

    (choose_day >> simulate_day >> check_day >> build_table >> check_table
     >> train_model >> compare_models >> replace_model)
    check_table >> check_drift
