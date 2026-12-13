"""Portable I/O adapter for the historical selection and trading scripts."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import duckdb
import numpy as np
import pandas as pd
import backtest as bt

P = D = None
inputs = {}
aux = {}
PAIRED = dict(resamples=2000, block_months=6, seed=20261203,
              status="predeclared descriptive uncertainty; not an optimization or causal test")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def js(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def save(path, obj):
    def convert(x):
        if isinstance(x, np.generic):
            return x.item()
        if isinstance(x, (dt.datetime, dt.date)):
            return x.isoformat()
        raise ValueError(type(x))
    path.write_text(json.dumps(obj, allow_nan=False, indent=2, default=convert) + "\n", encoding="utf-8")


def csv(frame, name):
    frame.to_csv(D / name, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")


def conn():
    db = duckdb.connect()
    db.execute("set threads=3")
    return db


def ref(path):
    if path.is_relative_to(P):
        return path.relative_to(P).as_posix()
    return "run/" + path.relative_to(D).as_posix()


def fingerprint(files):
    return {ref(p): sha(p) for p in files.values()}


def check(mapping):
    for key, digest in mapping.items():
        root, rel = (D, key[4:]) if key.startswith("run/") else (P, key)
        path = (root / rel).resolve()
        if not path.is_relative_to(root) or sha(path) != digest:
            raise ValueError("Input checksum mismatch " + key)


def prepare(source, destination):
    global P, D
    if not __debug__:
        raise RuntimeError("Use Python without -O. Assertions are required.")
    P = source.resolve(strict=True)
    D = destination.resolve()
    repository = Path(__file__).resolve().parents[1]
    if D.exists() or D.is_relative_to(P) or D.is_relative_to(repository):
        raise ValueError("Choose a new private output directory outside the repository and input tree.")
    if not D.parent.is_dir():
        raise ValueError("The private output parent must exist.")
    check(EXPECTED)
    D.mkdir(mode=0o700, exist_ok=False)
    for key, rel in INPUT_PATHS.items():
        dest = aux if key in {"liq", "limits"} else inputs
        dest[key] = P / rel
    save(D / "protocol.json", dict(inputs=EXPECTED, variants=[vars(v) for v in bt.SCENARIOS],
                                   paired_bootstrap=PAIRED, strict_PIT=False, formal_GE=False,
                                   original_protocol_digest=ORIGINAL_PROTOCOL, started=now()))



ORIGINAL_PROTOCOL = '270525137cdc37ab9aacf64d679e86ae8d5e270dca1d09d2697da19a41d62d5e'
INPUT_PATHS = {'base': 'v2_step3_refresh_20261213/expanded/base.parquet', 'scores': 'v2_step3_refresh_20261213/expanded/proxy_with_originals.parquet', 'calendar': 'v2_step2_20261211/daily_universe/data/csi300_calendar.parquet', 'monthly': 'v2_step2_20261211/data/monthly_panel_all_formation_observations.parquet', 'flags': 'v2_step2_20261211/daily_universe/data/daily_universe_observed_flags.parquet', 'liq': 'v2_step45_refresh_20261213/market_extended/liquidity.parquet', 'limits': 'v2_step45_refresh_20261213/market_extended/daily_constraints.parquet'}
EXPECTED = {'v2_step3_refresh_20261213/expanded/base.parquet': '95c003dc2797aae4ba0ade52ee60c457396aa3a53fc5dea73fc3bed1b320a296', 'v2_step3_refresh_20261213/expanded/proxy_with_originals.parquet': 'c1e545f57c378874016445792c712ac4389456e372f75ad07c0f9b4f1c698675', 'v2_step2_20261211/daily_universe/data/csi300_calendar.parquet': '54e9fd5dd0a38456ef58262aa2f3ad13f78f8aebfb37b76646637a831e579831', 'v2_step2_20261211/data/monthly_panel_all_formation_observations.parquet': 'f69def5f5a795630d27319bd2b4d0c41926d67f71753e7e4ac8405bd136a2ab1', 'v2_step2_20261211/daily_universe/data/daily_universe_observed_flags.parquet': '5db31445e5fbddb09cfbc947a7797e813defb2018fb36df7ed170b2555074c69', 'v2_step45_refresh_20261213/market_extended/liquidity.parquet': '275ee941c6a16be987da00aafe8c684b2fce1821be7797281ac482f2b3b31107', 'v2_step45_refresh_20261213/market_extended/daily_constraints.parquet': '0ca13be4caa7b4f818af171ec64b5f6a7f9eb525c775544f07830e0f8b061262'}
