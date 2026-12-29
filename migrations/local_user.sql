-- pgvector is already installed by the isolated bootstrap administrator.
-- psql reads the generated, per-profile hex value from the database container.
\getenv app_password PROOFLINE_DB_PASSWORD
CREATE ROLE proof LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE :"DBNAME" TO proof;
GRANT USAGE, CREATE ON SCHEMA public TO proof;
