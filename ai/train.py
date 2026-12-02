"""Reproduce the Smart City traffic forecast using only Python's standard library.

This is an educational *synthetic* model, not measured city traffic. Each seed
creates independent simplified intersection scenarios. A depth-limited CART
regressor learns a 12-second queue forecast. Seeds, rather than individual
rows, are split between training, validation and the final held-out test.

Run from any directory: python ai/train.py
The exported tree is used by game/ai.js, without a server or Python at runtime.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FEATURES = ["queue", "arrivalRate", "capacity", "meanWait", "hour"]
HORIZON = 12
QUEUE_SCALE = 20
SAMPLES_PER_SEED = 48
TRAIN_SEEDS = list(range(100, 220))
VALIDATION_SEEDS = list(range(1000, 1030))
TEST_SEEDS = list(range(2000, 2040))


def poisson(rng: random.Random, rate: float) -> int:
    """Knuth's sampler; rates are small (vehicles per one-second step)."""
    if rate <= 0:
        return 0
    limit = math.exp(-max(0.0, rate))
    count, product = 0, 1.0
    while product > limit:
        count += 1
        product *= rng.random()
    return count - 1


def generate(seed: int) -> list[dict]:
    """A family of traffic states and their stochastic 12-second continuations.

    One queue combines all approaches. A six-second green/six-second red cycle
    provides 50% mean service. The actual game has moving cars, routes and road
    geometry: they are deliberately absent from this smaller training model.
    Current arrivalRate is assumed approximately stationary over the horizon.
    """
    rng = random.Random(seed)
    records = []
    for index in range(SAMPLES_PER_SEED):
        regime = index % 3  # low demand, balanced demand, overload
        capacity = rng.uniform(0.65, 2.1)
        load = rng.uniform(*[(0.08, 0.65), (0.65, 1.2), (1.2, 2.6)][regime])
        arrival_rate = min(3.5, capacity * 0.5 * load)
        initial_queue = rng.randrange(0, 25)
        mean_wait = min(90.0, initial_queue / max(0.3, arrival_rate + capacity * 0.5) * rng.uniform(0.5, 1.8))
        hour = rng.uniform(0, 24)
        features = [initial_queue, arrival_rate, capacity, mean_wait, hour]
        phase_offset = rng.randrange(12)
        queue, service_remainder = float(initial_queue), 0.0
        # The future arrival rate varies mildly, so the tree cannot simply
        # reproduce a deterministic formula and metrics include forecast noise.
        future_rate = arrival_rate * rng.uniform(0.88, 1.12)
        for second in range(HORIZON):
            queue += poisson(rng, future_rate)
            green = (phase_offset + second) % 12 < 6
            if green:
                service_remainder += capacity
                served = min(queue, int(service_remainder))
                queue -= served
                service_remainder -= served
                if queue <= 0:
                    service_remainder = 0
        target = min(1.0, queue / QUEUE_SCALE)
        records.append({"seed": seed, "scenario": ["low", "balanced", "overload"][regime], "features": features, "target": target})
    return records


