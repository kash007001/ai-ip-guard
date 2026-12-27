"""
Timestamped backup, atomic file writer, and transactional rollback engine.
Guarantees that any failed configuration apply restores the user's prior state cleanly.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write text atomically using a sibling temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding=encoding) as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class BackupManager:
    """Manages timestamped snapshots and safe rollback under <state_dir>/backups/."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = Path(state_dir)
        self.backups_root = self.state_dir / "backups"

    def create_backup(
        self,
        target_paths: Sequence[Path],
        reason: str = "configure",
        revert_commands: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Snapshot existing target files (and record non-existent ones so rollback removes them)."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_dir = self.backups_root / ts
        files_dir = backup_dir / "files"
        files_dir.mkdir(parents=True, exist_ok=True)

        entries: List[Dict[str, Any]] = []
        seen = set()
        for idx, raw_path in enumerate(target_paths):
            target = Path(raw_path).expanduser().resolve()
            if str(target) in seen:
                continue
            seen.add(str(target))
            if target.exists() and target.is_file():
                snap_name = f"{idx:03d}_{target.name}"
                snap_path = files_dir / snap_name
                shutil.copy2(target, snap_path)
                entries.append(
                    {
                        "original_path": str(target),
                        "existed": True,
                        "snapshot_rel": f"files/{snap_name}",
                        "sha256": _sha256_file(target),
                    }
                )
            else:
                entries.append(
                    {
                        "original_path": str(target),
                        "existed": False,
                        "snapshot_rel": "",
                        "sha256": "",
                    }
                )

        manifest = {
            "backup_id": ts,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "reason": reason,
            "files": entries,
            "revert_commands": list(revert_commands or []),
        }
        atomic_write_text(
            backup_dir / "manifest.json",
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        )
        return manifest

    def list_backups(self) -> List[Dict[str, Any]]:
        if not self.backups_root.exists():
            return []
        items: List[Dict[str, Any]] = []
        for entry in sorted(self.backups_root.iterdir(), reverse=True):
            manifest_path = entry / "manifest.json"
            if not entry.is_dir() or not manifest_path.exists():
                continue
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                items.append(data)
            except Exception:
                continue
        return items

    def rollback(self, backup_id: str = "latest", dry_run: bool = False) -> Dict[str, Any]:
        """Restore files from a specified backup ID (or latest). Removes files newly created after backup."""
        backups = self.list_backups()
        if not backups:
            return {"ok": False, "error": "no_backups_found", "restored": [], "removed": []}

        manifest = None
        if backup_id in ("", "latest"):
            manifest = backups[0]
        else:
            for item in backups:
                if item.get("backup_id") == backup_id:
                    manifest = item
                    break
        if manifest is None:
            return {"ok": False, "error": f"backup_not_found:{backup_id}", "restored": [], "removed": []}

        backup_dir = self.backups_root / manifest["backup_id"]
        restored: List[str] = []
        removed: List[str] = []
        errors: List[str] = []

        for fentry in manifest.get("files", []):
            orig = Path(fentry["original_path"])
            if fentry.get("existed"):
                snap = backup_dir / fentry["snapshot_rel"]
                if not snap.exists():
                    errors.append(f"missing_snapshot:{snap}")
                    continue
                if not dry_run:
                    try:
                        orig.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(snap, orig)
                    except OSError as exc:
                        errors.append(f"restore_failed:{orig}:{exc}")
                        continue
                restored.append(str(orig))
            else:
                if orig.exists():
                    if not dry_run:
                        try:
                            orig.unlink()
                        except OSError as exc:
                            errors.append(f"remove_failed:{orig}:{exc}")
                            continue
                    removed.append(str(orig))

        return {
            "ok": not errors,
            "dry_run": dry_run,
            "backup_id": manifest["backup_id"],
            "restored": restored,
            "removed": removed,
            "errors": errors,
            "revert_commands": manifest.get("revert_commands", []),
        }

    def apply_with_auto_rollback(
        self,
        planned_writes: Dict[Path, str],
        reason: str = "configure",
        verify_fn: Optional[Callable[[], bool]] = None,
        revert_commands: Optional[Sequence[str]] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Backup target files, write all planned contents atomically, optionally run verify_fn,
        and automatically roll back if any write or verification fails.
        """
        target_paths = list(planned_writes.keys())
        if dry_run:
            return {
                "ok": True,
                "dry_run": True,
                "backup_id": "",
                "written": [str(p) for p in target_paths],
                "rolled_back": False,
            }

        manifest = self.create_backup(target_paths, reason=reason, revert_commands=revert_commands)
        written: List[str] = []
        try:
            for path, content in planned_writes.items():
                atomic_write_text(Path(path), content)
                written.append(str(path))
            if verify_fn is not None and not verify_fn():
                rb = self.rollback(manifest["backup_id"], dry_run=False)
                return {
                    "ok": False,
                    "dry_run": False,
                    "backup_id": manifest["backup_id"],
                    "written": written,
                    "rolled_back": True,
                    "rollback_result": rb,
                    "error": "post_apply_verify_failed",
                }
            return {
                "ok": True,
                "dry_run": False,
                "backup_id": manifest["backup_id"],
                "written": written,
                "rolled_back": False,
            }
        except Exception as exc:
            rb = self.rollback(manifest["backup_id"], dry_run=False)
            return {
                "ok": False,
                "dry_run": False,
                "backup_id": manifest["backup_id"],
                "written": written,
                "rolled_back": True,
                "rollback_result": rb,
                "error": f"{type(exc).__name__}: {exc}",
            }
