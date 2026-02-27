-- ================================================================
-- Local Calendar Backend — Seed Data
-- Sample providers and office hours for demo/testing
-- ================================================================

-- Providers
INSERT OR IGNORE INTO providers (id, name, title, specialties) VALUES
    ('prov_smith', 'Dr. Smith', 'DDS', '["general","cosmetic","implants"]'),
    ('prov_jones', 'Dr. Jones', 'DDS', '["general","pediatric","orthodontics"]'),
    ('prov_sarah', 'Sarah', 'RDH', '["cleanings","periodontal"]'),
    ('prov_mike', 'Mike', 'RDH', '["cleanings","sealants"]');

-- Operatories
INSERT OR IGNORE INTO operatories (id, name, provider_id) VALUES
    ('op_1', 'Operatory 1', NULL),
    ('op_2', 'Operatory 2', NULL);

-- Office Hours: Monday (0) through Thursday (3): 8:00–17:00
-- Friday (4): 8:00–14:00
-- Saturday (5) and Sunday (6): closed (no entries)

-- Dr. Smith
INSERT OR IGNORE INTO office_hours (provider_id, day_of_week, open_time, close_time) VALUES
    ('prov_smith', 0, '08:00', '17:00'),
    ('prov_smith', 1, '08:00', '17:00'),
    ('prov_smith', 2, '08:00', '17:00'),
    ('prov_smith', 3, '08:00', '17:00'),
    ('prov_smith', 4, '08:00', '14:00');

-- Dr. Jones
INSERT OR IGNORE INTO office_hours (provider_id, day_of_week, open_time, close_time) VALUES
    ('prov_jones', 0, '08:00', '17:00'),
    ('prov_jones', 1, '08:00', '17:00'),
    ('prov_jones', 2, '08:00', '17:00'),
    ('prov_jones', 3, '08:00', '17:00'),
    ('prov_jones', 4, '08:00', '14:00');

-- Sarah (Hygienist)
INSERT OR IGNORE INTO office_hours (provider_id, day_of_week, open_time, close_time) VALUES
    ('prov_sarah', 0, '08:00', '17:00'),
    ('prov_sarah', 1, '08:00', '17:00'),
    ('prov_sarah', 2, '08:00', '17:00'),
    ('prov_sarah', 3, '08:00', '17:00'),
    ('prov_sarah', 4, '08:00', '14:00');

-- Mike (Hygienist)
INSERT OR IGNORE INTO office_hours (provider_id, day_of_week, open_time, close_time) VALUES
    ('prov_mike', 0, '08:00', '17:00'),
    ('prov_mike', 1, '08:00', '17:00'),
    ('prov_mike', 2, '08:00', '17:00'),
    ('prov_mike', 3, '08:00', '17:00'),
    ('prov_mike', 4, '08:00', '14:00');
