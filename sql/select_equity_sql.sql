-- Select Equity | Tables, vues et contrôles dans MySQL Workbench
-- Lance le fichier entier pour actualiser les vues et vérifier les données déjà disponibles.
-- Les commandes d'import sont commentées à l'étape 2.

-- 1. Je crée la base de test et ses quatre tables.

CREATE DATABASE IF NOT EXISTS select_equity_sql;
USE select_equity_sql;

CREATE TABLE IF NOT EXISTS referentiel_titres (
    Ticker VARCHAR(10) PRIMARY KEY,
    ISIN CHAR(12) NOT NULL UNIQUE,
    Place_cotation VARCHAR(80) NOT NULL,
    CIK CHAR(10) NOT NULL
);

CREATE TABLE IF NOT EXISTS cours_journaliers (
    `Date` DATE NOT NULL,
    Cloture_ajustee DECIMAL(20,10) NOT NULL,
    Cloture DECIMAL(20,10) NOT NULL,
    High DECIMAL(20,10),
    Low DECIMAL(20,10),
    `Open` DECIMAL(20,10),
    Volume BIGINT,
    Ticker VARCHAR(10) NOT NULL,
    PRIMARY KEY (`Date`, Ticker)
);

CREATE TABLE IF NOT EXISTS synthese_marche (
    Ticker VARCHAR(10) PRIMARY KEY,
    Rendement_cumule_pct DECIMAL(18,6),
    Ecart_vs_SOXX_points DECIMAL(18,6),
    Perte_maximale_pct DECIMAL(18,6),
    Date_creux CHAR(10)
);

CREATE TABLE IF NOT EXISTS synthese_financiere (
    Ticker VARCHAR(10) NOT NULL,
    Date_bilan DATE NOT NULL,
    Date_depot DATE NOT NULL,
    Dette_nette_MUSD DECIMAL(18,4),
    Marge_operationnelle_pct DECIMAL(18,6),
    BPA_4_trimestres_USD DECIMAL(18,6),
    PE_historique DECIMAL(18,6),
    Date_analyse DATE NOT NULL,
    PRIMARY KEY (Ticker, Date_analyse)
);

-- 2. Imports ponctuels des CSV
-- Pour une table vide à alimenter, copie seulement son LOAD DATA dans un onglet SQL,
-- précédé de USE select_equity_sql;. Laisse ce bloc commenté dans le fichier principal.
-- Le CSV des cours utilisé dans Workbench est séparé par des points-virgules
-- et ses dates sont au format JJ/MM/AAAA.
-- LOAD DATA LOCAL INFILE nécessite un client et un serveur qui autorisent l'import local.
/*
LOAD DATA LOCAL INFILE '/Users/hellososo/Documents/SOPHIE/Data analyst /select-equity/data/processed/referentiel_titres.csv'
INTO TABLE referentiel_titres
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(Ticker, ISIN, Place_cotation, CIK);

LOAD DATA LOCAL INFILE '/Users/hellososo/Documents/SOPHIE/Data analyst /select-equity/data/processed/cours_journaliers_2021_2025.csv'
INTO TABLE cours_journaliers
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ';' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(@date_csv, Cloture_ajustee, Cloture, High, Low, `Open`, Volume, @ticker_csv)
SET `Date` = STR_TO_DATE(@date_csv, '%d/%m/%Y'),
    Ticker = TRIM(TRAILING CHAR(13) FROM @ticker_csv);

LOAD DATA LOCAL INFILE '/Users/hellososo/Documents/SOPHIE/Data analyst /select-equity/data/processed/synthese_marche_mysql.csv'
INTO TABLE synthese_marche
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(Ticker, Rendement_cumule_pct, Ecart_vs_SOXX_points,
 Perte_maximale_pct, Date_creux);

LOAD DATA LOCAL INFILE '/Users/hellososo/Documents/SOPHIE/Data analyst /select-equity/data/processed/synthese_financiere_2025_12_31.csv'
INTO TABLE synthese_financiere
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(Ticker, Date_bilan, Date_depot, Dette_nette_MUSD,
 Marge_operationnelle_pct, BPA_4_trimestres_USD, PE_historique, Date_analyse);
*/

