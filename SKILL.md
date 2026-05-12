---
name: wgbs-methylation-pipeline
description: End-to-end whole-genome bisulfite sequencing (WGBS) methylation analysis for paired-end FASTQ data plus a reference genome, using a Docker/Bismark workflow with raw QC, adapter trimming, bisulfite alignment, deduplication, methylation extraction, and MultiQC/Bismark summary reports. Use when Codex needs to analyze a new methylation sequencing sample from raw FASTQ files, especially when the workspace contains paired-end reads and a FASTA or FASTA.GZ reference and the user wants a reusable, beginner-friendly pipeline that produces downstream-ready outputs.
---

# WGBS Methylation Pipeline

## Overview

Run a stable Docker-based WGBS workflow that turns paired-end FASTQ files and a reference genome into formal downstream-ready outputs: alignment BAM, deduplicated BAM, methylation tables, Bismark reports, and MultiQC summaries.

Use the bundled scaffold script first so the analysis workspace gets the same validated environment and shell scripts every time.

## Workflow

1. Inspect the workspace and identify:
   - one `R1` FASTQ and one matching `R2` FASTQ
   - one reference genome in `.fa`, `.fasta`, `.fa.gz`, or `.fasta.gz`
   - a sample name; prefer an existing obvious prefix, otherwise derive it from `R1`
2. Run `scripts/scaffold_wgbs_pipeline.py` to create the reusable analysis folder and scripts.
3. Build the Docker image from the generated `Dockerfile` if it does not already exist.
4. Run raw QC with `run_fastqc_raw.sh`.
5. Run the formal pipeline with `run_wgbs_full.sh`.
6. If full alignment exits with `137`, `141`, or stalls under memory pressure after trimming completed, run `run_wgbs_resume_lowmem.sh` instead of restarting from scratch.
7. Read the final text or HTML reports and explain them in simple language.

## Scaffolding

Run the scaffold script from the skill folder:

```powershell
python "C:\Users\xwd20\.codex\skills\wgbs-methylation-pipeline\scripts\scaffold_wgbs_pipeline.py" `
  --workspace "D:\my-project" `
  --r1 "D:\my-project\sample_1.fq.gz" `
  --r2 "D:\my-project\sample_2.fq.gz" `
  --ref "D:\my-project\GRCh38.primary_assembly.genome.fa.gz" `
  --sample "sample-id"
```

Default output folder: `<workspace>\wgbs_analysis`

Generated files:
- `environment.yml`
- `Dockerfile`
- `run_fastqc_raw.sh`
- `run_wgbs_full.sh`
- `run_wgbs_resume_lowmem.sh`

## Docker Execution Pattern

Build the image from the generated analysis folder:

```powershell
docker build -t wgbs-bismark:latest "<analysis-dir>"
```

Run QC:

```powershell
docker run --rm -v <workspace>:/work -w /work wgbs-bismark:latest bash /work/wgbs_analysis/run_fastqc_raw.sh
```

Run the full formal pipeline:

```powershell
docker run --rm -v <workspace>:/work -w /work wgbs-bismark:latest bash /work/wgbs_analysis/run_wgbs_full.sh
```

Run the low-memory resume pipeline only if needed:

```powershell
docker run --rm -v <workspace>:/work -w /work wgbs-bismark:latest bash /work/wgbs_analysis/run_wgbs_resume_lowmem.sh
```

## Runtime Defaults

- Default to `ALIGN_PARALLEL=1` for stability on desktops with limited Docker memory.
- Increase to `ALIGN_PARALLEL=2` only when Docker memory is comfortably above about 24 GiB and the user prefers speed over safety.
- Keep methylation extraction at `EXTRACT_MULTICORE=2` unless resources are clearly abundant.
- Reuse an existing Bismark genome index whenever possible.
- Reuse trimmed FASTQ files if alignment needs to be restarted.

## Output Expectations

After a successful formal run, expect these key outputs in `results/full` or `results/full_retry_lowmem`:
- `*_bismark_bt2_PE_report.txt` and `.html`
- `*_bismark_bt2_pe.bam`
- `*_bismark_bt2_pe.deduplicated.bam`
- `*.deduplication_report.txt`
- `*.deduplicated_splitting_report.txt`
- `*.deduplicated.bedGraph.gz`
- `*.deduplicated.bismark.cov.gz`
- `*.deduplicated.CpG_report.txt.gz`
- `bismark_summary_report.html`
- `multiqc/multiqc_report.html`

## Interpretation Rules

Explain results in beginner-friendly language and walk through the chain:
- raw QC
- trimming
- alignment
- deduplication
- methylation extraction
- final summary

Prioritize these metrics:
- adapter percentage in trimming reports
- mapping efficiency
- duplicate removal rate
- unique reads remaining
- CpG, CHG, and CHH methylation percentages

For human WGBS, a typical reassuring pattern is:
- CpG clearly high
- CHG and CHH very low

Read these references only when needed:
- `references/report-interpretation.md` for how to read final metrics
- `references/troubleshooting.md` for memory-pressure recovery and stall diagnosis
