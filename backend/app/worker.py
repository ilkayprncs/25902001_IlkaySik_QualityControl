"""RQ worker girisi."""
from __future__ import annotations

import logging
import sys

from rq import Worker

from app.servisler.onbellek import kuyruk

logging.basicConfig(stream=sys.stdout, level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")


def main() -> None:
    kuyruk_ = kuyruk()
    Worker([kuyruk_], connection=kuyruk_.connection).work(with_scheduler=False)


if __name__ == "__main__":
    main()
