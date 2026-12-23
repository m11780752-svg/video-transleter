"""Translation Worker Process.

Runs in a separate process to handle heavy AI inference without blocking
the FastAPI event loop. Polls the database for pending jobs and processes them.
"""

import os
import sys
import time
import signal
import logging
import traceback
from pathlib import Path
from datetime import datetime
from typing import Optional, List
from sqlalchemy.orm import Session

# Ensure backend directory is in path
BACKEND_DIR = Path(__file__).parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database.base import SessionLocal, init_db
from database.Models import Job, UploadedFile, GeneratedAudio
from app.services.pipeline import PipelineService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('worker.log')
    ]
)
logger = logging.getLogger(__name__)


class TranslationWorker:
    """Background worker for processing translation jobs."""
    
    def __init__(self, poll_interval: float = 2.0, max_retries: int = 3):
        self.poll_interval = poll_interval
        self.max_retries = max_retries
        self.running = False
        self.current_job_id: Optional[str] = None
        self.pipeline: Optional[PipelineService] = None
        self._shutdown_requested = False
        
    def start(self):
        """Start the worker main loop."""
        logger.info("Starting Translation Worker")
        self.running = True
        self._setup_signal_handlers()
        
        # Initialize database
        init_db()
        logger.info("Database initialized")
        
        # Run startup recovery for any stuck jobs from previous crashes
        self._recover_stuck_jobs()
        
        # Pre-warm the pipeline (lazy initialization will happen on first job)
        self.pipeline = PipelineService(db_session=None)
        logger.info("Pipeline service initialized")
        
        # Main processing loop
        self._process_loop()
        
    def _setup_signal_handlers(self):
        """Set up signal handlers for graceful shutdown."""
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, initiating graceful shutdown...")
            self._shutdown_requested = True
            # If currently processing a job, mark it as queued for recovery
            if self.current_job_id:
                logger.info(f"Marking current job {self.current_job_id} as queued due to shutdown")
                self._mark_current_job_queued()
            
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
    def _mark_current_job_queued(self):
        """Mark the current job as queued when worker shuts down."""
        if not self.current_job_id:
            return
        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.job_id == self.current_job_id).first()
            if job and job.status == "processing":
                logger.warning(f"Worker shutdown: re-queuing job {self.current_job_id}")
                job.status = "queued"
                job.current_stage = "queued"
                job.progress_percent = 0
                job.worker_pid = None
                job.started_at = None
                db.commit()
        except Exception as e:
            logger.error(f"Failed to mark job {self.current_job_id} as queued: {e}")
            db.rollback()
        finally:
            db.close()
        
    def _process_loop(self):
        """Main job processing loop."""
        logger.info("Worker entering processing loop")
        
        last_recovery_check = time.time()
        recovery_check_interval = 60  # Check for stuck jobs every 60 seconds
        
        while self.running and not self._shutdown_requested:
            try:
                # Periodically check for stuck jobs
                current_time = time.time()
                if current_time - last_recovery_check > recovery_check_interval:
                    self._recover_stuck_jobs()
                    last_recovery_check = current_time
                
                job = self._fetch_next_job()
                
                if job:
                    self._process_job(job)
                else:
                    # No jobs, sleep before polling again
                    time.sleep(self.poll_interval)
                    
            except Exception as e:
                logger.error(f"Error in processing loop: {e}", exc_info=True)
                time.sleep(self.poll_interval * 2)  # Back off on error
                
        logger.info("Worker processing loop ended")
        
    def _fetch_next_job(self) -> Optional[object]:
        """Fetch the next queued job from the database.
        
        Returns:
            Job-like object if found, None otherwise.
        """
        db = SessionLocal()
        try:
            # Find the oldest queued job (not pending - pending is before user clicks start)
            job = db.query(Job).filter(
                Job.status == "queued"
            ).order_by(Job.created_at.asc()).first()
            
            if job:
                # Mark as processing to prevent other workers from picking it up
                job.status = "processing"
                job.current_stage = "starting"
                job.progress_percent = 0
                job.worker_pid = os.getpid()
                job.started_at = datetime.utcnow()
                job.worker_hostname = os.uname().nodename if hasattr(os, 'uname') else 'unknown'
                db.commit()
                logger.info(f"Claimed job {job.job_id} for processing (PID: {os.getpid()})")
                
                # Detach from session so we can use it in a new session
                job_id = job.job_id
                file_path = os.path.abspath(job.file_path)
                file_type = job.file_type
                source_language = job.source_language
                target_languages = job.target_languages or []
                
                # Create a detached job-like object
                from types import SimpleNamespace
                detached_job = SimpleNamespace(
                    job_id=job_id,
                    file_path=os.path.abspath(file_path),  # Normalize to absolute path
                    file_type=file_type,
                    source_language=source_language,
                    target_languages=target_languages,
                )
                return detached_job
                
            return None
            
        except Exception as e:
            logger.error(f"Error fetching next job: {e}", exc_info=True)
            db.rollback()
            return None
        finally:
            db.close()
            
    def _process_job(self, job):
        """Process a single translation job."""
        job_id = job.job_id
        self.current_job_id = job_id
        
        logger.info(f"Processing job {job_id}")
        
        # Create a new database session for this job
        db = SessionLocal()
        try:
            # Re-attach job to this session
            db_job = db.query(Job).filter(Job.job_id == job_id).first()
            if not db_job:
                logger.error(f"Job {job_id} not found in database")
                return
                
            # Verify job is still in processing state (not cancelled)
            if db_job.status not in ("processing", "queued"):
                logger.warning(f"Job {job_id} is no longer pending (status: {db_job.status}), skipping")
                return
                
            # Create pipeline with this database session
            pipeline = PipelineService(db_session=db)
            
            # Run the pipeline
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(
                    pipeline.process_job(
                        job_id,
                        Path(job.file_path),
                        job.target_languages,
                        source_language=job.source_language,
                    )
                )
                logger.info(f"Job {job_id} completed with status: {result.get('status')}")
            finally:
                loop.close()
                
        except Exception as e:
            logger.error(f"Job {job_id} failed with exception: {e}", exc_info=True)
            self._mark_job_failed(db, job_id, str(e))
        finally:
            db.close()
            self.current_job_id = None
            
    def _recover_stuck_jobs(self):
        """Recover jobs that were marked as processing but never completed.
        
        This handles cases where the worker crashed or was killed mid-job.
        """
        db = SessionLocal()
        try:
            # Find jobs stuck in processing for more than 10 minutes
            from datetime import timedelta
            cutoff = datetime.utcnow() - timedelta(minutes=10)
            
            stuck_jobs = db.query(Job).filter(
                Job.status == "processing",
                Job.started_at < cutoff
            ).all()
            
            for job in stuck_jobs:
                logger.warning(f"Recovering stuck job {job.job_id} (worker PID: {job.worker_pid})")
                job.status = "queued"
                job.current_stage = "queued"
                job.progress_percent = 0
                job.retry_count = (job.retry_count or 0) + 1
                job.worker_pid = None
                job.started_at = None
                
                if job.retry_count > self.max_retries:
                    job.status = "failed"
                    job.error_message = f"Max retries ({self.max_retries}) exceeded after worker crashes"
                    logger.error(f"Job {job.job_id} failed after max retries")
                    
            db.commit()
            
        except Exception as e:
            logger.error(f"Error recovering stuck jobs: {e}", exc_info=True)
            db.rollback()
        finally:
            db.close()
            
    def _mark_job_failed(self, db: Session, job_id: str, error: str):
        """Mark a job as failed in the database."""
        try:
            job = db.query(Job).filter(Job.job_id == job_id).first()
            if job:
                job.status = "failed"
                job.error_message = error
                job.current_stage = "failed"
                job.progress_percent = 0
                job.completed_at = datetime.utcnow()
                db.commit()
                logger.info(f"Marked job {job_id} as failed")
        except Exception as e:
            logger.error(f"Failed to mark job {job_id} as failed: {e}")
            try:
                db.rollback()
            except Exception:
                pass
                
    def stop(self):
        """Stop the worker gracefully."""
        logger.info("Stopping worker...")
        self.running = False
        
        # Wait for current job to complete (with timeout)
        if self.current_job_id:
            logger.info(f"Waiting for current job {self.current_job_id} to complete...")
            # The job will check _shutdown_requested periodically
            # For now, we just signal and let it finish


def main():
    """Main entry point for the worker process."""
    worker = TranslationWorker(
        poll_interval=2.0,
        max_retries=3
    )
    
    try:
        worker.start()
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    except Exception as e:
        logger.error(f"Worker crashed: {e}", exc_info=True)
        sys.exit(1)
    finally:
        worker.stop()
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()