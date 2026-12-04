CREATE TABLE IF NOT EXISTS predictions (
    id                 BIGSERIAL PRIMARY KEY,
    prediction_id      VARCHAR(40) UNIQUE NOT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    image_key          VARCHAR(255) NOT NULL,
    image_width        INT,
    image_height       INT,
    predicted_class    VARCHAR(16) NOT NULL,
    confidence         REAL NOT NULL,
    prediction_entropy REAL,
    confidence_margin  REAL,
    temperature        REAL NOT NULL DEFAULT 1.0,
    top_k              JSONB NOT NULL,
    latency_ms         INT,
    model_version      VARCHAR(64) NOT NULL,
    data_version       VARCHAR(64),
    is_low_confidence  BOOLEAN NOT NULL DEFAULT false,
    is_drift_suspected BOOLEAN NOT NULL DEFAULT false,
    brightness_score   REAL,
    blur_score         REAL,
    source             VARCHAR(16) NOT NULL DEFAULT 'web',
    correlation_id     VARCHAR(64)
);

ALTER TABLE predictions ADD COLUMN IF NOT EXISTS prediction_entropy REAL;
ALTER TABLE predictions ADD COLUMN IF NOT EXISTS confidence_margin REAL;
ALTER TABLE predictions ADD COLUMN IF NOT EXISTS temperature REAL NOT NULL DEFAULT 1.0;
ALTER TABLE predictions ADD COLUMN IF NOT EXISTS submitted_by BIGINT;

CREATE INDEX IF NOT EXISTS idx_pred_submitter_created ON predictions (submitted_by, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_pred_created ON predictions (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_pred_class   ON predictions (predicted_class);
CREATE INDEX IF NOT EXISTS idx_pred_model   ON predictions (model_version);
CREATE INDEX IF NOT EXISTS idx_pred_lowconf ON predictions (is_low_confidence) WHERE is_low_confidence;

CREATE TABLE IF NOT EXISTS reviews (
    id                   BIGSERIAL PRIMARY KEY,
    prediction_id        VARCHAR(40) NOT NULL UNIQUE REFERENCES predictions(prediction_id),
    review_label         VARCHAR(16),
    review_status        VARCHAR(16) NOT NULL DEFAULT 'pending',
    reviewer             VARCHAR(64),
    reviewed_at          TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    used_in_data_version VARCHAR(64)
);

CREATE INDEX IF NOT EXISTS idx_review_status ON reviews (review_status);

CREATE TABLE IF NOT EXISTS system_config (
    key        VARCHAR(64) PRIMARY KEY,
    value      JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_by VARCHAR(64)
);

CREATE TABLE IF NOT EXISTS retraining_runs (
    id             BIGSERIAL PRIMARY KEY,
    triggered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    trigger_reason VARCHAR(16) NOT NULL,
    mode           VARCHAR(16) NOT NULL,
    reviewed_count INT,
    production_tag VARCHAR(64),
    candidate_tag  VARCHAR(64),
    gate_passed    BOOLEAN,
    promoted       BOOLEAN,
    detail         JSONB
);

CREATE INDEX IF NOT EXISTS idx_runs_time ON retraining_runs (triggered_at DESC);

CREATE TABLE IF NOT EXISTS users (
    id            BIGSERIAL PRIMARY KEY,
    username      VARCHAR(64) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(16) NOT NULL DEFAULT 'doctor',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);


ALTER TABLE users ADD COLUMN IF NOT EXISTS auth_version BIGINT NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS lesion_cases (
    id                  UUID PRIMARY KEY,
    case_code           VARCHAR(24) NOT NULL UNIQUE,
    patient_code        VARCHAR(32) NOT NULL,
    lesion_location     VARCHAR(100) NOT NULL,
    referral_reason     VARCHAR(500) NOT NULL,
    submitted_by        BIGINT NOT NULL,
    submitted_by_name   VARCHAR(64) NOT NULL,
    status              VARCHAR(16) NOT NULL DEFAULT 'draft'
                        CHECK (status IN ('draft', 'submitted', 'in_review', 'needs_info', 'completed')),
    supplement_request  VARCHAR(500),
    clinical_assessment VARCHAR(16),
    clinical_label      VARCHAR(16),
    clinical_note       VARCHAR(1000),
    next_action         VARCHAR(24),
    reviewed_by         VARCHAR(64),
    reviewed_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_lesion_cases_submitter_updated
ON lesion_cases (submitted_by, updated_at DESC);

CREATE TABLE IF NOT EXISTS lesion_case_images (
    id            UUID PRIMARY KEY,
    case_id       UUID NOT NULL REFERENCES lesion_cases(id),
    object_key    VARCHAR(255) NOT NULL UNIQUE,
    content_type  VARCHAR(32) NOT NULL,
    image_type    VARCHAR(16) NOT NULL
                  CHECK (image_type IN ('locator', 'closeup', 'dermoscopic')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_lesion_case_images_case ON lesion_case_images (case_id, created_at);

CREATE TABLE IF NOT EXISTS lesion_case_events (
    id            BIGSERIAL PRIMARY KEY,
    case_id       UUID NOT NULL REFERENCES lesion_cases(id),
    event         VARCHAR(24) NOT NULL,
    actor         VARCHAR(64) NOT NULL,
    note          VARCHAR(1000),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_lesion_case_events_case ON lesion_case_events (case_id, id);
ALTER TABLE predictions ADD COLUMN IF NOT EXISTS case_image_id UUID REFERENCES lesion_case_images(id);
CREATE INDEX IF NOT EXISTS idx_pred_case_image ON predictions (case_image_id, created_at DESC)
WHERE case_image_id IS NOT NULL;
