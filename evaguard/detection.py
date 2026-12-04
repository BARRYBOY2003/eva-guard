"""ML detection baseline: RandomForest (known attacks) + IsolationForest (unknown anomalies)."""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.preprocessing import StandardScaler

from . import config as C

BASE_FEATURES = list(C.ML_FEATURES)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Raw window metrics + deltas vs. the previous 6 windows of the same episode."""
    out = df[BASE_FEATURES].copy()
    g = df.groupby("episode_id", sort=False)
    for f in BASE_FEATURES:
        prev = g[f].transform(lambda s: s.shift(1).rolling(6, min_periods=1).mean())
        out[f + "_d"] = (df[f] - prev.fillna(df[f])).values
    out["peer_churn_3"] = g["peer_churn"].transform(lambda s: s.rolling(3, min_periods=1).sum()).values
    return out


class Detector:
    def __init__(self):
        self.scaler = StandardScaler()
        self.iforest = IsolationForest(n_estimators=200, contamination=C.DETECTION["if_contamination"],
                                       random_state=C.SEED)
        self.rf = RandomForestClassifier(n_estimators=300, class_weight="balanced_subsample",
                                         min_samples_leaf=2, random_state=C.SEED, n_jobs=-1)
        self.feature_names: list[str] = []
        self.normal_mean = None
        self.normal_std = None

    def fit(self, train_df: pd.DataFrame):
        X = build_features(train_df)
        self.feature_names = list(X.columns)
        normal_mask = (train_df["label"] == "normal") & (train_df["kind"] == "normal")
        Xs = self.scaler.fit_transform(X)
        self.iforest.fit(Xs[normal_mask.values])
        self.rf.fit(Xs, train_df["label"].values)
        nm = train_df.loc[normal_mask, BASE_FEATURES]
        self.normal_mean = nm.mean()
        self.normal_std = nm.std().replace(0, 1e-6)
        return self

    def score(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per-window detection output."""
        X = build_features(df)[self.feature_names]
        Xs = self.scaler.transform(X)
        proba = self.rf.predict_proba(Xs)
        classes = list(self.rf.classes_)
        res = pd.DataFrame(proba, columns=[f"p_{c}" for c in classes], index=df.index)
        attack_cols = [f"p_{a}" for a in C.ATTACKS if f"p_{a}" in res]
        res["p_attack"] = res[attack_cols].sum(axis=1)
        res["rf_type"] = res[attack_cols].idxmax(axis=1).str[2:]
        res["if_score"] = -self.iforest.score_samples(Xs)
        res["if_anomaly"] = self.iforest.predict(Xs) == -1
        res["rf_alert"] = res["p_attack"] >= C.DETECTION["rf_attack_threshold"]
        res["anomalous"] = res["rf_alert"] | res["if_anomaly"]
        return res

    def zscores(self, row: pd.Series) -> pd.Series:
        return (row[BASE_FEATURES] - self.normal_mean) / self.normal_std

    def save(self, path):
        joblib.dump(self, path)

    @staticmethod
    def load(path) -> "Detector":
        return joblib.load(path)


def segment_incidents(ep_df: pd.DataFrame, flags: np.ndarray) -> list[dict]:
    """Turn per-window anomaly flags into incidents (k-of-n trigger + cooldown)."""
    k, n_, cool = C.DETECTION["trigger_k"], C.DETECTION["trigger_n"], C.DETECTION["cooldown"]
    incidents, cur, quiet = [], None, 0
    for i in range(len(flags)):
        recent = flags[max(0, i - n_ + 1): i + 1].sum()
        if cur is None:
            if flags[i] and recent >= k:
                cur = {"open_t": i, "close_t": i}
                quiet = 0
        else:
            if flags[i]:
                cur["close_t"] = i
                quiet = 0
            else:
                quiet += 1
                if quiet >= cool:
                    incidents.append(cur)
                    cur = None
    if cur is not None:
        incidents.append(cur)
    return incidents
