-- ================================================================
-- Dental AI Voice Agent — Database Schema
-- PostgreSQL initialization script
-- ================================================================

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ================================================================
-- Call Logs — every AI-handled call
-- ================================================================
CREATE TABLE IF NOT EXISTS call_logs (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    caller_number   VARCHAR(20) NOT NULL,
    call_start      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    call_end        TIMESTAMP WITH TIME ZONE,
    duration_seconds INTEGER,
    call_reason     VARCHAR(100),
    outcome         VARCHAR(50) NOT NULL DEFAULT 'in_progress',
    -- outcomes: booked, voicemail, escalated, callback_requested, general_inquiry, abandoned
    summary         TEXT,
    transcript      TEXT,
    appointment_id  VARCHAR(100),
    sms_sent        BOOLEAN DEFAULT FALSE,
    escalation_level VARCHAR(20),
    -- escalation: none, urgent, same_day, next_day, er_referral
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_call_logs_start ON call_logs(call_start);
CREATE INDEX idx_call_logs_outcome ON call_logs(outcome);
CREATE INDEX idx_call_logs_caller ON call_logs(caller_number);

-- ================================================================
-- Conversation States — audit trail of state transitions
-- ================================================================
CREATE TABLE IF NOT EXISTS conversation_states (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    call_id         UUID NOT NULL REFERENCES call_logs(id) ON DELETE CASCADE,
    from_state      VARCHAR(50),
    to_state        VARCHAR(50) NOT NULL,
    trigger_event   VARCHAR(100),
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_conv_states_call ON conversation_states(call_id);
CREATE INDEX idx_conv_states_time ON conversation_states(created_at);

-- ================================================================
-- Tool Invocations — audit trail of LLM tool calls
-- ================================================================
CREATE TABLE IF NOT EXISTS tool_invocations (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    call_id         UUID NOT NULL REFERENCES call_logs(id) ON DELETE CASCADE,
    tool_name       VARCHAR(100) NOT NULL,
    parameters      JSONB DEFAULT '{}',
    result          JSONB DEFAULT '{}',
    success         BOOLEAN NOT NULL DEFAULT TRUE,
    error_message   TEXT,
    duration_ms     INTEGER,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_tool_invocations_call ON tool_invocations(call_id);
CREATE INDEX idx_tool_invocations_name ON tool_invocations(tool_name);

-- ================================================================
-- SMS Log — record of all sent messages
-- ================================================================
CREATE TABLE IF NOT EXISTS sms_log (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    call_id         UUID REFERENCES call_logs(id) ON DELETE SET NULL,
    to_number       VARCHAR(20) NOT NULL,
    from_number     VARCHAR(20) NOT NULL,
    template_name   VARCHAR(50) NOT NULL,
    -- template_name: confirmation, cancellation, reminder
    provider        VARCHAR(20) NOT NULL,
    provider_msg_id VARCHAR(100),
    status          VARCHAR(20) NOT NULL DEFAULT 'sent',
    -- status: sent, delivered, failed
    error_message   TEXT,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- NOTE: SMS content is NOT stored to protect PHI

CREATE INDEX idx_sms_log_call ON sms_log(call_id);
CREATE INDEX idx_sms_log_time ON sms_log(created_at);

-- ================================================================
-- Emergency Escalations — urgent callbacks for dentist
-- ================================================================
CREATE TABLE IF NOT EXISTS emergency_escalations (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    call_id         UUID REFERENCES call_logs(id) ON DELETE SET NULL,
    patient_name    VARCHAR(200) NOT NULL,
    patient_phone   VARCHAR(20) NOT NULL,
    severity        VARCHAR(20) NOT NULL,
    -- severity: urgent, same_day, next_day, er_referral
    description     TEXT,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    -- status: pending, acknowledged, resolved
    acknowledged_by VARCHAR(200),
    acknowledged_at TIMESTAMP WITH TIME ZONE,
    resolved_at     TIMESTAMP WITH TIME ZONE,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_escalations_status ON emergency_escalations(status);
CREATE INDEX idx_escalations_severity ON emergency_escalations(severity);

-- ================================================================
-- Callback Requests — human callback requests
-- ================================================================
CREATE TABLE IF NOT EXISTS callback_requests (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    call_id         UUID REFERENCES call_logs(id) ON DELETE SET NULL,
    patient_name    VARCHAR(200) NOT NULL,
    patient_phone   VARCHAR(20) NOT NULL,
    reason          TEXT,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    -- status: pending, completed, no_answer
    completed_by    VARCHAR(200),
    completed_at    TIMESTAMP WITH TIME ZONE,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_callbacks_status ON callback_requests(status);

-- ================================================================
-- Dashboard Users — admin authentication
-- ================================================================
CREATE TABLE IF NOT EXISTS dashboard_users (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username        VARCHAR(100) UNIQUE NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    display_name    VARCHAR(200),
    role            VARCHAR(20) NOT NULL DEFAULT 'staff',
    -- role: admin, staff
    is_active       BOOLEAN DEFAULT TRUE,
    last_login      TIMESTAMP WITH TIME ZONE,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ================================================================
-- Audit Trail — immutable log of all data modifications
-- ================================================================
CREATE TABLE IF NOT EXISTS audit_trail (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    table_name      VARCHAR(100) NOT NULL,
    record_id       VARCHAR(100) NOT NULL,
    action          VARCHAR(20) NOT NULL,
    -- action: INSERT, UPDATE, DELETE
    old_values      JSONB,
    new_values      JSONB,
    performed_by    VARCHAR(200) DEFAULT 'system',
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_table ON audit_trail(table_name);
CREATE INDEX idx_audit_time ON audit_trail(created_at);
CREATE INDEX idx_audit_record ON audit_trail(record_id);

-- ================================================================
-- Audit trigger function
-- ================================================================
CREATE OR REPLACE FUNCTION audit_trigger_func()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO audit_trail (table_name, record_id, action, new_values)
        VALUES (TG_TABLE_NAME, NEW.id::TEXT, 'INSERT', to_jsonb(NEW));
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO audit_trail (table_name, record_id, action, old_values, new_values)
        VALUES (TG_TABLE_NAME, NEW.id::TEXT, 'UPDATE', to_jsonb(OLD), to_jsonb(NEW));
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO audit_trail (table_name, record_id, action, old_values)
        VALUES (TG_TABLE_NAME, OLD.id::TEXT, 'DELETE', to_jsonb(OLD));
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Apply audit triggers to key tables
CREATE TRIGGER audit_call_logs
    AFTER INSERT OR UPDATE OR DELETE ON call_logs
    FOR EACH ROW EXECUTE FUNCTION audit_trigger_func();

CREATE TRIGGER audit_sms_log
    AFTER INSERT OR UPDATE OR DELETE ON sms_log
    FOR EACH ROW EXECUTE FUNCTION audit_trigger_func();

CREATE TRIGGER audit_escalations
    AFTER INSERT OR UPDATE OR DELETE ON emergency_escalations
    FOR EACH ROW EXECUTE FUNCTION audit_trigger_func();

CREATE TRIGGER audit_callbacks
    AFTER INSERT OR UPDATE OR DELETE ON callback_requests
    FOR EACH ROW EXECUTE FUNCTION audit_trigger_func();
