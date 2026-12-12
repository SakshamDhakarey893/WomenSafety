import json
import os
import re
import zipfile
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# Configure matplotlib for publication-grade IEEE styling
plt.rcParams["font.sans-serif"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#333333"
plt.rcParams["axes.linewidth"] = 0.8

ML_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(ML_DIR)

metrics_file = os.path.join(ML_DIR, "evaluation_metrics.json")
with open(metrics_file, "r", encoding="utf-8") as f:
    metrics_data = json.load(f)

raw_categories = metrics_data["dataset"]["categories"]
categories = [c.replace(" ", "\n") for c in raw_categories]
cm = np.array(metrics_data["models"]["linear_svm"]["confusion_matrix"])


def _clean_social_text(text: str) -> str:
    t = str(text)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[URL\]", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\[USER\]", "", t, flags=re.IGNORECASE)
    t = re.sub(r"RT\s+@\w+:", "", t)
    t = re.sub(r"@\w+", "", t)
    t = re.sub(r"&amp;", "and", t)
    t = re.sub(r"&lt;|&gt;", "", t)
    t = re.sub(r"#\w+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def compute_dataset_provenance():
    """Return per-class (real, synthetic) counts from emergency_alerts.csv."""
    dataset_dir = os.path.join(ML_DIR, "dataset")
    df_final = pd.read_csv(os.path.join(dataset_dir, "emergency_alerts.csv"))

    sc_dfs = []
    for zname in ["train.csv.zip", "dev.csv.zip", "test.csv.zip"]:
        zpath = os.path.join(dataset_dir, "safecity-master", "multilabel_classification", zname)
        with zipfile.ZipFile(zpath, "r") as zf:
            with zf.open(zf.namelist()[0]) as f:
                sc_dfs.append(pd.read_csv(f))

    real_set = set(_clean_social_text(x) for x in pd.concat(sc_dfs)["Description"].dropna())
    real_set |= set(
        _clean_social_text(x)
        for x in pd.read_csv(os.path.join(dataset_dir, "train.csv"), usecols=["comment_text"])["comment_text"].dropna()
    )
    real_set |= set(
        _clean_social_text(x)
        for x in pd.read_csv(os.path.join(dataset_dir, "edos_processed.csv"), usecols=["text"])["text"].dropna()
    )
    real_set |= set(
        _clean_social_text(x)
        for x in pd.read_csv(os.path.join(dataset_dir, "unified_abuse_hate_dataset.csv"), usecols=["text"])["text"].dropna()
    )

    prefixes_911 = (
        "Emergency 911 dispatch:",
        "Emergency medical call:",
        "Road hazard alert:",
        "Automated sensor trigger:",
    )
    is_real = df_final["description"].apply(lambda d: d.startswith(prefixes_911) or d in real_set)
    df_final["is_real"] = is_real

    real_counts, synth_counts = [], []
    for cat in raw_categories:
        sub = df_final[df_final["category"] == cat]
        r_cnt = int(sub["is_real"].sum())
        real_counts.append(r_cnt)
        synth_counts.append(len(sub) - r_cnt)
    return np.array(real_counts), np.array(synth_counts)


def create_dataset_distribution_plot(output_path):
    """Stacked bar chart of the 21,098 corpus across 9 classes (real vs. synthetic)."""
    real_counts, synth_counts = compute_dataset_provenance()
    totals = real_counts + synth_counts
    x = np.arange(len(raw_categories))

    fig, ax = plt.subplots(figsize=(8.2, 4.4), dpi=300)
    ax.bar(x, real_counts, width=0.58, label="Real-World Curated (14,436)", color="#1D4ED8", edgecolor="#1E3A8A", zorder=3)
    ax.bar(
        x,
        synth_counts,
        width=0.58,
        bottom=real_counts,
        label="Synthetic Domain Templates (6,662)",
        color="#F59E0B",
        edgecolor="#B45309",
        zorder=3,
    )

    for i, tot in enumerate(totals):
        ax.annotate(
            f"{tot:,}",
            xy=(x[i], tot),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8,
            fontweight="bold",
            color="#1E293B",
        )

    ax.set_xticks(x)
    ax.set_xticklabels(categories, fontsize=8, rotation=22, ha="right")
    ax.set_ylabel("Number of Incident Records", fontsize=9.5, fontweight="bold")
    ax.set_ylim(0, 3400)
    ax.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax.set_title("Corpus Composition by Safety Category (N = 21,098 Records)", fontsize=11, fontweight="bold", pad=10)
    ax.legend(loc="upper center", ncol=2, fontsize=8.5, framealpha=0.95)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved: {output_path}")


def create_confusion_matrix_plot(output_path):
    fig, ax = plt.subplots(figsize=(7, 6), dpi=300)

    im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.ax.tick_params(labelsize=9)
    cbar.set_label("Test Instances (N = 4,220)", fontsize=9, fontweight="medium")

    ax.set_xticks(np.arange(len(categories)))
    ax.set_yticks(np.arange(len(categories)))
    ax.set_xticklabels(categories, fontsize=8, rotation=30, ha="right")
    ax.set_yticklabels([c.replace("\n", " ") for c in categories], fontsize=8)

    test_n = metrics_data["dataset"].get("test_samples", 4220)
    ax.set_title(
        f"Calibrated Linear SVM Confusion Matrix\n(Evaluation on Unseen Test Corpus: N = {test_n:,} Samples)",
        fontsize=11,
        fontweight="bold",
        pad=12,
    )
    ax.set_ylabel("True Threat Class", fontsize=10, fontweight="bold", labelpad=6)
    ax.set_xlabel("Predicted Threat Class", fontsize=10, fontweight="bold", labelpad=6)

    thresh = cm.max() / 2.0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            val = cm[i, j]
            color = "white" if val > thresh else "#222222"
            ax.text(j, i, f"{val}", ha="center", va="center", color=color, fontsize=8.5, fontweight="bold")

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved: {output_path}")


def _get_three_model_stats():
    nb = metrics_data["models"]["naive_bayes"]
    svm = metrics_data["models"]["linear_svm"]
    db = metrics_data["models"]["distilbert"]
    models = ["Multinomial NB", "Calibrated Linear SVM", "DistilBERT (Fine-Tuned)"]
    accuracy = [round(nb["accuracy"] * 100, 2), round(svm["accuracy"] * 100, 2), round(db["accuracy"] * 100, 2)]
    f1_score = [round(nb["f1_score"] * 100, 2), round(svm["f1_score"] * 100, 2), round(db["f1_score"] * 100, 2)]
    latencies = [round(nb["latency_ms"], 1), round(svm["latency_ms"], 1), round(db["latency_ms"], 1)]
    return models, accuracy, f1_score, latencies


def create_performance_graph(output_path):
    models, accuracy, f1_score, latencies = _get_three_model_stats()
    x = np.arange(len(models))
    width = 0.30

    fig, ax1 = plt.subplots(figsize=(7.2, 4.6), dpi=300)

    rects1 = ax1.bar(x - width / 2, accuracy, width, label="Accuracy (%)", color="#2563EB", edgecolor="#1D4ED8", alpha=0.92, zorder=3)
    rects2 = ax1.bar(x + width / 2, f1_score, width, label="Weighted F1 (%)", color="#10B981", edgecolor="#047857", alpha=0.92, zorder=3)

    ax1.set_ylabel("Model Performance (%)", fontsize=10, fontweight="bold", color="#1E293B")
    ax1.set_ylim(85, 98.5)
    ax1.set_xticks(x)
    ax1.set_xticklabels(models, fontsize=9, fontweight="medium")
    ax1.grid(axis="y", linestyle="--", alpha=0.5, zorder=0)

    ax2 = ax1.twinx()
    ax2.plot(x, latencies, color="#EF4444", marker="o", linewidth=2.2, markersize=6.5, label="CPU Latency (ms)", zorder=4)
    ax2.set_ylabel("Inference Latency (ms/sample)", fontsize=10, fontweight="bold", color="#B91C1C")
    ax2.set_ylim(0, 34)

    for rect in rects1:
        h = rect.get_height()
        ax1.annotate(f"{h:.2f}%", xy=(rect.get_x() + rect.get_width() / 2, h), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8, fontweight="bold", color="#1E3A8A")

    for rect in rects2:
        h = rect.get_height()
        ax1.annotate(f"{h:.2f}%", xy=(rect.get_x() + rect.get_width() / 2, h), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8, fontweight="bold", color="#065F46")

    for i, lat in enumerate(latencies):
        ax2.annotate(
            f"{lat:.1f} ms",
            xy=(x[i], lat),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center",
            fontsize=8.5,
            fontweight="bold",
            color="#991B1B",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.88),
        )

    ax1.set_title("Three-Way Benchmark: Performance vs. Per-Sample CPU Latency", fontsize=11, fontweight="bold", pad=12)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", framealpha=0.92, fontsize=8.5)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved: {output_path}")


