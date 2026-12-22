-- Creates the table that records every operation.
-- Run once, as sysdba, in the database that holds your schemas.
-- OPS must match DB_SCHEMA_PREFIX in .env.
WHENEVER SQLERROR EXIT FAILURE

CREATE USER ops NO AUTHENTICATION QUOTA UNLIMITED ON users;

CREATE TABLE ops.operations (
  op_id      NUMBER PRIMARY KEY,
  op_type    VARCHAR2(50),
  start_time VARCHAR2(30),
  end_time   VARCHAR2(30),
  status     VARCHAR2(20),
  logger     VARCHAR2(50)
);

EXIT;