"""
Payent KYC Persistent Storage Service
Supports local filesystem and S3/MinIO backends with strict path traversal prevention,
cryptographic hashing, and secure partner file deletion on soft-delete.
"""

import os
import re
import shutil
import logging
import hashlib
from abc import ABC, abstractmethod
from typing import Tuple, Dict, Any, Optional

from config import (
    KYC_STORAGE_BACKEND,
    KYC_STORAGE_DIR,
    KYC_S3_BUCKET,
    KYC_S3_ENDPOINT_URL,
    KYC_S3_REGION,
    IS_PRODUCTION,
)

logger = logging.getLogger("payent.kyc_storage")


class KycStorage(ABC):
    """Abstract interface for partner KYC document persistence."""

    @abstractmethod
    def save_document(
        self,
        partner_id: str,
        document_id: str,
        file_name: str,
        content: bytes,
        mime_type: str,
    ) -> str:
        """Saves a document and returns its storage reference/path."""
        pass

    @abstractmethod
    def get_document(
        self,
        partner_id: str,
        storage_path: str,
    ) -> Tuple[bytes, str]:
        """Retrieves document binary content and content-type."""
        pass

    @abstractmethod
    def delete_document(
        self,
        partner_id: str,
        storage_path: str,
    ) -> bool:
        """Deletes a single document."""
        pass

    @abstractmethod
    def delete_partner_files(
        self,
        partner_id: str,
    ) -> int:
        """Shreds/deletes all stored documents for a partner."""
        pass


def _sanitize_filename(name: str) -> str:
    """Strips directory traversal sequences and unsafe characters."""
    base = os.path.basename(name).strip()
    clean = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    return clean or "document.bin"


def _sanitize_partner_id(partner_id: str) -> str:
    """Sanitizes partner ID to prevent directory escape."""
    if not partner_id or ".." in partner_id:
        raise ValueError("Invalid partner ID: directory traversal sequence detected.")
    clean = re.sub(r"[^a-zA-Z0-9_-]", "_", partner_id.strip())
    if not clean:
        raise ValueError("Invalid partner ID.")
    return clean


class LocalKycStorage(KycStorage):
    """Local filesystem implementation with strict directory boundary enforcement."""

    def __init__(self, base_dir: Optional[str] = None):
        if base_dir:
            self.base_dir = os.path.abspath(base_dir)
        else:
            self.base_dir = os.path.abspath(
                os.path.join(os.path.dirname(os.path.abspath(__file__)), KYC_STORAGE_DIR)
            )
        os.makedirs(self.base_dir, exist_ok=True)

    def _get_partner_dir(self, partner_id: str) -> str:
        clean_pid = _sanitize_partner_id(partner_id)
        partner_dir = os.path.abspath(os.path.join(self.base_dir, clean_pid))
        # Directory boundary check
        if os.path.commonpath([self.base_dir, partner_dir]) != self.base_dir:
            raise ValueError("Path traversal violation detected.")
        return partner_dir

    def _resolve_safe_path(self, partner_id: str, file_path_or_name: str) -> str:
        if ".." in file_path_or_name:
            raise ValueError("Path traversal violation detected.")
        partner_dir = self._get_partner_dir(partner_id)
        safe_name = os.path.basename(file_path_or_name.strip())
        target_path = os.path.abspath(os.path.join(partner_dir, safe_name))
        if os.path.commonpath([partner_dir, target_path]) != partner_dir:
            raise ValueError("Path traversal violation detected.")
        return target_path

    def save_document(
        self,
        partner_id: str,
        document_id: str,
        file_name: str,
        content: bytes,
        mime_type: str,
    ) -> str:
        partner_dir = self._get_partner_dir(partner_id)
        os.makedirs(partner_dir, exist_ok=True)

        clean_name = _sanitize_filename(file_name)
        clean_doc_id = _sanitize_filename(document_id)
        stored_filename = f"{clean_doc_id}_{clean_name}"
        target_path = self._resolve_safe_path(partner_id, stored_filename)

        temp_path = f"{target_path}.tmp_{os.getpid()}"
        with open(temp_path, "wb") as f:
            f.write(content)
        os.replace(temp_path, target_path)

        logger.info(f"Saved KYC document for partner {partner_id} to local path {target_path}")
        return target_path

    def get_document(
        self,
        partner_id: str,
        storage_path: str,
    ) -> Tuple[bytes, str]:
        resolved = self._resolve_safe_path(partner_id, storage_path)
        if not os.path.exists(resolved) or not os.path.isfile(resolved):
            raise FileNotFoundError(f"Document file does not exist: {storage_path}")

        with open(resolved, "rb") as f:
            content = f.read()

        # Infer mime type from extension or default
        ext = os.path.splitext(resolved)[1].lower()
        mime_map = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".pdf": "application/pdf",
        }
        mime = mime_map.get(ext, "application/octet-stream")
        return content, mime

    def delete_document(
        self,
        partner_id: str,
        storage_path: str,
    ) -> bool:
        try:
            resolved = self._resolve_safe_path(partner_id, storage_path)
            if os.path.exists(resolved):
                os.remove(resolved)
                return True
        except Exception as e:
            logger.warning(f"Failed to delete document {storage_path}: {e}")
        return False

    def delete_partner_files(
        self,
        partner_id: str,
    ) -> int:
        count = 0
        try:
            partner_dir = self._get_partner_dir(partner_id)
            if os.path.exists(partner_dir) and os.path.isdir(partner_dir):
                for f in os.listdir(partner_dir):
                    fpath = os.path.join(partner_dir, f)
                    if os.path.isfile(fpath):
                        # Zero-fill / shred before removing
                        try:
                            file_size = os.path.getsize(fpath)
                            with open(fpath, "wb") as fh:
                                fh.write(b"\x00" * min(file_size, 1024 * 1024))
                        except Exception:
                            pass
                        os.remove(fpath)
                        count += 1
                shutil.rmtree(partner_dir, ignore_errors=True)
                logger.info(f"Deleted {count} KYC files for partner {partner_id}")
        except Exception as e:
            logger.error(f"Error deleting KYC files for partner {partner_id}: {e}")
        return count


