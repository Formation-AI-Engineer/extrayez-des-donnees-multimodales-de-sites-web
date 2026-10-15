-- Requêtes de la démonstration (rôle lecture seule checkit_reader).
-- docker compose exec -T warehouse-db sh -c 'PGPASSWORD="$WAREHOUSE_READER_PASSWORD" psql -h localhost -U checkit_reader -d checkit' < scripts/demo_requetes.sql
SET search_path = checkit;

-- 1. Lots chargés : entrées, rejets, publications gardées
SELECT lot_id, nb_entrees, nb_rejets, nb_publications FROM lots_extraction ORDER BY lot_id;

-- Rejets motivés : publications écartées et images refusées
SELECT lot_id, motif, count(*) FROM rejets GROUP BY 1, 2 ORDER BY 1;
SELECT split_part(motif_rejet, ' :', 1) AS motif, count(*) FROM images
WHERE NOT valide GROUP BY 1 ORDER BY 2 DESC;

-- 2. Texte + image dans la même entrée (Global Voices, image stockée sous licence libre)
SELECT left(p.titre, 70) AS titre, i.format, i.largeur || '×' || i.hauteur AS taille, i.licence
FROM publications p JOIN images i USING (publication_id)
WHERE i.statut = 'stockee' ORDER BY p.date_publication DESC LIMIT 3;

-- 3. Allégation + notation du fact-checker + label normalisé (cible du modèle)
SELECT left(p.titre, 60) AS allegation, left(v.notation_originale, 25) AS notation,
       l.categorie, l.cible_binaire, vr.nom AS fact_checker
FROM publications p JOIN verifications v USING (publication_id) JOIN labels l USING (publication_id)
LEFT JOIN verificateurs vr USING (verificateur_id)
WHERE p.langue = 'fr' ORDER BY p.date_publication DESC LIMIT 5;

-- 4. Verdict qualité des derniers lots et alertes
SELECT lot_id, nb_critiques, nb_avertissements FROM kpi_lots ORDER BY lot_id DESC LIMIT 3;
SELECT lot_id, gravite, message FROM alertes ORDER BY lot_id DESC LIMIT 4;

-- 5. Sécurité : l'auteur est chiffré pour ce rôle…
SELECT left(encode(auteur_chiffre, 'hex'), 24) AS auteur_chiffre
FROM publications WHERE auteur_chiffre IS NOT NULL LIMIT 1;
-- … et les tables de transit lui sont fermées (erreur attendue : permission denied)
SELECT count(*) FROM stg_publications;
