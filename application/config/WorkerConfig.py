"""
ReArq后台任务配置
"""

from application.config import YAML_CONTENT


class WorkerConfig:
    """ReArq后台任务配置。"""

    WORKER_CONFIG: dict = YAML_CONTENT.get("WorkerConfig", {})

    queue_name: str = WORKER_CONFIG.get("queue_name", "fastapi-template")
    max_jobs: int = max(1, int(WORKER_CONFIG.get("max_jobs", 5)))
    job_timeout: float = max(0.1, float(WORKER_CONFIG.get("job_timeout", 10)))
    job_retry: int = max(
        1, int(WORKER_CONFIG.get("job_retry", WORKER_CONFIG.get("max_tries", 3)))
    )
    job_retry_after: int = max(
        1,
        int(WORKER_CONFIG.get("job_retry_after", WORKER_CONFIG.get("retry_delay", 2))),
    )
    job_expires: int = max(1, int(WORKER_CONFIG.get("job_expires", 60)))
    enqueue_timeout: float = max(0.1, float(WORKER_CONFIG.get("enqueue_timeout", 0.5)))
