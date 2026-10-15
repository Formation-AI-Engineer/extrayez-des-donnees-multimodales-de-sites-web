-- Schéma physique de l'entrepôt CheckIt.AI (étape 4) : traduction PostgreSQL du modèle
-- conceptuel L4 (docs/modele_conceptuel_donnees.md), une table par entité.
--
-- Exécuté par le rôle d'écriture `checkit_etl`, propriétaire du schéma `checkit` (cf.
-- docker/warehouse-init/01_roles.sh) ; le rôle `checkit_reader` y reçoit SELECT par défaut.
-- Idempotent : rejouable sans erreur ni perte (IF NOT EXISTS, ON CONFLICT DO NOTHING).
--
-- Les tables de transit (staging) sont créées par le code de chargement, à partir du schéma
-- commun de la transformation (checkit/transform/schema.py).

SET search_path = checkit;

-- SOURCE : fournisseur de contenus ; ses conditions d'usage décident de ce qu'on stocke
CREATE TABLE IF NOT EXISTS sources (
    source_id        text PRIMARY KEY,                -- nom de l'extracteur
    source_type      text NOT NULL CHECK (source_type IN ('fact_check', 'presse', 'media_citoyen')),
    mode_acces       text NOT NULL,
    conditions_usage text NOT NULL
);

INSERT INTO sources (source_id, source_type, mode_acces, conditions_usage) VALUES
    ('factcheck', 'fact_check', 'API REST (Google Fact Check Tools)',
     'Métadonnées et notations ; pas de stockage du contenu des pages des fact-checkers'),
    ('newsdata', 'presse', 'API REST (NewsData.io)',
     'Métadonnées et URL d''image ; image contrôlée mais non conservée'),
    ('globalvoices', 'media_citoyen', 'API REST WordPress (Global Voices)',
     'Licence CC BY : texte et image conservés, attribution de l''auteur obligatoire')
ON CONFLICT (source_id) DO NOTHING;

-- LOT_EXTRACTION : une exécution de l'extraction (unité de rejouabilité et de suivi)
CREATE TABLE IF NOT EXISTS lots_extraction (
    lot_id          text PRIMARY KEY,                 -- horodatage UTC, ex. 20261007T155606Z
    date_collecte   timestamptz NOT NULL,
    nb_entrees      integer NOT NULL CHECK (nb_entrees >= 0),
    nb_rejets       integer NOT NULL CHECK (nb_rejets >= 0),
    nb_publications integer NOT NULL CHECK (nb_publications >= 0),
    rapport         jsonb NOT NULL,                   -- rapport de qualité complet (KPI, étape 5)
    charge_le       timestamptz NOT NULL DEFAULT now()
);

-- PUBLICATION : contenu à classer (article ou allégation vérifiée)
CREATE TABLE IF NOT EXISTS publications (
    publication_id    char(16) PRIMARY KEY,           -- empreinte stable de (source, url)
    source_id         text NOT NULL REFERENCES sources,
    lot_id            text NOT NULL REFERENCES lots_extraction,  -- lot de la 1re collecte
    collecte_le       timestamptz NOT NULL,
    url               text NOT NULL,
    domaine           text,
    titre             text,
    contenu           text,
    langue            char(2) NOT NULL CHECK (langue ~ '^[a-z]{2}$'),       -- ISO 639-1
    date_publication  timestamptz NOT NULL,
    auteur_chiffre    bytea,                          -- donnée personnelle : pgp_sym_encrypt
    editeur           text,
    licence_texte     text,
    licence_texte_url text,
    longueur_texte    integer NOT NULL CHECK (longueur_texte > 0),
    empreinte_contenu char(64) NOT NULL,              -- SHA-256 (titre, contenu, image)
    modifie_le        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_id, url)
);
CREATE INDEX IF NOT EXISTS publications_lot_idx ON publications (lot_id);
CREATE INDEX IF NOT EXISTS publications_date_idx ON publications (date_publication);

-- IMAGE : visuel principal de la publication (0..1), fichier conservé seulement si licence libre
CREATE TABLE IF NOT EXISTS images (
    publication_id char(16) PRIMARY KEY REFERENCES publications ON DELETE CASCADE,
    url            text NOT NULL,
    fichier        text,                              -- chemin relatif à data/
    sha256         char(64),
    format         text,                              -- format réel, même s'il est refusé
    largeur        integer CHECK (largeur > 0),
    hauteur        integer CHECK (hauteur > 0),
    licence        text,
    statut         text NOT NULL CHECK (statut IN ('stockee', 'controlee', 'non_telechargee',
                                                   'invalide')),
    valide         boolean NOT NULL,
    motif_rejet    text,
    CHECK (valide = (motif_rejet IS NULL)),
    CONSTRAINT images_format_valide CHECK (NOT valide OR format IN ('JPEG', 'PNG', 'WEBP')),
    CHECK (fichier IS NULL OR statut = 'stockee')
);

