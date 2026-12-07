"""
Client Service for OneClick LAN Transfer.
Connects to Host over direct Cat6 Ethernet, authenticates via pairing code,
fetches file list, streams chunks with resume support, and verifies SHA-256 integrity.
"""

import os
import json
import time
import socket
import hashlib
import logging
import threading
from pathlib import Path
from typing import List, Dict, Optional, Callable, Any, Tuple

from .file_manager import FileManager
from .authentication import (
    create_client_ssl_context,
    client_authenticate_host,
    recv_line,
)
from .integrity import verify_file_integrity
from .transfer_engine import (
    configure_high_speed_socket,
    receive_file_stream,
    TransferStatsTracker,
    TransferProgress,
)
from .error_handler import AppError, get_error

logger = logging.getLogger("OneClickLAN.Client")


def _hash_prefix_into(hasher, file_path: Path, length: int) -> None:
    """Feed the first `length` bytes of an existing .part file into `hasher` for resumed transfers."""
    buf_len = min(4 * 1024 * 1024, max(65536, length))
    buf = bytearray(buf_len)
    view = memoryview(buf)
    remaining = length
    with open(file_path, "rb", buffering=0) as f:
        while remaining > 0:
            to_read = min(buf_len, remaining)
            n = f.readinto(view[:to_read])
            if not n:
                break
            hasher.update(view[:n])
            remaining -= n


