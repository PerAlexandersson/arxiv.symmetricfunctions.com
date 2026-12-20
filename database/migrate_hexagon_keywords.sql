-- Automatic keyword assignments for Hexagon works, isolated from paper_keywords.
-- Apply after migrate_hexagon_works.sql. This migration is additive and idempotent.
CREATE TABLE IF NOT EXISTS hexagon_work_keywords (
    work_id INT NOT NULL,
    keyword_id INT NOT NULL,
    PRIMARY KEY (work_id, keyword_id),
    KEY idx_hexagon_keyword (keyword_id),
    FOREIGN KEY (work_id) REFERENCES hexagon_works(id) ON DELETE CASCADE,
    FOREIGN KEY (keyword_id) REFERENCES keywords(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
