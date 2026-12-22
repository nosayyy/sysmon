# Technical documentation

## Purpose
 
`sysmon` is a local console monitor for Linux systems. It collects readings
from the Linux filesystem, stores raw values in SQLite, converts them into
typed series, and creates an anomaly log.

The project uses only the Python standard library. Linux, Python 3.9 or newer,
and read access to `/proc/meminfo`, `/sys/devices/system/cpu`, and
`/sys/class/hwmon` are required.

## Architecture

```text
Linux procfs/sysfs
       |
       v
collector.py --raw_metrics--> SQLite <--raw_metrics-- rotator.py
                                  |
                                  +-- archive_metrics
                                  +-- series / categories
                                  +-- anomalies
                                  |
                                  v
                               cli.py
                         list / graph / alerts
```

The collector is responsible only for reading data and writing to the
`raw_metrics` buffer. The rotator normalizes the buffer, creates series
metadata, archives readings, and detects anomalies. The CLI reads only archived
series and the anomaly journal.

### Components

| Component | File | Responsibility |
|---|---|---|
| Package metadata | `src/sysmon/__init__.py` | Package version |
| Database | `src/sysmon/db.py` | Database path, connection setup, and schema |
| Collector | `src/sysmon/collector.py` | Metric collection and raw-buffer writes |
| Rotator | `src/sysmon/rotator.py` | Normalization, archiving, and anomaly detection |
| CLI | `src/sysmon/cli.py` | Series listing, graphs, and anomaly display |

## Lifecycle and processes

Editable or regular installation creates three executable commands:

- `sysmon-collector` runs as a separate background process;
- `sysmon-rotator` runs as a separate background process;
- `sysmon` provides interactive read commands.

Both daemons run `init_db()` and then repeat their work periodically. The
collector runs every 2 seconds by default, and the rotator every 10 seconds.
Stop either daemon with `KeyboardInterrupt` (`Ctrl+C`).

The database is created in the project root:

```text
<project-root>/sysmon.db
```

`DB_PATH` is calculated from `src/sysmon/db.py` as three levels up from that
file.

## Metric collection

### Memory

`collect_memory()` reads `/proc/meminfo`, parses lines in the form
`Key: value kB`, and collects:

- `MemTotal`;
- `MemAvailable`.

The source unit is KiB according to the file format. Values are written to the
raw buffer with `source=proc_meminfo`, `raw_key=MemTotal|MemAvailable`, and
`raw_tags={}`.

### CPU frequency

`collect_cpu_freq()` searches for:

```text
/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq
```

The integer frequency in kHz is read for every core. The core name is extracted
from the path. Tags use JSON such as `{"core": "cpu0"}` with sorted keys.

If a core file disappears or becomes unavailable, only that core is skipped.

### Temperatures

`collect_temps()` iterates over `/sys/class/hwmon/hwmon*`.

For each sensor it reads:

- `/hwmon*/name` — chip name;
- `/hwmon*/temp*_label`, when it exists;
- `/hwmon*/temp*_input`.

Temperature in sysfs is stored in thousandths of a degree Celsius. Tags have
the form `{"chip": "coretemp", "sensor": "Package id 0"}`.

If a sensor has no label file, the name of `temp*_input` is used, for example
`temp1`.

## SQLite data model

### `raw_metrics`

Raw metric buffer:

```sql
id         INTEGER PRIMARY KEY AUTOINCREMENT
ts         INTEGER NOT NULL
source     TEXT NOT NULL
raw_key    TEXT NOT NULL
raw_tags   TEXT NOT NULL (default '{}')
raw_val    REAL NOT NULL
```

`ts` is Unix time in seconds. This table is a transfer buffer between the
collector and the rotator, not long-term archive storage.

### `categories`

Category lookup table containing `memory`, `cpu`, `thermal`, or `other`.

### `series`

A unique archive series is identified by:

```text
category_id + metric_name + tags
```

The unit is stored in `unit`. Example series:

- `memory / memavailable / {} / MB`;
- `cpu / frequency / {"core":"cpu0"} / MHz`;
- `thermal / temperature / {"chip":"coretemp","sensor":"Package id 0"} / C`.

### `archive_metrics`

Normalized archive storage:

```sql
series_id  INTEGER NOT NULL
ts         INTEGER NOT NULL
val        REAL NOT NULL
PRIMARY KEY (series_id, ts)
```

The table uses `WITHOUT ROWID`. If multiple values arrive for one series during
the same second, the latest value replaces the previous one through
`INSERT OR REPLACE`.

### `anomalies`

Detected anomaly log:

```text
ts          Unix time
series_id   related archive series
severity    WARNING or CRITICAL
message     event text
val         value in normalized units
```

One anomaly record can be created for every processed memory or temperature
reading that crosses a threshold.

## Rotator pipeline

`process_rotation()` runs inside one SQLite transaction:

1. Opens a connection with WAL enabled and foreign keys enabled.
2. Acquires `BEGIN IMMEDIATE`, preventing concurrent writers until processing
   completes.
