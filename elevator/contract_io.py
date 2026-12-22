"""Reading and writing the class contract's files: config.json, requests.csv and output.csv."""
import csv
import json

REQUESTS_HEADER = ["request_id", "time_s", "src", "dst"]
OUTPUT_HEADER = REQUESTS_HEADER + ["elevator_id", "event", "floor"]


class ContractError(Exception):
    """A file breaks the class contract. `problems` lists every violation found."""

    def __init__(self, problems):
        if isinstance(problems, str):
            problems = [problems]
        self.problems = list(problems)
        Exception.__init__(self, "; ".join(self.problems))


def load_config(path):
    """Load a contract SimulationConfig."""
    with open(path, encoding="utf-8") as f:
        try:
            return json.load(f)
        except ValueError as e:
            raise ContractError("%s: not valid JSON (%s)" % (path, e))


def _read_csv(path, header):
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        found = next(reader, None)
        if found != header:
            raise ContractError("%s: header must be %s, found %s"
                                % (path, ",".join(header), ",".join(found or [])))
        return [row for row in reader if row]


def read_requests(path):
    """Read a contract requests.csv into Request dicts."""
    requests = []
    for n, row in enumerate(_read_csv(path, REQUESTS_HEADER), start=2):
        try:
            rid, t, src, dst = row
            requests.append({"request_id": rid, "time_s": float(t), "src": int(src),
                             "dst": int(dst)})
        except ValueError:
            raise ContractError("%s line %d: bad row %r" % (path, n, row))
    return requests


def format_time(t):
    return "%.2f" % t


def write_output(path, rows):
    """Write contract output.csv rows (already in output order)."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(OUTPUT_HEADER)
        for r in rows:
            w.writerow([r["request_id"], format_time(r["time_s"]), r["src"], r["dst"],
                        r["elevator_id"], r["event"], r["floor"]])
