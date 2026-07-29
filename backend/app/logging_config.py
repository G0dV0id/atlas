import logging
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIDFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def setup_logging() -> None:
    formatter = logging.Formatter(
        "[%(asctime)s] [%(request_id)s] [%(levelname)s] [%(name)s] %(message)s"
    )
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    handler.addFilter(RequestIDFilter())
    
    root_logger = logging.getLogger("atlas")
    root_logger.setLevel(logging.INFO)
    # Prevent duplicate logs if basicConfig was called
    root_logger.propagate = False
    
    # Clear existing handlers
    if root_logger.hasHandlers():
        root_logger.handlers.clear()
        
    root_logger.addHandler(handler)
