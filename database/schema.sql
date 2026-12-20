-- arXiv Combinatorics Frontend Database Schema
-- MariaDB/MySQL compatible
--
-- !! WARNING: FOR FRESH INSTALLS ONLY — DROPS ALL TABLES !!
-- !! Never run this on a live database. Use migrate_*.sql for changes. !!
-- !! sync_to_prod.sh intentionally skips this file. !!

-- Disable foreign key checks temporarily to allow dropping tables
SET FOREIGN_KEY_CHECKS = 0;

-- Drop tables if they exist (for clean reinstall)
DROP TABLE IF EXISTS user_watched_keywords;
DROP TABLE IF EXISTS user_watched_authors;
DROP TABLE IF EXISTS user_lists;
DROP TABLE IF EXISTS user_categories;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS doi_review_events;
DROP TABLE IF EXISTS doi_candidates;
DROP TABLE IF EXISTS hexagon_work_keywords;
DROP TABLE IF EXISTS paper_keywords;
DROP TABLE IF EXISTS keyword_aliases;
DROP TABLE IF EXISTS paper_authors;
DROP TABLE IF EXISTS paper_tags;   -- legacy, unused
DROP TABLE IF EXISTS paper_categories;
DROP TABLE IF EXISTS authors;
DROP TABLE IF EXISTS papers;
DROP TABLE IF EXISTS tags;         -- legacy, unused
DROP TABLE IF EXISTS keywords;
DROP TABLE IF EXISTS ignored_candidates;
DROP TABLE IF EXISTS math_words;
DROP TABLE IF EXISTS site_stats;
DROP TABLE IF EXISTS hexagon_works;
DROP TABLE IF EXISTS hexagon_fetch_state;

-- Re-enable foreign key checks
SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- Papers Table
-- Stores main metadata for each arXiv paper
-- ============================================================================
CREATE TABLE papers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    
    -- arXiv identifiers
    arxiv_id VARCHAR(20) UNIQUE NOT NULL,           -- e.g., "2401.12345" or "math/0601001"
    arxiv_base_id VARCHAR(20) NOT NULL,             -- stable across revisions
    arxiv_version SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    primary_category VARCHAR(20) DEFAULT 'math.CO', -- Always math.CO for this project
    
    -- Paper metadata
    title TEXT NOT NULL,
    abstract TEXT NOT NULL,
    
    -- Dates
    published_date DATE NOT NULL,                   -- First submission date
    updated_date DATE,                              -- Last update/revision (NULL if never updated)
    
    -- Publication info (optional)
    comment TEXT,                                   -- e.g., "23 pages, 5 figures, to appear in Combinatorica"
    journal_ref TEXT,                               -- e.g., "J. Combin. Theory Ser. A 156 (2018), 1-23"
    doi VARCHAR(100),                               -- Digital Object Identifier
    doi_status ENUM('arxiv','auto','verified','skipped') DEFAULT NULL, -- provenance (skipped = no DOI expected)
    doi_confidence DECIMAL(4,3) DEFAULT NULL,       -- match score (0-1)
    doi_checked_at TIMESTAMP NULL DEFAULT NULL,    -- last Crossref lookup
    publication_url VARCHAR(512),                   -- DOI-less publication page
    publication_venue_key VARCHAR(64),              -- known venue key, e.g. jis, slc, arxiv
    publication_status ENUM('published','known_no_doi','arxiv_only') DEFAULT NULL,
    editor_note TEXT,                               -- public admin/editor clarification

    -- Internal tracking
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    -- Indexes for common queries
    INDEX idx_arxiv_id (arxiv_id),
    UNIQUE KEY idx_arxiv_base_id (arxiv_base_id),
    INDEX idx_created_cursor (created_at, id),
    INDEX idx_updated_cursor (updated_at, id),
    INDEX idx_published_cursor (published_date, id),
    INDEX idx_published_date (published_date),
    INDEX idx_updated_date (updated_date),
    INDEX idx_doi_status (doi_status),
    INDEX idx_publication_status (publication_status),
    INDEX idx_publication_venue_key (publication_venue_key)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- DOI Candidates (Crossref lookup staging table)
