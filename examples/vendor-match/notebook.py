import marimo

__generated_with = "0.26.0"
app = marimo.App(width="full", app_title="Vendor match")


@app.cell
def _():
    import os
    import duckdb
    import marimo as mo

    # Configure GRC_SANDBOX_PG as an encrypted integration in the hub.
    # It reads casebook and writes analyst_sandbox. Never save a password here.
    # The PostgreSQL extension is installed in the kernel image.
    db = duckdb.connect()
    db.execute("LOAD postgres")
    auth = os.environ['GRC_SANDBOX_PG'].replace("'", "''")
    db.execute(f"ATTACH '{auth}' AS pg (TYPE postgres)")
    # One shared table for the project; marimohub's version history records who changed the notebook.
    table = "marimohub_vendor_matches"
    return db, mo, table


@app.cell
def _(mo):
    mo.md(
        """
        # Match a messy vendor export to the casebook

        **Lanternfin Studio** is fictional. This notebook invents supplier rows with *Inc / LLC* suffixes and mixed case.
        This notebook fuzzy-matches them to Lanternfin's vendor relationships in the casebook, then pivots spend
        by owner and review state. Move the slider to see matches appear and disappear.

        *Synthetic data only.*
        """
    )
    return


@app.cell
def _(db):
    # Invent a messy export from the fictional published relationships.
    export = db.sql("""
        SELECT upper(vendor) || ' LLC' AS "Supplier Name", owner AS "Department",
               1 + vendor_id % 12 AS "Invoices", 100 + vendor_id * 17 AS "Spend USD"
        FROM pg.casebook.vendor_findings WHERE company = 'Lanternfin Studio'
    """)
    casebook = db.sql("""
        SELECT relationship_id, vendor, owner, review_state, assurance_state
        FROM pg.casebook.vendor_findings WHERE company = 'Lanternfin Studio'
    """)
    return casebook, export


@app.cell
def _(mo):
    threshold = mo.ui.slider(0.70, 1.00, step=0.01, value=0.90, show_value=True,
                             label="Match threshold (Jaro-Winkler, after removing Inc/LLC/Services)")
    threshold
    return (threshold,)


@app.cell
def _(casebook, db, export, threshold):
    # Clean both names the same way, score every pair, keep each supplier's best match above the threshold.
    clean = r"""trim(regexp_replace(regexp_replace(lower({}), '[^a-z ]', ' ', 'g'),
                '\b(inc|llc|ltd|corp|co|services|svcs|srvcs)\b|\s+', ' ', 'g'))"""
    matches = db.sql(f"""
        WITH scored AS (
            SELECT e.*, c.*, jaro_winkler_similarity({clean.format('e."Supplier Name"')},
                                                     {clean.format('c.vendor')}) AS score
            FROM export e CROSS JOIN casebook c)
        SELECT "Supplier Name" AS supplier_name, "Department" AS department, "Invoices" AS invoices,
               "Spend USD" AS spend_usd,
               CASE WHEN score >= {threshold.value} THEN vendor END AS matched_vendor,
               CASE WHEN score >= {threshold.value} THEN relationship_id END AS relationship_id,
               CASE WHEN score >= {threshold.value} THEN owner END AS owner,
               CASE WHEN score >= {threshold.value} THEN review_state END AS review_state,
               CASE WHEN score >= {threshold.value} THEN assurance_state END AS assurance_state,
               round(score, 3) AS best_score
        FROM scored
        QUALIFY row_number() OVER (PARTITION BY "Supplier Name" ORDER BY score DESC) = 1
        ORDER BY best_score DESC
    """).pl()
    return (matches,)


@app.cell
def _(matches, mo):
    _hit = matches.filter(matches["matched_vendor"].is_not_null())
    mo.vstack([
        mo.md(f"### {_hit.height} of {matches.height} supplier rows matched a casebook vendor"),
        mo.ui.table(matches, selection=None, page_size=10, label="Best match per supplier row (unmatched rows have no vendor)"),
    ])
    return


@app.cell
def _(mo):
    rows = mo.ui.dropdown(["owner", "department", "review_state", "assurance_state"], value="owner", label="Rows")
    cols = mo.ui.dropdown(["review_state", "assurance_state", "department", "owner"], value="review_state", label="Columns")
    measure = mo.ui.dropdown({"Spend (USD)": "sum(spend_usd)", "Supplier rows": "count(*)"}, value="Spend (USD)", label="Values")
    mo.hstack([rows, cols, measure], justify="start")
    return cols, measure, rows


@app.cell
def _(cols, db, matches, measure, mo, rows):
    mo.stop(rows.value == cols.value, mo.md("**Pick different fields for rows and columns.**"))
    pivot = db.sql(f"""PIVOT (SELECT * FROM matches WHERE matched_vendor IS NOT NULL) ON {cols.value} USING round({measure.value}, 2) GROUP BY {rows.value}
                       ORDER BY {rows.value}""").pl()
    mo.vstack([mo.md(f"### {measure.selected_key} by {rows.value} and {cols.value} (matched rows)"),
               mo.ui.table(pivot, selection=None, label="Pivot")])
    return


@app.cell
def _(matches, mo):
    mo.vstack([mo.md("### Build your own summary (no code)\nAdd a *Group by* or *Pivot* transform below."),
               mo.ui.dataframe(matches.filter(matches["matched_vendor"].is_not_null()))])
    return


@app.cell
def _(mo, table):
    save = mo.ui.run_button(label=f"Save matches to analyst_sandbox.{table}")
    save
    return (save,)


@app.cell
def _(db, matches, mo, save, table):
    mo.stop(not save.value, mo.md("Saving replaces the table; Metabase sees it after its next schema refresh."))
    db.execute(f"DROP TABLE IF EXISTS pg.analyst_sandbox.{table}")
    db.execute(f"CREATE TABLE pg.analyst_sandbox.{table} AS SELECT * FROM matches")
    _n = db.execute(f"SELECT count(*) FROM pg.analyst_sandbox.{table}").fetchall()[0][0]  # fetchall: fetchone leaves a PostgreSQL transaction open
    mo.md(f"Saved **{_n} rows** to `analyst_sandbox.{table}`. In Metabase: Browse data, analyst_sandbox.")
    return


if __name__ == "__main__":
    app.run()
