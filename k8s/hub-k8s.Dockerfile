# Upstream Kubernetes compute backend recipe for marimohub v0.7.3:
# 1. Add the bring-your-own @kubernetes/client-node@1.4.0 runtime dependency into /app/node_modules.
# 2. Preserve the client Origin header on proxied WebSocket upgrades in proxy exposure mode
#    so marimo validates against MARIMOHUB_APP_BASE_URL instead of the internal Service URL.
ARG BASE_IMAGE=ghcr.io/marimo-team/marimohub:0.7.3@sha256:9813b523d10e5ef80055de7283d0f8efaa87038b706e2b466bb31afd88a519c8
FROM ${BASE_IMAGE}
# Optional build-time overrides for internal npm mirrors / corporate CA (not persisted in image ENV).
ARG NPM_CONFIG_REGISTRY
ARG NODE_EXTRA_CA_CERTS
RUN npm install --prefix /app --no-save --omit=dev --no-audit --no-fund @kubernetes/client-node@1.4.0 \
 && rm -rf /root/.npm /tmp/npm-* \
 && node -e 'const fs=require("fs"),p="/app/dist/index.mjs",s=fs.readFileSync(p,"utf8"),from="\t\t\t\thost: target.host,\n\t\t\t\torigin: target.origin,\n",to="\t\t\t\thost: target.host,\n"; if(s.split(from).length!==2)throw new Error("Expected single target.origin rewrite in "+p); fs.writeFileSync(p,s.replace(from,to));'
