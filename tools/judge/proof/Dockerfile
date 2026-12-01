# The proof judge's image (docs/proof-judge.md): Lean 4 at one pinned release, verified by its SHA-256, on the
# common judge's pinned base. Built before any file of a candidate is mounted: the only step with network. Every check
# then runs in a container of this image without network, read-only, as an unprivileged user.
FROM mirror.gcr.io/library/ubuntu@sha256:24737cef17f4e22b1977df7d9a05e77c4e28b7da5b8911f8d8ccda136bf3573c

# curl and its certificates fetch the release; zstd unpacks it. A failed download is retried up to five times.
RUN apt-get -o Acquire::Retries=5 update -q \
 && DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=5 install -y -q --no-install-recommends \
      ca-certificates curl zstd \
 && rm -rf /var/lib/apt/lists/*

# Lean 4.36.0, the release's own archive for x86-64 Linux, held to the digest GitHub gives for it.
RUN curl -fsSL --retry 5 -o /tmp/lean.tar.zst \
      https://github.com/leanprover/lean4/releases/download/v4.36.0/lean-4.36.0-linux.tar.zst \
 && echo "2b7ab1ed8b92d2e6abfaf41344823b510064dbc9c0260cac73eb496ab2dea6eb  /tmp/lean.tar.zst" | sha256sum -c - \
 && mkdir /opt/lean && tar --zstd -xf /tmp/lean.tar.zst -C /opt/lean --strip-components=1 \
 && rm /tmp/lean.tar.zst

ENV PATH=/opt/lean/bin:$PATH

# The judge's two programs and its list of kinds, the hive's own sources (checker/, allowed-kinds.txt), built here once
# against Lean's own library: the judge kind (tools/judge/proof.py) copies them from /opt/bee into each judgement's
# workspace, so that no judgement builds them. The build's own folder is not kept.
COPY checker /opt/bee/checker
COPY allowed-kinds.txt /opt/bee/allowed-kinds.txt
RUN cd /opt/bee/checker \
 && HOME=/tmp lake build \
 && mkdir /opt/bee/bin \
 && cp .lake/build/bin/bee_compile .lake/build/bin/bee_verify /opt/bee/bin/ \
 && rm -rf /opt/bee/checker/.lake /tmp/*

# Link to the root, as in the common judge's base: the runner (run.py) mounts each folder through it at a depth of its
# own (container.LINK).
RUN ln -s / /.root
USER 65534:65534
WORKDIR /
