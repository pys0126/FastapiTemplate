"""
ReArq后台任务配置
"""

from application.config import required_env, required_float, required_int


class WorkerConfig:
    """ReArq后台任务配置。"""

    queue_name: str = required_env("REARQ_QUEUE_NAME")
    max_jobs: int = max(1, required_int("REARQ_MAX_JOBS"))
    job_timeout: float = max(0.1, required_float("REARQ_JOB_TIMEOUT"))
    job_retry: int = max(1, required_int("REARQ_JOB_RETRY"))
    job_retry_after: int = max(1, required_int("REARQ_JOB_RETRY_AFTER"))
    job_expires: int = max(1, required_int("REARQ_JOB_EXPIRES"))
    enqueue_timeout: float = max(0.1, required_float("REARQ_ENQUEUE_TIMEOUT"))
