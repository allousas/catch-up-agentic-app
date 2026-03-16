"""Entry point for the Google Chat catch-up workflow."""

import logging
import sys

from src.catchup_workflow import catchup_workflow
from src.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def main():
    try:
        catchup_workflow(settings)
    except Exception as e:
        print(f"\nWorkflow failed: {e}", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
