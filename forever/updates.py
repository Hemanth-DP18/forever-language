"""Reviewable project updates for Forever.

This module stages text changes, shows a diff, and applies them only after
explicit host approval. It never executes proposed code.
"""
from dataclasses import dataclass
import base64
import difflib
import hashlib
import os
from pathlib import Path
import tempfile
import uuid


class UpdateError(Exception):
    """Raised when an update cannot safely be proposed, applied, or reverted."""


def _digest(content):
    return hashlib.sha256(content).hexdigest()


@dataclass(frozen=True)
class UpdateProposal:
    proposal_id: str
    path: str
    content: str
    original_digest: str | None


@dataclass(frozen=True)
class UpdateReceipt:
    receipt_id: str
    path: str
    applied_digest: str
    previous_content: bytes | None


class UpdateManager:
    """Manage reviewable text updates within one existing project directory."""

    def __init__(self, project_root):
        self.project_root = Path(project_root).resolve()
        if not self.project_root.is_dir():
            raise UpdateError("Project root must be an existing directory")
        self._proposals = {}
        self._receipts = {}

    def _target(self, relative_path):
        if not isinstance(relative_path, str) or not relative_path.strip():
            raise UpdateError("Update path must be a non-empty string")
        raw = Path(relative_path)
        if raw.is_absolute():
            raise UpdateError("Update path must be relative to the project")
        candidate = self.project_root / raw
        # Reject symlinks in every existing path component, even if they point
        # back inside the project. This reduces aliasing and race exposure.
        current = self.project_root
        for part in raw.parts:
            if part in ("", "."):
                continue
            if part == "..":
                raise UpdateError("Update path must stay inside the project")
            current = current / part
            if current.is_symlink():
                raise UpdateError("Update paths cannot contain symbolic links")
        target = candidate.resolve(strict=False)
        if not target.is_relative_to(self.project_root):
            raise UpdateError("Update path must stay inside the project")
        if target == self.project_root:
            raise UpdateError("Update path must name a file")
        if not target.parent.is_dir():
            raise UpdateError("Update parent directory must already exist")
        if target.exists() and not target.is_file():
            raise UpdateError("Update target must be a regular file")
        return target

    def propose(self, relative_path, content):
        """Create an in-memory proposal without changing project files."""
        if not isinstance(content, str):
            raise UpdateError("Proposed content must be a string")
        target = self._target(relative_path)
        try:
            previous = target.read_bytes() if target.exists() else None
            if previous is not None:
                previous.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise UpdateError(f"Cannot read existing UTF-8 file: {exc}") from exc
        proposal = UpdateProposal(
            proposal_id=uuid.uuid4().hex,
            path=target.relative_to(self.project_root).as_posix(),
            content=content,
            original_digest=_digest(previous) if previous is not None else None,
        )
        self._proposals[proposal.proposal_id] = proposal
        return proposal

    def review(self, proposal):
        """Return a unified diff for a proposal; does not apply it."""
        self._require_proposal(proposal)
        target = self._target(proposal.path)
        try:
            current = target.read_text(encoding="utf-8") if target.exists() else ""
        except (OSError, UnicodeDecodeError) as exc:
            raise UpdateError(f"Cannot review target file: {exc}") from exc
        return "".join(difflib.unified_diff(
            current.splitlines(keepends=True),
            proposal.content.splitlines(keepends=True),
            fromfile=f"a/{proposal.path}",
            tofile=f"proposed/{proposal.path}",
        ))

    def _require_proposal(self, proposal):
        if not isinstance(proposal, UpdateProposal):
            raise UpdateError("A valid update proposal is required")
        if self._proposals.get(proposal.proposal_id) != proposal:
            raise UpdateError("Unknown or already-used update proposal")

    def apply(self, proposal, *, approved=False):
        """Apply only after the host explicitly passes approved=True."""
        self._require_proposal(proposal)
        if approved is not True:
            raise UpdateError("Host approval is required before applying an update")
        target = self._target(proposal.path)
        try:
            previous = target.read_bytes() if target.exists() else None
        except OSError as exc:
            raise UpdateError(f"Cannot read update target: {exc}") from exc
        current_digest = _digest(previous) if previous is not None else None
        if current_digest != proposal.original_digest:
            raise UpdateError("Target changed after proposal; create a new proposal")
        encoded = proposal.content.encode("utf-8")
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=target.parent, prefix=".forever-update-",
                delete=False
            ) as temp:
                temp_name = temp.name
                temp.write(encoded)
                temp.flush()
                os.fsync(temp.fileno())
            if target.is_symlink():
                raise UpdateError("Update target became a symbolic link")
            os.replace(temp_name, target)
            temp_name = None
        except OSError as exc:
            raise UpdateError(f"Cannot apply update: {exc}") from exc
        finally:
            if temp_name is not None:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
        receipt = UpdateReceipt(
            receipt_id=uuid.uuid4().hex,
            path=proposal.path,
            applied_digest=_digest(encoded),
            previous_content=previous,
        )
        self._receipts[receipt.receipt_id] = receipt
        del self._proposals[proposal.proposal_id]
        return receipt

    def export_receipt(self, receipt):
        """Return a JSON-compatible rollback receipt for host-managed storage."""
        if not isinstance(receipt, UpdateReceipt) or self._receipts.get(receipt.receipt_id) != receipt:
            raise UpdateError("A valid active update receipt is required")
        return {
            "format_version": 1,
            "receipt_id": receipt.receipt_id,
            "path": receipt.path,
            "applied_digest": receipt.applied_digest,
            "previous_content": (
                base64.b64encode(receipt.previous_content).decode("ascii")
                if receipt.previous_content is not None else None
            ),
        }

    def restore_receipt(self, data):
        """Restore an exported receipt after restart; rollback still checks file digest."""
        if (not isinstance(data, dict) or isinstance(data.get("format_version"), bool) or
                data.get("format_version") != 1):
            raise UpdateError("Unsupported or invalid rollback receipt format")
        if set(data) != {"format_version", "receipt_id", "path", "applied_digest", "previous_content"}:
            raise UpdateError("Rollback receipt fields are invalid")
        receipt_id = data.get("receipt_id")
        path = data.get("path")
        applied_digest = data.get("applied_digest")
        encoded_previous = data.get("previous_content")
        if not isinstance(receipt_id, str) or len(receipt_id) != 32 or any(
            char not in "0123456789abcdef" for char in receipt_id
        ):
            raise UpdateError("Rollback receipt has an invalid identifier")
        if not isinstance(applied_digest, str) or len(applied_digest) != 64 or any(
            char not in "0123456789abcdef" for char in applied_digest
        ):
            raise UpdateError("Rollback receipt has an invalid applied digest")
        target = self._target(path)
        normalized_path = target.relative_to(self.project_root).as_posix()
        if normalized_path != path:
            raise UpdateError("Rollback receipt path must be normalized")
        if encoded_previous is None:
            previous = None
        elif isinstance(encoded_previous, str):
            try:
                previous = base64.b64decode(encoded_previous, validate=True)
                previous.decode("utf-8")
            except (ValueError, UnicodeDecodeError) as exc:
                raise UpdateError("Rollback receipt has invalid previous content") from exc
        else:
            raise UpdateError("Rollback receipt previous content must be text data or null")
        receipt = UpdateReceipt(receipt_id, normalized_path, applied_digest, previous)
        if receipt_id in self._receipts:
            raise UpdateError("Rollback receipt is already registered")
        self._receipts[receipt_id] = receipt
        return receipt
    def rollback(self, receipt):
        """Restore the previous bytes, but only if the applied file is unchanged."""
        if not isinstance(receipt, UpdateReceipt):
            raise UpdateError("A valid update receipt is required")
        if self._receipts.get(receipt.receipt_id) != receipt:
            raise UpdateError("Unknown or already-used update receipt")
        target = self._target(receipt.path)
        try:
            current = target.read_bytes() if target.exists() else None
        except OSError as exc:
            raise UpdateError(f"Cannot read rollback target: {exc}") from exc
        if current is None or _digest(current) != receipt.applied_digest:
            raise UpdateError("File changed after update; refusing unsafe rollback")
        if receipt.previous_content is None:
            try:
                target.unlink()
            except OSError as exc:
                raise UpdateError(f"Cannot remove newly created file: {exc}") from exc
        else:
            temp_name = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="wb", dir=target.parent, prefix=".forever-rollback-",
                    delete=False
                ) as temp:
                    temp_name = temp.name
                    temp.write(receipt.previous_content)
                    temp.flush()
                    os.fsync(temp.fileno())
                if target.is_symlink():
                    raise UpdateError("Rollback target became a symbolic link")
                os.replace(temp_name, target)
                temp_name = None
            except OSError as exc:
                raise UpdateError(f"Cannot restore previous file: {exc}") from exc
            finally:
                if temp_name is not None:
                    try:
                        os.unlink(temp_name)
                    except OSError:
                        pass
        del self._receipts[receipt.receipt_id]
        return True
