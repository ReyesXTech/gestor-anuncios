"""Job manager para los scripts de automatización de Facebook.

Reglas:
- Un solo job a la vez (chrome_profile es único).
- El proceso se lanza con start_new_session=True para poder matar
  todo el grupo (run.sh + python).
- El stdout+stderr se escribe a automation/jobs/{job_id}.log
- Login: stdin=PIPE para poder enviar ENTER cuando el frontend confirma.
- Publish: stdin=DEVNULL (input() del orquestador provoca EOFError,
  que cae en el except y reinicia silenciosamente).
"""
import json
import os
import re
import signal
import subprocess
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from app.config import BASE_DIR
from app.utils.logger import logger

AUTOMATION_DIR = BASE_DIR / "automation"
JOBS_DIR = AUTOMATION_DIR / "jobs"
RUN_SH = AUTOMATION_DIR / "run.sh"
LOG_TAIL_LINES = 60

RE_ANUNCIO = re.compile(r"ANUNCIO (\d+)/(\d+)\s+id=(\S+)")
RE_TANDA = re.compile(r"Tanda #(\d+): (\d+) grupos\. Acumulado: (\d+)\.")
RE_FIN = re.compile(r"FIN: (\d+)/(\d+) anuncios completados\.")


@dataclass
class JobState:
    job_id: str
    type: str
    status: str
    started_at: str
    finished_at: str | None = None
    exit_code: int | None = None
    params: dict = field(default_factory=dict)
    log_path: str = ""
    pid: int | None = None


class AutomationManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._jobs: dict[str, JobState] = {}
        self._popens: dict[str, subprocess.Popen] = {}
        self._current_job_id: str | None = None
        JOBS_DIR.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Estado
    # ------------------------------------------------------------------
    def _is_busy(self) -> bool:
        if self._current_job_id is None:
            return False
        job = self._jobs.get(self._current_job_id)
        if job is None or job.status != "running":
            self._current_job_id = None
            return False
        if job.pid is None:
            return True
        try:
            os.kill(job.pid, 0)
            return True
        except OSError:
            job.status = "failed"
            job.finished_at = datetime.now().isoformat()
            self._current_job_id = None
            return False

    # ------------------------------------------------------------------
    # Start
    # ------------------------------------------------------------------
    def start_login(self) -> JobState:
        with self._lock:
            if self._is_busy():
                raise RuntimeError(
                    f"Ya hay un job en curso: {self._current_job_id}"
                )
            job_id = uuid.uuid4().hex[:12]
            log_path = JOBS_DIR / f"{job_id}.log"
            return self._spawn(
                job_id=job_id,
                job_type="login",
                args=[str(RUN_SH), "login"],
                log_path=log_path,
                params={},
                use_pipe_stdin=True,
            )

    def start_publish(self, categories=None, providers=None,
                      order="created_desc", max_pages=5,
                      batch_size=0, mode="resume") -> JobState:
        with self._lock:
            if self._is_busy():
                raise RuntimeError(
                    f"Ya hay un job en curso: {self._current_job_id}"
                )
            # Matar cualquier Chrome huérfano de crashes previos.
            self._kill_orphan_chrome()

            job_id = uuid.uuid4().hex[:12]
            log_path = JOBS_DIR / f"{job_id}.log"
            args = [str(RUN_SH), "publish"]
            if categories:
                args.append(f"--category={','.join(map(str, categories))}")
            if providers:
                args.append(f"--provider={','.join(map(str, providers))}")
            args.append(f"--max-pages={max_pages}")
            if batch_size and batch_size > 0:
                args.append(f"--batch-size={batch_size}")
            if mode == "fresh":
                args.append("--fresh")
            else:
                args.append("--resume")

            return self._spawn(
                job_id=job_id,
                job_type="publish",
                args=args,
                log_path=log_path,
                params={
                    "categories": list(categories or []),
                    "providers": list(providers or []),
                    "order": order,
                    "max_pages": max_pages,
                    "batch_size": batch_size,
                    "mode": mode,
                },
                use_pipe_stdin=False,
            )

    # ─── Estado guardado ───
    def read_state(self):
        """Lee automation/estado_lote.json sin interpretar. None si no existe."""
        state_path = AUTOMATION_DIR / "estado_lote.json"
        if not state_path.is_file():
            return None
        try:
            return json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def clear_state(self) -> bool:
        """Borra automation/estado_lote.json. True si borró algo."""
        state_path = AUTOMATION_DIR / "estado_lote.json"
        if state_path.is_file():
            try:
                state_path.unlink()
                return True
            except OSError:
                return False
        return False

    def read_last_logs(self, lines: int = 1500) -> list[str]:
        """Devuelve las últimas N líneas del log del job más reciente."""
        if not JOBS_DIR.is_dir():
            return []
        logs = sorted(
            JOBS_DIR.glob("*.log"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not logs:
            return []
        try:
            with logs[0].open("r", encoding="utf-8", errors="replace") as f:
                content = f.readlines()
            return [l.rstrip("\n") for l in content[-lines:]]
        except OSError:
            return []

    def _kill_orphan_chrome(self):
        """Mata cualquier proceso de Chrome huérfano del perfil persistente."""
        try:
            subprocess.run(
                ["pkill", "-f", "chrome_profile"],
                capture_output=True, timeout=5,
            )
            # Dar tiempo a que los procesos mueran.
            import time as _t
            _t.sleep(0.5)
        except Exception:
            pass

    def _spawn(self, job_id: str, job_type: str, args: list[str],
               log_path: Path, params: dict,
               use_pipe_stdin: bool) -> JobState:
        log_f = open(log_path, "w", encoding="utf-8", buffering=1)
        try:
            popen = subprocess.Popen(
                args,
                cwd=str(AUTOMATION_DIR),
                stdin=(subprocess.PIPE if use_pipe_stdin
                       else subprocess.DEVNULL),
                stdout=log_f,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except FileNotFoundError as e:
            log_f.close()
            raise RuntimeError(f"No se encontró {args[0]}: {e}")

        job = JobState(
            job_id=job_id,
            type=job_type,
            status="running",
            started_at=datetime.now().isoformat(),
            params=params,
            log_path=str(log_path),
            pid=popen.pid,
        )
        self._jobs[job_id] = job
        self._popens[job_id] = popen
        self._current_job_id = job_id
        logger.info("Automation job started: %s (%s) pid=%d",
                    job_id, job_type, popen.pid)

        threading.Thread(
            target=self._watch,
            args=(job_id, popen, log_f),
            daemon=True,
        ).start()
        return job

    def _watch(self, job_id, popen, log_f):
        code = popen.wait()
        try:
            log_f.close()
        except Exception:
            pass
        job = self._jobs.get(job_id)
        if job is None:
            return
        if job.status != "cancelled":
            job.status = "success" if code == 0 else "failed"
        job.exit_code = code
        job.finished_at = datetime.now().isoformat()
        if self._current_job_id == job_id:
            self._current_job_id = None
        logger.info("Automation job finished: %s code=%d", job_id, code)

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def get_status(self, job_id: str, tail_lines: int = LOG_TAIL_LINES) -> dict | None:
        job = self._jobs.get(job_id)
        if job is None:
            return None
        data = asdict(job)
        tail = self._read_tail(job.log_path, tail_lines=tail_lines)
        data["logs_tail"] = tail
        data["progress"] = self._parse_progress(tail)
        return data

    def current(self, tail_lines: int = LOG_TAIL_LINES) -> dict | None:
        if self._current_job_id is None:
            return None
        return self.get_status(self._current_job_id, tail_lines=tail_lines)

    def _read_tail(self, path_str: str, tail_lines: int = LOG_TAIL_LINES) -> list[str]:
        try:
            with open(path_str, "r", encoding="utf-8",
                      errors="replace") as f:
                lines = f.readlines()
            return [l.rstrip("\n") for l in lines[-tail_lines:]]
        except OSError:
            return []

    def _parse_progress(self, lines: list[str]) -> dict:
        progress: dict = {}
        for line in lines:
            m = RE_ANUNCIO.search(line)
            if m:
                progress["anuncio_actual"] = int(m.group(1))
                progress["total_anuncios"] = int(m.group(2))
                progress["anuncio_id"] = m.group(3)
            m = RE_TANDA.search(line)
            if m:
                progress["tanda_actual"] = int(m.group(1))
                progress["grupos_en_tanda"] = int(m.group(2))
                progress["grupos_acumulados"] = int(m.group(3))
            m = RE_FIN.search(line)
            if m:
                progress["completados"] = int(m.group(1))
                progress["total_final"] = int(m.group(2))
        return progress

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def confirm_login(self, job_id: str) -> bool:
        """Envía ENTER al proceso de login para que lea cookies y cierre."""
        job = self._jobs.get(job_id)
        if job is None or job.type != "login" or job.status != "running":
            return False
        popen = self._popens.get(job_id)
        if popen is None or popen.stdin is None:
            return False
        try:
            popen.stdin.write(b"\n")
            popen.stdin.flush()
            return True
        except OSError:
            return False

    def stop(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if job is None or job.status != "running" or job.pid is None:
            return False
        try:
            os.killpg(os.getpgid(job.pid), signal.SIGTERM)
        except OSError:
            try:
                os.kill(job.pid, signal.SIGTERM)
            except OSError:
                return False
        job.status = "cancelled"
        job.finished_at = datetime.now().isoformat()
        if self._current_job_id == job_id:
            self._current_job_id = None
        return True


manager = AutomationManager()