def create_combined_figure(output_path):
    models, accuracy, f1_score, latencies = _get_three_model_stats()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), dpi=300)

    im = ax1.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
    cbar = fig.colorbar(im, ax=ax1, fraction=0.046, pad=0.04)
    cbar.ax.tick_params(labelsize=8)

    ax1.set_xticks(np.arange(len(categories)))
    ax1.set_yticks(np.arange(len(categories)))
    ax1.set_xticklabels(categories, fontsize=7.5, rotation=30, ha="right")
    ax1.set_yticklabels([c.replace("\n", " ") for c in categories], fontsize=8)
    ax1.set_title("(a) Confusion Matrix (Calibrated Linear SVM, N=4,220)", fontsize=10, fontweight="bold", pad=10)
    ax1.set_ylabel("True Threat Category", fontsize=9, fontweight="bold")
    ax1.set_xlabel("Predicted Threat Category", fontsize=9, fontweight="bold")

    thresh = cm.max() / 2.0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            val = cm[i, j]
            color = "white" if val > thresh else "#1E293B"
            ax1.text(j, i, f"{val}", ha="center", va="center", color=color, fontsize=8, fontweight="bold")

    x = np.arange(len(models))
    width = 0.30
    rects1 = ax2.bar(x - width / 2, accuracy, width, label="Accuracy (%)", color="#2563EB", alpha=0.92, zorder=3)
    rects2 = ax2.bar(x + width / 2, f1_score, width, label="Weighted F1 (%)", color="#10B981", alpha=0.92, zorder=3)

    ax2.set_ylabel("Performance (%)", fontsize=9, fontweight="bold")
    ax2.set_ylim(85, 98.5)
    ax2.set_xticks(x)
    ax2.set_xticklabels(["MNB", "Linear SVM", "DistilBERT"], fontsize=8.5, fontweight="medium")
    ax2.grid(axis="y", linestyle="--", alpha=0.5, zorder=0)
    ax2.set_title("(b) Three-Way Performance vs. CPU Latency", fontsize=10, fontweight="bold", pad=10)

    for rect in rects1:
        h = rect.get_height()
        ax2.annotate(f"{h:.2f}%", xy=(rect.get_x() + rect.get_width() / 2, h), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#1E3A8A")
    for rect in rects2:
        h = rect.get_height()
        ax2.annotate(f"{h:.2f}%", xy=(rect.get_x() + rect.get_width() / 2, h), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#065F46")

    ax2_twin = ax2.twinx()
    ax2_twin.plot(x, latencies, color="#EF4444", marker="s", linewidth=2, markersize=5.5, label="Latency (ms)", zorder=4)
    ax2_twin.set_ylabel("Latency (ms/sample)", fontsize=9, fontweight="bold", color="#B91C1C")
    ax2_twin.set_ylim(0, 34)

    for i, lat in enumerate(latencies):
        ax2_twin.annotate(
            f"{lat:.1f} ms",
            xy=(x[i], lat),
            xytext=(0, 7),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
            fontweight="bold",
            color="#991B1B",
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.88),
        )

    lines1, labels1 = ax2.get_legend_handles_labels()
    lines2, labels2 = ax2_twin.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=7.5, framealpha=0.9)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved: {output_path}")


if __name__ == "__main__":
    p_dist = os.path.join(BASE_DIR, "fig1_dataset_distribution.png")
    p_cm = os.path.join(BASE_DIR, "fig2_confusion_matrix.png")
    p_perf = os.path.join(BASE_DIR, "fig2_performance_graph.png")
    p_comb = os.path.join(BASE_DIR, "fig2_combined_result_figure.png")

    create_dataset_distribution_plot(p_dist)
    create_confusion_matrix_plot(p_cm)
    create_performance_graph(p_perf)
    create_combined_figure(p_comb)
    print("All figures successfully generated!")
