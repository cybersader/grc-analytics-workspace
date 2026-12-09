# Upstream single-instance recipe: add the Docker client to the unmodified hub.
FROM docker.io/library/docker:29.10.1-cli@sha256:f65e9c50deb9606383e317aabf6ea5336a5e81721ff038de7ec988b998a6336c AS cli
FROM ghcr.io/marimo-team/marimohub:0.7.3@sha256:9813b523d10e5ef80055de7283d0f8efaa87038b706e2b466bb31afd88a519c8
COPY --from=cli /usr/local/bin/docker /usr/local/bin/docker
