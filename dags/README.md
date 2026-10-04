# DAGs Airflow (étape 4)

Dossier monté dans les conteneurs Airflow (`/opt/airflow/dags`). Les DAGs n'embarquent pas de
logique métier : chaque tâche (`PythonOperator`) appelle une fonction du paquet `checkit`
(monté dans `/opt/airflow/project/checkit`, présent sur le `PYTHONPATH`).

Airflow 3 : importer `DAG` depuis `airflow.sdk` et `PythonOperator` depuis
`airflow.providers.standard.operators.python`.
