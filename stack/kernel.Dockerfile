# Add the PostgreSQL extension before the image enters the no-internet network.
FROM ghcr.io/marimo-team/marimo-sandbox:py3.13-marimo0.26.1@sha256:39632d796389fe98a7d7ee35ac5c0e1cd84a1883cb056b9283c50ed46ad6fc23
RUN python -c "import duckdb; c=duckdb.connect(); c.execute(\"SET extension_directory='/opt/marimohub/duckdb-extensions'\"); c.install_extension('postgres')" \
 && python -c "import duckdb; c=duckdb.connect(); c.install_extension('postgres'); c.load_extension('postgres')"
