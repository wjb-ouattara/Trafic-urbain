#!/bin/bash
# The MySQL user of Grafana: it can read the live data and change nothing. Runs by itself when the database is created.
# For a database that already exists:  docker compose exec mysql bash /docker-entrypoint-initdb.d/grafana_user.sh
MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root <<SQL
CREATE USER IF NOT EXISTS 'grafana'@'%' IDENTIFIED BY '$GRAFANA_DB_PASSWORD';
ALTER USER 'grafana'@'%' IDENTIFIED BY '$GRAFANA_DB_PASSWORD' WITH MAX_USER_CONNECTIONS 10;
GRANT SELECT ON traffic.* TO 'grafana'@'%';
SQL
