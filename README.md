# Qwen4-35B-A3B NVFP4 on Strata — RTX 5060 Ti 16 GB + 64 GB RAM

Measured results of running **Qwen4-35B-A3B CUSTOM-NVFP4** through **Strata** on a
single consumer GPU, with expert cache fully resident in 64 GB of system RAM.

## Hardware

| Component | Value |
|---|---|
| GPU | NVIDIA GeForce RTX 5060 Ti, 16 GB VRAM |
| CPU | Intel Core i5-14600KF |
| RAM | 64 GB (63.8 GB recognized by the engine) |
| OS | Windows 11 |

## Software

| Component | Version |
|---|---|
| Strata | 0.2.37 |
| Engine | 0.1.89-windows-x86_64-cuda-cuda13 |

## Model package

`Qwen4-35B-A3B CUSTOM-NVFP4`, ~53.9 GB on disk:

| Component | Size | Role |
|---|---|---|
| Main GGUF (NVFP4 experts, Q8_0 attention/dense) | 21.5 GB | The model itself |
| Expert runtime pack | ~18.9 GB | Engine-built copy for the expert cache |
| PLE n-gram table (IQ4_NL, 20.5 B params) | 11.5 GB | Separate lookup component |
| MTP draft + runtime | ~1.9 GB | Speculative decoding (`--spec 3`) |

Key configuration (sanitized copy in `config/`):

- Drafting: **dflash2** with `--mtp` and `--spec-min-p 0.5`
- Expert cache: `auto`, fully RAM-resident after the 64 GB upgrade (0 disk reads observed)
- `STRATA_PREFILL_NVFP4` and `STRATA_RESIDENT_HEADROOM_GIB` environment settings
- No API keys or credentials are included in this repository

## Measured performance

### With 32 GB RAM (before upgrade, 2026-12-21 → 12-22)

| Metric | Values |
|---|---|
| Decode, 512-token non-streaming | 98 → 153 tok/s across the day |
| Prefill (6.4K-token prompt) | ~2,540 → ~3,780 tok/s |
| TTFT (cold / warm) | 0.514 s / 0.097 s → 0.235 s / 0.077 s |

### With 64 GB RAM (after upgrade, 2026-12-23)

| Metric | Value |
|---|---|
| Decode, 512-token non-streaming (3 runs) | **139 / 173 / 170 tok/s** |
| Streaming decode (384–1024 tokens) | 132–165 tok/s |
| Prefill (6.4K-token prompt) | ~3,590–3,660 tok/s |
| TTFT streaming | 0.035–0.29 s |
| Expert reads from disk | **0** (fully resident) |

The 64 GB upgrade improved decode by ~13% (peak 153 → 173 tok/s) because experts no
longer spill to disk. Prefill is GPU-bound and unchanged.

Raw per-run data: `results/*.json`. Measurement scripts: `scripts/`.

## Community comparison (same GPU class, same model)

| Source | Decode | Prefill |
|---|---|---|
| This machine (Strata, NVFP4, dflash2, 64 GB) | 139–173 tok/s | ~3,600 tok/s |
| CheneyX2000/qwen4-strata-16gb (5060 Ti 16 GB + 64 GB, NVFP4 hybrid + MTP) | 126–268 tok/s by task | 3,591–3,837 tok/s |
| kennuardo NVFP4 pack on 5060 Ti (cited by CheneyX2000) | 133–137 tok/s | — |
| Basalt NVFP4 + MTP on 5060 Ti | 104–139 tok/s | — |
| llama.cpp Q4_K_M on 5060 Ti (CyberQ) | 43–51 tok/s | — |

Methodology notes: decode figures depend on prompt type and output length; compare
by ranges, not single numbers. Prefill is the most comparable metric across machines.

## Repository layout

```
config/    Sanitized Strata instance configs (no API keys)
results/   Raw benchmark run data (JSON)
scripts/   Measurement scripts (PowerShell + Python)
```

## License

To be decided by the repository owner. Model weights are not distributed here;
see the respective model providers for their licenses.