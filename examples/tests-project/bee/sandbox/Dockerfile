# The sandbox of the project's bees: gcc with its sanitizers and the C library's headers, no network at run time.
# git is there for the bees: with it one command gives the tip's files beside theirs (docs/local.md of the hive).
# Keep it as it is for a C library that needs nothing else; add to the install line what bee/check.sh needs more.
# The base is pinned by its digest, the same as the hive's judge image (tools/judge/Dockerfile.base).
FROM mirror.gcr.io/library/ubuntu@sha256:24737cef17f4e22b1977df7d9a05e77c4e28b7da5b8911f8d8ccda136bf3573c
RUN apt-get -o Acquire::Retries=5 update -q \
 && DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=5 install -y -q --no-install-recommends gcc git libc6-dev \
 && rm -rf /var/lib/apt/lists/*
USER 65534:65534
WORKDIR /work
