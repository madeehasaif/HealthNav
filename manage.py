#!/usr/bin/env python
"""Django's command-line utility for HealthNav."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "healthnav.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Django is not installed. Run setup.bat first (it creates the virtual environment)."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
