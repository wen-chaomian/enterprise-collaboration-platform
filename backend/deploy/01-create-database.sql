-- The official PostgreSQL image runs this only on a new data volume.
-- This password is for the database role, independent of the web administrator.
\getenv app_password POSTGRES_PASSWORD
CREATE ROLE after_sales LOGIN PASSWORD :'app_password';
CREATE DATABASE after_sales OWNER after_sales;
