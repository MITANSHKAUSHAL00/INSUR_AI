"""
Database module for InsurAI — Multi-Agent AI Insurance Claim Assistant.
Handles SQLite initialization, non-destructive migrations, exact paise accounting,
immutable policy snapshots, atomic settlements, and audit history.
"""

import os
import json
import uuid
import sqlite3
import tempfile
from datetime import datetime
from decimal import Decimal

from engines.validation_engine import (
    ValidationError,
    to_paise,
    paise_to_float,
    validate_non_negative_money,
    validate_positive_money,
    validate_percentage,
    validate_date_iso,
    validate_policy_config,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IS_VERCEL = bool(os.environ.get('VERCEL') or os.environ.get('VERCEL_ENV'))
DB_PATH = os.environ.get('INSURAI_DB_PATH') or (
    os.path.join(tempfile.gettempdir(), 'insurai_demo.db')
    if IS_VERCEL
    else os.path.join(BASE_DIR, 'insurance_claims.db')
)


def is_ephemeral_storage() -> bool:
    """Return True when running on Vercel without an external INSURAI_DB_PATH (volatile /tmp SQLite)."""
    return bool(IS_VERCEL and not os.environ.get('INSURAI_DB_PATH'))


def get_db_path() -> str:
    return os.environ.get('INSURAI_DB_PATH') or DB_PATH


def get_connection() -> sqlite3.Connection:
    """Get a SQLite connection with WAL mode and foreign key constraints enabled."""
    db_file = get_db_path()
    parent = os.path.dirname(db_file)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_file, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def ensure_db_ready():
    """Ensure SQLite schema exists on ephemeral cold-start containers without touching existing DBs unnecessarily."""
    db_file = get_db_path()
    if not os.path.exists(db_file) or os.path.getsize(db_file) == 0:
        init_db()


def init_db():
    """Initialize the database schema, apply non-destructive migrations, and seed demo data."""
    conn = get_connection()
    try:
        cursor = conn.cursor()

        # Claims table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_number TEXT UNIQUE NOT NULL,
                customer_name TEXT NOT NULL,
                insurance_type TEXT NOT NULL,
                claim_category TEXT NOT NULL,
                policy_number TEXT NOT NULL,
                incident_date TEXT NOT NULL,
                claimed_amount REAL NOT NULL,
                description TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                risk_level TEXT DEFAULT 'unknown',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Documents table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                upload_path TEXT NOT NULL,
                extracted_text TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (claim_id) REFERENCES claims(id)
            )
        """)

        # Agent results table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agent_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER NOT NULL,
                agent_name TEXT NOT NULL,
                result_data TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (claim_id) REFERENCES claims(id)
            )
        """)

        # Deduplicate before unique index
        cursor.execute("""
            DELETE FROM agent_results
            WHERE id NOT IN (
                SELECT MAX(id) FROM agent_results GROUP BY claim_id, agent_name
            )
        """)
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_results_claim_agent
            ON agent_results(claim_id, agent_name)
        """)

        # Recommendations table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER UNIQUE NOT NULL,
                decision TEXT NOT NULL,
                confidence_score REAL DEFAULT 0.0,
                reasons TEXT NOT NULL,
                summary TEXT DEFAULT '',
                ai_used INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (claim_id) REFERENCES claims(id)
            )
        """)

        # Human reviews table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS human_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER UNIQUE NOT NULL,
                officer_decision TEXT NOT NULL,
                officer_notes TEXT DEFAULT '',
                reviewed_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (claim_id) REFERENCES claims(id)
            )
        """)

        # Policies table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS policies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                policy_number TEXT UNIQUE NOT NULL,
                insurance_type TEXT NOT NULL,
                policy_holder TEXT NOT NULL,
                effective_date TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                coverage_limit REAL NOT NULL,
                remaining_limit REAL NOT NULL,
                deductible REAL DEFAULT 0.0,
                co_pay_percent REAL DEFAULT 0.0,
                waiting_period_days INTEGER DEFAULT 0,
                covered_events TEXT NOT NULL,
                exclusions TEXT NOT NULL,
                sub_limits TEXT NOT NULL,
                conditions TEXT DEFAULT '{}',
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Policy immutable version history
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS policy_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                policy_number TEXT NOT NULL,
                version INTEGER NOT NULL,
                snapshot_json TEXT NOT NULL,
                changed_by TEXT DEFAULT 'system',
                change_reason TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Settlements ledger table (atomic payout disbursement records)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settlements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER NOT NULL,
                policy_number TEXT NOT NULL,
                settlement_reference TEXT UNIQUE NOT NULL,
                settled_amount REAL NOT NULL,
                settled_amount_paise INTEGER NOT NULL,
                approved_by TEXT DEFAULT 'Claims Officer',
                policy_version INTEGER DEFAULT 1,
                analysis_version INTEGER DEFAULT 1,
                status TEXT DEFAULT 'settled',
                notes TEXT DEFAULT '',
                settled_at TEXT DEFAULT (datetime('now')),
                reversed_at TEXT DEFAULT NULL,
                reversal_reason TEXT DEFAULT '',
                FOREIGN KEY (claim_id) REFERENCES claims(id)
            )
        """)

        # Claim audits table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS claim_audits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                changed_fields TEXT DEFAULT '{}',
                audit_note TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (claim_id) REFERENCES claims(id)
            )
        """)

        # Analysis history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS analysis_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER NOT NULL,
                version INTEGER DEFAULT 1,
                status TEXT NOT NULL,
                risk_level TEXT,
                decision TEXT,
                confidence_score REAL,
                reasons TEXT,
                summary TEXT,
                payout_breakdown TEXT,
                agent_results TEXT,
                is_stale INTEGER DEFAULT 0,
                analyzed_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (claim_id) REFERENCES claims(id)
            )
        """)

        # Users table (educational demo role-based auth)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT DEFAULT '',
                role TEXT NOT NULL CHECK(role IN ('customer', 'officer')),
                password_hash TEXT NOT NULL,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Policy assignments table (maps customers to assigned policies)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS policy_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                policy_number TEXT NOT NULL,
                username TEXT NOT NULL,
                assigned_by TEXT DEFAULT 'system',
                created_at TEXT DEFAULT (datetime('now')),
                UNIQUE(policy_number, username)
            )
        """)

        # App settings (holds local HMAC auth secret)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        _run_migrations(cursor)
        conn.commit()

        _seed_sample_claims(cursor, conn)
        _seed_sample_policies(cursor, conn)
        _seed_demo_users_and_assignments(cursor, conn)
        _backfill_paise_and_policy_snapshots(cursor, conn)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _run_migrations(cursor):
    """Apply non-destructive column migrations across existing SQLite tables."""
    def _ensure_cols(table: str, cols: list[tuple[str, str]]):
        cursor.execute(f"PRAGMA table_info({table})")
        existing = {row['name'] for row in cursor.fetchall()}
        for col_name, col_def in cols:
            if col_name not in existing:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")

    _ensure_cols('claims', [
        ('contact_email', "TEXT DEFAULT ''"),
        ('contact_phone', "TEXT DEFAULT ''"),
        ('is_outdated', "INTEGER DEFAULT 0"),
        ('reopened', "INTEGER DEFAULT 0"),
        ('reopened_reason', "TEXT DEFAULT ''"),
        ('reopened_at', "TEXT DEFAULT NULL"),
        ('supported_amount', "REAL DEFAULT 0.0"),
        ('other_reimbursements', "REAL DEFAULT 0.0"),
        ('airline_refund_status', "TEXT DEFAULT 'none'"),
        ('coverage_outcome', "TEXT DEFAULT 'NEEDS MORE INFORMATION'"),
        ('estimated_payout', "REAL DEFAULT 0.0"),
        ('deductible', "REAL DEFAULT 0.0"),
        ('payout_notes', "TEXT DEFAULT ''"),
        ('claimed_amount_paise', "INTEGER DEFAULT NULL"),
        ('supported_amount_paise', "INTEGER DEFAULT NULL"),
        ('estimated_payout_paise', "INTEGER DEFAULT 0"),
        ('deductible_paise', "INTEGER DEFAULT 0"),
        ('other_reimbursements_paise', "INTEGER DEFAULT 0"),
        ('approved_payout', "REAL DEFAULT NULL"),
        ('approved_payout_paise', "INTEGER DEFAULT NULL"),
        ('settled_payout', "REAL DEFAULT 0.0"),
        ('settled_payout_paise', "INTEGER DEFAULT 0"),
        ('settlement_status', "TEXT DEFAULT 'unsettled'"),
        ('settlement_reference', "TEXT DEFAULT ''"),
        ('claim_details', "TEXT DEFAULT '{}'"),
        ('analysis_version', "INTEGER DEFAULT 0"),
        ('policy_version_at_analysis', "INTEGER DEFAULT NULL"),
        ('model_version', "TEXT DEFAULT ''"),
        ('analysis_complete', "INTEGER DEFAULT 1"),
        ('submitted_by_user_id', "INTEGER DEFAULT NULL"),
        ('submitted_by_username', "TEXT DEFAULT ''"),
        ('total_documented_expenses', "REAL DEFAULT 0.0"),
        ('total_documented_expenses_paise', "INTEGER DEFAULT 0"),
        ('extracted_data', "TEXT DEFAULT '{}'"),
        ('customer_corrections', "TEXT DEFAULT '{}'"),
        ('extraction_confirmed', "INTEGER DEFAULT 0"),
    ])

    _ensure_cols('policies', [
        ('version', "INTEGER DEFAULT 1"),
        ('coverage_limit_paise', "INTEGER DEFAULT NULL"),
        ('remaining_limit_paise', "INTEGER DEFAULT NULL"),
        ('deductible_paise', "INTEGER DEFAULT 0"),
        ('cancellation_date', "TEXT DEFAULT NULL"),
        ('updated_at', "TEXT DEFAULT NULL"),
        ('assigned_username', "TEXT DEFAULT ''"),
    ])

    _ensure_cols('documents', [
        ('doc_type', "TEXT DEFAULT 'Supporting Document'"),
        ('file_hash', "TEXT DEFAULT ''"),
        ('validation_status', "TEXT DEFAULT 'uploaded'"),
        ('ocr_attempted', "INTEGER DEFAULT 0"),
        ('ocr_status', "TEXT DEFAULT 'not_applicable'"),
        ('extracted_fields', "TEXT DEFAULT '{}'"),
        ('evidence_json', "TEXT DEFAULT '{}'"),
        ('extraction_method', "TEXT DEFAULT ''"),
        ('verified_by_officer', "TEXT DEFAULT ''"),
        ('verified_at', "TEXT DEFAULT NULL"),
    ])

    _ensure_cols('recommendations', [
        ('analysis_version', "INTEGER DEFAULT 1"),
        ('model_version', "TEXT DEFAULT ''"),
    ])

    _ensure_cols('human_reviews', [
        ('officer_name', "TEXT DEFAULT 'Claims Officer'"),
        ('approved_payout', "REAL DEFAULT NULL"),
        ('approved_payout_paise', "INTEGER DEFAULT NULL"),
    ])

    _ensure_cols('analysis_history', [
        ('model_version', "TEXT DEFAULT ''"),
        ('policy_version', "INTEGER DEFAULT NULL"),
        ('analysis_complete', "INTEGER DEFAULT 1"),
    ])


def _backfill_paise_and_policy_snapshots(cursor, conn):
    """Safely populate paise columns for legacy rows and ensure initial policy snapshots exist."""
    cursor.execute("SELECT id, claimed_amount, supported_amount, estimated_payout, deductible, other_reimbursements, claimed_amount_paise FROM claims")
    for row in cursor.fetchall():
        if row['claimed_amount_paise'] is None:
            c_p = int(round(float(row['claimed_amount'] or 0.0) * 100))
            s_p = int(round(float(row['supported_amount'] or row['claimed_amount'] or 0.0) * 100))
            e_p = int(round(float(row['estimated_payout'] or 0.0) * 100))
            d_p = int(round(float(row['deductible'] or 0.0) * 100))
            o_p = int(round(float(row['other_reimbursements'] or 0.0) * 100))
            cursor.execute("""
                UPDATE claims SET
                    claimed_amount_paise = ?,
                    supported_amount_paise = ?,
                    estimated_payout_paise = ?,
                    deductible_paise = ?,
                    other_reimbursements_paise = ?
                WHERE id = ?
            """, (c_p, s_p, e_p, d_p, o_p, row['id']))

    cursor.execute("SELECT * FROM policies")
    for pol in cursor.fetchall():
        if pol['coverage_limit_paise'] is None or pol['remaining_limit_paise'] is None:
            cov_p = int(round(float(pol['coverage_limit'] or 0.0) * 100))
            rem_p = int(round(float(pol['remaining_limit'] or 0.0) * 100))
            ded_p = int(round(float(pol['deductible'] or 0.0) * 100))
            cursor.execute("""
                UPDATE policies SET
                    coverage_limit_paise = ?,
                    remaining_limit_paise = ?,
                    deductible_paise = ?
                WHERE id = ?
            """, (cov_p, rem_p, ded_p, pol['id']))

        cursor.execute("SELECT COUNT(*) as cnt FROM policy_history WHERE policy_number = ?", (pol['policy_number'],))
        if cursor.fetchone()['cnt'] == 0:
            snap = dict(pol)
            cursor.execute("""
                INSERT INTO policy_history (policy_number, version, snapshot_json, changed_by, change_reason)
                VALUES (?, ?, ?, 'system', 'Initial policy snapshot')
            """, (pol['policy_number'], pol['version'] or 1, json.dumps(snap)))

    conn.commit()


def _seed_sample_claims(cursor, conn):
    """Seed sample claims only when claims table is empty."""
    cursor.execute("SELECT COUNT(*) as cnt FROM claims")
    if cursor.fetchone()['cnt'] > 0:
        return

    sample_claims = [
        {
            'claim_number': 'CLM-2024-0001',
            'customer_name': 'Rajesh Kumar',
            'insurance_type': 'Health',
            'claim_category': 'Hospitalization',
            'policy_number': 'POL-HEALTH-001',
            'incident_date': '2024-10-01',
            'claimed_amount': 85000.0,
            'description': 'Patient was admitted for emergency appendectomy surgery. Hospital stay of 5 days. Includes surgery, anesthesia, and post-operative care.',
            'status': 'analyzed',
            'risk_level': 'low',
        },
        {
            'claim_number': 'CLM-2024-0002',
            'customer_name': 'Priya Sharma',
            'insurance_type': 'Motor',
            'claim_category': 'Accident',
            'policy_number': 'POL-MOTOR-002',
            'incident_date': '2024-10-10',
            'claimed_amount': 125000.0,
            'description': 'Vehicle collision at highway intersection. Front bumper, hood, and engine damage. Third-party vehicle also involved.',
            'status': 'under_review',
            'risk_level': 'medium',
        },
        {
            'claim_number': 'CLM-2024-0003',
            'customer_name': 'Amit Patel',
            'insurance_type': 'Travel',
            'claim_category': 'Trip Cancellation',
            'policy_number': 'POL-TRAVEL-003',
            'incident_date': '2024-09-15',
            'claimed_amount': 45000.0,
            'description': 'International flight cancelled due to airline operational issues. Hotel bookings forfeited. Visa fees non-refundable.',
            'status': 'approved',
            'risk_level': 'low',
        },
        {
            'claim_number': 'CLM-2024-0004',
            'customer_name': 'Sunita Mehta',
            'insurance_type': 'Property',
            'claim_category': 'Fire Damage',
            'policy_number': 'POL-PROP-004',
            'incident_date': '2024-10-05',
            'claimed_amount': 350000.0,
            'description': 'Kitchen fire caused by gas leak. Extensive damage to kitchen area, partial damage to living room. Electrical wiring needs replacement.',
            'status': 'analyzed',
            'risk_level': 'high',
        },
        {
            'claim_number': 'CLM-2024-0005',
            'customer_name': 'Vikram Singh',
            'insurance_type': 'Health',
            'claim_category': 'Outpatient',
            'policy_number': 'POL-HEALTH-FAKE-999',
            'incident_date': '2024-10-20',
            'claimed_amount': 500000.0,
            'description': 'Regular checkup and blood tests.',
            'status': 'flagged',
            'risk_level': 'high',
        },
    ]

    for claim in sample_claims:
        c_p = int(round(claim['claimed_amount'] * 100))
        cursor.execute("""
            INSERT INTO claims (
                claim_number, customer_name, insurance_type, claim_category,
                policy_number, incident_date, claimed_amount, claimed_amount_paise,
                supported_amount, supported_amount_paise, description, status, risk_level
            ) VALUES (
                :claim_number, :customer_name, :insurance_type, :claim_category,
                :policy_number, :incident_date, :claimed_amount, :claimed_amount_paise,
                :claimed_amount, :claimed_amount_paise, :description, :status, :risk_level
            )
        """, {**claim, 'claimed_amount_paise': c_p})

    conn.commit()

    cursor.execute("SELECT id, claim_number FROM claims WHERE status IN ('analyzed', 'approved', 'flagged')")
    analyzed = cursor.fetchall()
    sample_recs = {
        'CLM-2024-0001': ('approve', 0.88, '["[HISTORICAL SAMPLE] Policy active at incident date","[HISTORICAL SAMPLE] Claimed amount within limit"]', '[HISTORICAL SAMPLE] Health claim for emergency surgery. Re-run analysis with upgraded engine for current deterministic ledger.'),
        'CLM-2024-0003': ('approve', 0.92, '["[HISTORICAL SAMPLE] Travel policy active at incident date"]', '[HISTORICAL SAMPLE] Trip cancellation sample record.'),
        'CLM-2024-0004': ('review', 0.61, '["[HISTORICAL SAMPLE] High-value property claim"]', '[HISTORICAL SAMPLE] Requires surveyor inspection.'),
        'CLM-2024-0005': ('reject', 0.91, '["[HISTORICAL SAMPLE] Policy number not found"]', '[HISTORICAL SAMPLE] Flagged missing policy record.'),
    }
    for row in analyzed:
        cnum = row['claim_number']
        if cnum in sample_recs:
            dec, conf, reasons, summary = sample_recs[cnum]
            cursor.execute("""
                INSERT OR IGNORE INTO recommendations (claim_id, decision, confidence_score, reasons, summary, ai_used)
                VALUES (?, ?, ?, ?, ?, 0)
            """, (row['id'], dec, conf, reasons, summary))
    conn.commit()


def _seed_sample_policies(cursor, conn):
    """
    Seed demonstration policies non-destructively (INSERT OR IGNORE).
    Preserves historical policies (2024-2025, expired, waiting) AND adds
    clearly labelled active demonstration policies valid through 2027 for live evaluation.
    """
    demo_policies = [
        # Historical / Existing policies
        {
            'policy_number': 'POL-HEALTH-001',
            'insurance_type': 'Health',
            'policy_holder': 'Rajesh Kumar',
            'effective_date': '2024-01-01',
            'expiry_date': '2025-12-31',
            'status': 'active',
            'coverage_limit': 500000.0,
            'remaining_limit': 428000.0,
            'deductible': 5000.0,
            'co_pay_percent': 10.0,
            'waiting_period_days': 30,
            'covered_events': json.dumps(['Hospitalization', 'Surgery', 'Outpatient', 'Dental', 'Vision', 'Prescription', 'Inpatient Care', 'ICU']),
            'exclusions': json.dumps(['cosmetic surgery', 'self-inflicted injury', 'experimental treatment', 'maternity within 9 months']),
            'sub_limits': json.dumps({'Hospitalization': 400000.0, 'Surgery': 400000.0, 'Outpatient': 50000.0, 'Dental': 25000.0, 'Vision': 15000.0}),
            'conditions': json.dumps({'requires_preauth_above': 100000.0, 'clause_code': 'DEMO-HEALTH-HIST-2024', 'demo_label': '[DEMO HISTORICAL DATA]'}),
        },
        {
            'policy_number': 'POL-HEALTH-002',
            'insurance_type': 'Health',
            'policy_holder': 'Generic Customer',
            'effective_date': '2024-03-01',
            'expiry_date': '2025-02-28',
            'status': 'active',
            'coverage_limit': 300000.0,
            'remaining_limit': 300000.0,
            'deductible': 3000.0,
            'co_pay_percent': 15.0,
            'waiting_period_days': 30,
            'covered_events': json.dumps(['Hospitalization', 'Surgery', 'Outpatient']),
            'exclusions': json.dumps(['cosmetic surgery', 'dental', 'vision']),
            'sub_limits': json.dumps({'Hospitalization': 250000.0, 'Outpatient': 30000.0}),
            'conditions': json.dumps({'clause_code': 'DEMO-HEALTH-STD-2024', 'demo_label': '[DEMO HISTORICAL DATA]'}),
        },
        {
            'policy_number': 'POL-MOTOR-001',
            'insurance_type': 'Motor',
            'policy_holder': 'Generic Customer',
            'effective_date': '2024-01-15',
            'expiry_date': '2025-01-14',
            'status': 'active',
            'coverage_limit': 800000.0,
            'remaining_limit': 800000.0,
            'deductible': 10000.0,
            'co_pay_percent': 5.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Accident', 'Theft', 'Windscreen Damage', 'Natural Disaster', 'Third-party Liability']),
            'exclusions': json.dumps(['drunk driving', 'racing', 'illegal use', 'commercial use']),
            'sub_limits': json.dumps({'Accident': 800000.0, 'Theft': 700000.0, 'Windscreen Damage': 20000.0}),
            'conditions': json.dumps({'clause_code': 'DEMO-MOTOR-COMP-2024', 'demo_label': '[DEMO HISTORICAL DATA]'}),
        },
        {
            'policy_number': 'POL-MOTOR-002',
            'insurance_type': 'Motor',
            'policy_holder': 'Priya Sharma',
            'effective_date': '2024-02-01',
            'expiry_date': '2025-01-31',
            'status': 'active',
            'coverage_limit': 600000.0,
            'remaining_limit': 531600.0,
            'deductible': 8000.0,
            'co_pay_percent': 5.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Accident', 'Theft', 'Windscreen Damage', 'Natural Disaster']),
            'exclusions': json.dumps(['drunk driving', 'racing', 'unlicensed driving']),
            'sub_limits': json.dumps({'Accident': 600000.0, 'Theft': 500000.0, 'Windscreen Damage': 25000.0}),
            'conditions': json.dumps({'clause_code': 'DEMO-MOTOR-PREM-2024', 'demo_label': '[DEMO HISTORICAL DATA]'}),
        },
        {
            'policy_number': 'POL-TRAVEL-001',
            'insurance_type': 'Travel',
            'policy_holder': 'Generic Customer',
            'effective_date': '2024-01-01',
            'expiry_date': '2025-12-31',
            'status': 'active',
            'coverage_limit': 200000.0,
            'remaining_limit': 200000.0,
            'deductible': 2000.0,
            'co_pay_percent': 0.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Trip Cancellation', 'Baggage Loss', 'Medical Emergency', 'Flight Delay', 'Passport Loss']),
            'exclusions': json.dumps(['pre-existing conditions', 'extreme sports']),
            'sub_limits': json.dumps({'Trip Cancellation': 100000.0, 'Baggage Loss': 50000.0, 'Medical Emergency': 150000.0}),
            'conditions': json.dumps({'clause_code': 'DEMO-TRAVEL-STD-2024', 'demo_label': '[DEMO HISTORICAL DATA]'}),
        },
        {
            'policy_number': 'POL-TRAVEL-003',
            'insurance_type': 'Travel',
            'policy_holder': 'Amit Patel',
            'effective_date': '2024-01-01',
            'expiry_date': '2025-12-31',
            'status': 'active',
            'coverage_limit': 150000.0,
            'remaining_limit': 106500.0,
            'deductible': 1500.0,
            'co_pay_percent': 0.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Trip Cancellation', 'Baggage Loss', 'Flight Delay']),
            'exclusions': json.dumps(['pre-existing conditions', 'voluntary cancellation without carrier confirmation']),
            'sub_limits': json.dumps({'Trip Cancellation': 80000.0, 'Baggage Loss': 40000.0}),
            'conditions': json.dumps({'requires_carrier_cancellation_proof': True, 'clause_code': 'DEMO-TRAVEL-CARRIER-2024'}),
        },
        {
            'policy_number': 'POL-PROP-001',
            'insurance_type': 'Property',
            'policy_holder': 'Generic Customer',
            'effective_date': '2024-01-01',
            'expiry_date': '2026-12-31',
            'status': 'active',
            'coverage_limit': 5000000.0,
            'remaining_limit': 5000000.0,
            'deductible': 25000.0,
            'co_pay_percent': 0.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Fire Damage', 'Flood Damage', 'Theft', 'Structural Damage', 'Natural Disaster']),
            'exclusions': json.dumps(['wear and tear', 'pest damage', 'intentional damage']),
            'sub_limits': json.dumps({'Fire Damage': 4000000.0, 'Flood Damage': 3000000.0, 'Theft': 1000000.0}),
            'conditions': json.dumps({'clause_code': 'DEMO-PROP-COMM-2024'}),
        },
        {
            'policy_number': 'POL-PROP-004',
            'insurance_type': 'Property',
            'policy_holder': 'Sunita Mehta',
            'effective_date': '2023-06-01',
            'expiry_date': '2026-05-31',
            'status': 'active',
            'coverage_limit': 3000000.0,
            'remaining_limit': 2650000.0,
            'deductible': 20000.0,
            'co_pay_percent': 0.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Fire Damage', 'Flood Damage', 'Structural Damage']),
            'exclusions': json.dumps(['wear and tear', 'intentional damage', 'unoccupied over 60 days']),
            'sub_limits': json.dumps({'Fire Damage': 2500000.0, 'Flood Damage': 2000000.0}),
            'conditions': json.dumps({'surveyor_required_above': 250000.0, 'clause_code': 'DEMO-PROP-RES-2024'}),
        },
        {
            'policy_number': 'POL-EXPIRED-999',
            'insurance_type': 'Health',
            'policy_holder': 'John Expired',
            'effective_date': '2022-01-01',
            'expiry_date': '2023-01-01',
            'status': 'expired',
            'coverage_limit': 200000.0,
            'remaining_limit': 0.0,
            'deductible': 5000.0,
            'co_pay_percent': 10.0,
            'waiting_period_days': 30,
            'covered_events': json.dumps(['Hospitalization', 'Surgery']),
            'exclusions': json.dumps(['cosmetic surgery']),
            'sub_limits': json.dumps({'Hospitalization': 150000.0}),
            'conditions': json.dumps({'clause_code': 'DEMO-HEALTH-EXPIRED-2023'}),
        },
        {
            'policy_number': 'POL-WAITING-90D',
            'insurance_type': 'Health',
            'policy_holder': 'Sarah Newholder',
            'effective_date': '2024-11-01',
            'expiry_date': '2025-10-31',
            'status': 'active',
            'coverage_limit': 400000.0,
            'remaining_limit': 400000.0,
            'deductible': 4000.0,
            'co_pay_percent': 10.0,
            'waiting_period_days': 90,
            'covered_events': json.dumps(['Hospitalization', 'Surgery']),
            'exclusions': json.dumps(['cosmetic surgery']),
            'sub_limits': json.dumps({'Hospitalization': 350000.0}),
            'conditions': json.dumps({'clause_code': 'DEMO-HEALTH-WAIT-2024'}),
        },
        # Active 2026-2027 Demonstration Policies for Evaluation Scenarios
        {
            'policy_number': 'POL-HEALTH-DEMO-2026',
            'insurance_type': 'Health',
            'policy_holder': 'Ananya Deshmukh [DEMO]',
            'effective_date': '2026-01-01',
            'expiry_date': '2027-12-31',
            'status': 'active',
            'coverage_limit': 500000.0,
            'remaining_limit': 500000.0,
            'deductible': 5000.0,
            'co_pay_percent': 10.0,
            'waiting_period_days': 30,
            'covered_events': json.dumps(['Hospitalization', 'Surgery', 'Outpatient', 'Dental', 'Vision', 'Prescription']),
            'exclusions': json.dumps(['cosmetic surgery', 'self-inflicted injury', 'experimental treatment']),
            'sub_limits': json.dumps({'Hospitalization': 500000.0, 'Surgery': 400000.0, 'Outpatient': 50000.0, 'Dental': 25000.0, 'Vision': 20000.0, 'Prescription': 30000.0}),
            'conditions': json.dumps({
                'demo_label': '[DEMO 2026 HEALTH POLICY]',
                'room_rent_limit_per_day': 5000.0,
                'proportionate_room_deduction': False,
                'emergency_waiting_period_exception': True,
                'requires_preauth_above': 100000.0,
                'clause_code': 'DEMO-HEALTH-2026-V1',
            }),
        },
        {
            'policy_number': 'POL-MOTOR-DEMO-2026',
            'insurance_type': 'Motor',
            'policy_holder': 'Rohan Verma [DEMO]',
            'effective_date': '2026-01-01',
            'expiry_date': '2027-12-31',
            'status': 'active',
            'coverage_limit': 800000.0,
            'remaining_limit': 800000.0,
            'deductible': 5000.0,
            'co_pay_percent': 0.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Accident', 'Theft', 'Windscreen Damage', 'Natural Disaster', 'Third-party Liability']),
            'exclusions': json.dumps(['drunk driving', 'racing', 'illegal use', 'unlicensed driving']),
            'sub_limits': json.dumps({'Accident': 800000.0, 'Theft': 800000.0, 'Windscreen Damage': 35000.0, 'Natural Disaster': 800000.0, 'Third-party Liability': 800000.0}),
            'conditions': json.dumps({
                'demo_label': '[DEMO 2026 MOTOR POLICY]',
                'default_parts_depreciation_percent': 10.0,
                'total_loss_threshold_percent': 75.0,
                'clause_code': 'DEMO-MOTOR-2026-V1',
            }),
        },
        {
            'policy_number': 'POL-TRAVEL-DEMO-2026',
            'insurance_type': 'Travel',
            'policy_holder': 'Kavita Nair [DEMO]',
            'effective_date': '2026-01-01',
            'expiry_date': '2027-12-31',
            'status': 'active',
            'coverage_limit': 200000.0,
            'remaining_limit': 200000.0,
            'deductible': 2000.0,
            'co_pay_percent': 0.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Trip Cancellation', 'Baggage Loss', 'Medical Emergency', 'Flight Delay', 'Passport Loss']),
            'exclusions': json.dumps(['pre-existing conditions', 'extreme sports', 'war']),
            'sub_limits': json.dumps({'Trip Cancellation': 150000.0, 'Baggage Loss': 50000.0, 'Medical Emergency': 200000.0, 'Flight Delay': 30000.0, 'Passport Loss': 25000.0}),
            'conditions': json.dumps({
                'demo_label': '[DEMO 2026 TRAVEL POLICY]',
                'requires_carrier_cancellation_proof': True,
                'clause_code': 'DEMO-TRAVEL-2026-V1',
            }),
        },
        {
            'policy_number': 'POL-PROP-DEMO-2026',
            'insurance_type': 'Property',
            'policy_holder': 'Meera Joshi [DEMO]',
            'effective_date': '2026-01-01',
            'expiry_date': '2027-12-31',
            'status': 'active',
            'coverage_limit': 1000000.0,
            'remaining_limit': 1000000.0,
            'deductible': 10000.0,
            'co_pay_percent': 0.0,
            'waiting_period_days': 0,
            'covered_events': json.dumps(['Fire Damage', 'Flood Damage', 'Theft', 'Structural Damage', 'Natural Disaster']),
            'exclusions': json.dumps(['wear and tear', 'pest damage', 'intentional damage']),
            'sub_limits': json.dumps({'Fire Damage': 1000000.0, 'Flood Damage': 800000.0, 'Theft': 500000.0, 'Structural Damage': 1000000.0, 'Natural Disaster': 1000000.0}),
            'conditions': json.dumps({
                'demo_label': '[DEMO 2026 PROPERTY POLICY (AVERAGE CLAUSE)]',
                'average_clause_enabled': True,
                'insured_property_value': 800000.0,
                'surveyor_required_above': 250000.0,
                'clause_code': 'DEMO-PROP-2026-V1',
            }),
        },
        {
            'policy_number': 'POL-HEALTH-WAIT-2026',
            'insurance_type': 'Health',
            'policy_holder': 'Siddharth Rao [DEMO WAITING]',
            'effective_date': '2026-11-01',
            'expiry_date': '2027-10-31',
            'status': 'active',
            'coverage_limit': 400000.0,
            'remaining_limit': 400000.0,
            'deductible': 4000.0,
            'co_pay_percent': 10.0,
            'waiting_period_days': 90,
            'covered_events': json.dumps(['Hospitalization', 'Surgery']),
            'exclusions': json.dumps(['cosmetic surgery']),
            'sub_limits': json.dumps({'Hospitalization': 350000.0, 'Surgery': 350000.0}),
            'conditions': json.dumps({
                'demo_label': '[DEMO 90-DAY WAITING PERIOD POLICY]',
                'emergency_waiting_period_exception': True,
                'clause_code': 'DEMO-HEALTH-WAIT-2026',
            }),
        },
    ]

    for pol in demo_policies:
        cov_p = int(round(pol['coverage_limit'] * 100))
        rem_p = int(round(pol['remaining_limit'] * 100))
        ded_p = int(round(pol['deductible'] * 100))
        cursor.execute("""
            INSERT OR IGNORE INTO policies (
                policy_number, insurance_type, policy_holder, effective_date, expiry_date,
                status, coverage_limit, remaining_limit, deductible, co_pay_percent,
                waiting_period_days, covered_events, exclusions, sub_limits, conditions,
                version, coverage_limit_paise, remaining_limit_paise, deductible_paise
            ) VALUES (
                :policy_number, :insurance_type, :policy_holder, :effective_date, :expiry_date,
                :status, :coverage_limit, :remaining_limit, :deductible, :co_pay_percent,
                :waiting_period_days, :covered_events, :exclusions, :sub_limits, :conditions,
                1, :cov_p, :rem_p, :ded_p
            )
        """, {**pol, 'cov_p': cov_p, 'rem_p': rem_p, 'ded_p': ded_p})
    conn.commit()


def _seed_demo_users_and_assignments(cursor, conn):
    """Seed clearly labelled demo customer & officer accounts and initial policy assignments."""
    from auth import hash_password

    demo_users = [
        ('customer', 'Demo Customer [DEMO]', 'customer@insurai.demo', 'customer', 'Customer@2026'),
        ('ananya', 'Ananya Deshmukh [DEMO]', 'ananya@insurai.demo', 'customer', 'Customer@2026'),
        ('officer', 'Senior Claims Officer [DEMO]', 'officer@insurai.demo', 'officer', 'Officer@2026'),
    ]
    for uname, fname, email, role, pwd in demo_users:
        cursor.execute("SELECT id FROM users WHERE username = ?", (uname,))
        if not cursor.fetchone():
            cursor.execute(
                """
                INSERT INTO users (username, full_name, email, role, password_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                (uname, fname, email, role, hash_password(pwd)),
            )

    assignments = [
        ('POL-HEALTH-DEMO-2026', 'customer'),
        ('POL-MOTOR-DEMO-2026', 'customer'),
        ('POL-TRAVEL-DEMO-2026', 'customer'),
        ('POL-PROP-DEMO-2026', 'customer'),
        ('POL-HEALTH-WAIT-2026', 'customer'),
        ('POL-EXPIRED-999', 'customer'),
        ('POL-HEALTH-DEMO-2026', 'ananya'),
    ]
    for pnum, uname in assignments:
        cursor.execute(
            """
            INSERT OR IGNORE INTO policy_assignments (policy_number, username, assigned_by)
            VALUES (?, ?, 'system_seed')
            """,
            (pnum, uname),
        )
    conn.commit()


