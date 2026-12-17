import json, logging, os, sys
from datetime import datetime, timezone

_RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime"}
_SECRETS = [v for k, v in os.environ.items() if k.endswith("_API_KEY") and v]

class JsonFormatter(logging.Formatter):
    def format(self, record):
        d = {"ts": datetime.now(timezone.utc).isoformat(),
             "level": record.levelname, "logger": record.name,
             "event": record.getMessage()}
        d.update({k: v for k, v in record.__dict__.items() if k not in _RESERVED})
        if record.exc_info:
            d["exc"] = self.formatException(record.exc_info)
        line = json.dumps(d, default=str)
        for s in _SECRETS:                      # never leak keys into logs
            line = line.replace(s, "***")
        return line

def setup_logging(level="INFO"):
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(level)