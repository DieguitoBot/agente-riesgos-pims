-- Solo DBA, revisión manual. No contiene contraseñas ni se ejecuta al arrancar.
-- No modifica roles ajenos, public, core ni otros esquemas.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='pims_riesgos_mantenimiento') THEN
    CREATE ROLE pims_riesgos_mantenimiento LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='pims_riesgos_app') THEN
    CREATE ROLE pims_riesgos_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('pims_riesgos_app','pims_riesgos_mantenimiento')
             AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)) THEN
    RAISE EXCEPTION 'Identidad de riesgos con privilegios excesivos';
  END IF;
END $$;
GRANT CONNECT ON DATABASE pims TO pims_riesgos_app, pims_riesgos_mantenimiento;
-- Si riesgos ya está reservado por otro propietario: revisión DBA antes de continuar.
CREATE SCHEMA IF NOT EXISTS riesgos AUTHORIZATION pims_riesgos_mantenimiento;
REVOKE ALL ON SCHEMA riesgos FROM PUBLIC;
REVOKE CREATE ON SCHEMA riesgos FROM pims_riesgos_app;
ALTER ROLE pims_riesgos_app IN DATABASE pims SET search_path=pg_catalog,riesgos;
ALTER ROLE pims_riesgos_mantenimiento IN DATABASE pims SET search_path=pg_catalog,riesgos;
-- Configurar contraseñas SCRAM por canal privado después de revisar el inventario
-- de membresías, permisos heredados y propietario del esquema. Sin contraseña
-- nueva, las cuentas creadas aquí no pueden autenticarse por SCRAM.