# ─── USER & POLICY ASSIGNMENT OPERATIONS ─────────────────────────────────────

def _sanitize_user(row) -> dict | None:
    if not row:
        return None
    d = dict(row)
    d.pop('password_hash', None)
    d['is_active'] = bool(d.get('is_active', 1))
    return d


def get_user_by_username(username: str, include_hash: bool = False) -> dict | None:
    if not username:
        return None
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
        if not row:
            return None
        return dict(row) if include_hash else _sanitize_user(row)
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> dict | None:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _sanitize_user(row)
    finally:
        conn.close()


def create_user(username: str, full_name: str, password: str, role: str = 'customer', email: str = '') -> dict:
    from auth import hash_password
    uname = (username or '').strip().lower()
    if not uname or len(uname) < 3:
        raise ValidationError('username', "Username must be at least 3 characters.")
    if role not in ('customer', 'officer'):
        raise ValidationError('role', "Role must be 'customer' or 'officer'.")
    if not password or len(password) < 6:
        raise ValidationError('password', "Password must be at least 6 characters.")
    if not full_name or len(full_name.strip()) < 2:
        raise ValidationError('full_name', "Full name is required.")

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE username = ?", (uname,))
        if cursor.fetchone():
            raise ValidationError('username', f"Username '{uname}' already exists.")
        cursor.execute(
            """
            INSERT INTO users (username, full_name, email, role, password_hash)
            VALUES (?, ?, ?, ?, ?)
            """,
            (uname, full_name.strip(), (email or '').strip(), role, hash_password(password)),
        )
        uid = cursor.lastrowid
        conn.commit()
        return _sanitize_user(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
    finally:
        conn.close()


def list_customers() -> list[dict]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM users WHERE role = 'customer' ORDER BY username").fetchall()
        return [_sanitize_user(r) for r in rows]
    finally:
        conn.close()


def assign_policy_to_user(policy_number: str, username: str, assigned_by: str = 'officer') -> dict:
    pnum = (policy_number or '').strip()
    uname = (username or '').strip().lower()
    if not pnum or not uname:
        raise ValidationError('assignment', "Both policy_number and username are required.")
    conn = get_connection()
    try:
        pol = conn.execute("SELECT policy_number FROM policies WHERE policy_number = ?", (pnum,)).fetchone()
        if not pol:
            raise ValidationError('policy_number', f"Policy '{pnum}' not found.")
        usr = conn.execute("SELECT username, role FROM users WHERE username = ?", (uname,)).fetchone()
        if not usr:
            raise ValidationError('username', f"Customer '{uname}' not found.")
        conn.execute(
            """
            INSERT OR IGNORE INTO policy_assignments (policy_number, username, assigned_by)
            VALUES (?, ?, ?)
            """,
            (pnum, uname, assigned_by),
        )
        conn.execute("UPDATE policies SET assigned_username = ? WHERE policy_number = ?", (uname, pnum))
        conn.commit()
        return {'policy_number': pnum, 'username': uname, 'assigned_by': assigned_by}
    finally:
        conn.close()


def get_policies_for_user(user: dict) -> list[dict]:
    """Return assigned policies for customers, or all policies with assignments for officers."""
    conn = get_connection()
    try:
        if user.get('role') == 'officer':
            rows = conn.execute("SELECT * FROM policies ORDER BY insurance_type, policy_number").fetchall()
            out = []
            for r in rows:
                p = _hydrate_policy(r)
                ass_rows = conn.execute(
                    "SELECT username FROM policy_assignments WHERE policy_number = ? ORDER BY username",
                    (p['policy_number'],),
                ).fetchall()
                p['assigned_usernames'] = [a['username'] for a in ass_rows]
                out.append(p)
            return out

        uname = (user.get('username') or '').lower()
        rows = conn.execute(
            """
            SELECT DISTINCT p.* FROM policies p
            LEFT JOIN policy_assignments pa ON pa.policy_number = p.policy_number
            WHERE LOWER(pa.username) = ? OR LOWER(COALESCE(p.assigned_username, '')) = ?
            ORDER BY p.insurance_type, p.policy_number
            """,
            (uname, uname),
        ).fetchall()
        return [_hydrate_policy(r) for r in rows]
    finally:
        conn.close()


def is_policy_assigned_to_user(policy_number: str, user: dict) -> bool:
    if not user:
        return False
    if user.get('role') == 'officer':
        return True
    uname = (user.get('username') or '').lower()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT 1 FROM policies p
            LEFT JOIN policy_assignments pa ON pa.policy_number = p.policy_number
            WHERE p.policy_number = ? AND (LOWER(pa.username) = ? OR LOWER(COALESCE(p.assigned_username, '')) = ?)
            LIMIT 1
            """,
            (policy_number.strip(), uname, uname),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


# ─── CLAIM OPERATIONS ────────────────────────────────────────────────────────

def generate_claim_number() -> str:
    """Safely generate a unique claim number without count-based collisions."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        year = datetime.now().year
        cursor.execute("SELECT COALESCE(MAX(id), 0) as max_id FROM claims")
        next_num = int(cursor.fetchone()['max_id']) + 1
        while True:
            candidate = f"CLM-{year}-{next_num:04d}"
            cursor.execute("SELECT 1 FROM claims WHERE claim_number = ?", (candidate,))
            if not cursor.fetchone():
                return candidate
            next_num += 1
    finally:
        conn.close()


def create_claim(data: dict) -> int:
    """
    Insert a new claim with strict financial validation (no silent zeroing,
    no automatic POL-GENERAL substitution). Returns claim ID.
    """
    claimed_dec = validate_positive_money(data.get('claimed_amount'), 'claimed_amount')
    claimed_paise = to_paise(claimed_dec)

    supp_raw = data.get('supported_amount')
    if supp_raw is not None and str(supp_raw).strip() != '':
        supp_dec = validate_non_negative_money(supp_raw, 'supported_amount')
        if supp_dec > claimed_dec:
            raise ValidationError('supported_amount', "Supported amount cannot exceed claimed amount.")
    else:
        supp_dec = claimed_dec
    supp_paise = to_paise(supp_dec)

    other_reimb_dec = validate_non_negative_money(data.get('other_reimbursements', Decimal('0.00')), 'other_reimbursements', default=Decimal('0.00'))
    other_reimb_paise = to_paise(other_reimb_dec)

    ded_raw = data.get('deductible')
    ded_dec = validate_non_negative_money(ded_raw if ded_raw not in (None, '') else Decimal('0.00'), 'deductible', default=Decimal('0.00'))
    ded_paise = to_paise(ded_dec)

    # User must NOT dictate authoritative calculated payout
    est_dec = Decimal('0.00')
    est_paise = 0

    incident_date = validate_date_iso(data.get('incident_date', ''), 'incident_date').isoformat()
    claim_details = data.get('claim_details') or {}
    if isinstance(claim_details, str):
        try:
            claim_details = json.loads(claim_details)
        except Exception:
            raise ValidationError('claim_details', "claim_details must be valid JSON.")

    conn = get_connection()
    try:
        cursor = conn.cursor()
        claim_number = (data.get('claim_number') or '').strip()
        if not claim_number:
            year = datetime.now().year
            cursor.execute("SELECT COALESCE(MAX(id), 0) as max_id FROM claims")
            next_num = int(cursor.fetchone()['max_id']) + 1
            while True:
                candidate = f"CLM-{year}-{next_num:04d}"
                cursor.execute("SELECT 1 FROM claims WHERE claim_number = ?", (candidate,))
                if not cursor.fetchone():
                    claim_number = candidate
                    break
                next_num += 1

        policy_number = str(data.get('policy_number') or '').strip()

        cursor.execute("""
            INSERT INTO claims (
                claim_number, customer_name, contact_email, contact_phone,
                insurance_type, claim_category, policy_number, incident_date,
                claimed_amount, claimed_amount_paise,
                supported_amount, supported_amount_paise,
                other_reimbursements, other_reimbursements_paise,
                airline_refund_status,
                estimated_payout, estimated_payout_paise,
                deductible, deductible_paise,
                payout_notes, description, claim_details,
                submitted_by_user_id, submitted_by_username,
                total_documented_expenses, total_documented_expenses_paise,
                extracted_data, customer_corrections, extraction_confirmed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            claim_number,
            str(data['customer_name']).strip(),
            str(data.get('contact_email') or '').strip(),
            str(data.get('contact_phone') or '').strip(),
            str(data['insurance_type']).strip(),
            str(data['claim_category']).strip(),
            policy_number,
            incident_date,
            float(claimed_dec), claimed_paise,
            float(supp_dec), supp_paise,
            float(other_reimb_dec), other_reimb_paise,
            str(data.get('airline_refund_status') or 'none').strip().lower(),
            float(est_dec), est_paise,
            float(ded_dec), ded_paise,
            str(data.get('payout_notes') or '').strip(),
            str(data['description']).strip(),
            json.dumps(claim_details),
            data.get('submitted_by_user_id'),
            str(data.get('submitted_by_username') or '').strip(),
            float(validate_non_negative_money(data.get('total_documented_expenses', 0), 'total_documented_expenses', default=Decimal('0.00'))),
            to_paise(validate_non_negative_money(data.get('total_documented_expenses', 0), 'total_documented_expenses', default=Decimal('0.00'))),
            json.dumps(data.get('extracted_data') or {}),
            json.dumps(data.get('customer_corrections') or {}),
            1 if data.get('extraction_confirmed') else 0,
        ))
        claim_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note)
            VALUES (?, 'claim_created', ?, ?)
        """, (
            claim_id,
            json.dumps({'claim_number': claim_number, 'policy_number': policy_number, 'claimed_amount': float(claimed_dec)}),
            f"Claim {claim_number} submitted for {data['insurance_type']} ({data['claim_category']})."
        ))
        conn.commit()
        return claim_id
    finally:
        conn.close()


def _hydrate_claim_row(row: sqlite3.Row) -> dict:
    c = dict(row)
    c['is_outdated'] = bool(c.get('is_outdated', 0))
    c['reopened'] = bool(c.get('reopened', 0))
    c['analysis_complete'] = bool(c.get('analysis_complete', 1))
    c['contact_email'] = c.get('contact_email') or ''
    c['contact_phone'] = c.get('contact_phone') or ''
    if c.get('claimed_amount_paise') is not None:
        c['claimed_amount'] = paise_to_float(c['claimed_amount_paise'])
    if c.get('supported_amount_paise') is not None:
        c['supported_amount'] = paise_to_float(c['supported_amount_paise'])
    elif not c.get('supported_amount'):
        c['supported_amount'] = float(c.get('claimed_amount') or 0.0)
    if c.get('estimated_payout_paise') is not None:
        c['estimated_payout'] = paise_to_float(c['estimated_payout_paise'])
    if c.get('deductible_paise') is not None:
        c['deductible'] = paise_to_float(c['deductible_paise'])
    if c.get('other_reimbursements_paise') is not None:
        c['other_reimbursements'] = paise_to_float(c['other_reimbursements_paise'])
    if c.get('approved_payout_paise') is not None:
        c['approved_payout'] = paise_to_float(c['approved_payout_paise'])
    if c.get('settled_payout_paise') is not None:
        c['settled_payout'] = paise_to_float(c['settled_payout_paise'])
    for jcol in ('claim_details', 'extracted_data', 'customer_corrections'):
        if isinstance(c.get(jcol), str):
            try:
                c[jcol] = json.loads(c[jcol])
            except Exception:
                c[jcol] = {}
        elif c.get(jcol) is None:
            c[jcol] = {}
    c['extraction_confirmed'] = bool(c.get('extraction_confirmed', 0))
    if c.get('total_documented_expenses_paise'):
        c['total_documented_expenses'] = paise_to_float(c['total_documented_expenses_paise'])
    c['airline_refund_status'] = c.get('airline_refund_status') or 'none'
    c['coverage_outcome'] = c.get('coverage_outcome') or 'NEEDS MORE INFORMATION'
    c['payout_notes'] = c.get('payout_notes') or ''
    c['settlement_status'] = c.get('settlement_status') or 'unsettled'
    return c


def get_all_claims() -> list[dict]:
    """Return all claims ordered by creation date descending."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.*,
                   r.decision as recommendation_decision,
                   r.confidence_score,
                   hr.officer_decision
            FROM claims c
            LEFT JOIN recommendations r ON r.claim_id = c.id
            LEFT JOIN human_reviews hr ON hr.claim_id = c.id
            ORDER BY c.id DESC
        """)
        return [_hydrate_claim_row(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_claim_by_id(claim_id: int) -> dict | None:
    """Return full claim details including documents, agent results, policy, settlements, and audits."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM claims WHERE id = ?", (claim_id,))
        row = cursor.fetchone()
        if not row:
            return None
        claim = _hydrate_claim_row(row)

        cursor.execute("SELECT * FROM documents WHERE claim_id = ? ORDER BY id", (claim_id,))
        docs = []
        for r in cursor.fetchall():
            d = dict(r)
            for jf in ('extracted_fields', 'evidence_json'):
                if isinstance(d.get(jf), str):
                    try:
                        d[jf] = json.loads(d[jf])
                    except Exception:
                        d[jf] = {}
                elif d.get(jf) is None:
                    d[jf] = {}
            docs.append(d)
        claim['documents'] = docs

        cursor.execute("SELECT * FROM agent_results WHERE claim_id = ? ORDER BY id", (claim_id,))
        claim['agent_results'] = {}
        for r in cursor.fetchall():
            try:
                claim['agent_results'][r['agent_name']] = json.loads(r['result_data'])
            except Exception:
                claim['agent_results'][r['agent_name']] = {}

        cursor.execute("SELECT * FROM recommendations WHERE claim_id = ?", (claim_id,))
        rec = cursor.fetchone()
        claim['recommendation'] = dict(rec) if rec else None
        if claim['recommendation'] and isinstance(claim['recommendation'].get('reasons'), str):
            try:
                claim['recommendation']['reasons'] = json.loads(claim['recommendation']['reasons'])
            except Exception:
                pass

        cursor.execute("SELECT * FROM human_reviews WHERE claim_id = ?", (claim_id,))
        review = cursor.fetchone()
        claim['human_review'] = dict(review) if review else None

        cursor.execute("SELECT * FROM settlements WHERE claim_id = ? ORDER BY id DESC", (claim_id,))
        claim['settlements'] = [dict(s) for s in cursor.fetchall()]

        claim['policy_record'] = get_policy(claim.get('policy_number', '')) if claim.get('policy_number') else None
        claim['audits'] = get_claim_audits(claim_id)
        claim['analysis_history'] = get_analysis_history(claim_id)
        return claim
    finally:
        conn.close()


def update_claim(claim_id: int, form_data: dict, audit_note: str = '') -> tuple[bool, dict]:
    """
    Update editable claim fields with strict validation, archive current analysis,
    mark claim analysis outdated (is_outdated=1), and clear stale calculated payout.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM claims WHERE id = ?", (claim_id,))
        current_row = cursor.fetchone()
        if not current_row:
            return False, {'error': f"Claim {claim_id} not found"}
        current = _hydrate_claim_row(current_row)

        if current['status'] in ('approved', 'rejected', 'settled') and not current['reopened']:
            return False, {'error': f"Claim is finalized with status '{current['status']}'. Reopen claim before editing."}

        editable_fields = [
            'customer_name', 'contact_email', 'contact_phone',
            'insurance_type', 'claim_category', 'policy_number',
            'incident_date', 'claimed_amount', 'description',
            'deductible', 'payout_notes', 'supported_amount',
            'other_reimbursements', 'airline_refund_status', 'claim_details',
        ]

        changed_fields = {}
        updates = {}

        for field in editable_fields:
            if field not in form_data:
                continue
            old_val = current.get(field)
            new_val = form_data[field]

            if field == 'claimed_amount':
                dec = validate_positive_money(new_val, 'claimed_amount')
                new_num = float(dec)
                if float(old_val or 0) != new_num:
                    changed_fields[field] = {'old': old_val, 'new': new_num}
                    updates['claimed_amount'] = new_num
                    updates['claimed_amount_paise'] = to_paise(dec)
            elif field in ('supported_amount', 'deductible', 'other_reimbursements'):
                if new_val in (None, ''):
                    continue
                dec = validate_non_negative_money(new_val, field)
                new_num = float(dec)
                if float(old_val or 0) != new_num:
                    changed_fields[field] = {'old': old_val, 'new': new_num}
                    updates[field] = new_num
                    updates[f'{field}_paise'] = to_paise(dec)
            elif field == 'incident_date':
                d_iso = validate_date_iso(str(new_val), 'incident_date').isoformat()
                if old_val != d_iso:
                    changed_fields[field] = {'old': old_val, 'new': d_iso}
                    updates[field] = d_iso
            elif field == 'claim_details':
                if isinstance(new_val, str):
                    try:
                        parsed = json.loads(new_val) if new_val.strip() else {}
                    except Exception:
                        raise ValidationError('claim_details', "claim_details must be valid JSON.")
                elif isinstance(new_val, dict):
                    parsed = new_val
                else:
                    raise ValidationError('claim_details', "claim_details must be an object.")
                if (old_val or {}) != parsed:
                    changed_fields[field] = {'old': old_val, 'new': parsed}
                    updates[field] = json.dumps(parsed)
            else:
                cleaned = str(new_val or '').strip()
                if field == 'airline_refund_status':
                    cleaned = cleaned.lower() or 'none'
                if str(old_val or '') != cleaned:
                    changed_fields[field] = {'old': old_val, 'new': cleaned}
                    updates[field] = cleaned

        if 'claimed_amount' in updates and 'supported_amount' not in updates:
            # Keep supported_amount aligned when claimed_amount changes and supported wasn't separately specified
            if float(current.get('supported_amount') or 0) == float(current.get('claimed_amount') or 0) or float(current.get('supported_amount') or 0) > updates['claimed_amount']:
                updates['supported_amount'] = updates['claimed_amount']
                updates['supported_amount_paise'] = updates['claimed_amount_paise']

        if not changed_fields and not audit_note:
            return True, {'changed': False, 'message': 'No changes detected.'}

        # Archive existing analysis as stale before modifying
        _archive_analysis_history(cursor, claim_id, is_stale=1)

        # Prevent stale payouts from masquerading as current
        updates['is_outdated'] = 1
        updates['estimated_payout'] = 0.0
        updates['estimated_payout_paise'] = 0
        updates['coverage_outcome'] = 'NEEDS MORE INFORMATION'
        updates['updated_at'] = datetime.now().isoformat()

        set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
        values = list(updates.values()) + [claim_id]
        cursor.execute(f"UPDATE claims SET {set_clause} WHERE id = ?", values)

        cursor.execute("""
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note, created_at)
            VALUES (?, 'claim_edited', ?, ?, datetime('now'))
        """, (claim_id, json.dumps(changed_fields), audit_note or f"Updated {len(changed_fields)} field(s)"))

        conn.commit()
        return True, {
            'changed': True,
            'changed_fields': changed_fields,
            'is_outdated': True,
            'message': f"Claim updated ({len(changed_fields)} field(s)). Previous analysis marked outdated; re-analysis required."
        }
    finally:
        conn.close()


def reopen_claim(claim_id: int, reason: str) -> tuple[bool, dict]:
    """
    Controlled reopen of a finalized claim.
    Preserves settlement records; if already settled, marks settlement_status='reversal_required'
    instead of silently resetting policy coverage.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM claims WHERE id = ?", (claim_id,))
        claim = cursor.fetchone()
        if not claim:
            return False, {'error': f"Claim {claim_id} not found"}

        now_str = datetime.now().isoformat()
        _archive_analysis_history(cursor, claim_id, is_stale=1)

        new_settlement_status = claim['settlement_status'] or 'unsettled'
        if new_settlement_status == 'settled':
            new_settlement_status = 'reversal_required'

        cursor.execute("""
            UPDATE claims SET
                status = 'reopened',
                reopened = 1,
                reopened_reason = ?,
                reopened_at = ?,
                is_outdated = 1,
                settlement_status = ?,
                updated_at = ?
            WHERE id = ?
        """, (reason, now_str, new_settlement_status, now_str, claim_id))

        cursor.execute("""
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note, created_at)
            VALUES (?, 'claim_reopened', ?, ?, datetime('now'))
        """, (
            claim_id,
            json.dumps({'status': {'old': claim['status'], 'new': 'reopened'}, 'settlement_status': new_settlement_status}),
            f"Reopened by officer: {reason}"
        ))
        conn.commit()
        return True, {'message': f"Claim {claim['claim_number']} reopened successfully.", 'new_status': 'reopened', 'settlement_status': new_settlement_status}
    finally:
        conn.close()


def delete_document(claim_id: int, doc_id: int) -> tuple[bool, str]:
    """Delete a document if claim is not finalized, mark analysis outdated, and log audit."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT status, reopened FROM claims WHERE id = ?", (claim_id,))
        claim = cursor.fetchone()
        if not claim:
            return False, "Claim not found"
        if claim['status'] in ('approved', 'rejected', 'settled') and not claim['reopened']:
            return False, f"Claim is finalized with status '{claim['status']}'. Reopen before removing documents."

        cursor.execute("SELECT * FROM documents WHERE id = ? AND claim_id = ?", (doc_id, claim_id))
        doc = cursor.fetchone()
        if not doc:
            return False, "Document not found"

        file_path = doc['upload_path']
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass

        cursor.execute("DELETE FROM documents WHERE id = ? AND claim_id = ?", (doc_id, claim_id))
        _archive_analysis_history(cursor, claim_id, is_stale=1)
        cursor.execute("UPDATE claims SET is_outdated = 1, updated_at = datetime('now') WHERE id = ?", (claim_id,))
        cursor.execute("""
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note, created_at)
            VALUES (?, 'document_removed', ?, ?, datetime('now'))
        """, (claim_id, json.dumps({'filename': doc['original_filename']}), f"Removed document '{doc['original_filename']}'"))
        conn.commit()
        return True, f"Document '{doc['original_filename']}' removed. Analysis marked outdated."
    finally:
        conn.close()


