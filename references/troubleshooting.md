# Troubleshooting

Use this reference only when the formal run fails, stalls, or behaves strangely.

## Memory Pressure Signals

Common signs of Docker memory pressure:
- `bowtie2-align exited with value 137`
- `bowtie2-align exited with value 141`
- container still marked `Up` but logs stop changing for a long time
- BAM or report files stop updating during alignment

## Recovery Strategy

1. Confirm trimming finished and trimmed FASTQ files exist in `results/full`.
2. Confirm the Bismark index exists in `full_reference/Bisulfite_Genome`.
3. Reuse those completed steps instead of restarting from raw data.
4. Run `run_wgbs_resume_lowmem.sh`.

## Stable Runtime Defaults

- Prefer Docker memory at or above 16 GiB.
- Keep `ALIGN_PARALLEL=1` on typical desktops.
- Increase parallelism only when Docker memory is clearly abundant.

## Stall Diagnosis

Check:
- container status with `docker ps -a`
- log file last update time
- result directory last update time

If the container is still `Up` but logs and outputs have not changed for many hours after repeated checks, treat the run as stalled and restart from the trimmed FASTQ stage.
