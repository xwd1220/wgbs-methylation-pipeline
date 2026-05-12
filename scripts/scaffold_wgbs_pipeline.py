#!/usr/bin/env python
from __future__ import annotations

import argparse
import os
import re
from pathlib import Path


ENVIRONMENT_YML = """name: wgbs
channels:
  - conda-forge
  - bioconda
dependencies:
  - python=3.11
  - fastqc
  - trim-galore
  - bismark
  - bowtie2
  - samtools
  - multiqc
  - pigz
  - seqkit
"""


DOCKERFILE = """FROM mambaorg/micromamba:2.3.2

COPY --chown=$MAMBA_USER:$MAMBA_USER environment.yml /tmp/environment.yml

RUN micromamba install -y -n base -f /tmp/environment.yml && \\
    micromamba clean --all --yes

SHELL ["/bin/bash", "-lc"]
ENV PATH=/opt/conda/bin:$PATH

WORKDIR /work
"""


RAW_QC_TEMPLATE = """#!/usr/bin/env bash
set -euo pipefail

ROOT="{root}"
RAW1="{raw1}"
RAW2="{raw2}"

mkdir -p "$ROOT/results/raw_qc"

FASTQC_THREADS="${{FASTQC_THREADS:-4}}"

fastqc \\
  --threads "$FASTQC_THREADS" \\
  --outdir "$ROOT/results/raw_qc" \\
  "$RAW1" \\
  "$RAW2"

multiqc \\
  --force \\
  --outdir "$ROOT/results/raw_qc" \\
  "$ROOT/results/raw_qc"
"""


FULL_TEMPLATE = """#!/usr/bin/env bash
set -euo pipefail

ROOT="{root}"
RAW1="{raw1}"
RAW2="{raw2}"
REF_SRC="{ref_src}"
REF_DIR="$ROOT/full_reference"
SAMPLE="{sample}"
ALIGN_PARALLEL="${{ALIGN_PARALLEL:-1}}"
EXTRACT_MULTICORE="${{EXTRACT_MULTICORE:-2}}"

mkdir -p "$ROOT"/{{full_reference,results/full}}

echo "[1/6] Prepare reference FASTA"
if [[ ! -f "$REF_DIR/{ref_fa_name}" ]]; then
  if [[ "{ref_is_gz}" == "yes" ]]; then
    gzip -dc "$REF_SRC" > "$REF_DIR/{ref_fa_name}"
  else
    cp "$REF_SRC" "$REF_DIR/{ref_fa_name}"
  fi
fi

echo "[2/6] Prepare Bismark genome index"
if [[ ! -d "$REF_DIR/Bisulfite_Genome" ]]; then
  bismark_genome_preparation --bowtie2 "$REF_DIR"
fi

echo "[3/6] Trim paired-end reads"
trim_galore \\
  --paired \\
  --gzip \\
  --cores 4 \\
  --output_dir "$ROOT/results/full" \\
  "$RAW1" \\
  "$RAW2"

echo "[4/6] Align full reads"
bismark \\
  --genome "$REF_DIR" \\
  --path_to_bowtie2 /opt/conda/bin \\
  --parallel "$ALIGN_PARALLEL" \\
  -1 "$ROOT/results/full/${{SAMPLE}}_1_val_1.fq.gz" \\
  -2 "$ROOT/results/full/${{SAMPLE}}_2_val_2.fq.gz" \\
  -o "$ROOT/results/full"

echo "[5/6] Deduplicate and extract methylation"
cd "$ROOT/results/full"
deduplicate_bismark --paired --bam "${{SAMPLE}}_1_val_1_bismark_bt2_pe.bam"

bismark_methylation_extractor \\
  --paired-end \\
  --gzip \\
  --bedGraph \\
  --cytosine_report \\
  --multicore "$EXTRACT_MULTICORE" \\
  --genome_folder "$REF_DIR" \\
  --output "$ROOT/results/full" \\
  "${{SAMPLE}}_1_val_1_bismark_bt2_pe.deduplicated.bam"

echo "[6/6] Generate summary reports"
bismark2report
bismark2summary

multiqc \\
  --force \\
  --outdir "$ROOT/results/full/multiqc" \\
  .
"""


