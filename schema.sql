USE smartgeoattend;

ALTER TABLE registration_requests
MODIFY COLUMN id VARCHAR(50) NOT NULL;