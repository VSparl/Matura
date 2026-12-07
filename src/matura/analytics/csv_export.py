"""Atomic CSV export for analytics tables.

`CsvExporter` projects the recorder through `AnalyticsAggregator`, writes each
table to a temporary sibling file and atomically renames it into place. Readers
therefore see either the previous complete table or the new complete table.

This file was written by AI and corrected by a human.
"""

from __future__ import annotations

import csv
import hashlib
import os
import re
import tempfile
from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from matura.analytics.aggregation import AnalyticsAggregator, RecorderLike, is_recorder
from matura.analytics.events import (
    AGENT_SUMMARY_COLUMNS,
    TABLE_FILES,
    TURN_COLUMNS,
    compact_json,
)

__all__ = ["CsvExporter", "sanitize_filename_component", "TABLE_FILES", "CSV_HEADERS"]


def sanitize_filename_component(value: str) -> str:
    """Turn an agent ID into a safe, deterministic filename component."""

    value = value.replace("@", "__")
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", value)
    value = value.strip("._") or "agent"
    return value


def _unique_agent_filenames(agent_ids: Iterable[str]) -> dict[str, str]:
    """Create collision-free filenames for per-agent projections."""
    result: dict[str, str] = {}
    used: set[str] = set()
    for agent_id in agent_ids:
        base = sanitize_filename_component(agent_id)
        candidate = base
        if candidate in used:
            suffix = hashlib.sha256(agent_id.encode("utf-8")).hexdigest()[:8]
            candidate = f"{base}_{suffix}"
        used.add(candidate)
        result[agent_id] = candidate
    return result


def _csv_value(value: object) -> str:
    """Convert one Python value to a CSV-safe cell."""

    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (dict, list, tuple, set)):
        return compact_json(value)
    if isinstance(value, float):
        # Avoid scientific notation, NaN/Infinity and binary-float artifacts
        if value != value or value in (float("inf"), float("-inf")):
            return ""
        if value.is_integer():
            return str(int(value))
        return f"{value:.3f}".rstrip("0").rstrip(".")
    text = str(value)
    # Escape formula-like text while leaving structured JSON values unchanged
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


