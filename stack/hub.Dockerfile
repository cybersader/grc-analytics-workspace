# Upstream single-instance recipe: add the Docker client to the unmodified hub.
FROM docker.io/library/docker:28.5.2-cli@sha256:625d9431a9f54c5a2bc90f24f0e1c3d55b1349fd857dd85035f98c2c9acbdd4d AS cli
FROM ghcr.io/marimo-team/marimohub:0.7.3@sha256:9813b523d10e5ef80055de7283d0f8efaa87038b706e2b466bb31afd88a519c8
COPY --from=cli /usr/local/bin/docker /usr/local/bin/docker
