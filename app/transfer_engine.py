"""
High-Performance Streaming File Transfer Engine for OneClick LAN Transfer.
Supports 100GB+ files, multi-Gigabit Ethernet saturation, resume capability,
single-pass in-stream SHA-256 hashing, and throttled real-time statistics.
"""

import os
import time
import socket
import logging
from collections import deque
from pathlib import Path
from dataclasses import dataclass
from typing import Callable, Optional, Any, Deque, Tuple

logger = logging.getLogger("OneClickLAN.TransferEngine")

# Always-on maximum throughput buffers (no manual tuning required):
# - 8 MB contiguous send chunks & file I/O buffering minimize syscall overhead
# - 1 MB reusable recv_into buffer drains OpenSSL records with zero heap allocations
# - 4 MB TCP kernel socket buffers + TCP_NODELAY saturate 1GbE / 2.5GbE / 10GbE links
DEFAULT_BUFFER_SIZE = 8 * 1024 * 1024
RECV_BUFFER_SIZE = 1 * 1024 * 1024
FILE_IO_BUFFER_SIZE = 8 * 1024 * 1024
SOCKET_KERNEL_BUFFER_SIZE = 4 * 1024 * 1024
PROGRESS_MIN_INTERVAL = 0.05  # ~20 Hz UI updates; prevents Qt event-loop flooding


@dataclass
class TransferProgress:
    current_file_name: str
    file_index: int
    total_files: int
    file_bytes_transferred: int
    file_total_bytes: int
    total_bytes_transferred: int
    total_batch_bytes: int
    speed_mb_s: float
    eta_seconds: int
    percentage: float
    status: str  # "Transferring", "Verifying SHA-256", "Paused", "Completed", "Failed"


def configure_high_speed_socket(sock: socket.socket) -> None:
    """Tune a raw TCP socket for maximum LAN throughput and low control-frame latency."""
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    for opt in (socket.SO_SNDBUF, socket.SO_RCVBUF):
        try:
            sock.setsockopt(socket.SOL_SOCKET, opt, SOCKET_KERNEL_BUFFER_SIZE)
        except OSError:
            pass


class TransferStatsTracker:
    """Calculates smoothed transfer speed (MB/s) and ETA in O(1) amortized time."""

    def __init__(self, window_seconds: float = 1.5):
        self.window_seconds = window_seconds
        self.history: Deque[Tuple[float, int]] = deque()
        self.last_speed: float = 0.0

    def update(self, current_bytes: int) -> float:
        now = time.monotonic()
        self.history.append((now, current_bytes))

        cutoff = now - self.window_seconds
        while len(self.history) > 2 and self.history[0][0] < cutoff:
            self.history.popleft()

        if len(self.history) >= 2:
            time_delta = self.history[-1][0] - self.history[0][0]
            bytes_delta = self.history[-1][1] - self.history[0][1]
            if time_delta > 0:
                self.last_speed = (bytes_delta / (1024 * 1024)) / time_delta

        return max(0.0, self.last_speed)

    def calculate_eta(self, remaining_bytes: int) -> int:
        if self.last_speed <= 0.01:
            return 0
        speed_bytes_sec = self.last_speed * 1024 * 1024
        return int(remaining_bytes / speed_bytes_sec)


def send_file_stream(
    sock: socket.socket,
    file_path: str,
    offset: int = 0,
    chunk_size: int = DEFAULT_BUFFER_SIZE,
    progress_callback: Optional[Callable[[int], None]] = None,
    pause_flag: Optional[Callable[[], bool]] = None,
    cancel_flag: Optional[Callable[[], bool]] = None,
    hasher: Optional[Any] = None,
) -> int:
    """
    Streams binary chunks of a file across the TLS socket starting from offset
    using a reusable zero-allocation memoryview buffer and optional single-pass hashing.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Source file not found: {file_path}")

    file_size = os.path.getsize(file_path)
    remaining_total = max(0, file_size - offset)
    if remaining_total == 0:
        return 0

    buf_len = max(65536, min(chunk_size, remaining_total))
    buf = bytearray(buf_len)
    view = memoryview(buf)

    total_sent = 0
    pending_progress = 0
    last_emit = time.monotonic()

    with open(file_path, "rb", buffering=0) as f:
        if offset > 0:
            f.seek(offset)

        while (offset + total_sent) < file_size:
            if cancel_flag and cancel_flag():
                logger.info(f"Send cancelled for {file_path}")
                break

            while pause_flag and pause_flag():
                time.sleep(0.1)
                if cancel_flag and cancel_flag():
                    break

            bytes_to_read = min(buf_len, file_size - (offset + total_sent))
            n_read = f.readinto(view[:bytes_to_read])
            if not n_read:
                break

            slice_view = view[:n_read]
            if hasher is not None:
                hasher.update(slice_view)

            sock.sendall(slice_view)
            total_sent += n_read
            pending_progress += n_read

            if progress_callback:
                now = time.monotonic()
                if (now - last_emit) >= PROGRESS_MIN_INTERVAL or (offset + total_sent) >= file_size:
                    progress_callback(pending_progress)
                    pending_progress = 0
                    last_emit = now

    if progress_callback and pending_progress > 0:
        progress_callback(pending_progress)

    return total_sent


def receive_file_stream(
    sock: socket.socket,
    part_path: Path,
    expected_bytes: int,
    offset: int = 0,
    chunk_size: int = RECV_BUFFER_SIZE,
    progress_callback: Optional[Callable[[int], None]] = None,
    pause_flag: Optional[Callable[[], bool]] = None,
    cancel_flag: Optional[Callable[[], bool]] = None,
    hasher: Optional[Any] = None,
) -> int:
    """
    Receives binary stream from TLS socket into a reusable zero-allocation buffer,
    updates an optional streaming SHA-256 hasher in RAM, and writes sequentially
    using an 8 MB file buffer.
    """
    part_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "r+b" if part_path.exists() and offset > 0 else "wb"

    if expected_bytes <= 0:
        if mode == "wb":
            part_path.write_bytes(b"")
        return 0

    buf_len = max(65536, min(chunk_size, expected_bytes))
    buf = bytearray(buf_len)
    view = memoryview(buf)

    total_received = 0
    pending_progress = 0
    last_emit = time.monotonic()

    with open(part_path, mode, buffering=FILE_IO_BUFFER_SIZE) as f:
        if offset > 0:
            f.seek(offset)

        while total_received < expected_bytes:
            if cancel_flag and cancel_flag():
                logger.info(f"Receive cancelled for {part_path.name}")
                break

            while pause_flag and pause_flag():
                time.sleep(0.1)
                if cancel_flag and cancel_flag():
                    break

            bytes_to_read = min(buf_len, expected_bytes - total_received)
            n_recv = sock.recv_into(view[:bytes_to_read], bytes_to_read)
            if not n_recv:
                logger.warning(f"Connection closed by sender after {total_received}/{expected_bytes} bytes.")
                break

            slice_view = view[:n_recv]
            if hasher is not None:
                hasher.update(slice_view)
            f.write(slice_view)

            total_received += n_recv
            pending_progress += n_recv

            if progress_callback:
                now = time.monotonic()
                if (now - last_emit) >= PROGRESS_MIN_INTERVAL or total_received >= expected_bytes:
                    progress_callback(pending_progress)
                    pending_progress = 0
                    last_emit = now

        f.flush()

    if progress_callback and pending_progress > 0:
        progress_callback(pending_progress)

    return total_received