3. Reads `MAX(id)` from `raw_metrics`.
4. Reads every raw record with `id <= max_id`.
5. Converts each record into a category, metric name, value, and unit.
6. Gets or creates the category and series.
7. Writes the archived point.
8. Checks anomaly thresholds.
9. Inserts values and deletes processed rows with `id <= max_id`.
10. Commits the transaction; exceptions cause a rollback.
11. Runs incremental vacuum.

The buffer is bounded by snapshot processing time: records with a newer `id`
that arrive during a rotator cycle remain until the next cycle.

### Normalization

| Source | Category | Metric | Conversion |
|---|---|---|---|
| `proc_meminfo` | `memory` | lowercase `raw_key` | KiB / 1024, rounded to 2 decimals, `MB` |
| `sys_cpufreq` | `cpu` | `frequency` | kHz / 1000, rounded to 1 decimal, `MHz` |
| `sys_hwmon` | `thermal` | `temperature` | millidegrees Celsius / 1000, rounded to 1 decimal, `C` |
| Other sources | `other` | original `raw_key` | value unchanged |

## Anomaly rules

Threshold checks run in the rotator after normalization:

| Condition | Severity |
|---|---|
| Temperature >= 85 °C | `WARNING` |
| Temperature >= 95 °C | `CRITICAL` |
| Available RAM <= 512 MB | `WARNING` |

The memory check applies to the `memavailable` metric. The message includes the
series tags. The memory warning text is currently in Russian.

## SQLite settings

`get_connection()` creates a connection with a 15-second lock timeout and sets:

- `journal_mode=WAL`;
- `synchronous=NORMAL`;
- `temp_store=MEMORY`;
- `foreign_keys=ON`;
- `auto_vacuum=INCREMENTAL`.

WAL allows CLI reads to continue while daemons are writing. The repository
ignores the database and SQLite sidecar files: `sysmon.db`,
`sysmon.db-wal`, `sysmon.db-shm`, and `sysmon.db-journal`.

## CLI

### `sysmon list`

Displays all series joined with categories, sorted by category name, metric
name, and series ID.

When no series exist, it says that the collector and rotator need to run.

### `sysmon graph ID [--minutes N]`

Selects archived points for the requested series from the last `N` minutes.
The default window is 15 minutes.

The command calculates minimum, maximum, and latest values, then limits the
sample to approximately 60 points. The sparkline uses:

- the lowest character for the minimum;
- the highest character for the maximum;
- the middle character when all values are equal;
- the unit from the series metadata.

The command does not validate negative or zero minute intervals.

### `sysmon alerts`

Displays the latest 10 anomaly records in descending `ts` order. The number of
records is not currently configurable through the CLI.

## Installation and startup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .

sysmon-collector
sysmon-rotator
```

Run the daemons in separate processes:

```bash
# Terminal 1
sysmon-collector

# Terminal 2
sysmon-rotator

# Any terminal
sysmon list
sysmon graph <ID> --minutes 60
sysmon alerts
```

To run directly from the source tree without installation, set `PYTHONPATH`:

```bash
PYTHONPATH=src python -m sysmon.db
PYTHONPATH=src python -m sysmon.cli list
PYTHONPATH=src python -m sysmon.collector
PYTHONPATH=src python -m sysmon.rotator
```

## Source validation

The repository has no test suite. The minimum validation is source compilation
and a smoke test of the database and CLI:

```bash
PYTHONPATH=src python -m sysmon.db
PYTHONPATH=src python -m sysmon.cli list
PYTHONPATH=src python -m compileall -q src
```

To validate collection and rotation with real local data:

```bash
timeout 6s env PYTHONPATH=src python -m sysmon.collector
timeout 12s env PYTHONPATH=src python -m sysmon.rotator
sysmon list
sysmon alerts
```

These commands read only Linux read-only filesystem interfaces and create or
update `sysmon.db`.

## Current limitations

- There is no automatic deletion of old `archive_metrics` rows, so the database
  grows over time.
- There is no retention policy or archive downsampling.
- There are no configuration files or environment variables: intervals and
  thresholds are constants in code or function arguments.
- One active rotator process is assumed.
- The collector silently skips unavailable `/proc` or sysfs nodes.
- There is no explicit health metric for the collector or service.
- Every temperature reading above a threshold creates an anomaly; repeated
  events are not suppressed.
- CPU core identification depends on parsing a fixed path index and may be wrong
  with a nonstandard sysfs layout.
- The CLI only accepts minute ranges, not arbitrary second precision.
- The package does not install systemd units or background-service logging
  outside the console.

## Extension points

Add a new metric consistently by:

1. Creating a collection function in `collector.py` that returns tuples
   `(ts, source, raw_key, raw_tags, raw_val)`.
2. Adding a conversion branch to `transform_row()` in the rotator.
3. Adding threshold rules to `check_anomaly()` when needed.
4. Initializing the database and checking the new series through the CLI.

Schema changes should use a compatible migration in `init_db()` rather than
deleting an existing database in a working system.
