<h1 align="center">sysmon</h1>

<p align="center">
  <strong>Lightweight Linux system monitoring in the console</strong>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9+-3776ab"/>
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-Local-4c7e9b"/>
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green"/>
</p>
 
---

## About

Sysmon collects Linux system metrics and stores them in a local SQLite database.
It reads memory information from `/proc/meminfo`, CPU frequencies from
`/sys/devices/system/cpu`, and sensor temperatures from `/sys/class/hwmon`.

The CLI can list collected series, render ASCII graphs for a metric, and show
high-temperature or low-memory anomalies.

## Features

- Collects memory, CPU-frequency, and thermal metrics
- Archives raw measurements in SQLite
- Displays metrics as ASCII sparklines
- Reports temperature and memory warnings
- Uses only the Python standard library
- Stores `sysmon.db` in the project root

## Requirements

- Linux
- Python 3.9 or newer

## Build from source

```bash
git clone https://github.com/nosayyy/sysmon.git
cd sysmon

python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

## Usage

Start the collector and rotator in separate terminals:

```bash
sysmon-collector
sysmon-rotator
```

The collector reads metrics every 2 seconds. The rotator processes the raw
buffer every 10 seconds and looks for anomalies. Stop either process with
`Ctrl+C`.

List available metrics:

```bash
sysmon list
```

Render a metric graph:

```bash
sysmon graph <ID>
sysmon graph <ID> --minutes 60
```

Show recent anomalies:

```bash
sysmon alerts
```

Example graph output:

```text
[memory] memavailable {} (last 15 min)
Min: 2048.0 MB | Max: 4096.0 MB | Last: 3072.0 MB
Graph: [▃▄▅▄▆▇]
```

## Testing

Initialize the database and run a CLI smoke test:

```bash
python -m sysmon.db
python -m sysmon.cli list
python -m compileall -q src
```

## Project structure

```text
.
├── pyproject.toml
├── LICENSE.md
├── README.md
├── src
│   └── sysmon
│       ├── __init__.py — package metadata
│       ├── cli.py      — argument parsing and terminal output
│       ├── collector.py — background metric collection
│       ├── db.py       — SQLite schema and connection
│       └── rotator.py  — archive processing and anomalies
└── sysmon.db           — local runtime database
```

## Technical documentation

See [TECHNICAL.md](TECHNICAL.md) for the architecture, data model, metric
processing pipeline, operational behavior, and extension points.

## License

Sysmon is distributed under the MIT License.
See [LICENSE.md](LICENSE.md) for details.
