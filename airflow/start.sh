#!/bin/bash
# The password of the page comes from .env; Airflow reads it in this file
set -e
if [ -z "$AIRFLOW_ADMIN_PASSWORD" ]; then echo "Add AIRFLOW_ADMIN_PASSWORD to .env, see .env.example"; exit 1; fi
umask 077
printf '{"admin": "%s"}' "$AIRFLOW_ADMIN_PASSWORD" > "$AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE"
unset AIRFLOW_ADMIN_PASSWORD
umask 000                     # the owner of the project must be able to replace the files made here
exec airflow standalone
