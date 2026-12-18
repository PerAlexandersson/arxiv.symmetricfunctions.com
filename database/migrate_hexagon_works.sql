-- Hexagon (hexagonmath.org) math.CO works.
--
-- Additive and idempotent: safe to re-run, touches no existing table.
-- Creates hexagon_works and hexagon_fetch_state.
-- Hexagon identifiers share the YYMM.NNNNN shape of arXiv identifiers but
-- name different works, so they are kept out of `papers` entirely.
-- Apply before running src/fetch_hexagon.py or enabling the /hexagon page.

CREATE TABLE IF NOT EXISTS hexagon_works (
    id INT AUTO_INCREMENT PRIMARY KEY,
    hexagon_id VARCHAR(20) NOT NULL,              -- stable Hexagon identifier, e.g. 2612.03814 (not an arXiv ID)
    version SMALLINT UNSIGNED NOT NULL DEFAULT 1, -- latest public version seen
    title TEXT NOT NULL,
    abstract TEXT NOT NULL,
    authors_json TEXT NOT NULL,                   -- [{"name","orcid","kind"}] in Hexagon order
    primary_subject VARCHAR(20) DEFAULT NULL,
    subjects TEXT NOT NULL,                       -- space-separated, primary first
    comments TEXT,
    license VARCHAR(64) DEFAULT NULL,             -- e.g. "CC BY 4.0"; NULL if only seen via RSS
    license_name VARCHAR(255) DEFAULT NULL,
    license_url VARCHAR(512) DEFAULT NULL,
    doi VARCHAR(100) DEFAULT NULL,
    arxiv_id VARCHAR(20) DEFAULT NULL,            -- arXiv twin declared by Hexagon, if any
    authorship_mode VARCHAR(40) DEFAULT NULL,     -- Hexagon text-origin declaration
    human_understanding VARCHAR(40) DEFAULT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'published',
    submitted_at DATETIME NULL DEFAULT NULL,      -- Hexagon createdAt (UTC)
    version_published_at DATETIME NOT NULL,       -- latest version publishedAt (UTC)
    metadata_source ENUM('api','rss') NOT NULL DEFAULT 'api',
    first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY idx_hexagon_id (hexagon_id),
    INDEX idx_hexagon_published (version_published_at, id),
    INDEX idx_hexagon_arxiv_id (arxiv_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- How far back the stored Hexagon listing is known to be complete.  Only a
-- complete JSON-API walk advances complete_through; degraded runs (RSS
-- fallback, truncation, failures) record their status but leave it alone.
CREATE TABLE IF NOT EXISTS hexagon_fetch_state (
    id TINYINT NOT NULL DEFAULT 1,
    complete_through DATETIME NULL DEFAULT NULL,  -- UTC
    last_run_at DATETIME NULL DEFAULT NULL,       -- UTC
    last_run_status VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
