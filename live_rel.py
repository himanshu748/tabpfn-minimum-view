"""Run from the prepared NestedRel checkout. Send data only on explicit opt-in."""
import argparse
from pathlib import Path
import tempfile
import numpy as np


def evaluate(y, score, baseline):
    if not len(y) or len(y) != len(score) or not np.isfinite(score).all():
        raise ValueError("Require aligned and complete predictions")
    from sklearn.metrics import average_precision_score as ap
    if len(baseline) != len(y) or not np.isfinite(baseline).all():
        raise ValueError("Invalid baseline")
    rng = np.random.default_rng(15)
    gains = []
    for _ in range(500):
        idx = rng.integers(0, len(y), len(y))
        if len(np.unique(y[idx])) == 2:
            gains.append(ap(y[idx], score[idx])-ap(y[idx], baseline[idx]))
    if not gains:
        raise ValueError("Both classes required")
    return dict(nested_ap=float(ap(y, score)), events_ap=float(ap(y, baseline)),
                paired_interval=np.quantile(gains, [.025,.975]).tolist())


def predict(path, cache):
    import pandas as pd
    from tabpfn_rel import PredictiveContext, PredictiveQuery
    ctx = PredictiveContext.from_yaml(str(path), data_dir="data/gharchive")
    labels = ctx.compute_test_labels(data_end_timestamp="2024-01-02 05:59:59")
    model = ctx.fit("tabpfn-rel-client-latest", n_trials=0, cache_dir=str(cache))
    batches = [model.predict(PredictiveQuery(entities=ids, at_timestamp=t))
               for t, ids in ctx.group_test_entities(labels)]
    keys = [ctx.task.time_col, ctx.task.entity_col]
    target = ctx.task.target_col
    scored = labels.merge(pd.concat(batches, ignore_index=True), on=keys,
                          how="left", validate="one_to_one").set_index(keys).sort_index()
    return scored[target], scored[target+"_pred"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-hosted-nested", action="store_true")

    args = parser.parse_args()
    if not args.allow_hosted_nested:
        y = np.array([1,0,1,0])
        scores = np.array([.7,.6,.5,.1])
        result = evaluate(y, scores, scores)
        assert result["paired_interval"] == [0.,0.]
        print("Synthetic check passed", result)
        raise SystemExit
    task = Path("tasks/repo_push_30m.yaml")
    with tempfile.TemporaryDirectory() as tmp:
        labels, scores = predict(task, Path(tmp)/"nested")
        import yaml
        spec = yaml.safe_load(task.read_text())
        spec["database"] = "../data/gharchive/database_no_nested.yaml"
        with tempfile.NamedTemporaryFile(mode="w", dir=task.parent, suffix=".yaml") as f:
            yaml.safe_dump(spec, f)
            f.flush()
            actual, base = predict(Path(f.name), Path(tmp)/"events")
        if not labels.equals(actual):
            raise ValueError("Different entity keys or outcomes")
        print(evaluate(labels.to_numpy(), scores.to_numpy(), base.to_numpy()))