def _archive_analysis_history(cursor, claim_id: int, is_stale: int = 1):
    """Snapshot current recommendation, agent results, and status to analysis_history."""
    cursor.execute("SELECT * FROM claims WHERE id = ?", (claim_id,))
    c = cursor.fetchone()
    if not c:
        return

    cursor.execute("SELECT * FROM recommendations WHERE claim_id = ?", (claim_id,))
    rec = cursor.fetchone()
    cursor.execute("SELECT * FROM agent_results WHERE claim_id = ?", (claim_id,))
    results = {r['agent_name']: json.loads(r['result_data']) for r in cursor.fetchall()}
    if not rec and not results:
        return

    cursor.execute("SELECT COALESCE(MAX(version), 0) as max_v FROM analysis_history WHERE claim_id = ?", (claim_id,))
    version = cursor.fetchone()['max_v'] + 1

    cursor.execute("""
        INSERT INTO analysis_history (
            claim_id, version, status, risk_level, decision, confidence_score,
            reasons, summary, payout_breakdown, agent_results, is_stale,
            model_version, policy_version, analysis_complete, analyzed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
    """, (
        claim_id,
        version,
        c['status'],
        c['risk_level'],
        rec['decision'] if rec else 'review',
        rec['confidence_score'] if rec else 0.0,
        rec['reasons'] if rec else '[]',
        rec['summary'] if rec else '',
        json.dumps(results.get('billing', {})),
        json.dumps(results),
        is_stale,
        c['model_version'] or '',
        c['policy_version_at_analysis'],
        c['analysis_complete'] if c['analysis_complete'] is not None else 1,
    ))


