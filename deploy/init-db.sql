-- Runs once in the unprivileged application's database, as the bootstrap role.
\set ON_ERROR_STOP on
DO $init$
DECLARE
  app_password text := btrim(pg_read_file('/run/bootstrap/app_db'), E' \t\r\n');
BEGIN
  IF length(app_password) < 40 THEN
    RAISE EXCEPTION 'invalid bootstrap secret';
  END IF;
  EXECUTE format('CREATE ROLE premium LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD %L', app_password);
END;
$init$;
REVOKE ALL ON DATABASE premium FROM PUBLIC;
GRANT CONNECT ON DATABASE premium TO premium;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO premium;
