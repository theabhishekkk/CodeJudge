FROM golang:1.24-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
# Precompile the standard library: sandboxes mount this cache read-only, so a submission
# only pays for compiling its own package.
ENV CGO_ENABLED=0 GOCACHE=/opt/go-cache GOTOOLCHAIN=local GOFLAGS=-buildvcs=false
RUN go build std && chmod -R a+rX /opt/go-cache
COPY ./backend/codejudge/worker/runner/runner.py /runner/runner.py
RUN mkdir -p /code /data /out /build && chmod -R 755 /runner
CMD ["python3", "/runner/runner.py"]