def update_claim_analysis_output(
    claim_id: int,
    status: str,
    risk_level: str,
    coverage_outcome: str,
    estimated_payout_paise: int,
    deductible_paise: int,
    policy_version: int | None,
    model_version: str,
    analysis_complete: bool,
):
    """
    Persist authoritative analysis results atomically.
    Only marks analysis fresh (is_outdated=0) if all essential agents succeeded (analysis_complete=True).
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COALESCE(analysis_version, 0) as av FROM claims WHERE id = ?", (claim_id,))
        row = cursor.fetchone()
        next_av = (row['av'] if row else 0) + 1
        is_outdated = 0 if analysis_complete else 1

        cursor.execute("""
            UPDATE claims SET
                status = ?,
                risk_level = ?,
                coverage_outcome = ?,
                estimated_payout = ?,
                estimated_payout_paise = ?,
                deductible = ?,
                deductible_paise = ?,
                is_outdated = ?,
                analysis_version = ?,
                policy_version_at_analysis = ?,
                model_version = ?,
                analysis_complete = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """, (
            status,
            risk_level,
            coverage_outcome,
            paise_to_float(estimated_payout_paise),
            int(estimated_payout_paise),
            paise_to_float(deductible_paise),
            int(deductible_paise),
            is_outdated,
            next_av,
            policy_version,
            model_version or '',
            1 if analysis_complete else 0,
            claim_id,
        ))
        conn.commit()
    finally:
        conn.close()


def mark_analysis_fresh(claim_id: int, coverage_outcome: str = '', analysis_complete: bool = True):
    """Mark claim analysis as fresh ONLY if analysis_complete is True."""
    conn = get_connection()
    try:
        is_outdated = 0 if analysis_complete else 1
        conn.execute("""
            UPDATE claims SET is_outdated = ?, coverage_outcome = ?, analysis_complete = ?, updated_at = datetime('now')
            WHERE id = ?
        """, (is_outdated, coverage_outcome or 'NEEDS MORE INFORMATION', 1 if analysis_complete else 0, claim_id))
        conn.commit()
    finally:
        conn.close()


def get_analysis_history(claim_id: int) -> list:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM analysis_history WHERE claim_id = ? ORDER BY version DESC", (claim_id,))
        rows = []
        for r in cursor.fetchall():
            d = dict(r)
            for jf in ('reasons', 'payout_breakdown', 'agent_results'):
                if isinstance(d.get(jf), str):
                    try:
                        d[jf] = json.loads(d[jf])
                    except Exception:
                        pass
            rows.append(d)
        return rows
    finally:
        conn.close()


def get_claim_audits(claim_id: int) -> list:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM claim_audits WHERE claim_id = ? ORDER BY id DESC", (claim_id,))
        rows = []
        for r in cursor.fetchall():
            d = dict(r)
            if isinstance(d.get('changed_fields'), str):
                try:
                    d['changed_fields'] = json.loads(d['changed_fields'])
                except Exception:
                    pass
            rows.append(d)
        return rows
    finally:
        conn.close()


# ─── POLICY OPERATIONS ────────────────────────────────────────────────────────

def _hydrate_policy(row: sqlite3.Row) -> dict:
    d = dict(row)
    for jcol in ('covered_events', 'exclusions', 'sub_limits', 'conditions'):
        if isinstance(d.get(jcol), str):
            try:
                d[jcol] = json.loads(d[jcol])
            except Exception:
                pass
    if d.get('coverage_limit_paise') is not None:
        d['coverage_limit'] = paise_to_float(d['coverage_limit_paise'])
    if d.get('remaining_limit_paise') is not None:
        d['remaining_limit'] = paise_to_float(d['remaining_limit_paise'])
    if d.get('deductible_paise') is not None:
        d['deductible'] = paise_to_float(d['deductible_paise'])
    d['version'] = int(d.get('version') or 1)
    return d


def get_policy(policy_number: str) -> dict | None:
    if not policy_number:
        return None
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM policies WHERE policy_number = ?", (policy_number.strip(),))
        row = cursor.fetchone()
        return _hydrate_policy(row) if row else None
    finally:
        conn.close()


def get_all_policies() -> list[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM policies ORDER BY insurance_type, policy_number")
        return [_hydrate_policy(r) for r in cursor.fetchall()]
    finally:
        conn.close()


def save_policy(policy_data: dict, changed_by: str = 'admin', change_reason: str = 'Policy configured') -> dict:
    """
    Validate and upsert a policy record cleanly without destructive DELETE+INSERT.
    Increments policy version and records immutable snapshot in policy_history.
    Marks unfinalized claims referencing this policy as outdated when terms change.
    """
    norm = validate_policy_config(policy_data)
    pnum = str(policy_data.get('policy_number') or '').strip()
    if not pnum:
        raise ValidationError('policy_number', "policy_number is required.")
    ins_type = str(policy_data.get('insurance_type') or '').strip()
    if ins_type not in ('Health', 'Motor', 'Travel', 'Property'):
        raise ValidationError('insurance_type', "insurance_type must be Health, Motor, Travel, or Property.")
    holder = str(policy_data.get('policy_holder') or '').strip()
    if not holder:
        raise ValidationError('policy_holder', "policy_holder is required.")

    status = str(policy_data.get('status') or 'active').strip().lower()
    if status not in ('active', 'expired', 'cancelled', 'lapsed', 'suspended'):
        raise ValidationError('status', "Invalid policy status.")
    cancellation_date = policy_data.get('cancellation_date')
    if cancellation_date:
        cancellation_date = validate_date_iso(cancellation_date, 'cancellation_date').isoformat()

    cov_p = to_paise(norm['coverage_limit'])
    rem_p = to_paise(norm['remaining_limit'])
    ded_p = to_paise(norm['deductible'])
    sub_limits_json = json.dumps({k: float(v) for k, v in norm['sub_limits'].items()})
    covered_events_json = json.dumps(policy_data.get('covered_events') or [])
    exclusions_json = json.dumps(policy_data.get('exclusions') or [])
    conditions_json = json.dumps(policy_data.get('conditions') or {})

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM policies WHERE policy_number = ?", (pnum,))
        existing = cursor.fetchone()
        new_version = (int(existing['version']) + 1) if existing else 1

        if existing:
            cursor.execute("""
                UPDATE policies SET
                    insurance_type = ?, policy_holder = ?, effective_date = ?, expiry_date = ?,
                    status = ?, coverage_limit = ?, remaining_limit = ?, deductible = ?,
                    co_pay_percent = ?, waiting_period_days = ?, covered_events = ?,
                    exclusions = ?, sub_limits = ?, conditions = ?,
                    version = ?, coverage_limit_paise = ?, remaining_limit_paise = ?,
                    deductible_paise = ?, cancellation_date = ?, updated_at = datetime('now')
                WHERE policy_number = ?
            """, (
                ins_type, holder, norm['effective_date'].isoformat(), norm['expiry_date'].isoformat(),
                status, float(norm['coverage_limit']), float(norm['remaining_limit']), float(norm['deductible']),
                float(norm['co_pay_percent']), norm['waiting_period_days'], covered_events_json,
                exclusions_json, sub_limits_json, conditions_json,
                new_version, cov_p, rem_p, ded_p, cancellation_date, pnum,
            ))
            # Mark open/unanalyzed/analyzed-not-settled claims on this policy as outdated
            cursor.execute("""
                UPDATE claims SET is_outdated = 1, updated_at = datetime('now')
                WHERE policy_number = ? AND status NOT IN ('approved', 'rejected', 'settled')
            """, (pnum,))
        else:
            cursor.execute("""
                INSERT INTO policies (
                    policy_number, insurance_type, policy_holder, effective_date, expiry_date,
                    status, coverage_limit, remaining_limit, deductible, co_pay_percent,
                    waiting_period_days, covered_events, exclusions, sub_limits, conditions,
                    version, coverage_limit_paise, remaining_limit_paise, deductible_paise, cancellation_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                pnum, ins_type, holder, norm['effective_date'].isoformat(), norm['expiry_date'].isoformat(),
                status, float(norm['coverage_limit']), float(norm['remaining_limit']), float(norm['deductible']),
                float(norm['co_pay_percent']), norm['waiting_period_days'], covered_events_json,
                exclusions_json, sub_limits_json, conditions_json,
                new_version, cov_p, rem_p, ded_p, cancellation_date,
            ))

        cursor.execute("SELECT * FROM policies WHERE policy_number = ?", (pnum,))
        saved = _hydrate_policy(cursor.fetchone())
        cursor.execute("""
            INSERT INTO policy_history (policy_number, version, snapshot_json, changed_by, change_reason)
            VALUES (?, ?, ?, ?, ?)
        """, (pnum, new_version, json.dumps(saved), changed_by, change_reason))
        conn.commit()
        return saved
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ─── SETTLEMENT & REVIEW TRANSACTIONS ─────────────────────────────────────────

