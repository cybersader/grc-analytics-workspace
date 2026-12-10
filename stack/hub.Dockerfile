# Upstream single-instance recipe: add the Docker client to the pinned hub image.
# Also preserve the client Origin header on proxied WebSocket upgrades so marimo's
# WebSocketOriginMiddleware validates it against --allow-origins (MARIMOHUB_APP_BASE_URL)
# instead of rejecting non-loopback proxy host aliases like 169.254.1.3.
FROM docker.io/library/docker:29.10.1-cli@sha256:f65e9c50deb9606383e317aabf6ea5336a5e81721ff038de7ec988b998a6336c AS cli
FROM ghcr.io/marimo-team/marimohub:0.7.3@sha256:9813b523d10e5ef80055de7283d0f8efaa87038b706e2b466bb31afd88a519c8
COPY --from=cli /usr/local/bin/docker /usr/local/bin/docker
RUN node -e 'const fs=require("fs"),p="/app/dist/index.mjs",s=fs.readFileSync(p,"utf8"),from="\t\t\t\thost: target.host,\n\t\t\t\torigin: target.origin,\n",to="\t\t\t\thost: target.host,\n"; if(s.split(from).length!==2)throw new Error("Expected single target.origin rewrite in "+p); fs.writeFileSync(p,s.replace(from,to));'
