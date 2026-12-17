import os
import rius
import logging
from functools import wraps
from dotenv import load_dotenv

log = logging.getLogger(__name__)

load_dotenv()

def initialize():
    """Call once, before instrumented app modules are loaded."""
    if not os.getenv("RIUS_API_KEY") or os.getenv("RIUS_ENABLED", "false").lower() in ("1", "true", "yes"):
        log.info("Rius observability disabled (no key or kill switch)")
        return 
    try:
        rius.init(service_name = os.getenv("RIUS_SERVICE_NAME", "kairo-ai-enterprise"), capture_content = False)
        log.info("Rius observability enabled")
    except Exception:
        log.exception("Rius initialization failed; application will continue without telemetry")

def trace(name):
    """Decorate sync/async functions; never export arguments or return values."""
    def decorate(fn):
        try:
            return rius.observe(name = name, capture_input = False, capture_output = False)(fn)
        except ImportError:
            return fn
    return decorate                