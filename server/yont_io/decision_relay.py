"""Short-lived decision requests for the single shared portal process.

The existing enrolled workers pull these only after their normal queue is empty.
No workstation address, model weights or free-form prompt is submitted by a browser.
"""
import secrets
import threading
import time
from dataclasses import dataclass, field
from functools import cached_property

from fastapi import HTTPException

from .decision_cases import CaseModels, packets


@dataclass
class Task:
    owner: str
    worker: str
    packet: dict
    deadline: float
    claimed: bool = False
    done: threading.Event = field(default_factory=threading.Event)
    result: dict | None = None


class DecisionRelay:
    def __init__(self):
        self.lock = threading.Lock()
        self.pending: dict[str, Task] = {}
        self.seen: dict[str, float] = {}
        self.reviews: dict[tuple[str, str], float] = {}

    @cached_property
    def models(self):
        return CaseModels()

    def claim(self, worker, permitted):
        with self.lock:
            now = time.monotonic()
            self.seen[worker] = now
            for lease, job in self.pending.items():
                if job.worker != worker or job.claimed or job.done.is_set() or job.deadline <= now:
                    continue
                if not permitted(job.owner):
                    job.done.set()
                    continue
                job.claimed = True
                return {"kind": "decision", "lease": lease, "packet": job.packet}
        return None

    def finish(self, worker, lease, result, permitted):
        with self.lock:
            job = self.pending.get(lease)
            if (not job or not job.claimed or job.done.is_set() or job.worker != worker
                    or job.deadline <= time.monotonic()):
                raise HTTPException(409)
            if not permitted(job.owner):
                job.done.set()
                raise HTTPException(403)
            job.result = result
            job.done.set()
        return {"ok": True}

    def send(self, owner, packet):
        worker = "training-gpu" if packet["operation"] == "train" else "inference-mac"
        lease = secrets.token_urlsafe(36)
        start = time.monotonic()
        job = Task(owner, worker, packet, start + 55)
        with self.lock:
            if worker not in self.seen or start - self.seen[worker] > 30:
                raise HTTPException(503, "Case worker unavailable")
            if len(self.pending) >= 6:
                raise HTTPException(429)
            self.pending[lease] = job
        try:
            if not job.done.wait(max(0, job.deadline - time.monotonic())):
                raise HTTPException(504)
            if job.result is None:
                raise HTTPException(503, "No verified case result")
            return job.result
        finally:
            with self.lock:
                self.pending.pop(lease, None)

    def run(self, owner, operation, key, digest, label):
        if key not in packets:
            raise HTTPException(404)
        if (digest and operation not in ("train", "infer")) or (label and operation != "train"):
            raise HTTPException(422)
        if operation in ("review", "speech"):
            with self.lock:
                now = time.monotonic()
                self.reviews = {k: at for k, at in self.reviews.items() if at > now}
                if operation == "speech":
                    if (owner, key) not in self.reviews:
                        raise HTTPException(409)
                    return packets[key].tr
                self.reviews.pop((owner, key), None)
        try:
            packet = self.models.prepare(owner, key, operation, digest, label)
        except LookupError:
            raise HTTPException(409, "Model unavailable") from None
        except ValueError:
            raise HTTPException(422) from None
        start = time.monotonic()
        result = self.send(owner, packet)
        try:
            verified = self.models.accept(owner, key, packet, result, start)
        except (ValueError, TypeError, KeyError, OverflowError, IndexError, AttributeError):
            raise HTTPException(502, "Invalid case result") from None
        if operation == "review":
            with self.lock:
                self.reviews[owner, key] = time.monotonic() + 3600
        return verified
