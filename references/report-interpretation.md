# Report Interpretation

Use this reference when the pipeline finished and the user wants help reading outputs.

## Read Order

Read in this order:
1. `results/raw_qc/multiqc_report.html`
2. `*_bismark_bt2_PE_report.html`
3. `bismark_summary_report.html`
4. `multiqc/multiqc_report.html`

## Key Metrics

- Raw QC: per-base quality, adapter content, duplication warning
- Trimming: adapter percentage and fraction removed by length cutoff
- Alignment: total read pairs, unique best hits, mapping efficiency
- Deduplication: duplicate fraction removed and unique reads remaining
- Methylation extraction: CpG, CHG, CHH methylation percentages

## Beginner-Friendly Interpretation Rules

- Adapter contamination high plus low discard rate after trimming:
  trimming was necessary and successful.
- Mapping efficiency on a full human reference around the mid range or higher:
  alignment likely worked normally.
- Duplicate removal under severe loss:
  data remain usable after deduplication.
- CpG high and CHG or CHH low:
  result matches the common human WGBS methylation pattern.

## Formal Result Files

Treat these as downstream-ready outputs:
- `*.deduplicated.bam`
- `*.deduplicated.bedGraph.gz`
- `*.deduplicated.bismark.cov.gz`
- `*.deduplicated.CpG_report.txt.gz`
- `bismark_summary_report.html`
- `multiqc/multiqc_report.html`