RESUME_TEMPLATE = """#!/usr/bin/env bash
set -euo pipefail

ROOT="{root}"
REF_DIR="$ROOT/full_reference"
PREV_OUT="$ROOT/results/full"
OUT_DIR="$ROOT/results/full_retry_lowmem"
SAMPLE="{sample}"
EXTRACT_MULTICORE="${{EXTRACT_MULTICORE:-2}}"

TRIM1="$PREV_OUT/${{SAMPLE}}_1_val_1.fq.gz"
TRIM2="$PREV_OUT/${{SAMPLE}}_2_val_2.fq.gz"

mkdir -p "$OUT_DIR"

echo "[check] Reuse existing Bismark index and trimmed FASTQ files"
if [[ ! -d "$REF_DIR/Bisulfite_Genome" ]]; then
  echo "Missing Bismark index: $REF_DIR/Bisulfite_Genome" >&2
  exit 1
fi

if [[ ! -f "$TRIM1" || ! -f "$TRIM2" ]]; then
  echo "Missing trimmed FASTQ files in $PREV_OUT" >&2
  exit 1
fi

cp "$PREV_OUT/${{SAMPLE}}_1.fq.gz_trimming_report.txt" "$OUT_DIR/"
cp "$PREV_OUT/${{SAMPLE}}_1.fq.gz_trimming_report.json" "$OUT_DIR/"
cp "$PREV_OUT/${{SAMPLE}}_2.fq.gz_trimming_report.txt" "$OUT_DIR/"
cp "$PREV_OUT/${{SAMPLE}}_2.fq.gz_trimming_report.json" "$OUT_DIR/"

echo "[4/6] Align full trimmed reads with low-memory settings"
bismark \\
  --genome "$REF_DIR" \\
  --path_to_bowtie2 /opt/conda/bin \\
  --parallel 1 \\
  -1 "$TRIM1" \\
  -2 "$TRIM2" \\
  -o "$OUT_DIR"

echo "[5/6] Deduplicate and extract methylation"
cd "$OUT_DIR"
deduplicate_bismark --paired --bam "${{SAMPLE}}_1_val_1_bismark_bt2_pe.bam"

bismark_methylation_extractor \\
  --paired-end \\
  --gzip \\
  --bedGraph \\
  --cytosine_report \\
  --multicore "$EXTRACT_MULTICORE" \\
  --genome_folder "$REF_DIR" \\
  --output "$OUT_DIR" \\
  "${{SAMPLE}}_1_val_1_bismark_bt2_pe.deduplicated.bam"

echo "[6/6] Generate summary reports"
bismark2report
bismark2summary

multiqc \\
  --force \\
  --outdir "$OUT_DIR/multiqc" \\
  .
"""


def infer_sample_name(r1: Path) -> str:
    name = r1.name
    if name.endswith(".gz"):
        name = name[:-3]
    for suffix in (".fastq", ".fq"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    patterns = [
        r"([_-])R?1$",
        r"([_-])1$",
        r"([_-])read1$",
    ]
    for pattern in patterns:
        updated = re.sub(pattern, "", name, flags=re.IGNORECASE)
        if updated != name:
            return updated
    return name


def container_path(workspace: Path, target: Path) -> str:
    rel = target.resolve().relative_to(workspace.resolve())
    return "/work/" + rel.as_posix()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def ensure_within_workspace(workspace: Path, target: Path) -> None:
    target.resolve().relative_to(workspace.resolve())


def main() -> None:
    parser = argparse.ArgumentParser(description="Scaffold a reusable Docker-based WGBS pipeline.")
    parser.add_argument("--workspace", required=True, help="Workspace root mounted into Docker as /work")
    parser.add_argument("--r1", required=True, help="Absolute path to read 1 FASTQ")
    parser.add_argument("--r2", required=True, help="Absolute path to read 2 FASTQ")
    parser.add_argument("--ref", required=True, help="Absolute path to reference FASTA or FASTA.GZ")
    parser.add_argument("--sample", help="Sample name; derived from R1 when omitted")
    parser.add_argument("--analysis-dir", default="wgbs_analysis", help="Analysis folder to create under the workspace")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    r1 = Path(args.r1).resolve()
    r2 = Path(args.r2).resolve()
    ref = Path(args.ref).resolve()

    if not workspace.is_dir():
        raise SystemExit(f"Workspace does not exist: {workspace}")
    for candidate in (r1, r2, ref):
        if not candidate.exists():
            raise SystemExit(f"Missing input file: {candidate}")
        ensure_within_workspace(workspace, candidate)

    sample = args.sample or infer_sample_name(r1)
    analysis_root = workspace / args.analysis_dir
    analysis_root.mkdir(parents=True, exist_ok=True)

    root_container = f"/work/{analysis_root.relative_to(workspace).as_posix()}"
    raw1_container = container_path(workspace, r1)
    raw2_container = container_path(workspace, r2)
    ref_container = container_path(workspace, ref)
    ref_is_gz = "yes" if ref.suffix == ".gz" else "no"
    ref_fa_name = ref.name[:-3] if ref_is_gz == "yes" else ref.name

    files = {
        analysis_root / "environment.yml": ENVIRONMENT_YML,
        analysis_root / "Dockerfile": DOCKERFILE,
        analysis_root / "run_fastqc_raw.sh": RAW_QC_TEMPLATE.format(
            root=root_container,
            raw1=raw1_container,
            raw2=raw2_container,
        ),
        analysis_root / "run_wgbs_full.sh": FULL_TEMPLATE.format(
            root=root_container,
            raw1=raw1_container,
            raw2=raw2_container,
            ref_src=ref_container,
            sample=sample,
            ref_fa_name=ref_fa_name,
            ref_is_gz=ref_is_gz,
        ),
        analysis_root / "run_wgbs_resume_lowmem.sh": RESUME_TEMPLATE.format(
            root=root_container,
            sample=sample,
        ),
    }

    for path, text in files.items():
        write_text(path, text)

    print(f"Scaffolded WGBS pipeline in: {analysis_root}")
    for path in sorted(files):
        print(f" - {path.name}")


if __name__ == "__main__":
    main()