def fit_tree(rows: list[dict], max_depth: int, min_leaf: int = 32) -> dict:
    """CART: greedily minimize within-child squared prediction error."""
    def build(data: list[dict], depth: int) -> dict:
        values = [row["target"] for row in data]
        mean = sum(values) / len(values)
        node = {"value": round(mean, 9), "samples": len(data)}
        total_sum = sum(values)
        total_sq = sum(value * value for value in values)
        parent_sse = total_sq - total_sum * total_sum / len(data)
        if depth >= max_depth or len(data) < 2 * min_leaf or parent_sse < 1e-7:
            return node
        best = None
        for feature in range(len(FEATURES)):
            ordered = sorted(data, key=lambda row: row["features"][feature])
            left_sum = left_sq = 0.0
            # Exhaustive thresholds, subject to the minimum leaf size. The
            # training code does not contain hand-written forecast thresholds.
            for split in range(1, len(ordered)):
                value = ordered[split - 1]["target"]
                left_sum += value
                left_sq += value * value
                if split < min_leaf or len(ordered) - split < min_leaf:
                    continue
                lo = ordered[split - 1]["features"][feature]
                hi = ordered[split]["features"][feature]
                if lo == hi:
                    continue
                right_sum = total_sum - left_sum
                right_sq = total_sq - left_sq
                sse = left_sq - left_sum * left_sum / split
                sse += right_sq - right_sum * right_sum / (len(ordered) - split)
                if best is None or sse < best[0]:
                    best = (sse, feature, (lo + hi) / 2, ordered[:split], ordered[split:])
        if best is None or parent_sse - best[0] < 1e-6:
            return node
        _, feature, threshold, left, right = best
        node.update({"feature": feature, "threshold": round(threshold, 9), "left": build(left, depth + 1), "right": build(right, depth + 1)})
        return node
    return build(rows, 0)


def predict(tree: dict, features: list[float]) -> float:
    while "feature" in tree:
        tree = tree["left"] if features[tree["feature"]] <= tree["threshold"] else tree["right"]
    return tree["value"]


def metrics(rows: list[dict], predictions: list[float]) -> dict:
    targets = [row["target"] for row in rows]
    errors = [prediction - target for prediction, target in zip(predictions, targets)]
    threshold = 0.75
    positives = [value >= threshold for value in targets]
    predicted = [value >= threshold for value in predictions]
    tp = sum(a and b for a, b in zip(predicted, positives))
    fp = sum(a and not b for a, b in zip(predicted, positives))
    fn = sum(not a and b for a, b in zip(predicted, positives))
    mean = sum(targets) / len(targets)
    ss_total = sum((target - mean) ** 2 for target in targets)
    return {
        "mae": round(sum(abs(error) for error in errors) / len(errors), 6),
        "rmse": round(math.sqrt(sum(error * error for error in errors) / len(errors)), 6),
        "r2": round(1 - sum(error * error for error in errors) / max(ss_total, 1e-9), 6),
        "congestion_threshold": threshold,
        "classification_accuracy": round(sum(a == b for a, b in zip(predicted, positives)) / len(targets), 6),
        "precision": round(tp / max(1, tp + fp), 6),
        "recall": round(tp / max(1, tp + fn), 6),
        "positive_count": sum(positives),
        "samples": len(rows),
    }