-- ============================================================================
CREATE TABLE doi_candidates (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    paper_id        INT NOT NULL,
    doi             VARCHAR(100) NOT NULL,
    confidence      DECIMAL(4,3) NOT NULL,
    crossref_title  TEXT,
    crossref_authors TEXT,
    crossref_year   SMALLINT,
    status          ENUM('pending','approved','rejected') DEFAULT 'pending',
    reviewed_at     TIMESTAMP NULL DEFAULT NULL,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY idx_paper_doi (paper_id, doi),
    INDEX idx_status (status),
    INDEX idx_confidence (confidence),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Additive, idempotent migration. Apply before enabling the DOI review token.
-- Retain audit snapshots even if a candidate or paper is later removed.
CREATE TABLE IF NOT EXISTS doi_review_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    candidate_id INT NOT NULL,
    paper_id INT NOT NULL,
    doi VARCHAR(100) NOT NULL,
    decision ENUM('approve', 'reject') NOT NULL,
    reviewer VARCHAR(100) NOT NULL,
    reason TEXT NOT NULL,
    review_token CHAR(64) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY idx_doi_review_candidate (candidate_id),
    INDEX idx_doi_review_paper (paper_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Authors Table
-- Stores unique author names to avoid duplication
-- ============================================================================
CREATE TABLE authors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(255),                    -- URL-friendly version of name

    -- Ensure uniqueness (same author name stored only once)
    UNIQUE KEY idx_unique_name (name),
    INDEX idx_name (name),
    INDEX idx_author_slug (slug)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Paper-Authors Junction Table
-- Many-to-many relationship: papers can have multiple authors,
-- authors can have multiple papers
-- ============================================================================
CREATE TABLE paper_authors (
    paper_id INT NOT NULL,
    author_id INT NOT NULL,
    author_order INT NOT NULL,    -- Position in author list (1, 2, 3, ...)

    PRIMARY KEY (paper_id, author_id),

    -- Foreign key constraints
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES authors(id) ON DELETE CASCADE,

    -- Indexes for common queries
    INDEX idx_author_id (author_id),
    INDEX idx_paper_id (paper_id),
    INDEX idx_author_order (paper_id, author_order)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Paper Categories Table
-- All arXiv subject categories for each paper (primary + cross-listings)
-- Populated automatically during fetch; powers /category/<cat> browsing
-- ============================================================================
CREATE TABLE paper_categories (
    paper_id INT NOT NULL,
    category VARCHAR(20) NOT NULL,
    PRIMARY KEY (paper_id, category),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Tags Table (LEGACY — replaced by keywords/paper_keywords, kept for compat)
-- ============================================================================
CREATE TABLE tags (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,

    -- Tag type: 'msc' for MSC 2020 codes, 'personal' for custom tags,
    -- 'arxiv' for arXiv categories, 'other' for miscellaneous
    tag_type ENUM('msc', 'personal', 'arxiv', 'other') DEFAULT 'personal',

    -- Optional description
    description TEXT,

    -- For hierarchical tags (e.g., MSC 05A is parent of 05A15)
    parent_tag_id INT,

    -- Ensure unique name per type
    UNIQUE KEY idx_unique_tag (name, tag_type),
    INDEX idx_tag_name (name),
    INDEX idx_tag_type (tag_type),

    FOREIGN KEY (parent_tag_id) REFERENCES tags(id) ON DELETE SET NULL

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Paper-Tags Junction Table (LEGACY — see paper_keywords)
-- ============================================================================
CREATE TABLE paper_tags (
    paper_id INT NOT NULL,
    tag_id INT NOT NULL,

    -- Track when tag was added (useful for personal tags)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (paper_id, tag_id),

    -- Foreign key constraints
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE,

    -- Indexes for common queries
    INDEX idx_paper_id (paper_id),
    INDEX idx_tag_id (tag_id)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Full-Text Search Index
-- Enable fast searching in title and abstract
-- ============================================================================
ALTER TABLE papers ADD FULLTEXT INDEX idx_fulltext_search (title, abstract);

-- ============================================================================
-- Pre-populate Common MSC 2020 Codes for Combinatorics
-- ============================================================================
INSERT INTO tags (name, tag_type, description) VALUES
    ('05A05', 'msc', 'Permutations, words, matrices'),
    ('05A10', 'msc', 'Factorials, binomial coefficients, combinatorial functions'),
    ('05A15', 'msc', 'Exact enumeration problems, generating functions'),
    ('05A16', 'msc', 'Asymptotic enumeration'),
    ('05A17', 'msc', 'Combinatorial aspects of partitions of integers'),
    ('05A18', 'msc', 'Partitions of sets'),
    ('05A19', 'msc', 'Combinatorial identities, bijective combinatorics'),
    ('05A20', 'msc', 'Combinatorial inequalities'),
    ('05A30', 'msc', 'q-calculus and related topics'),
    ('05A40', 'msc', 'Umbral calculus'),
    ('05E05', 'msc', 'Symmetric functions and generalizations'),
    ('05E10', 'msc', 'Combinatorial aspects of representation theory'),
    ('05E14', 'msc', 'Combinatorial aspects of algebraic geometry'),
    ('05E16', 'msc', 'Combinatorial structures in finite geometry'),
    ('05E18', 'msc', 'Group actions on combinatorial structures');

-- ============================================================================
-- Keywords Table
-- Curated keyword phrases for auto-tagging papers (managed via admin UI)
-- ============================================================================
CREATE TABLE keywords (
    id        INT AUTO_INCREMENT PRIMARY KEY,
    phrase    VARCHAR(255) NOT NULL,
    score     INT NOT NULL DEFAULT 5,          -- Relevance weight 1-10
    url       TEXT,                            -- Reference URL (e.g. symmetricfunctions.com page)
    active    BOOLEAN NOT NULL DEFAULT 1,      -- Set to 0 to disable without deleting

    UNIQUE KEY idx_unique_phrase (phrase),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Keyword Aliases Table
-- Alternative phrasings that map to the same keyword
-- ============================================================================
CREATE TABLE keyword_aliases (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    keyword_id INT NOT NULL,
    alias      VARCHAR(255) NOT NULL,

    UNIQUE KEY idx_unique_alias (alias),
    FOREIGN KEY (keyword_id) REFERENCES keywords(id) ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Ignored Candidates Table
-- Phrases confirmed as non-math or typos (excluded from keyword candidates)
-- ============================================================================
CREATE TABLE ignored_candidates (
    id     INT AUTO_INCREMENT PRIMARY KEY,
    phrase VARCHAR(255) NOT NULL,
    UNIQUE KEY idx_unique_phrase (phrase)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Math Words Table
-- Words that are valid math terms but too broad to be useful tags alone
-- ============================================================================
CREATE TABLE math_words (
    id     INT AUTO_INCREMENT PRIMARY KEY,
    phrase VARCHAR(255) NOT NULL,
    UNIQUE KEY idx_unique_phrase (phrase)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Paper-Keywords Junction Table
-- Auto-generated by auto_tag.py; links papers to matched keywords
-- ============================================================================
CREATE TABLE paper_keywords (
    paper_id   INT NOT NULL,
    keyword_id INT NOT NULL,
    source     ENUM('auto','manual','system') NOT NULL DEFAULT 'auto',

    PRIMARY KEY (paper_id, keyword_id),
    KEY idx_keyword_id (keyword_id),

    FOREIGN KEY (paper_id)   REFERENCES papers(id)   ON DELETE CASCADE,
    FOREIGN KEY (keyword_id) REFERENCES keywords(id) ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
-- ============================================================================
-- Users Table
-- Authenticated users (ORCID login; provider field is future-proof for Google)
-- ============================================================================
CREATE TABLE users (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    provider     ENUM('orcid', 'google') NOT NULL,
    provider_id  VARCHAR(100) NOT NULL,        -- ORCID iD (0000-0002-xxxx-xxxx) or Google sub
    display_name VARCHAR(255),
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY idx_provider (provider, provider_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- User Categories Table
-- Named list buckets per user (Starred list + custom lists)
-- ============================================================================
CREATE TABLE user_categories (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    user_id    INT NOT NULL,
    name       VARCHAR(100) NOT NULL,
    is_starred TINYINT(1)   NOT NULL DEFAULT 0,
    created_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY idx_user_cat_name (user_id, name),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Watched Keywords Table
-- Users can watch keywords to get a personalised feed
-- ============================================================================
CREATE TABLE user_watched_keywords (
    user_id    INT NOT NULL,
    keyword_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, keyword_id),
    FOREIGN KEY (user_id)    REFERENCES users(id)    ON DELETE CASCADE,
    FOREIGN KEY (keyword_id) REFERENCES keywords(id) ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Watched Authors Table
-- Users can watch authors to get a personalised feed
-- ============================================================================
CREATE TABLE user_watched_authors (
    user_id   INT NOT NULL,
    author_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, author_id),
    FOREIGN KEY (user_id)   REFERENCES users(id)    ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES authors(id)  ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- User Lists Table
-- Personal paper lists (Favorites, To read, etc.) linked to a user
-- ============================================================================
CREATE TABLE user_lists (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    category_id INT NOT NULL,
    paper_id    INT NOT NULL,
    added_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY idx_user_list_paper (category_id, paper_id),
    INDEX idx_user_list_paper_lookup (paper_id, category_id),
    FOREIGN KEY (category_id) REFERENCES user_categories(id) ON DELETE CASCADE,
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Persisted Homepage Statistics
-- Created by schema/migrations, never as a web-process startup side effect
-- ============================================================================
CREATE TABLE site_stats (
    id                  TINYINT NOT NULL DEFAULT 1,
    paper_count         INT     NOT NULL DEFAULT 0,
    author_count        INT     NOT NULL DEFAULT 0,
    latest_date         DATE,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    cache_dirty_at      DATETIME NULL DEFAULT NULL,
    cache_rebuild_after DATETIME NULL DEFAULT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO site_stats (id, paper_count, author_count, latest_date)
SELECT 1, COUNT(*), (SELECT COUNT(*) FROM authors), MAX(published_date)
FROM papers;

-- ============================================================================
-- Hexagon works (hexagonmath.org), kept apart from arXiv `papers` because
-- Hexagon identifiers share the arXiv YYMM.NNNNN shape. See migrate_hexagon_works.sql.
-- ============================================================================
CREATE TABLE hexagon_works (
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
CREATE TABLE hexagon_fetch_state (
    id TINYINT NOT NULL DEFAULT 1,
    complete_through DATETIME NULL DEFAULT NULL,  -- UTC
    last_run_at DATETIME NULL DEFAULT NULL,       -- UTC
    last_run_status VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Automatic tags for Hexagon works use the same curated keyword catalogue.
CREATE TABLE hexagon_work_keywords (
    work_id INT NOT NULL,
    keyword_id INT NOT NULL,
    PRIMARY KEY (work_id, keyword_id),
    KEY idx_hexagon_keyword (keyword_id),
    FOREIGN KEY (work_id) REFERENCES hexagon_works(id) ON DELETE CASCADE,
    FOREIGN KEY (keyword_id) REFERENCES keywords(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