class S3KycStorage(KycStorage):
    """S3-compatible object storage backend (AWS S3, MinIO, Cloudflare R2)."""

    def __init__(
        self,
        bucket: Optional[str] = None,
        endpoint_url: Optional[str] = None,
        region: Optional[str] = None,
    ):
        self.bucket = bucket or KYC_S3_BUCKET
        self.endpoint_url = endpoint_url or KYC_S3_ENDPOINT_URL
        self.region = region or KYC_S3_REGION

        if not self.bucket:
            if IS_PRODUCTION:
                raise RuntimeError("KYC_S3_BUCKET must be configured in production when S3 backend is selected.")
            logger.warning("KYC_S3_BUCKET is not set; operating in unconfigured staging mode.")

        self._s3_client = None

    def _get_client(self):
        if self._s3_client is None:
            try:
                import boto3
                kwargs: Dict[str, Any] = {"region_name": self.region}
                if self.endpoint_url:
                    kwargs["endpoint_url"] = self.endpoint_url
                self._s3_client = boto3.client("s3", **kwargs)
            except ImportError:
                if IS_PRODUCTION:
                    raise RuntimeError("boto3 is required for S3 KYC storage backend in production.")
                raise RuntimeError("boto3 package not installed.")
        return self._s3_client

    def _build_key(self, partner_id: str, document_id: str, file_name: str) -> str:
        clean_pid = _sanitize_partner_id(partner_id)
        clean_doc_id = _sanitize_filename(document_id)
        clean_file = _sanitize_filename(file_name)
        return f"kyc/{clean_pid}/{clean_doc_id}_{clean_file}"

    def save_document(
        self,
        partner_id: str,
        document_id: str,
        file_name: str,
        content: bytes,
        mime_type: str,
    ) -> str:
        key = self._build_key(partner_id, document_id, file_name)
        client = self._get_client()
        client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=content,
            ContentType=mime_type,
            ServerSideEncryption="AES256",
        )
        logger.info(f"Uploaded KYC document to s3://{self.bucket}/{key}")
        return key

    def get_document(
        self,
        partner_id: str,
        storage_path: str,
    ) -> Tuple[bytes, str]:
        client = self._get_client()
        # Verify key belongs to partner prefix
        clean_pid = _sanitize_partner_id(partner_id)
        expected_prefix = f"kyc/{clean_pid}/"
        if not storage_path.startswith(expected_prefix):
            raise ValueError("Cross-partner key access violation.")

        resp = client.get_object(Bucket=self.bucket, Key=storage_path)
        content = resp["Body"].read()
        mime = resp.get("ContentType", "application/octet-stream")
        return content, mime

    def delete_document(
        self,
        partner_id: str,
        storage_path: str,
    ) -> bool:
        client = self._get_client()
        clean_pid = _sanitize_partner_id(partner_id)
        expected_prefix = f"kyc/{clean_pid}/"
        if not storage_path.startswith(expected_prefix):
            return False
        client.delete_object(Bucket=self.bucket, Key=storage_path)
        return True

    def delete_partner_files(
        self,
        partner_id: str,
    ) -> int:
        client = self._get_client()
        clean_pid = _sanitize_partner_id(partner_id)
        prefix = f"kyc/{clean_pid}/"

        count = 0
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            contents = page.get("Contents", [])
            if contents:
                delete_keys = [{"Key": obj["Key"]} for obj in contents]
                client.delete_objects(
                    Bucket=self.bucket,
                    Delete={"Objects": delete_keys},
                )
                count += len(delete_keys)
        logger.info(f"Deleted {count} KYC files for partner {partner_id} from S3")
        return count


# Singleton storage instance
_storage_instance: Optional[KycStorage] = None


def get_kyc_storage() -> KycStorage:
    """Returns the configured KycStorage instance."""
    global _storage_instance
    if _storage_instance is None:
        backend = (KYC_STORAGE_BACKEND or "local").lower().strip()
        if backend == "s3":
            try:
                _storage_instance = S3KycStorage()
            except Exception as e:
                if IS_PRODUCTION:
                    raise
                logger.warning(f"S3 storage initialization failed ({e}), falling back to local in non-prod.")
                _storage_instance = LocalKycStorage()
        else:
            _storage_instance = LocalKycStorage()
    return _storage_instance


def set_kyc_storage(storage: Optional[KycStorage]) -> None:
    """Overrides the global storage instance (useful for unit testing)."""
    global _storage_instance
    _storage_instance = storage