def count_nodes(tree: dict) -> int:
    return 1 + count_nodes(tree["left"]) + count_nodes(tree["right"]) if "feature" in tree else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-csv", action="store_true", help="Skip the inspectable training CSV export")
    args = parser.parse_args()
    train = [row for seed in TRAIN_SEEDS for row in generate(seed)]
    validation = [row for seed in VALIDATION_SEEDS for row in generate(seed)]
    test = [row for seed in TEST_SEEDS for row in generate(seed)]
    candidates = []
    trained = []
    for depth in [4, 5, 6, 7, 8]:
        tree = fit_tree(train, depth)
        score = metrics(validation, [predict(tree, row["features"]) for row in validation])
        candidates.append({"max_depth": depth, "nodes": count_nodes(tree), "validation_mae": score["mae"]})
        trained.append(tree)
    best_index = min(range(len(candidates)), key=lambda index: candidates[index]["validation_mae"])
    tree = trained[best_index]
    train_mean = sum(row["target"] for row in train) / len(train)
    test_score = metrics(test, [predict(tree, row["features"]) for row in test])
    baseline = metrics(test, [min(1, row["features"][0] / QUEUE_SCALE) for row in test])
    constant_baseline = metrics(test, [train_mean for _ in test])
    meta = {
        "id": "traffic-cart-v1",
        "algorithm": "CART regression tree; split thresholds fitted from data",
        "data_origin": "Synthetic simplified single-intersection queue simulation, not real traffic measurements or game rollouts",
        "target": "min(queue_after_12_seconds / 20, 1)",
        "prediction_kind": "normalized future queue index, not a calibrated congestion probability",
        "horizon_seconds": HORIZON,
        "queue_scale": QUEUE_SCALE,
        "feature_names": FEATURES,
        "feature_units": {"queue": "vehicles within the local junction", "arrivalRate": "vehicles/second", "capacity": "vehicles/second while green", "meanWait": "seconds", "hour": "game time 0..24"},
        "training_ranges": {"queue": [0, 24], "arrivalRate": [0.026, 2.73], "capacity": [0.65, 2.1], "meanWait": [0, 90], "hour": [0, 24]},
        "train_samples": len(train),
        "validation_samples": len(validation),
        "test_samples": len(test),
        "max_depth": candidates[best_index]["max_depth"],
        "nodes": count_nodes(tree),
        "test_mae": test_score["mae"],
        "baseline_mae": baseline["mae"],
        "test_accuracy": test_score["classification_accuracy"],
        "baseline_accuracy": baseline["classification_accuracy"],
        "limits": ["Single aggregate queue, fixed 50% mean green service, stationary short-term arrivals", "No geometry, pedestrian model, accidents or lane-changing in training", "Game supplies a city-wide approximate arrival rate; local forecast is illustrative", "No measured claim of reduced congestion in the actual game"],
    }
    report = {
        "metadata": meta,
        "split": {"unit": "independent scenario seed, no overlapping seeds", "samples_per_seed": SAMPLES_PER_SEED, "train_seeds": TRAIN_SEEDS, "validation_seeds": VALIDATION_SEEDS, "test_seeds": TEST_SEEDS},
        "selection": {"metric": "validation MAE", "candidates": candidates, "selected_max_depth": meta["max_depth"], "test_set_used_for_selection": False},
        "test": test_score,
        "persistence_baseline": {"rule": "current queue / 20, capped at 1", **baseline},
        "constant_baseline": {"rule": "mean training target", "value": round(train_mean, 9), **constant_baseline},
        "test_by_scenario": {scenario: metrics([row for row in test if row["scenario"] == scenario], [predict(tree, row["features"]) for row in test if row["scenario"] == scenario]) for scenario in ["low", "balanced", "overload"]},
        "reproduction": "python ai/train.py (Python standard library only; deterministic seeds)",
        "fixtures": [{"features": dict(zip(FEATURES, row["features"])), "target": row["target"], "prediction": predict(tree, row["features"])} for row in test[:8]],
    }
    (ROOT / "game").mkdir(exist_ok=True)
    (ROOT / "ai").mkdir(exist_ok=True)
    serialized = json.dumps({"metadata": meta, "tree": tree}, ensure_ascii=False, indent=2)
    (ROOT / "game" / "traffic-model.json").write_text(serialized + "\n", encoding="utf-8")
    # Same model as a plain ES module: works offline with the app's server.
    (ROOT / "game" / "model.js").write_text("// Generated by ai/train.py. Do not edit fitted thresholds by hand.\nexport const trafficModel = " + serialized + ";\n", encoding="utf-8")
    (ROOT / "ai" / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not args.no_csv:
        with (ROOT / "ai" / "dataset.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["split", "seed", "scenario", *FEATURES, "future_queue_index"])
            for split, data in [("train", train), ("validation", validation), ("test", test)]:
                for row in data:
                    writer.writerow([split, row["seed"], row["scenario"], *row["features"], row["target"]])
    print(json.dumps({"selected_depth": meta["max_depth"], "train": len(train), "validation": len(validation), "test": len(test), "test_mae": test_score["mae"], "persistence_mae": baseline["mae"], "accuracy": test_score["classification_accuracy"], "persistence_accuracy": baseline["classification_accuracy"]}, indent=2))


if __name__ == "__main__":
    main()
