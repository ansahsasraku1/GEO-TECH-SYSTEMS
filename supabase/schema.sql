CREATE SEQUENCE IF NOT EXISTS public.users_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.customers_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.instruments_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.jobs_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.status_log_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.expected_visits_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.attendance_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.overtime_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.overtime_staff_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.attendance_corrections_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.activity_log_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.messages_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.message_reads_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.job_cards_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.waybills_id_seq;
CREATE SEQUENCE IF NOT EXISTS public.auto_messages_id_seq;

CREATE TABLE IF NOT EXISTS public.users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    department TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    pin TEXT NOT NULL CHECK (pin LIKE 'pbkdf2_sha256$%'),
    active TEXT NOT NULL CHECK (active IN ('Yes', 'No')),
    created_at TIMESTAMP WITHOUT TIME ZONE
);

ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS department TEXT NOT NULL DEFAULT '';
ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS phone TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS public.customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    company TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITHOUT TIME ZONE
);

CREATE TABLE IF NOT EXISTS public.instruments (
    instrument_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    serial_number TEXT NOT NULL,
    instrument_type TEXT NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT instruments_customer_fk
        FOREIGN KEY (customer_id) REFERENCES public.customers(customer_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS instruments_customer_serial_uidx
    ON public.instruments (serial_number, customer_id);
CREATE UNIQUE INDEX IF NOT EXISTS instruments_id_customer_serial_uidx
    ON public.instruments (instrument_id, customer_id, serial_number);

CREATE TABLE IF NOT EXISTS public.jobs (
    job_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    instrument_id TEXT NOT NULL,
    serial_number TEXT NOT NULL DEFAULT '',
    reason_type TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    logged_by TEXT NOT NULL DEFAULT '',
    logged_at TIMESTAMP WITHOUT TIME ZONE,
    finished_at TIMESTAMP WITHOUT TIME ZONE,
    finished_by TEXT NOT NULL DEFAULT '',
    email_sent_at TIMESTAMP WITHOUT TIME ZONE,
    next_service_date DATE,
    service_interval_months INTEGER,
    CONSTRAINT jobs_customer_fk
        FOREIGN KEY (customer_id) REFERENCES public.customers(customer_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT jobs_instrument_fk
        FOREIGN KEY (instrument_id) REFERENCES public.instruments(instrument_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT jobs_instrument_customer_serial_fk
        FOREIGN KEY (instrument_id, customer_id, serial_number)
        REFERENCES public.instruments(instrument_id, customer_id, serial_number)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS public.status_log (
    log_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    serial_number TEXT NOT NULL DEFAULT '',
    old_status TEXT NOT NULL DEFAULT '',
    new_status TEXT NOT NULL DEFAULT '',
    changed_by TEXT NOT NULL DEFAULT '',
    changed_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT status_log_job_fk
        FOREIGN KEY (job_id) REFERENCES public.jobs(job_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS public.expected_visits (
    serial_number TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    expected_date DATE,
    updated_by TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT expected_visits_customer_fk
        FOREIGN KEY (customer_id) REFERENCES public.customers(customer_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT expected_visits_instrument_fk
        FOREIGN KEY (serial_number, customer_id)
        REFERENCES public.instruments(serial_number, customer_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS public.attendance (
    att_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    username TEXT NOT NULL DEFAULT '',
    date DATE NOT NULL,
    sign_in_time TIME WITHOUT TIME ZONE,
    sign_out_time TIME WITHOUT TIME ZONE,
    sign_in_ip TEXT NOT NULL DEFAULT '',
    sign_out_ip TEXT NOT NULL DEFAULT '',
    device TEXT NOT NULL DEFAULT '',
    sign_in_distance_m DOUBLE PRECISION,
    sign_in_accuracy_m DOUBLE PRECISION,
    sign_out_distance_m DOUBLE PRECISION,
    sign_out_accuracy_m DOUBLE PRECISION,
    session_type TEXT NOT NULL DEFAULT 'Regular',
    overtime_id TEXT NOT NULL DEFAULT '',
    effective_start TIME WITHOUT TIME ZONE,
    sign_out_method TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    CONSTRAINT attendance_user_fk
        FOREIGN KEY (user_id) REFERENCES public.users(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

-- Upgrades for databases created before overtime and auto sign-out existed.
ALTER TABLE public.attendance
    ADD COLUMN IF NOT EXISTS session_type TEXT NOT NULL DEFAULT 'Regular';
ALTER TABLE public.attendance
    ADD COLUMN IF NOT EXISTS overtime_id TEXT NOT NULL DEFAULT '';
ALTER TABLE public.attendance
    ADD COLUMN IF NOT EXISTS effective_start TIME WITHOUT TIME ZONE;
ALTER TABLE public.attendance
    ADD COLUMN IF NOT EXISTS sign_out_method TEXT NOT NULL DEFAULT '';
ALTER TABLE public.attendance
    ADD COLUMN IF NOT EXISTS note TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS public.overtime (
    ot_id TEXT PRIMARY KEY,
    date DATE NOT NULL,
    start_time TIME WITHOUT TIME ZONE NOT NULL,
    end_time TIME WITHOUT TIME ZONE NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Scheduled'
        CHECK (status IN ('Scheduled', 'Cancelled')),
    created_by TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITHOUT TIME ZONE,
    cancelled_by TEXT NOT NULL DEFAULT '',
    cancelled_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT overtime_window_check CHECK (end_time > start_time)
);

CREATE TABLE IF NOT EXISTS public.overtime_staff (
    assign_id TEXT PRIMARY KEY,
    ot_id TEXT NOT NULL REFERENCES public.overtime(ot_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES public.users(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    active TEXT NOT NULL DEFAULT 'Yes' CHECK (active IN ('Yes', 'No')),
    added_by TEXT NOT NULL DEFAULT '',
    added_at TIMESTAMP WITHOUT TIME ZONE,
    removed_by TEXT NOT NULL DEFAULT '',
    removed_at TIMESTAMP WITHOUT TIME ZONE
);

CREATE TABLE IF NOT EXISTS public.attendance_corrections (
    corr_id TEXT PRIMARY KEY,
    att_id TEXT NOT NULL DEFAULT '',
    user_id TEXT NOT NULL REFERENCES public.users(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    date DATE NOT NULL,
    original_sign_in TIME WITHOUT TIME ZONE,
    original_sign_out TIME WITHOUT TIME ZONE,
    new_sign_in TIME WITHOUT TIME ZONE,
    new_sign_out TIME WITHOUT TIME ZONE,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Pending'
        CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Cancelled')),
    requested_by TEXT NOT NULL DEFAULT '',
    requested_by_id TEXT NOT NULL DEFAULT '',
    requested_at TIMESTAMP WITHOUT TIME ZONE,
    reviewed_by TEXT NOT NULL DEFAULT '',
    reviewed_by_id TEXT NOT NULL DEFAULT '',
    reviewed_at TIMESTAMP WITHOUT TIME ZONE,
    review_note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS public.activity_log (
    log_id TEXT PRIMARY KEY,
    timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    user_id TEXT NOT NULL DEFAULT '',
    username TEXT NOT NULL DEFAULT '',
    full_name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '',
    record_table TEXT NOT NULL DEFAULT '',
    record_id TEXT NOT NULL DEFAULT ''
);

-- Job cards, waybills, and the extra instrument / visit details (December 2026).
ALTER TABLE public.customers ADD COLUMN IF NOT EXISTS address TEXT NOT NULL DEFAULT '';
ALTER TABLE public.instruments ADD COLUMN IF NOT EXISTS brand TEXT NOT NULL DEFAULT '';
ALTER TABLE public.instruments ADD COLUMN IF NOT EXISTS model TEXT NOT NULL DEFAULT '';
ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS card_id TEXT NOT NULL DEFAULT '';
ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS accessories TEXT NOT NULL DEFAULT '';
ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS faults TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS public.job_cards (
    card_id TEXT PRIMARY KEY,
    card_no INTEGER NOT NULL,
    date DATE,
    customer_id TEXT NOT NULL REFERENCES public.customers(customer_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    customer_name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    contact_person TEXT NOT NULL DEFAULT '',
    order_no TEXT NOT NULL DEFAULT '',
    prepared_by TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITHOUT TIME ZONE,
    created_by TEXT NOT NULL DEFAULT '',
    printed_at TIMESTAMP WITHOUT TIME ZONE
);
CREATE UNIQUE INDEX IF NOT EXISTS job_cards_no_uidx ON public.job_cards (card_no);

CREATE TABLE IF NOT EXISTS public.waybills (
    waybill_id TEXT PRIMARY KEY,
    waybill_no INTEGER NOT NULL,
    date DATE,
    card_id TEXT NOT NULL DEFAULT '',
    customer_id TEXT NOT NULL DEFAULT '',
    to_name TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    driver_name TEXT NOT NULL DEFAULT '',
    lpo_no TEXT NOT NULL DEFAULT '',
    vehicle_no TEXT NOT NULL DEFAULT '',
    items TEXT NOT NULL DEFAULT '[]',
    dispatched_by TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITHOUT TIME ZONE,
    created_by TEXT NOT NULL DEFAULT '',
    printed_at TIMESTAMP WITHOUT TIME ZONE
);
CREATE UNIQUE INDEX IF NOT EXISTS waybills_no_uidx ON public.waybills (waybill_no);

-- New accounts start with the default PIN and must choose their own at first login.
ALTER TABLE public.users ADD COLUMN IF NOT EXISTS pin_must_change TEXT NOT NULL DEFAULT '';

-- Collection hand-over and automatic customer messages (December 2026).
ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS collected_at TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS collected_by TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS public.auto_messages (
    am_id TEXT PRIMARY KEY,
    created_at TIMESTAMP WITHOUT TIME ZONE,
    kind TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL DEFAULT '',
    job_id TEXT NOT NULL DEFAULT '',
    card_id TEXT NOT NULL DEFAULT '',
    customer_id TEXT NOT NULL DEFAULT '',
    serial_number TEXT NOT NULL DEFAULT '',
    channels TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT ''
);
-- One automatic message per job, kind and stage: never send the same reminder twice.
CREATE UNIQUE INDEX IF NOT EXISTS auto_messages_once_uidx
    ON public.auto_messages (kind, stage, job_id, card_id);

CREATE TABLE IF NOT EXISTS public.messages (
    msg_id TEXT PRIMARY KEY,
    sent_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    sender_id TEXT NOT NULL DEFAULT '',
    sender_name TEXT NOT NULL DEFAULT '',
    recipient_id TEXT NOT NULL,          -- a user_id, or 'ALL' for everyone
    recipient_name TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS public.message_reads (
    read_id TEXT PRIMARY KEY,
    msg_id TEXT NOT NULL REFERENCES public.messages(msg_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    read_at TIMESTAMP WITHOUT TIME ZONE
);

CREATE TABLE IF NOT EXISTS public.app_settings (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS public.estimates (
    estimate_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS public.reminder_logs (
    log_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS public.app_assets (
    asset_key TEXT PRIMARY KEY,
    content_type TEXT NOT NULL,
    data BYTEA NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

DO $$
DECLARE
    item RECORD;
    old_type TEXT;
BEGIN
    FOR item IN
        SELECT * FROM (VALUES
            ('users', 'created_at', 'timestamp without time zone', TRUE),
            ('customers', 'created_at', 'timestamp without time zone', TRUE),
            ('instruments', 'created_at', 'timestamp without time zone', TRUE),
            ('jobs', 'logged_at', 'timestamp without time zone', TRUE),
            ('jobs', 'finished_at', 'timestamp without time zone', TRUE),
            ('jobs', 'email_sent_at', 'timestamp without time zone', TRUE),
            ('jobs', 'next_service_date', 'date', TRUE),
            ('jobs', 'service_interval_months', 'integer', TRUE),
            ('status_log', 'changed_at', 'timestamp without time zone', TRUE),
            ('expected_visits', 'expected_date', 'date', TRUE),
            ('expected_visits', 'updated_at', 'timestamp without time zone', TRUE),
            ('attendance', 'date', 'date', FALSE),
            ('attendance', 'sign_in_time', 'time without time zone', TRUE),
            ('attendance', 'sign_out_time', 'time without time zone', TRUE),
            ('attendance', 'sign_in_distance_m', 'double precision', TRUE),
            ('attendance', 'sign_in_accuracy_m', 'double precision', TRUE),
            ('attendance', 'sign_out_distance_m', 'double precision', TRUE),
            ('attendance', 'sign_out_accuracy_m', 'double precision', TRUE)
        ) AS column_types(table_name, column_name, pg_type, nullable)
    LOOP
        SELECT data_type INTO old_type
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = item.table_name
          AND column_name = item.column_name;

        IF old_type IN ('text', 'character varying') THEN
            EXECUTE format(
                'ALTER TABLE public.%I ALTER COLUMN %I DROP DEFAULT',
                item.table_name, item.column_name
            );
            EXECUTE format(
                'ALTER TABLE public.%I ALTER COLUMN %I TYPE %s '
                'USING NULLIF(BTRIM(%I::text), '''')::%s',
                item.table_name, item.column_name, item.pg_type,
                item.column_name, item.pg_type
            );
        END IF;

        IF item.nullable THEN
            EXECUTE format(
                'ALTER TABLE public.%I ALTER COLUMN %I DROP NOT NULL',
                item.table_name, item.column_name
            );
        END IF;
    END LOOP;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'instruments_customer_fk'
          AND conrelid = 'public.instruments'::regclass
    ) THEN
        ALTER TABLE public.instruments
            ADD CONSTRAINT instruments_customer_fk
            FOREIGN KEY (customer_id) REFERENCES public.customers(customer_id)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'jobs_customer_fk'
          AND conrelid = 'public.jobs'::regclass
    ) THEN
        ALTER TABLE public.jobs
            ADD CONSTRAINT jobs_customer_fk
            FOREIGN KEY (customer_id) REFERENCES public.customers(customer_id)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'jobs_instrument_fk'
          AND conrelid = 'public.jobs'::regclass
    ) THEN
        ALTER TABLE public.jobs
            ADD CONSTRAINT jobs_instrument_fk
            FOREIGN KEY (instrument_id) REFERENCES public.instruments(instrument_id)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'jobs_instrument_customer_serial_fk'
          AND conrelid = 'public.jobs'::regclass
    ) THEN
        ALTER TABLE public.jobs
            ADD CONSTRAINT jobs_instrument_customer_serial_fk
            FOREIGN KEY (instrument_id, customer_id, serial_number)
            REFERENCES public.instruments(instrument_id, customer_id, serial_number)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'status_log_job_fk'
          AND conrelid = 'public.status_log'::regclass
    ) THEN
        ALTER TABLE public.status_log
            ADD CONSTRAINT status_log_job_fk
            FOREIGN KEY (job_id) REFERENCES public.jobs(job_id)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'expected_visits_customer_fk'
          AND conrelid = 'public.expected_visits'::regclass
    ) THEN
        ALTER TABLE public.expected_visits
            ADD CONSTRAINT expected_visits_customer_fk
            FOREIGN KEY (customer_id) REFERENCES public.customers(customer_id)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'expected_visits_instrument_fk'
          AND conrelid = 'public.expected_visits'::regclass
    ) THEN
        ALTER TABLE public.expected_visits
            ADD CONSTRAINT expected_visits_instrument_fk
            FOREIGN KEY (serial_number, customer_id)
            REFERENCES public.instruments(serial_number, customer_id)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'attendance_user_fk'
          AND conrelid = 'public.attendance'::regclass
    ) THEN
        ALTER TABLE public.attendance
            ADD CONSTRAINT attendance_user_fk
            FOREIGN KEY (user_id) REFERENCES public.users(user_id)
            ON UPDATE CASCADE ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'users_pin_hash_check'
          AND conrelid = 'public.users'::regclass
    ) THEN
        ALTER TABLE public.users
            ADD CONSTRAINT users_pin_hash_check
            CHECK (pin LIKE 'pbkdf2_sha256$%');
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower_uidx
    ON public.users (lower(username));
CREATE UNIQUE INDEX IF NOT EXISTS customers_phone_digits_uidx
    ON public.customers (regexp_replace(phone, '[^0-9]', '', 'g'))
    WHERE phone <> '';
CREATE UNIQUE INDEX IF NOT EXISTS instruments_serial_normalized_uidx
    ON public.instruments (upper(regexp_replace(serial_number, '[[:space:]]', '', 'g')))
    WHERE serial_number <> '';
CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_open_per_instrument_uidx
    ON public.jobs (instrument_id)
    WHERE instrument_id <> '' AND status <> 'Finished';
-- One regular session per person per day; overtime sessions are separate rows.
DROP INDEX IF EXISTS public.attendance_user_date_uidx;
CREATE UNIQUE INDEX IF NOT EXISTS attendance_regular_user_date_uidx
    ON public.attendance (user_id, date)
    WHERE session_type IN ('', 'Regular');
CREATE UNIQUE INDEX IF NOT EXISTS attendance_overtime_user_uidx
    ON public.attendance (overtime_id, user_id)
    WHERE overtime_id <> '';
CREATE UNIQUE INDEX IF NOT EXISTS overtime_staff_ot_user_uidx
    ON public.overtime_staff (ot_id, user_id);
CREATE UNIQUE INDEX IF NOT EXISTS estimates_number_uidx
    ON public.estimates ((data->>'number'))
    WHERE COALESCE(data->>'number', '') <> '';

CREATE INDEX IF NOT EXISTS jobs_customer_id_idx ON public.jobs (customer_id);
CREATE INDEX IF NOT EXISTS jobs_instrument_id_idx ON public.jobs (instrument_id);
CREATE INDEX IF NOT EXISTS status_log_job_changed_idx
    ON public.status_log (job_id, changed_at);
CREATE INDEX IF NOT EXISTS instruments_customer_id_idx
    ON public.instruments (customer_id);
CREATE INDEX IF NOT EXISTS expected_visits_customer_id_idx
    ON public.expected_visits (customer_id);
CREATE INDEX IF NOT EXISTS attendance_user_date_idx
    ON public.attendance (user_id, date);
CREATE INDEX IF NOT EXISTS overtime_date_idx ON public.overtime (date);
CREATE INDEX IF NOT EXISTS corrections_status_idx
    ON public.attendance_corrections (status);
CREATE INDEX IF NOT EXISTS activity_log_timestamp_idx
    ON public.activity_log (timestamp);
CREATE INDEX IF NOT EXISTS messages_recipient_idx ON public.messages (recipient_id, sent_at);
CREATE UNIQUE INDEX IF NOT EXISTS message_reads_msg_user_uidx
    ON public.message_reads (msg_id, user_id);

DO $$
DECLARE
    table_name TEXT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'users', 'customers', 'instruments', 'jobs', 'status_log',
        'expected_visits', 'attendance', 'app_settings', 'estimates',
        'reminder_logs', 'app_assets', 'overtime', 'overtime_staff',
        'attendance_corrections', 'activity_log', 'messages', 'message_reads',
        'job_cards', 'waybills', 'auto_messages'
    ]
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', table_name);
    END LOOP;
END $$;
