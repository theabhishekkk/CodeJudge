# Design decisions

- The worker never mounts expected outputs into the sandbox. Instead, they remain in the worker memory and are compared after the run. This avoids leaking hidden answers into the container and reduces attack surface.
- `make start` runs the worker in Docker so a first run needs no Python setup. The sandbox work directory is mounted at the same path inside and outside the worker, because the host's Docker daemon resolves the bind mounts. `make worker` runs it on the host for development.
- Docker socket access is intentionally limited to the optional worker profile; it grants the worker root-equivalent control over the host docker daemon and should only be used in trusted environments.
- For API-side security, the platform keeps hidden test data out of response payloads and logs by default.
- Batch metadata is stored separately from submissions; `submissions.batch_id` stays nullable so the existing single-submission path and historic rows remain unchanged.
- Repeated batch items use zero-based `repeat_index` values, and `queued_at` is set when the submission is created so queue-wait measurements include broker delay.
- Batch and worker capacity limits are configurable through environment-backed settings, with conservative defaults and a worker-side container limit independent of Celery concurrency.
- Container capacity uses renewable Redis leases scoped by `WORKER_HOST_ID`, so threads and prefork processes share one host limit; the worker heartbeat separately lets the sweeper distinguish live execution from a lost worker.
- Compilation is a separate phase with separate limits. Compiling inside the test container charged the compiler to the solution: Go could not build within 128 MB, and reported C++ memory was really g++'s.
- The time limit applies to CPU time, with a looser wall-clock cap. A wall-clock limit made verdicts depend on host load, which is unacceptable for comparing models.
- A timeout at the memory ceiling is reported as `MLE`: the kernel can spend the whole CPU allowance on reclaim before the OOM killer acts.
- Sandbox reports are treated as hostile input. The worker pre-creates the report files in a directory the sandbox user cannot modify and refuses to follow links when reading them, because a planted link once allowed reading worker files.
- Sandbox image tags are bumped with the runner contract, so a new worker fails clearly instead of driving an old image.
- Problem difficulty and topic are stored fields. The UI used to guess difficulty from the time limit, which says nothing about how hard a problem is.
- Progress counts only submissions made one at a time. Batches usually hold model output, so counting them would mark problems as solved that the user never tried.
- Hidden inputs are generated from a seed derived from the problem title. The tests are identical on every machine, and adding a problem does not change the others.
- Fonts are bundled with the frontend, so the UI works offline and sends no requests to third parties.
- JavaScript and Java get one extra second of CPU time. On a busy host Node.js alone can use a full second to start, so correct solutions were failing one-second limits.
