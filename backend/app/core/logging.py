import json
import logging
import sys


class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {"t": self.formatTime(record), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        for k in ("request_id", "path", "status", "ms", "user_id"):
            if hasattr(record, k):
                data[k] = getattr(record, k)
        return json.dumps(data, ensure_ascii=False)


def setup_logging(prod: bool):
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(JsonFormatter() if prod else logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers = [h]
    root.setLevel(logging.INFO)
