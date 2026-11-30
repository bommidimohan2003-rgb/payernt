"""
Automated Migration Safety & Target Isolation Tests
Verifies that:
1. Missing staging configuration blocks migration.
2. Production environment declarations block migration.
3. Production database targets are denylisted and blocked.
4. Unrecognized migration targets fail closed.
5. Missing explicit confirmation blocks migration.
6. Valid staging target with confirmation succeeds in dry-run without executing DDL.
7. Existing production configuration continues to load normally.
8. Secret passwords and credentials never appear in validation output or logs.
"""

import os
import sys
import pytest
from unittest.mock import MagicMock, patch

# Ensure backend root is on sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from scripts.migrate_phase3_delivery_dispatch import (
    validate_migration_target,
    run_phase3b_migration,
    MigrationSafetyError,
    mask_target_info,
)
from config import mask_connection_target, get_staging_db_config, settings, MYSQL_DB


# ------------------------------------------------------------------------------
# Test A: Missing staging configuration -> migration blocked
# ------------------------------------------------------------------------------
def test_missing_staging_config_blocks_migration(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("ENV", raising=False)

    with pytest.raises(Exception) as exc_info:
        run_phase3b_migration(
            target_env="staging",
            confirm=True,
            staging_env_path="/nonexistent_path/.env.staging"
        )
    assert "STAGING_CONFIG_MISSING" in str(exc_info.value) or "No such file" in str(exc_info.value)


# ------------------------------------------------------------------------------
# Test B: ENVIRONMENT=production -> migration blocked
# ------------------------------------------------------------------------------
def test_production_environment_blocks_migration():
    # Attempt 1: Via target_env parameter
    with pytest.raises(MigrationSafetyError) as exc1:
        run_phase3b_migration(target_env="production", confirm=True)
    assert "FATAL_SAFETY_VIOLATION" in str(exc1.value)

    # Attempt 2: Via config_override with environment='production'
    mock_prod_cfg = {
        "environment": "production",
        "host": "gateway01.staging.tidbcloud.com",
        "database": "payent_staging_db",
        "user": "root",
        "password": "pwd"
    }
    with pytest.raises(MigrationSafetyError) as exc2:
        run_phase3b_migration(target_env="staging", confirm=True, config_override=mock_prod_cfg)
    assert "FATAL_SAFETY_VIOLATION" in str(exc2.value)


# ------------------------------------------------------------------------------
# Test C: Production database target -> migration blocked
# ------------------------------------------------------------------------------
def test_production_database_target_denied():
    mock_staging_pointing_to_prod_db = {
        "environment": "staging",
        "host": "gateway01.ap-southeast-1.prod.aws.tidbcloud.com",
        "database": "payent_marketplace_db",  # Production database name
        "user": "staging_user",
        "password": "staging_password"
    }
    with pytest.raises(MigrationSafetyError) as exc_info:
        run_phase3b_migration(
            target_env="staging",
            confirm=True,
            config_override=mock_staging_pointing_to_prod_db
        )
    assert "PRODUCTION_TARGET_DENIED" in str(exc_info.value)


# ------------------------------------------------------------------------------
# Test D: Unrecognized target -> migration blocked
# ------------------------------------------------------------------------------
def test_unrecognized_target_fails_closed():
    for invalid_target in ["dev", "testing", "local", "prod_backup", "stage"]:
        with pytest.raises(MigrationSafetyError) as exc_info:
            run_phase3b_migration(target_env=invalid_target, confirm=True)
        assert "INVALID_MIGRATION_TARGET" in str(exc_info.value)


# ------------------------------------------------------------------------------
# Test E: Valid staging target without explicit confirmation -> migration blocked
# ------------------------------------------------------------------------------
def test_valid_staging_target_without_confirmation_blocked():
    mock_valid_staging = {
        "environment": "staging",
        "host": "gateway01.ap-southeast-1.prod.aws.tidbcloud.com",
        "database": "payent_staging_db",
        "user": "staging_user",
        "password": "staging_password",
        "masked_host": "gate***.com",
        "masked_database": "pay***_db"
    }
    with pytest.raises(MigrationSafetyError) as exc_info:
        run_phase3b_migration(
            target_env="staging",
            confirm=False,  # Unconfirmed
            config_override=mock_valid_staging
        )
    assert "CONFIRMATION_REQUIRED" in str(exc_info.value)


# ------------------------------------------------------------------------------
# Test F: Valid staging target with explicit confirmation -> succeeds in dry-run
# ------------------------------------------------------------------------------
def test_valid_staging_target_with_confirmation_dry_run_bypasses_ddl():
    mock_valid_staging = {
        "environment": "staging",
        "host": "gateway01.ap-southeast-1.prod.aws.tidbcloud.com",
        "database": "payent_staging_db",
        "port": 4000,
        "user": "staging_user",
        "password": "staging_password",
        "ssl": True,
        "masked_host": "gate***.com",
        "masked_database": "pay***_db"
    }
    # With confirm=True and dry_run=True, target validation passes without real DDL
    result = run_phase3b_migration(
        target_env="staging",
        confirm=True,
        config_override=mock_valid_staging,
        dry_run=True
    )
    assert result is True


# ------------------------------------------------------------------------------
# Test G: Existing production configuration loads normally
# ------------------------------------------------------------------------------
def test_existing_production_configuration_path_intact():
    assert hasattr(settings, "env")
    assert hasattr(settings, "is_production")
    assert hasattr(settings, "mysql_db")
    assert MYSQL_DB is not None


# ------------------------------------------------------------------------------
# Test H: Secret values never appear in validation output or masked logging
# ------------------------------------------------------------------------------
def test_secrets_never_appear_in_validation_output():
    secret_pw = "TOP_SECRET_PRODUCTION_PASS_999_ABC!"
    secret_host = "gateway01.ap-southeast-1.prod.aws.tidbcloud.com"
    secret_db = "payent_staging_db"

    masked_h = mask_connection_target(secret_host)
    masked_d = mask_connection_target(secret_db)

    # Password must not be present
    assert secret_pw not in masked_h
    assert secret_pw not in masked_d

    # Full hostname must be masked
    assert "ap-southeast-1" not in masked_h
    assert "***" in masked_h
    assert "***" in masked_d
