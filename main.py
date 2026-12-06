#!/usr/bin/env python3
"""Rank small games by breakout likelihood from a 14-day snapshot.

A ridge-regularized logistic model, fitted offline on the practice
snapshots, scores each eligible game from trajectory features: recent
volume, growth, log-slope, acceleration, spike shape, favorites rate,
session length and age. Platform drift among established games picks
the week regime and therefore how many ids to return. Standard
library only, deterministic, no network.
"""
import json
import math
import os
import statistics
from pathlib import Path

# Fitted on the 12 practice snapshots (leave-one-out 6.37/12).
MU = [4.7122, 4.6248, 8.0603, 0.557, 0.2741, 0.8647, 0.6277, 2.8826,
      0.4202, 0.5247, 1.3899, 3.6517, 0.4739, 0.1427, 0.1477, 4.7226]
SD = [1.5461, 1.5022, 1.315, 0.8843, 0.8116, 1.4302, 3.7629, 2.5648,
      0.3625, 0.2985, 0.7748, 1.4809, 0.8574, 0.1788, 0.2877, 1.5525]
W = [0.5209, 0.2961, 0.1888, 0.8563, 0.3001, -0.7305, -0.3117, -2.0701,
     -0.6858, 0.5004, 0.2758, -1.111, 0.1166, 1.7006, -0.4375, 0.552]
BIAS = -2.3196


def mean(values):
    return sum(values) / len(values) if values else 0.0


def log_slope(daily):
    xs = list(range(len(daily)))
    ys = [math.log1p(x) for x in daily]
    mx, my = mean(xs), mean(ys)
    denom = sum((x - mx) ** 2 for x in xs) or 1e-9
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom


def features(game):
    daily = [float(x) for x in game.get("daily_visits", [])] or [0.0]
    n = len(daily)
    last3 = mean(daily[-3:])
    prev = mean(daily[-7:-3]) if n >= 7 else mean(daily[:-3] or daily)
    first7, last7 = mean(daily[:7]), mean(daily[-7:])
    half = n // 2
    accel = log_slope(daily[half:]) - log_slope(daily[:half])
    peak = max(daily)
    peak_at = daily.index(peak)
    fav_rate = game.get("favorites", 0) / max(1, game.get("visits", 0))
    growth = math.log((last7 + 5) / (first7 + 5))
    recent = math.log((last3 + 5) / (prev + 5))
    return [
        math.log1p(last3),
        math.log1p(last7),
        math.log1p(game.get("visits", 0)),
        max(-2.0, min(2.0, growth)),
        max(-2.0, min(2.0, recent)),
        log_slope(daily) * 7,
        accel * 7,
        peak / max(1.0, mean(daily)),
        (n - 1 - peak_at) / max(1, n - 1),
        fav_rate * 10,
        game.get("avg_session_min", 0) / 10,
        math.log1p(game.get("days_since_release", 30)),
        fav_rate * 10 * max(0.0, growth),
        daily[-1] / max(1.0, sum(daily)),
        sum(1 for x in daily if x == 0) / n,
        math.log1p(mean(daily[-2:])),
    ]


def score(game):
    feats = features(game)
    return BIAS + sum(
        w * (f - mu) / sd for w, f, mu, sd in zip(W, feats, MU, SD))


def pick_count(games):
    ratios = []
    for game in games:
        daily = game.get("daily_visits", [])
        if game.get("visits", 0) >= 25000 and len(daily) >= 14:
            ratios.append((sum(daily[-7:]) + 5) / (sum(daily[:7]) + 5))
    if not ratios:
        return 6
    drift = statistics.median(ratios)
    if drift < 0.89:
        return 0
    if drift < 0.985:
        return 3
    if drift < 1.10:
        return 6
    return 10


def ranked_ids(snapshot):
    games = snapshot.get("games", [])
    eligible = [g for g in games
                if g.get("visits", 0) < 25000 and g.get("id")]
    eligible.sort(key=lambda g: (-score(g), str(g.get("id", ""))))
    count = pick_count(games)
    return [g["id"] for g in eligible[:count]]


def main():
    in_dir = Path(os.environ.get("MAKEFUN_INPUT_DIR", "/input"))
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(in_dir.glob("*.in")):
        snapshot = json.loads(path.read_text())
        answer = {"ranked": ranked_ids(snapshot)}
        (out_dir / (path.stem + ".out")).write_text(json.dumps(answer))


if __name__ == "__main__":
    main()