class CsvExporter:
    """Write all analytics tables to a directory.

    If `output_dir` is given to the constructor it is treated as the exact
    run directory. If it is omitted, `export` derives a unique run
    directory below the recorder's configured analytics base directory.
    """

    def __init__(
        self,
        output_dir: str | Path | None = None,
        *,
        create_run_directory: bool = True,
        recorder: RecorderLike | None = None,
        aggregator: AnalyticsAggregator | None = None,
        source: RecorderLike | AnalyticsAggregator | None = None,
    ) -> None:
        """Configure the exporter with an optional fixed output directory."""
        self.output_dir: Path | None = (
            None if output_dir is None else Path(output_dir).expanduser()
        )
        self.create_run_directory: bool = bool(create_run_directory)
        self.source: RecorderLike | AnalyticsAggregator | None = (
            source or recorder or aggregator
        )
        self.last_run_dir: Path | None = None
        self.last_files: list[Path] = []

    def _run_directory(self, recorder: RecorderLike | None) -> Path:
        """Derive a timestamped directory name for one run."""
        # Run timestamp in local time
        timestamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        if recorder is not None:
            # First part of LiteLLM session ID
            short_id = re.sub(r"[^A-Za-z0-9_-]", "", recorder.run_id)[:8] or "run"
            return recorder.output_dir / f"{timestamp}_{short_id}"
        return Path("analytics") / f"{timestamp}_run"

    def _agent_tables(
        self,
        aggregator: AnalyticsAggregator,
    ) -> dict[str, list[dict[str, object]]]:
        """Create per-agent convenience projections."""

        summaries = aggregator.agent_summary()
        turns = aggregator.turn_rows()
        filenames = _unique_agent_filenames(
            str(row.get("agent_id") or "") for row in summaries
        )
        tables: dict[str, list[dict[str, object]]] = {}
        for row in summaries:
            agent_id = str(row.get("agent_id") or "")
            component = filenames[agent_id]
            tables[f"agents/{component}_summary.csv"] = [row]
            agent_turns = [
                turn for turn in turns if str(turn.get("agent_id") or "") == agent_id
            ]
            tables[f"agents/{component}_turns.csv"] = agent_turns
        return tables

    def _write_table_atomic(
        self, path: Path, rows: Iterable[Mapping[str, object]], columns: list[str]
    ) -> None:
        """Write a complete CSV through a temporary file and atomic rename."""
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a sibling temp file so readers never see a partial table
        file_descriptor, temp_name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
        )
        try:
            with os.fdopen(
                file_descriptor, "w", newline="", encoding="utf-8"
            ) as handle:
                writer = csv.DictWriter(
                    handle, fieldnames=columns, extrasaction="ignore"
                )
                writer.writeheader()
                for row in rows:
                    writer.writerow(
                        {column: _csv_value(row.get(column)) for column in columns}
                    )
            os.replace(temp_name, path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    def export(
        self,
        source: (
            RecorderLike
            | AnalyticsAggregator
            | Mapping[str, Iterable[Mapping[str, object]]]
            | None
        ) = None,
        output_dir: str | Path | None = None,
        *,
        run_dir: str | Path | None = None,
        destination: str | Path | None = None,
        output_directory: str | Path | None = None,
    ) -> Path:
        """Export a recorder, aggregator or table mapping and return its directory."""

        # Accept several historical keyword names for the destination
        output_dir = output_dir or run_dir or destination or output_directory
        source = source if source is not None else self.source
        if source is None:
            raise TypeError("no analytics source supplied")
        tables_override: Mapping[str, Iterable[Mapping[str, object]]] = {}
        if is_recorder(source):
            recorder: RecorderLike | None = source
            aggregator = AnalyticsAggregator(source)
        elif isinstance(source, AnalyticsAggregator):
            recorder = source.recorder
            aggregator = source
        elif isinstance(source, Mapping):
            recorder = None
            aggregator = AnalyticsAggregator()
            tables_override = dict(source)
        else:
            raise TypeError(f"unsupported analytics source: {type(source).__name__}")

        destination = (
            Path(output_dir).expanduser() if output_dir is not None else self.output_dir
        )
        if destination is None:
            destination = self._run_directory(recorder)
        # Repeated exports to one explicit directory overwrite deterministically
        destination.mkdir(parents=True, exist_ok=True)

        tables: dict[str, Iterable[Mapping[str, object]]]
        if isinstance(source, Mapping):
            tables = {name: list(rows) for name, rows in tables_override.items()}
        else:
            tables = {name: list(rows) for name, rows in aggregator.tables().items()}
        # Per-agent files are convenience projections over the canonical tables
        tables.update(self._agent_tables(aggregator))

        self.last_files = []
        for filename, rows in tables.items():
            relative = Path(filename)
            if relative.parts and relative.parts[0] == "agents":
                columns = (
                    AGENT_SUMMARY_COLUMNS
                    if filename.endswith("_summary.csv")
                    else TURN_COLUMNS
                )
            else:
                columns = TABLE_FILES.get(filename)
                if columns is None:
                    # Derive dynamic table columns from the first available row
                    first = next(iter(rows), None)
                    columns = list(first.keys()) if first is not None else []
            path = destination / relative
            self._write_table_atomic(path, rows, columns)
            self.last_files.append(path)

        # Ensure every canonical file exists even for a partial table mapping
        for filename, columns in TABLE_FILES.items():
            path = destination / filename
            if not path.exists():
                self._write_table_atomic(path, [], columns)
                self.last_files.append(path)

        self.last_run_dir = destination
        return destination

    def export_to(
        self,
        output_dir: str | Path,
        source: (
            RecorderLike
            | AnalyticsAggregator
            | Mapping[str, Iterable[Mapping[str, object]]]
        ),
    ) -> Path:
        """Export a source to a fixed directory."""
        return self.export(source, output_dir=output_dir)


CSV_HEADERS = TABLE_FILES
