import logging
import os
import time

from app.collectors import collect_enabled_sources
from app.database import SessionLocal

logger = logging.getLogger("message_collectors")


def run_forever() -> None:
    interval = int(os.getenv("COLLECTOR_INTERVAL_SECONDS", "600"))
    if interval < 1:
        raise ValueError("COLLECTOR_INTERVAL_SECONDS must be positive")
    while True:
        started = time.monotonic()
        db = SessionLocal()
        try:
            collect_enabled_sources(db)
        except Exception:
            logger.exception("Collector cycle failed")
        finally:
            db.close()
        time.sleep(max(0, interval - (time.monotonic() - started)))


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    run_forever()
