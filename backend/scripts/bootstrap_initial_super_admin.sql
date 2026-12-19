-- Run once in saas_plateform_db as a PostgreSQL administrator after migrations.
-- Delete this file after use; it contains the initial password hash.
DO $bootstrap$
DECLARE
    bootstrap_email CONSTANT TEXT := 'abhi2050sri@gmail.com';
    bootstrap_name CONSTANT TEXT := 'Abhilash Srivastava';
    bootstrap_password_hash CONSTANT TEXT :=
        '$argon2id$v=19$m=65536,t=3,p=2$8QrXIfSOA1ap90swLq7nPg$wZ1SEdmgBC/TTGEK15sQKREQ9DkFTUIw72GcQeNQV3E';
    bootstrap_user_id UUID;
BEGIN
    IF current_database() <> 'saas_plateform_db' THEN
        RAISE EXCEPTION 'Wrong database: expected saas_plateform_db, connected to %',
            current_database();
    END IF;

    IF EXISTS (
        SELECT 1
        FROM users
        WHERE normalized_email = bootstrap_email
    ) THEN
        RAISE EXCEPTION 'User % already exists; refusing to alter it', bootstrap_email;
    END IF;

    INSERT INTO users (normalized_email, display_name, status, password_hash)
    VALUES (bootstrap_email, bootstrap_name, 'active', bootstrap_password_hash)
    RETURNING id INTO bootstrap_user_id;

    INSERT INTO platform_admin_grants (user_id, status)
    VALUES (bootstrap_user_id, 'active');

    INSERT INTO security_audit_logs (user_id, action, details)
    VALUES (
        bootstrap_user_id,
        'platform_admin.bootstrap_granted',
        jsonb_build_object('method', 'one_time_database_bootstrap')
    );
END;
$bootstrap$;