-- Migration (15/10/2026) : le format n'était accepté que JPEG / PNG / WEBP pour toute image, ce qui
-- rejetait le chargement d'une image refusée pour son format (AVIF) ; il n'est imposé qu'aux
-- images valides
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'images_format_check') THEN
        ALTER TABLE images DROP CONSTRAINT images_format_check;
        ALTER TABLE images ADD CONSTRAINT images_format_valide
            CHECK (NOT valide OR format IN ('JPEG', 'PNG', 'WEBP'));
    END IF;
END $$;

-- VERIFICATEUR : organisation de fact-checking
CREATE TABLE IF NOT EXISTS verificateurs (
    verificateur_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nom             text NOT NULL UNIQUE
);

-- VERIFICATION : article d'un fact-checker évaluant une allégation (premier avis retenu)
CREATE TABLE IF NOT EXISTS verifications (
    publication_id     char(16) PRIMARY KEY REFERENCES publications ON DELETE CASCADE,
    verificateur_id    integer REFERENCES verificateurs,  -- inconnu pour quelques notations
    notation_originale text NOT NULL,
    titre_article      text,                          -- révèle souvent le verdict : hors entraînement
    url                text,
    date_verification  timestamptz
);

-- LABEL : verdict normalisé, cible du modèle (cf. docs/table_correspondance_labels.md)
CREATE TABLE IF NOT EXISTS labels (
    publication_id char(16) PRIMARY KEY REFERENCES publications ON DELETE CASCADE,
    categorie      text NOT NULL CHECK (categorie IN ('faux', 'trompeur', 'vrai', 'non_verifiable')),
    cible_binaire  smallint,
    origine        text NOT NULL CHECK (origine IN ('fact_check', 'proxy')),
    CHECK (cible_binaire IS NOT DISTINCT FROM CASE categorie WHEN 'faux' THEN 1
                                                             WHEN 'trompeur' THEN 1
                                                             WHEN 'vrai' THEN 0 END)
);

-- REJET : élément brut écarté par la transformation, avec son motif
CREATE TABLE IF NOT EXISTS rejets (
    lot_id         text NOT NULL REFERENCES lots_extraction ON DELETE CASCADE,
    publication_id char(16) NOT NULL,                 -- pas de clé étrangère : jamais chargé
    source_id      text NOT NULL REFERENCES sources,
    url            text,
    titre          text,
    motif          text NOT NULL,
    PRIMARY KEY (lot_id, publication_id)
);

-- Suivi des tâches du DAG (durée, volumes, statut) : alimente les KPI de l'étape 5
CREATE TABLE IF NOT EXISTS metriques_taches (
    metrique_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dag_id      text NOT NULL,
    dag_run_id  text NOT NULL,
    task_id     text NOT NULL,
    lot_id      text,                                 -- sans clé étrangère : la tâche peut échouer avant
    debut       timestamptz NOT NULL,
    fin         timestamptz NOT NULL,
    statut      text NOT NULL CHECK (statut IN ('succes', 'echec')),
    nb_entrees  integer,
    nb_sorties  integer,
    details     jsonb
);
CREATE INDEX IF NOT EXISTS metriques_taches_run_idx ON metriques_taches (dag_run_id);

-- KPI de chaque lot, calculés par la tâche de contrôle du DAG (checkit/kpi.py) : historique du
-- tableau de bord ; recalculés (remplacés) si le contrôle est relancé
CREATE TABLE IF NOT EXISTS kpi_lots (
    lot_id         text PRIMARY KEY REFERENCES lots_extraction ON DELETE CASCADE,
    dag_run_id     text,
    calcule_le     timestamptz NOT NULL DEFAULT now(),
    kpis           jsonb NOT NULL,
    nb_critiques   integer NOT NULL CHECK (nb_critiques >= 0),
    nb_avertissements integer NOT NULL CHECK (nb_avertissements >= 0)
);

-- Alertes levées par le contrôle d'un lot (seuils KPI_* du .env)
CREATE TABLE IF NOT EXISTS alertes (
    alerte_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lot_id     text,                                  -- sans clé étrangère : lot parfois non chargé
    dag_run_id text,
    kpi        text NOT NULL,
    valeur     double precision,
    seuil      double precision,
    gravite    text NOT NULL CHECK (gravite IN ('critique', 'avertissement')),
    message    text NOT NULL,
    cree_le    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS alertes_lot_idx ON alertes (lot_id);