def update_claim_status(claim_id: int, status: str, risk_level: str = None):
    conn = get_connection()
    try:
        if risk_level:
            conn.execute(
                "UPDATE claims SET status = ?, risk_level = ?, updated_at = datetime('now') WHERE id = ?",
                (status, risk_level, claim_id),
            )
        else:
            conn.execute(
                "UPDATE claims SET status = ?, updated_at = datetime('now') WHERE id = ?",
                (status, claim_id),
            )
        conn.commit()
    finally:
        conn.close()


def save_agent_result(claim_id: int, agent_name: str, result_data: dict):
    """Idempotent upsert without replacing row ID unnecessarily."""
    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO agent_results (claim_id, agent_name, result_data)
            VALUES (?, ?, ?)
            ON CONFLICT(claim_id, agent_name) DO UPDATE SET
                result_data = excluded.result_data,
                created_at = datetime('now')
        """, (claim_id, agent_name, json.dumps(result_data)))
        conn.commit()
    finally:
        conn.close()


def save_recommendation(claim_id: int, rec: dict):
    conn = get_connection()
    try:
        reasons_str = json.dumps(rec.get('reasons', []))
        conn.execute("""
            INSERT INTO recommendations (
                claim_id, decision, confidence_score, reasons, summary, ai_used, analysis_version, model_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(claim_id) DO UPDATE SET
                decision = excluded.decision,
                confidence_score = excluded.confidence_score,
                reasons = excluded.reasons,
                summary = excluded.summary,
                ai_used = excluded.ai_used,
                analysis_version = excluded.analysis_version,
                model_version = excluded.model_version,
                created_at = datetime('now')
        """, (
            claim_id,
            rec.get('decision', 'review'),
            float(rec.get('confidence_score') or 0.0),
            reasons_str,
            rec.get('summary', ''),
            1 if rec.get('ai_used') else 0,
            int(rec.get('analysis_version') or 1),
            str(rec.get('model_version') or ''),
        ))
        conn.commit()
    finally:
        conn.close()


def save_document(
    doc_or_claim_id,
    doc_type='Supporting Document',
    original_filename=None,
    filename=None,
    file_size=0,
    extracted_text='',
    upload_path='',
    file_hash='',
    validation_status='uploaded',
    ocr_attempted=0,
    ocr_status='not_applicable',
    extracted_fields=None,
    evidence_json=None,
    extraction_method='',
) -> int:
    """Save document metadata including doc_type, SHA-256 hash, OCR status, and extracted evidence."""
    if isinstance(doc_or_claim_id, dict):
        doc = dict(doc_or_claim_id)
    else:
        doc = {
            'claim_id': doc_or_claim_id,
            'doc_type': doc_type or 'Supporting Document',
            'original_filename': original_filename or 'document.pdf',
            'filename': filename or original_filename or 'document.pdf',
            'file_type': (original_filename or filename or 'pdf').rsplit('.', 1)[-1].lower(),
            'file_size': int(file_size or 0),
            'upload_path': upload_path or filename or '',
            'extracted_text': extracted_text or '',
            'file_hash': file_hash or '',
            'validation_status': validation_status or 'uploaded',
            'ocr_attempted': int(ocr_attempted or 0),
            'ocr_status': ocr_status or 'not_applicable',
            'extracted_fields': json.dumps(extracted_fields or {}),
            'evidence_json': json.dumps(evidence_json or {}),
            'extraction_method': extraction_method or '',
        }
    doc.setdefault('doc_type', 'Supporting Document')
    doc.setdefault('upload_path', '')
    doc.setdefault('extracted_text', '')
    doc.setdefault('file_type', 'pdf')
    doc.setdefault('file_hash', '')
    doc.setdefault('validation_status', 'uploaded')
    doc.setdefault('ocr_attempted', 0)
    doc.setdefault('ocr_status', 'not_applicable')
    doc.setdefault('extraction_method', '')
    if isinstance(doc.get('extracted_fields'), dict):
        doc['extracted_fields'] = json.dumps(doc['extracted_fields'])
    elif doc.get('extracted_fields') is None:
        doc['extracted_fields'] = '{}'
    if isinstance(doc.get('evidence_json'), dict):
        doc['evidence_json'] = json.dumps(doc['evidence_json'])
    elif doc.get('evidence_json') is None:
        doc['evidence_json'] = '{}'

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO documents (
                claim_id, filename, original_filename, file_type, file_size,
                upload_path, extracted_text, doc_type, file_hash,
                validation_status, ocr_attempted, ocr_status,
                extracted_fields, evidence_json, extraction_method
            ) VALUES (
                :claim_id, :filename, :original_filename, :file_type, :file_size,
                :upload_path, :extracted_text, :doc_type, :file_hash,
                :validation_status, :ocr_attempted, :ocr_status,
                :extracted_fields, :evidence_json, :extraction_method
            )
        """, doc)
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def verify_document_by_officer(claim_id: int, doc_id: int, officer_name: str, status: str = 'verified_by_officer') -> tuple[bool, dict]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM documents WHERE id = ? AND claim_id = ?", (doc_id, claim_id)).fetchone()
        if not row:
            return False, {'error': f"Document {doc_id} not found for claim {claim_id}."}
        conn.execute(
            """
            UPDATE documents SET validation_status = ?, verified_by_officer = ?, verified_at = datetime('now')
            WHERE id = ? AND claim_id = ?
            """,
            (status, officer_name, doc_id, claim_id),
        )
        conn.execute(
            """
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note)
            VALUES (?, 'document_verified', ?, ?)
            """,
            (claim_id, json.dumps({'doc_id': doc_id, 'status': status, 'officer': officer_name}), f"Document '{row['original_filename']}' marked '{status}' by {officer_name}."),
        )
        conn.commit()
        return True, {'doc_id': doc_id, 'validation_status': status, 'verified_by_officer': officer_name}
    finally:
        conn.close()


