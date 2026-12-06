from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler


CONTAM = 0.45
WEIGHT1 = 0.5
#MIN_SCORE = 0.65
MIN_SCORE = 0.45


FEATURE_COLS = [
    "fan_in",
    "fan_out",
    "logic_depth",
    "scoap_cc0",
    "scoap_cc1",
    "scoap_co",
    "dist_to_pi",
    "dist_to_po",
    "rarity_score",
    "coar_asymmetry",
    "fanout_to_depth_ratio",
]

SCOAP_COLS = ["scoap_cc0", "scoap_cc1", "scoap_co"]
LOG1P_COLS = {
    "scoap_cc0",
    "scoap_cc1",
    "scoap_co",
    "rarity_score",
    "coar_asymmetry",
    "fanout_to_depth_ratio",
}
CONSTANT_NETS = {"1'b0", "1'b1", "0", "1"}


def _scale_features(fit_df: pd.DataFrame) -> np.ndarray:
    X = fit_df[FEATURE_COLS].replace([np.inf, -np.inf], np.nan).copy()

    for col in SCOAP_COLS:
        if col in X.columns:
            X[col] = X[col].where(X[col] < 9999, np.nan)

    X = X.fillna(X.median(numeric_only=True))

    for col in LOG1P_COLS:
        if col in X.columns:
            X[col] = np.log1p(np.clip(X[col], a_min=0.0, a_max=None))

    scaled = RobustScaler().fit_transform(X)
    return np.nan_to_num(scaled, nan=0.0, posinf=0.0, neginf=0.0)

def _rank_normalize(scores: np.ndarray) -> np.ndarray:
    n = len(scores)
    if n <= 1:
        return np.zeros(n, dtype=float)
    order = np.argsort(np.argsort(scores))
    return order / float(n - 1)

def normalize_truth_series(series: pd.Series) -> pd.Series:
    def _map_val(v):
        if isinstance(v, (int, float, np.integer, np.floating)):
            return 1 if int(v) == 1 else 0
        s = str(v).strip().lower()
        if s in {"1", "trojan", "t", "malicious", "anomaly", "true", "yes"}:
            return 1
        return 0
    return series.map(_map_val).astype(int)