class ClientService:
    def __init__(
        self,
        host_ip: str = "192.168.50.1",
        port: int = 52428,
        destination_dir: Optional[str] = None,
        verify_sha256: bool = True,
    ):
        self.host_ip = host_ip
        self.port = port
        self.destination_dir = destination_dir or str(Path.home() / "Downloads" / "OneClickLAN_Transfers")
        self.verify_sha256 = verify_sha256

        # Session state
        self.session_token: Optional[str] = None
        self.remote_files: List[Dict[str, Any]] = []
        self.total_remote_bytes: int = 0
        self.is_connected = False
        self.is_transferring = False
        self.is_paused = False
        self.is_cancelled = False

        # Current socket
        self.tls_conn: Optional[socket.socket] = None

        # Callbacks for UI
        self.on_connected: Optional[Callable[[], None]] = None
        self.on_disconnected: Optional[Callable[[], None]] = None
        self.on_files_received: Optional[Callable[[List[Dict[str, Any]], int], None]] = None
        self.on_progress_update: Optional[Callable[[TransferProgress], None]] = None
        self.on_status_change: Optional[Callable[[str], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        self.on_transfer_complete: Optional[Callable[[], None]] = None

    def connect_and_authenticate(self, pairing_code: str, timeout: float = 5.0) -> Tuple[bool, str]:
        """
        Connects to the Host PC and executes mutual authentication.
        """
        try:
            logger.info(f"Connecting to Host at {self.host_ip}:{self.port}...")
            raw_sock = socket.create_connection((self.host_ip, self.port), timeout=timeout)
            configure_high_speed_socket(raw_sock)
            ssl_ctx = create_client_ssl_context()
            self.tls_conn = ssl_ctx.wrap_socket(raw_sock)

            # Authenticate with pairing code
            success, token_or_err = client_authenticate_host(self.tls_conn, pairing_code)
            if not success:
                self.tls_conn.close()
                self.tls_conn = None
                return False, token_or_err

            self.session_token = token_or_err
            self.is_connected = True
            logger.info("Successfully connected and authenticated with Host!")

            if self.on_connected:
                self.on_connected()

            return True, "Connected and Authenticated"

        except ConnectionRefusedError:
            return False, "Connection refused. Host service may not be running or IP is incorrect."
        except socket.timeout:
            return False, "Connection timed out. Check Ethernet cable connection."
        except Exception as e:
            logger.error(f"Failed to connect: {e}")
            return False, str(e)

    def fetch_shared_files(self) -> Tuple[bool, List[Dict[str, Any]]]:
        """
        Retrieve list of shared files from Host.
        """
        if not self.tls_conn or not self.session_token:
            return False, []

        try:
            req = json.dumps({"action": "LIST_FILES", "token": self.session_token}) + "\n"
            self.tls_conn.sendall(req.encode("utf-8"))

            line = recv_line(self.tls_conn)
            if not line:
                return False, []

            data = json.loads(line.strip())
            if data.get("status") == "OK":
                self.remote_files = data.get("files", [])
                self.total_remote_bytes = data.get("total_bytes", 0)
                if self.on_files_received:
                    self.on_files_received(self.remote_files, self.total_remote_bytes)
                return True, self.remote_files
            else:
                return False, []
        except Exception as e:
            logger.error(f"Error fetching file list: {e}")
            return False, []

    def start_transfer_batch(self, selected_files: Optional[List[str]] = None) -> None:
        """Start transfer in background worker thread."""
        if self.is_transferring:
            return

        self.is_transferring = True
        self.is_cancelled = False
        self.is_paused = False

        thread = threading.Thread(
            target=self._run_transfer_batch,
            args=(selected_files,),
            daemon=True
        )
        thread.start()

    def pause(self) -> None:
        self.is_paused = True
        if self.on_status_change:
            self.on_status_change("Transfer Paused")

    def resume(self) -> None:
        self.is_paused = False
        if self.on_status_change:
            self.on_status_change("Transfer Resumed")

    def cancel(self) -> None:
        self.is_cancelled = True
        self.is_transferring = False
        if self.on_status_change:
            self.on_status_change("Transfer Cancelled")

    def disconnect(self) -> None:
        self.cancel()
        if self.tls_conn:
            try:
                self.tls_conn.close()
            except Exception:
                pass
            self.tls_conn = None
        self.is_connected = False
        if self.on_disconnected:
            self.on_disconnected()

    def _run_transfer_batch(self, selected_files: Optional[List[str]]) -> None:
        """Executes the file batch download sequence."""
        try:
            # Filter files to download
            if selected_files is not None:
                targets = [f for f in self.remote_files if f["relative_path"] in selected_files]
            else:
                targets = list(self.remote_files)

            if not targets:
                logger.warning("No files selected for transfer.")
                self.is_transferring = False
                return

            total_batch_bytes = sum(f["size_bytes"] for f in targets)

            # Check disk space
            if not FileManager.check_disk_space(self.destination_dir, total_batch_bytes):
                raise AppError(get_error("INSUFFICIENT_DISK_SPACE"))

            tracker = TransferStatsTracker()
            cumulative_batch_bytes = 0

            for idx, file_info in enumerate(targets, start=1):
                if self.is_cancelled:
                    break

                rel_path = file_info["relative_path"]
                total_file_size = file_info["size_bytes"]
                file_name = Path(rel_path).name

                # Determine destination and partial path
                final_path, part_path = FileManager.get_destination_target(self.destination_dir, rel_path)

                # Check if partial file exists for resume
                offset = 0
                if part_path.exists():
                    current_part_size = part_path.stat().st_size
                    if current_part_size < total_file_size:
                        offset = current_part_size
                        logger.info(f"Resuming {file_name} from byte offset {offset}")
                    elif current_part_size == total_file_size:
                        # Already finished bytes, just verify
                        offset = current_part_size

                # Request file from Host
                computed_sha256: Optional[str] = None
                expected_sha256: str = ""
                if offset < total_file_size:
                    req = json.dumps({
                        "action": "DOWNLOAD_FILE",
                        "relative_path": rel_path,
                        "offset": offset,
                        "token": self.session_token
                    }) + "\n"
                    self.tls_conn.sendall(req.encode("utf-8"))

                    line = recv_line(self.tls_conn)
                    if not line:
                        raise AppError(get_error("TRANSFER_INTERRUPTED", "Host closed connection before stream."))

                    resp = json.loads(line.strip())
                    if resp.get("status") != "READY":
                        raise AppError(get_error("TRANSFER_INTERRUPTED", resp.get("reason", "Host not ready.")))

                    expected_sha256 = resp.get("expected_sha256") or ""
                    bytes_to_receive = total_file_size - offset

                    stream_hasher = hashlib.sha256() if self.verify_sha256 else None
                    if stream_hasher is not None and offset > 0 and part_path.exists():
                        _hash_prefix_into(stream_hasher, part_path, offset)

                    file_received = 0

                    def on_chunk(chunk_len: int):
                        nonlocal file_received, cumulative_batch_bytes
                        file_received += chunk_len
                        cumulative_batch_bytes += chunk_len
                        speed = tracker.update(cumulative_batch_bytes)
                        rem_batch = max(0, total_batch_bytes - cumulative_batch_bytes)
                        eta = tracker.calculate_eta(rem_batch)
                        pct = (cumulative_batch_bytes / total_batch_bytes) * 100 if total_batch_bytes > 0 else 100.0

                        if self.on_progress_update:
                            self.on_progress_update(TransferProgress(
                                current_file_name=file_name,
                                file_index=idx,
                                total_files=len(targets),
                                file_bytes_transferred=offset + file_received,
                                file_total_bytes=total_file_size,
                                total_bytes_transferred=cumulative_batch_bytes,
                                total_batch_bytes=total_batch_bytes,
                                speed_mb_s=speed,
                                eta_seconds=eta,
                                percentage=pct,
                                status="Transferring"
                            ))

                    received_now = receive_file_stream(
                        sock=self.tls_conn,
                        part_path=part_path,
                        expected_bytes=bytes_to_receive,
                        offset=offset,
                        progress_callback=on_chunk,
                        pause_flag=lambda: self.is_paused,
                        cancel_flag=lambda: self.is_cancelled,
                        hasher=stream_hasher,
                    )
                    if not self.is_cancelled and received_now < bytes_to_receive:
                        raise AppError(get_error(
                            "TRANSFER_INTERRUPTED",
                            f"Stream ended early after {offset + received_now}/{total_file_size} bytes.",
                        ))
                    if stream_hasher is not None:
                        computed_sha256 = stream_hasher.hexdigest().lower()
                else:
                    # File was already fully downloaded in .part
                    cumulative_batch_bytes += total_file_size

                if self.is_cancelled:
                    break

                # Post-transfer SHA-256 integrity verification (instant via single-pass stream hash)
                if self.verify_sha256:
                    if self.on_progress_update:
                        pct = (cumulative_batch_bytes / total_batch_bytes) * 100 if total_batch_bytes > 0 else 100.0
                        self.on_progress_update(TransferProgress(
                            current_file_name=file_name,
                            file_index=idx,
                            total_files=len(targets),
                            file_bytes_transferred=total_file_size,
                            file_total_bytes=total_file_size,
                            total_bytes_transferred=cumulative_batch_bytes,
                            total_batch_bytes=total_batch_bytes,
                            speed_mb_s=tracker.last_speed,
                            eta_seconds=0,
                            percentage=pct,
                            status="Verifying SHA-256..."
                        ))

                    if not expected_sha256:
                        req_hash = json.dumps({
                            "action": "GET_FILE_HASH",
                            "relative_path": rel_path,
                            "token": self.session_token
                        }) + "\n"
                        self.tls_conn.sendall(req_hash.encode("utf-8"))
                        hash_line = recv_line(self.tls_conn)
                        hash_data = json.loads(hash_line.strip()) if hash_line else {}
                        expected_sha256 = hash_data.get("sha256", "")

                    if expected_sha256:
                        if computed_sha256 is not None:
                            valid = (computed_sha256 == expected_sha256.lower().strip())
                        else:
                            valid = verify_file_integrity(str(part_path), expected_sha256)
                        if not valid:
                            raise AppError(get_error("HASH_MISMATCH", f"Checksum verification failed for {file_name}"))

                # Rename .part to final destination safely
                conflict_resolved_path = FileManager.resolve_file_conflict(final_path, conflict_strategy="rename")
                if part_path.exists():
                    part_path.replace(conflict_resolved_path)
                    logger.info(f"Verified & saved: {conflict_resolved_path}")

            if not self.is_cancelled:
                logger.info("Batch transfer completed successfully!")
                if self.on_transfer_complete:
                    self.on_transfer_complete()

        except AppError as ae:
            if not self.is_cancelled:
                logger.error(f"Application error during transfer: {ae.detail.title}")
                if self.on_error:
                    self.on_error(ae.detail.format_user_message())
        except Exception as e:
            if not self.is_cancelled:
                logger.error(f"Unexpected error during transfer: {e}")
                if self.on_error:
                    err = get_error("TRANSFER_INTERRUPTED", str(e))
                    self.on_error(err.format_user_message())
        finally:
            self.is_transferring = False