def save_human_review(
    claim_id: int,
    decision: str,
    notes: str,
    officer_name: str = 'Claims Officer',
    approved_payout: float | None = None,
    approved_payout_paise: int | None = None,
):
    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO human_reviews (claim_id, officer_decision, officer_notes, officer_name, approved_payout, approved_payout_paise, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(claim_id) DO UPDATE SET
                officer_decision = excluded.officer_decision,
                officer_notes = excluded.officer_notes,
                officer_name = excluded.officer_name,
                approved_payout = excluded.approved_payout,
                approved_payout_paise = excluded.approved_payout_paise,
                reviewed_at = datetime('now')
        """, (claim_id, decision, notes, officer_name or 'Claims Officer', approved_payout, approved_payout_paise))

        if decision == 'approve' and approved_payout_paise is not None:
            conn.execute("""
                UPDATE claims SET approved_payout = ?, approved_payout_paise = ?, updated_at = datetime('now')
                WHERE id = ?
            """, (approved_payout, approved_payout_paise, claim_id))

        conn.execute("""
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note)
            VALUES (?, 'officer_review', ?, ?)
        """, (
            claim_id,
            json.dumps({'decision': decision, 'approved_payout': approved_payout, 'officer_name': officer_name}),
            f"Officer decision '{decision}' recorded by {officer_name or 'Claims Officer'}.",
        ))
        conn.commit()
    finally:
        conn.close()


def settle_claim(
    claim_id: int,
    settlement_reference: str,
    approved_by: str = 'Claims Officer',
    notes: str = '',
) -> tuple[bool, int, dict]:
    """
    Atomically settle an approved claim inside a single BEGIN IMMEDIATE transaction.
    Verifies officer approval, fresh & complete analysis, policy version match,
    available remaining coverage, and settlement reference idempotency.
    Returns (success, http_status, payload_or_error).
    """
    ref = str(settlement_reference or '').strip()
    if not ref:
        ref = f"STL-{claim_id}-{uuid.uuid4().hex[:8].upper()}"

    conn = get_connection()
    try:
        conn.isolation_level = None
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        # 1. Verify claim and officer approval
        cursor.execute("SELECT * FROM claims WHERE id = ?", (claim_id,))
        claim_row = cursor.fetchone()
        if not claim_row:
            conn.execute("ROLLBACK")
            return False, 404, {'error': f"Claim {claim_id} not found"}
        claim = _hydrate_claim_row(claim_row)

        if claim['status'] != 'approved':
            conn.execute("ROLLBACK")
            return False, 400, {'error': f"Claim must be officer-approved before settlement (current status: '{claim['status']}')."}

        cursor.execute("SELECT * FROM human_reviews WHERE claim_id = ?", (claim_id,))
        review = cursor.fetchone()
        if not review or review['officer_decision'] != 'approve':
            conn.execute("ROLLBACK")
            return False, 400, {'error': "Official officer approval record is required before settlement."}

        # 2. Verify analysis is current & complete
        if claim['is_outdated'] or not claim['analysis_complete']:
            conn.execute("ROLLBACK")
            return False, 409, {'error': "Claim analysis is outdated or incomplete. Re-run analysis and re-approve before settling."}

        if claim['coverage_outcome'] in ('NOT COVERED', 'NEEDS MORE INFORMATION'):
            conn.execute("ROLLBACK")
            return False, 400, {'error': f"Cannot settle claim with coverage outcome '{claim['coverage_outcome']}'."}

        # 3. Check duplicate settlement / idempotency
        cursor.execute("SELECT * FROM settlements WHERE settlement_reference = ?", (ref,))
        existing_ref = cursor.fetchone()
        if existing_ref:
            conn.execute("ROLLBACK")
            return False, 409, {'error': f"Settlement reference '{ref}' already exists (idempotency guard).", 'settlement': dict(existing_ref)}

        if claim['settlement_status'] == 'settled':
            conn.execute("ROLLBACK")
            return False, 409, {'error': f"Claim {claim['claim_number']} is already settled (Ref: {claim['settlement_reference']})."}

        # 4. Determine settlement amount in exact paise
        settle_paise = claim.get('approved_payout_paise')
        if settle_paise is None:
            settle_paise = int(claim.get('estimated_payout_paise') or 0)
        if settle_paise <= 0:
            conn.execute("ROLLBACK")
            return False, 400, {'error': "Approved payout is ₹0.00; zero-value claims do not disburse funds."}

        # 5. Verify policy record, version match, and remaining balance
        cursor.execute("SELECT * FROM policies WHERE policy_number = ?", (claim['policy_number'],))
        pol_row = cursor.fetchone()
        if not pol_row:
            conn.execute("ROLLBACK")
            return False, 400, {'error': f"Policy '{claim['policy_number']}' not found."}
        pol = _hydrate_policy(pol_row)

        if claim.get('policy_version_at_analysis') is not None and int(pol['version']) != int(claim['policy_version_at_analysis']):
            conn.execute("ROLLBACK")
            return False, 409, {
                'error': (
                    f"Policy '{pol['policy_number']}' changed from version {claim['policy_version_at_analysis']} "
                    f"to version {pol['version']} after analysis. Re-run analysis before settlement."
                )
            }

        rem_paise = int(pol['remaining_limit_paise']) if pol.get('remaining_limit_paise') is not None else int(round(float(pol['remaining_limit']) * 100))
        if settle_paise > rem_paise:
            conn.execute("ROLLBACK")
            return False, 409, {
                'error': f"Insufficient remaining policy balance (₹{paise_to_float(rem_paise):,.2f}) for settlement amount (₹{paise_to_float(settle_paise):,.2f})."
            }

        new_rem_paise = rem_paise - settle_paise
        if new_rem_paise < 0:
            conn.execute("ROLLBACK")
            return False, 409, {'error': "Settlement would result in negative remaining policy balance."}

        settle_rupees = paise_to_float(settle_paise)
        new_rem_rupees = paise_to_float(new_rem_paise)

        # 6. Record settlement, update policy balance & snapshot, update claim, log audit
        cursor.execute("""
            INSERT INTO settlements (
                claim_id, policy_number, settlement_reference, settled_amount, settled_amount_paise,
                approved_by, policy_version, analysis_version, status, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'settled', ?)
        """, (
            claim_id, pol['policy_number'], ref, settle_rupees, settle_paise,
            approved_by or 'Claims Officer', pol['version'], claim.get('analysis_version') or 1, notes or ''
        ))
        settlement_id = cursor.lastrowid

        cursor.execute("""
            UPDATE policies SET
                remaining_limit = ?,
                remaining_limit_paise = ?,
                updated_at = datetime('now')
            WHERE policy_number = ?
        """, (new_rem_rupees, new_rem_paise, pol['policy_number']))

        cursor.execute("""
            UPDATE claims SET
                settled_payout = ?,
                settled_payout_paise = ?,
                settlement_status = 'settled',
                settlement_reference = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """, (settle_rupees, settle_paise, ref, claim_id))

        cursor.execute("""
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note)
            VALUES (?, 'claim_settled', ?, ?)
        """, (
            claim_id,
            json.dumps({
                'settlement_reference': ref,
                'settled_amount': settle_rupees,
                'policy_number': pol['policy_number'],
                'remaining_limit_before': paise_to_float(rem_paise),
                'remaining_limit_after': new_rem_rupees,
            }),
            f"Settled ₹{settle_rupees:,.2f} under ref {ref}. Policy {pol['policy_number']} remaining balance updated to ₹{new_rem_rupees:,.2f}.",
        ))

        conn.execute("COMMIT")
        return True, 200, {
            'settlement_id': settlement_id,
            'settlement_reference': ref,
            'settled_amount': settle_rupees,
            'settled_amount_paise': settle_paise,
            'policy_number': pol['policy_number'],
            'remaining_limit_before': paise_to_float(rem_paise),
            'remaining_limit_after': new_rem_rupees,
            'message': f"Settlement {ref} completed atomically for ₹{settle_rupees:,.2f}.",
        }
    except Exception as e:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        return False, 500, {'error': f"Settlement transaction failed and rolled back: {str(e)}"}
    finally:
        conn.close()


def reverse_settlement(claim_id: int, settlement_reference: str, reason: str, officer_name: str = 'Claims Officer') -> tuple[bool, int, dict]:
    """
    Controlled reversal of a prior settlement after claim reopening.
    Preserves full settlement ledger history (marks status='reversed', never deletes) and restores balance atomically.
    """
    if not reason or len(reason.strip()) < 5:
        return False, 400, {'error': "Reversal reason (at least 5 characters) is required."}

    conn = get_connection()
    try:
        conn.isolation_level = None
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("SELECT * FROM settlements WHERE claim_id = ? AND settlement_reference = ?", (claim_id, settlement_reference))
        stl = cursor.fetchone()
        if not stl:
            conn.execute("ROLLBACK")
            return False, 404, {'error': f"Settlement '{settlement_reference}' not found for claim {claim_id}."}
        if stl['status'] != 'settled':
            conn.execute("ROLLBACK")
            return False, 409, {'error': f"Settlement '{settlement_reference}' is already '{stl['status']}'."}

        cursor.execute("SELECT * FROM policies WHERE policy_number = ?", (stl['policy_number'],))
        pol = cursor.fetchone()
        if not pol:
            conn.execute("ROLLBACK")
            return False, 404, {'error': f"Policy '{stl['policy_number']}' not found."}

        cov_p = int(pol['coverage_limit_paise'] or round(float(pol['coverage_limit']) * 100))
        rem_p = int(pol['remaining_limit_paise'] or round(float(pol['remaining_limit']) * 100))
        restored_p = min(cov_p, rem_p + int(stl['settled_amount_paise']))

        cursor.execute("""
            UPDATE settlements SET status = 'reversed', reversed_at = datetime('now'), reversal_reason = ?
            WHERE id = ?
        """, (reason.strip(), stl['id']))

        cursor.execute("""
            UPDATE policies SET remaining_limit = ?, remaining_limit_paise = ?, updated_at = datetime('now')
            WHERE policy_number = ?
        """, (paise_to_float(restored_p), restored_p, stl['policy_number']))

        cursor.execute("""
            UPDATE claims SET settled_payout = 0.0, settled_payout_paise = 0, settlement_status = 'reversed', updated_at = datetime('now')
            WHERE id = ?
        """, (claim_id,))

        cursor.execute("""
            INSERT INTO claim_audits (claim_id, action, changed_fields, audit_note)
            VALUES (?, 'settlement_reversed', ?, ?)
        """, (
            claim_id,
            json.dumps({'settlement_reference': settlement_reference, 'restored_amount': paise_to_float(stl['settled_amount_paise']), 'officer': officer_name}),
            f"Settlement {settlement_reference} reversed: {reason.strip()}",
        ))

        conn.execute("COMMIT")
        return True, 200, {
            'settlement_reference': settlement_reference,
            'restored_amount': paise_to_float(stl['settled_amount_paise']),
            'remaining_limit_after': paise_to_float(restored_p),
            'message': f"Settlement {settlement_reference} reversed and policy balance restored.",
        }
    except Exception as e:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        return False, 500, {'error': f"Reversal failed: {str(e)}"}
    finally:
        conn.close()


# ─── DASHBOARD & DB INSPECTION ────────────────────────────────────────────────

def get_dashboard_stats() -> dict:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM claims")
        total = cursor.fetchone()['cnt']
        cursor.execute("SELECT COUNT(*) as cnt FROM claims WHERE status = 'pending'")
        pending = cursor.fetchone()['cnt']
        cursor.execute("SELECT COUNT(*) as cnt FROM claims WHERE status IN ('analyzed', 'flagged', 'under_review', 'reopened')")
        requiring_review = cursor.fetchone()['cnt']
        cursor.execute("SELECT COUNT(*) as cnt FROM human_reviews")
        completed = cursor.fetchone()['cnt']
        cursor.execute("SELECT COUNT(*) as cnt FROM claims WHERE risk_level = 'high'")
        high_risk = cursor.fetchone()['cnt']
        cursor.execute("SELECT COALESCE(SUM(claimed_amount_paise), 0) as total_p FROM claims")
        total_paise = cursor.fetchone()['total_p'] or 0
        cursor.execute("SELECT COALESCE(SUM(settled_amount_paise), 0) as total_stl_p FROM settlements WHERE status = 'settled'")
        total_settled_paise = cursor.fetchone()['total_stl_p'] or 0

        cursor.execute("SELECT insurance_type, COUNT(*) as cnt FROM claims GROUP BY insurance_type")
        by_type = {row['insurance_type']: row['cnt'] for row in cursor.fetchall()}
        cursor.execute("SELECT status, COUNT(*) as cnt FROM claims GROUP BY status")
        by_status = {row['status']: row['cnt'] for row in cursor.fetchall()}
        cursor.execute("SELECT risk_level, COUNT(*) as cnt FROM claims GROUP BY risk_level")
        by_risk = {row['risk_level']: row['cnt'] for row in cursor.fetchall()}

        return {
            'total_claims': total,
            'pending_claims': pending,
            'requiring_review': requiring_review,
            'completed_reviews': completed,
            'high_risk_claims': high_risk,
            'total_claimed_amount': paise_to_float(total_paise),
            'total_settled_amount': paise_to_float(total_settled_paise),
            'by_insurance_type': by_type,
            'by_status': by_status,
            'by_risk_level': by_risk,
        }
    finally:
        conn.close()


def get_database_info() -> dict:
    db_file = get_db_path()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        file_size = os.path.getsize(db_file) if os.path.exists(db_file) else 0
        cursor.execute("PRAGMA journal_mode")
        journal_mode = cursor.fetchone()[0]
        cursor.execute("PRAGMA foreign_keys")
        foreign_keys = bool(cursor.fetchone()[0])
        cursor.execute("SELECT sqlite_version()")
        sqlite_version = cursor.fetchone()[0]

        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        table_names = [row['name'] for row in cursor.fetchall() if row['name'] != 'app_settings']

        tables = {}
        total_rows = 0
        for tname in table_names:
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {tname}")
            row_count = cursor.fetchone()['cnt']
            total_rows += row_count
            cursor.execute(f"PRAGMA table_info({tname})")
            columns = [
                {
                    'cid': col['cid'],
                    'name': col['name'],
                    'type': col['type'],
                    'notnull': bool(col['notnull']),
                    'dflt_value': col['dflt_value'],
                    'pk': bool(col['pk']),
                }
                for col in cursor.fetchall()
            ]
            cursor.execute(f"SELECT * FROM {tname} ORDER BY rowid DESC LIMIT 15")
            sample_data = []
            for r in cursor.fetchall():
                d = dict(r)
                if 'password_hash' in d:
                    d['password_hash'] = '***REDACTED***'
                for k, v in d.items():
                    if isinstance(v, str) and len(v) > 120 and k in ('result_data', 'reasons', 'extracted_text', 'agent_results', 'snapshot_json'):
                        d[k] = v[:117] + '...'
                sample_data.append(d)
            tables[tname] = {'name': tname, 'count': row_count, 'columns': columns, 'sample': sample_data}

        cursor.execute("SELECT MAX(created_at) as latest_claim FROM claims")
        latest_claim = cursor.fetchone()['latest_claim']
        cursor.execute("SELECT MAX(created_at) as latest_result FROM agent_results")
        latest_result = cursor.fetchone()['latest_result']
        cursor.execute("SELECT MAX(reviewed_at) as latest_review FROM human_reviews")
        latest_review = cursor.fetchone()['latest_review']

        return {
            'status': 'connected',
            'engine': 'SQLite 3 (Embedded)',
            'version': sqlite_version,
            'db_path': db_file,
            'file_size_bytes': file_size,
            'file_size_formatted': f"{file_size / 1024:.1f} KB" if file_size < 1024 * 1024 else f"{file_size / (1024 * 1024):.2f} MB",
            'journal_mode': journal_mode.upper(),
            'foreign_keys': 'Enabled' if foreign_keys else 'Disabled',
            'total_tables': len(tables),
            'total_rows': total_rows,
            'tables': tables,
            'latest_activity': {
                'latest_claim_created': latest_claim,
                'latest_agent_analysis': latest_result,
                'latest_officer_review': latest_review,
            },
        }
    finally:
        conn.close()


def get_table_data(table_name: str, limit: int = 50, offset: int = 0) -> dict:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        valid_tables = [row['name'] for row in cursor.fetchall() if row['name'] != 'app_settings']
        if table_name not in valid_tables:
            return {'error': f"Invalid table '{table_name}'"}
        cursor.execute(f"SELECT COUNT(*) as cnt FROM {table_name}")
        total = cursor.fetchone()['cnt']
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = [col['name'] for col in cursor.fetchall()]
        cursor.execute(f"SELECT * FROM {table_name} ORDER BY rowid DESC LIMIT ? OFFSET ?", (limit, offset))
        rows = []
        for r in cursor.fetchall():
            d = dict(r)
            if 'password_hash' in d:
                d['password_hash'] = '***REDACTED***'
            rows.append(d)
        return {'table': table_name, 'total': total, 'limit': limit, 'offset': offset, 'columns': columns, 'rows': rows}
    finally:
        conn.close()