-- 3. Je crée les deux vues pour réutiliser les données dans Power BI.

-- Je pars des cours pour conserver SOXX même sans entrée dans le référentiel.
CREATE OR REPLACE VIEW v_cours_avec_isin AS
SELECT
    c.`Date`,
    c.Ticker,
    r.ISIN,
    c.Cloture,
    c.Cloture_ajustee
FROM cours_journaliers AS c
LEFT JOIN referentiel_titres AS r
    ON c.Ticker = r.Ticker;

-- Je pars du référentiel pour obtenir une fiche par action.
CREATE OR REPLACE VIEW v_fiche_action_2025 AS
SELECT
    r.Ticker,
    r.ISIN,
    m.Rendement_cumule_pct,
    m.Ecart_vs_SOXX_points,
    m.Perte_maximale_pct,
    STR_TO_DATE(m.Date_creux, '%d/%m/%Y') AS Date_creux,
    f.Dette_nette_MUSD,
    f.Marge_operationnelle_pct,
    f.PE_historique,
    f.Date_bilan,
    f.Date_depot,
    f.Date_analyse
FROM referentiel_titres AS r
LEFT JOIN synthese_marche AS m
    ON m.Ticker = r.Ticker
LEFT JOIN synthese_financiere AS f
    ON f.Ticker = r.Ticker
    AND f.Date_analyse = '2025-12-31';

-- 4. Je contrôle les données présentes dans les tables.

SELECT DATABASE() AS base_active;

SELECT 'referentiel_titres' AS table_cible, COUNT(*) AS lignes FROM referentiel_titres
UNION ALL
SELECT 'cours_journaliers', COUNT(*) FROM cours_journaliers
UNION ALL
SELECT 'synthese_marche', COUNT(*) FROM synthese_marche
UNION ALL
SELECT 'synthese_financiere', COUNT(*) FROM synthese_financiere;

SELECT Ticker, ISIN, Place_cotation, CIK
FROM referentiel_titres
ORDER BY Ticker;

SELECT Ticker, HEX(Ticker) AS ticker_hex, COUNT(*) AS nombre_seances
FROM cours_journaliers
GROUP BY Ticker, HEX(Ticker)
ORDER BY Ticker;

-- Je vérifie les cours et les ISIN au 31 décembre 2025, avec SOXX.
SELECT Ticker, ISIN, `Date`, Cloture_ajustee
FROM v_cours_avec_isin
WHERE `Date` = '2025-12-31'
ORDER BY Ticker;

SELECT
    COUNT(*) AS total_lignes,
    COUNT(ISIN) AS lignes_avec_isin
FROM v_cours_avec_isin;

SELECT *
FROM synthese_marche
ORDER BY Ticker;

SELECT Ticker, Dette_nette_MUSD, Marge_operationnelle_pct, PE_historique
FROM synthese_financiere
WHERE Date_analyse = '2025-12-31'
ORDER BY Ticker;

-- Je vérifie les fiches par ISIN avant de les utiliser dans Power BI.
SELECT *
FROM v_fiche_action_2025
ORDER BY Ticker;

-- 5. Je ramène les cours ajustés à 100 au 31 décembre 2020.
-- Un ticker sans cours ajusté à cette date sera absent du résultat.

SELECT
    c.`Date`,
    c.Ticker,
    ROUND(100 * c.Cloture_ajustee / d.Cloture_ajustee, 6) AS Indice_base_100
FROM v_cours_avec_isin AS c
JOIN v_cours_avec_isin AS d
    ON c.Ticker = d.Ticker
    AND d.`Date` = '2020-12-31'
ORDER BY c.`Date`, c.Ticker;