def run_unsupervised_detection(
    netlist_path: Path,
    truth_csv: Path | None = None,
    top_module: str | None = None,
    contamination: str | float = CONTAM,
    random_state: int = 42,
    clock_nets: set[str] | None = None,
    features_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    netlist_path = Path(netlist_path)
    truth_csv = Path(truth_csv) if truth_csv is not None else None

    if features_df is not None:
        df = features_df.copy()
    else:
        from feature_extraction_tool import FeatureExtractor
        extractor = FeatureExtractor(netlist_path)
        extractor.top_module = top_module
        df = extractor.extract_features()
        clock_nets = extractor.clock_nets
    df = df.reset_index(drop=True)
    clocks = {c.lower() for c in (clock_nets or set())}
    if "is_clock" in df.columns:
        clocks.update(df.loc[df["is_clock"] == 1, "net_name"].str.lower())

    is_pi = df["is_pi"] if "is_pi" in df.columns else 0
    is_po = df["is_po"] if "is_po" in df.columns else 0
 
    const_tied_mask = (df["scoap_cc0"] >= 9999) | (df["scoap_cc1"] >= 9999)

    active_mask = (
        ~df["net_name"].isin(CONSTANT_NETS)
        & ~df["net_name"].str.lower().isin(clocks)
        & ~const_tied_mask
        & ~(
            (df["fan_in"] == 0)
            & (df["fan_out"] == 0)
            & (is_pi == 0)
            & (is_po == 0)
        )
    )

    df["anomaly_score"] = -9999.0
    df["pred_is_trojan"] = 0

    fit_df = df[active_mask]
    if len(fit_df) >= 2:
        X_scaled = _scale_features(fit_df)

        n_neighbors = min(25, len(fit_df) - 1)
        lof = LocalOutlierFactor(n_neighbors=n_neighbors, contamination=contamination)
        lof_pred = lof.fit_predict(X_scaled)
        lof_scores = -lof.negative_outlier_factor_

        iforest = IsolationForest(
            n_estimators=200,
            contamination=contamination,
            random_state=random_state,
        )
        if_pred = iforest.fit_predict(X_scaled)
        if_scores = -iforest.decision_function(X_scaled)

        cc_sum = (fit_df["scoap_cc0"] + fit_df["scoap_cc1"]).to_numpy()
        co_vals = fit_df["scoap_co"].to_numpy()
        rarity = fit_df["rarity_score"].to_numpy()
        dist_po = np.clip(fit_df["dist_to_po"].to_numpy(), 0, None)

        scoap_prior = (
            0.35 * _rank_normalize(cc_sum)
            + 0.35 * _rank_normalize(co_vals)
            + 0.20 * _rank_normalize(rarity)
            + 0.10 * _rank_normalize(dist_po)
        )

        unsup_scores = WEIGHT1 * _rank_normalize(lof_scores) + (1 - WEIGHT1) * _rank_normalize(if_scores)
        combined_scores = 0.25 * unsup_scores + 0.75 * scoap_prior

        # Gentle penalty for structural boundary nets that inflate false positives, if attacker knows this they can avoid our design much easier
        pi_mask = (fit_df["is_pi"] == 1).to_numpy() if "is_pi" in fit_df.columns else np.zeros(len(fit_df), dtype=bool)
        high_fanout_mask = (fit_df["fan_out"] >= 5).to_numpy() if "fan_out" in fit_df.columns else np.zeros(len(fit_df), dtype=bool)
        penalty_mask = pi_mask | high_fanout_mask

        combined_scores = np.where(penalty_mask, combined_scores * 0.5, combined_scores)
        combined_scores = np.clip(combined_scores, 0.0, None)

        plausible_trojan_mask = (
            (cc_sum >= 12)
            | (co_vals >= 10)
            | (rarity >= 12.0)
        )

        if isinstance(contamination, (int, float)):
            k_anom = max(1, int(round(float(contamination) * len(fit_df))))
            top_idx = np.argsort(combined_scores)[-k_anom:]
            gated_idx = top_idx[
                (combined_scores[top_idx] >= MIN_SCORE)
                & plausible_trojan_mask[top_idx]
            ]
            fit_pred_final = np.zeros(len(fit_df), dtype=int)
            fit_pred_final[gated_idx] = 1
        else:
            fit_pred_final = ((lof_pred == -1) | (if_pred == -1)).astype(int)

        df.loc[active_mask, "anomaly_score"] = np.round(combined_scores, 4)
        df.loc[active_mask, "pred_is_trojan"] = pd.Series(fit_pred_final, index=df.index[active_mask], dtype=int)
        """print(f"[{netlist_path.name}] active={int(active_mask.sum())}, "
      f"fit_pred_1s={int(fit_pred_final.sum())}, "
      f"df_pred_1s={int(df['pred_is_trojan'].sum())}")"""

    df["predicted_label"] = np.where(df["pred_is_trojan"] == 1, "Trojan", "normal")

    if truth_csv is not None and truth_csv.exists():
        truth_df = pd.read_csv(truth_csv)
        label_col = next(
            (c for c in ["ground_truth", "label", "is_trojan", "class"] if c in truth_df.columns),
            None,
        )
        if label_col is None:
            raise ValueError(f"No label column found in {truth_csv}.")

        truth_df["true_is_trojan"] = normalize_truth_series(truth_df[label_col])
        df = df.merge(truth_df[["net_name", "true_is_trojan"]], on="net_name", how="left")
        df["true_is_trojan"] = df["true_is_trojan"].fillna(0).astype(int)
        df["ground_truth_label"] = np.where(df["true_is_trojan"] == 1, "Trojan", "normal")

        evaluate_predictions(df["true_is_trojan"].to_numpy(), df["pred_is_trojan"].to_numpy(), netlist_path.name)

    return df


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray, label: str = "") -> dict:
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = (tp + tn) / len(y_true) if len(y_true) > 0 else 0.0

    # Print Trojan Detection Data
    print(f"\n+=== Evaluation Summary: {label} ===")
    print(f"| Total Nets       : {len(y_true)}")
    print(f"| True Positives   : {tp}")
    print(f"| False Positives  : {fp}")
    print(f"| False Negatives  : {fn}")
    print(f"| True Negatives   : {tn}")
    print(f"| Precision        : {precision:.4f}")
    print(f"| Recall           : {recall:.4f}")
    print(f"| F1-Score         : {f1:.4f}")
    print(f"| Accuracy         : {accuracy:.4f}")

    return {
        "total": len(y_true),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": accuracy,
    }