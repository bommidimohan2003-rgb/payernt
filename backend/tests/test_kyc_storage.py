"""
Unit tests for backend/kyc_storage.py
Tests:
- Local filesystem storage: save, retrieve, delete, delete_partner_files
- Path traversal defenses (partner_id, file_name)
- S3 storage: save, retrieve, delete, delete_partner_files with mocked boto3
- Factory and fallback behaviors
"""

import os
import sys
import shutil
import tempfile
import pytest
from unittest.mock import MagicMock, patch

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from kyc_storage import (
    LocalKycStorage,
    S3KycStorage,
    get_kyc_storage,
    set_kyc_storage,
    _sanitize_filename,
    _sanitize_partner_id,
)


@pytest.fixture
def temp_kyc_dir():
    temp_dir = tempfile.mkdtemp(prefix="test_kyc_storage_")
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


# ==============================================================================
# LOCAL STORAGE TESTS
# ==============================================================================

def test_local_storage_save_and_get(temp_kyc_dir):
    storage = LocalKycStorage(base_dir=temp_kyc_dir)
    partner_id = "PAY-DEL-PARTNER-001"
    doc_id = "DOC-A1B2C3"
    content = b"PDF_SAMPLE_DATA_BYTES"
    file_name = "driving_license.pdf"
    mime_type = "application/pdf"

    saved_path = storage.save_document(partner_id, doc_id, file_name, content, mime_type)
    assert os.path.exists(saved_path)
    assert partner_id in saved_path

    retrieved_bytes, retrieved_mime = storage.get_document(partner_id, saved_path)
    assert retrieved_bytes == content
    assert retrieved_mime == "application/pdf"


def test_local_storage_path_traversal_prevention(temp_kyc_dir):
    storage = LocalKycStorage(base_dir=temp_kyc_dir)

    # Malicious partner ID with traversal
    with pytest.raises(ValueError):
        storage._get_partner_dir("../../etc")

    # Malicious file path with traversal
    with pytest.raises(ValueError):
        storage._resolve_safe_path("PARTNER-1", "../../../secret.txt")


def test_local_storage_delete_single_document(temp_kyc_dir):
    storage = LocalKycStorage(base_dir=temp_kyc_dir)
    partner_id = "PARTNER-DEL"
    saved_path = storage.save_document(
        partner_id, "DOC-1", "doc.png", b"IMAGE_DATA", "image/png"
    )
    assert os.path.exists(saved_path)

    deleted = storage.delete_document(partner_id, saved_path)
    assert deleted is True
    assert not os.path.exists(saved_path)


def test_local_storage_delete_partner_files(temp_kyc_dir):
    storage = LocalKycStorage(base_dir=temp_kyc_dir)
    partner_id = "PARTNER-PURGE"

    storage.save_document(partner_id, "DOC-1", "doc1.jpg", b"111", "image/jpeg")
    storage.save_document(partner_id, "DOC-2", "doc2.jpg", b"222", "image/jpeg")
    storage.save_document(partner_id, "DOC-3", "doc3.jpg", b"333", "image/jpeg")

    partner_dir = storage._get_partner_dir(partner_id)
    assert os.path.exists(partner_dir)
    assert len(os.listdir(partner_dir)) == 3

    deleted_count = storage.delete_partner_files(partner_id)
    assert deleted_count == 3
    assert not os.path.exists(partner_dir)


def test_local_storage_nonexistent_file_raises_not_found(temp_kyc_dir):
    storage = LocalKycStorage(base_dir=temp_kyc_dir)
    with pytest.raises(FileNotFoundError):
        storage.get_document("PARTNER-1", "nonexistent_file.pdf")


# ==============================================================================
# S3 STORAGE TESTS (MOCKED BOTO3)
# ==============================================================================

def test_s3_storage_save_and_get():
    mock_boto = MagicMock()
    mock_s3 = MagicMock()
    mock_boto.client.return_value = mock_s3

    with patch.dict("sys.modules", {"boto3": mock_boto}):
        storage = S3KycStorage(bucket="payent-test-kyc", region="ap-south-1")
        storage._s3_client = mock_s3

        # Save document
        key = storage.save_document(
            partner_id="PARTNER-S3",
            document_id="DOC-99",
            file_name="aadhaar.png",
            content=b"PNG_BYTES",
            mime_type="image/png",
        )
        assert key.startswith("kyc/PARTNER-S3/DOC-99_aadhaar")
        mock_s3.put_object.assert_called_once()

        # Get document
        mock_body = MagicMock()
        mock_body.read.return_value = b"PNG_BYTES"
        mock_s3.get_object.return_value = {
            "Body": mock_body,
            "ContentType": "image/png",
        }

        content, mime = storage.get_document("PARTNER-S3", key)
        assert content == b"PNG_BYTES"
        assert mime == "image/png"


def test_s3_storage_cross_partner_key_access_rejected():
    storage = S3KycStorage(bucket="payent-test-kyc")
    storage._s3_client = MagicMock()

    # Partner A tries to access Partner B's key
    with pytest.raises(ValueError):
        storage.get_document("PARTNER-A", "kyc/PARTNER-B/DOC-1_license.pdf")


def test_s3_storage_delete_partner_files():
    mock_s3 = MagicMock()
    storage = S3KycStorage(bucket="payent-test-kyc")
    storage._s3_client = mock_s3

    paginator = MagicMock()
    paginator.paginate.return_value = [
        {"Contents": [{"Key": "kyc/PARTNER-P/doc1.pdf"}, {"Key": "kyc/PARTNER-P/doc2.pdf"}]}
    ]
    mock_s3.get_paginator.return_value = paginator

    count = storage.delete_partner_files("PARTNER-P")
    assert count == 2
    mock_s3.delete_objects.assert_called_once()


# ==============================================================================
# FACTORY & SANITIZATION TESTS
# ==============================================================================

def test_sanitize_helpers():
    assert _sanitize_filename("../../etc/passwd.jpg") == "passwd.jpg"
    assert _sanitize_filename("valid_doc-1.2.pdf") == "valid_doc-1.2.pdf"
    assert _sanitize_partner_id("PARTNER/123\\456") == "PARTNER_123_456"


def test_factory_returns_singleton():
    set_kyc_storage(None)
    s1 = get_kyc_storage()
    s2 = get_kyc_storage()
    assert s1 is s2
    assert isinstance(s1, LocalKycStorage)
    set_kyc_storage(None)
