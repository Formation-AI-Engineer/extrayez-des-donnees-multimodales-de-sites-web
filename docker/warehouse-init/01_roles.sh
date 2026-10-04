#!/bin/bash
# Initialisation de l'entrepôt (exécuté une seule fois, à la création du volume PostgreSQL).
# Sécurité : rôles séparés (moindre privilège), pas d'accès PUBLIC, authentification SCRAM-SHA-256,
# extension pgcrypto disponible pour chiffrer/pseudonymiser les champs sensibles.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v db="$POSTGRES_DB" \
  -v etl_user="$WAREHOUSE_ETL_USER" -v etl_pwd="$WAREHOUSE_ETL_PASSWORD" \
  -v reader_user="$WAREHOUSE_READER_USER" -v reader_pwd="$WAREHOUSE_READER_PASSWORD" <<'EOSQL'
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Rôle d'écriture (pipeline ETL) et rôle lecture seule (tableau de bord)
CREATE ROLE :"etl_user" LOGIN PASSWORD :'etl_pwd';
CREATE ROLE :"reader_user" LOGIN PASSWORD :'reader_pwd';

-- Personne d'autre ne se connecte à la base ni ne crée d'objets dans `public`
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO :"etl_user", :"reader_user";

-- Schéma applicatif : propriété du rôle ETL, lecture seule pour le tableau de bord
CREATE SCHEMA checkit AUTHORIZATION :"etl_user";
GRANT USAGE ON SCHEMA checkit TO :"reader_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"etl_user" IN SCHEMA checkit
  GRANT SELECT ON TABLES TO :"reader_user";
ALTER ROLE :"etl_user" SET search_path = checkit;
ALTER ROLE :"reader_user" SET search_path = checkit;
EOSQL
