#!/usr/bin/env python3
"""Command-line interface for IoT SDK."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path


def main() -> int:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="iot-sdk",
        description="IoT Component SDK - Build and run IoT systems",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Run command
    run_parser = subparsers.add_parser("run", help="Run an IoT system from config")
    run_parser.add_argument(
        "config",
        type=str,
        help="Path to YAML configuration file",
    )
    run_parser.add_argument(
        "--no-api",
        action="store_true",
        help="Disable the API server",
    )
    run_parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Override API server port",
    )

    # Validate command
    validate_parser = subparsers.add_parser("validate", help="Validate a configuration file")
    validate_parser.add_argument(
        "config",
        type=str,
        help="Path to YAML configuration file",
    )

    # List command
    list_parser = subparsers.add_parser("list", help="List available component types")

    # Info command
    info_parser = subparsers.add_parser("info", help="Show component type information")
    info_parser.add_argument(
        "type",
        type=str,
        help="Component type (e.g., sensor.temperature)",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "run":
        return cmd_run(args)
    elif args.command == "validate":
        return cmd_validate(args)
    elif args.command == "list":
        return cmd_list(args)
    elif args.command == "info":
        return cmd_info(args)

    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Run an IoT system from configuration."""
    config_path = Path(args.config)

    if not config_path.exists():
        print(f"Error: Configuration file not found: {config_path}")
        return 1

    try:
        from iot_sdk.system.runner import SystemRunner

        runner = SystemRunner.from_config(config_path)

        # Override port if specified
        if args.port is not None:
            runner.system.config.system.api.port = args.port

        asyncio.run(runner.run(with_api=not args.no_api))
        return 0

    except KeyboardInterrupt:
        return 0
    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_validate(args: argparse.Namespace) -> int:
    """Validate a configuration file."""
    config_path = Path(args.config)

    if not config_path.exists():
        print(f"Error: Configuration file not found: {config_path}")
        return 1

    try:
        from iot_sdk.system.loader import ConfigLoader

        loader = ConfigLoader()
        config = loader.load(config_path)

        print(f"Configuration valid: {config_path}")
        print(f"  System name: {config.system.name}")
        print(f"  Mode: {config.system.mode}")
        print(f"  Components: {len(config.components)}")

        for comp in config.components:
            print(f"    - {comp.id} ({comp.type})")

        if config.scenarios:
            print(f"  Scenarios: {len(config.scenarios)}")
            for name in config.scenarios:
                print(f"    - {name}")

        return 0

    except Exception as e:
        print(f"Validation error: {e}")
        return 1


def cmd_list(args: argparse.Namespace) -> int:
    """List available component types."""
    from iot_sdk.system.factory import get_factory

    factory = get_factory()
    types = factory.get_registered_types()

    print("Available component types:")
    print()

    # Group by category
    categories: dict[str, list[str]] = {}
    for t in sorted(types):
        category = t.split(".")[0]
        if category not in categories:
            categories[category] = []
        categories[category].append(t)

    for category, type_list in sorted(categories.items()):
        print(f"  {category.upper()}")
        for t in type_list:
            print(f"    - {t}")
        print()

    return 0


def cmd_info(args: argparse.Namespace) -> int:
    """Show information about a component type."""
    from iot_sdk.system.factory import get_factory

    factory = get_factory()

    if not factory.is_registered(args.type):
        print(f"Error: Unknown component type: {args.type}")
        print(f"Use 'iot-sdk list' to see available types.")
        return 1

    # Get the component class
    component_class = factory._registry[args.type]

    print(f"Component: {args.type}")
    print()
    print(f"Class: {component_class.__module__}.{component_class.__name__}")
    print()

    if component_class.__doc__:
        print("Description:")
        for line in component_class.__doc__.strip().split("\n"):
            print(f"  {line.strip()}")
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
