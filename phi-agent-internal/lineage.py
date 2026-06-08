from googleapiclient.discovery import build

from google.auth import default

from google.cloud import bigquery

import json
 
# =========================

# CONFIG

# =========================

PROJECT_ID = "anz-cloud-migration"

LOCATION = "us-central1"

DATASET = "gold_layer"

TABLE = "revenue"
 
# =========================

# BUILD FQN

# =========================

def build_fqn(project, dataset, table):

    return f"bigquery:{project}.{dataset}.{table}"
 
# =========================

# GET FULL TABLE LINEAGE (UPDATED)

# =========================

def get_table_lineage(project, location, fqn, credentials):

    """

    Fetch FULL table-level lineage (multi-hop upstream + downstream)

    """

    lineage_service = build("datalineage", "v1", credentials=credentials)
 
    visited = set()

    queue = [fqn]

    lineage = []
 
    while queue:

        current = queue.pop(0)
 
        if current in visited:

            continue
 
        visited.add(current)
 
        # -------- Upstream (who feeds into current) --------

        upstream_response = lineage_service.projects().locations().searchLinks(

            parent=f"projects/{project}/locations/{location}",

            body={"target": {"fullyQualifiedName": current}}

        ).execute()
 
        for link in upstream_response.get("links", []):

            source = link["source"]["fullyQualifiedName"]

            target = link["target"]["fullyQualifiedName"]
 
            record = {"source": source, "target": target}

            if record not in lineage:

                lineage.append(record)
 
            if source not in visited:

                queue.append(source)
 
        # -------- Downstream (where current flows to) --------

        downstream_response = lineage_service.projects().locations().searchLinks(

            parent=f"projects/{project}/locations/{location}",

            body={"source": {"fullyQualifiedName": current}}

        ).execute()
 
        for link in downstream_response.get("links", []):

            source = link["source"]["fullyQualifiedName"]

            target = link["target"]["fullyQualifiedName"]
 
            record = {"source": source, "target": target}

            if record not in lineage:

                lineage.append(record)
 
            if target not in visited:

                queue.append(target)
 
    return lineage
 
# =========================

# GET METADATA FOR ALL LINEAGE TABLES

# =========================

def get_all_lineage_table_metadata(lineage_edges):
    """Fetch BigQuery metadata for every unique table referenced in lineage edges.

    Parses each FQN of the form ``bigquery:project.dataset.table``, skips
    dataset-level or malformed entries, and returns a dict keyed by the
    ``project.dataset.table`` string.  Tables whose metadata fetch fails are
    included with an ``error`` key so callers can still report them.
    """
    unique_tables = set()
    for edge in lineage_edges:
        for key in ("source", "target"):
            fqn = edge.get(key, "")
            if isinstance(fqn, str) and fqn.startswith("bigquery:"):
                parts = fqn[len("bigquery:"):].split(".")
                if len(parts) == 3:
                    unique_tables.add(tuple(parts))

    all_metadata = {}
    for project, dataset, table in sorted(unique_tables):
        key = f"{project}.{dataset}.{table}"
        try:
            metadata, columns = get_bigquery_metadata(project, dataset, table)
            all_metadata[key] = {"metadata": metadata, "columns": columns}
        except Exception as exc:
            all_metadata[key] = {"error": str(exc)}

    return all_metadata


# =========================

# GET METADATA FROM BIGQUERY

# =========================

def get_bigquery_metadata(project, dataset, table):

    """

    Fetch table metadata + schema from BigQuery

    """

    client = bigquery.Client(project=project)
 
    table_id = f"{project}.{dataset}.{table}"
 
    try:

        table_obj = client.get_table(table_id)
 
        metadata = {

            "table_name": table_obj.table_id,

            "dataset": table_obj.dataset_id,

            "project": table_obj.project,

            "num_rows": table_obj.num_rows,

            "created": str(table_obj.created),

            "modified": str(table_obj.modified),

            "description": table_obj.description

        }
 
        columns = []

        for field in table_obj.schema:

            columns.append({

                "name": field.name,

                "type": field.field_type,

                "mode": field.mode,

                "description": field.description

            })
 
        return metadata, columns
 
    except Exception as e:

        print("❌ BigQuery metadata fetch failed:", e)

        return {}, []
 
 
# =========================

# MAIN EXECUTION

# =========================

def main():
    credentials, _ = default()

    fqn = build_fqn(PROJECT_ID, DATASET, TABLE)
 
    # Get lineage

    lineage = get_table_lineage(PROJECT_ID, LOCATION, fqn, credentials)
 
    # Get metadata

    metadata, columns = get_bigquery_metadata(PROJECT_ID, DATASET, TABLE)
 
    # Final structure

    result = {

        "table": fqn,

        "lineage": lineage,

        "metadata": metadata,

        "columns": columns

    }
 
    # =========================

    # OUTPUT

    # =========================

    print("\n📊 LINEAGE:")

    for l in lineage:

        print(f"{l['source']} → {l['target']}")
 
    print("\n📋 COLUMNS:")

    for c in columns:

        print(f"{c['name']} ({c['type']})")
 
    print("\n🤖 FINAL JSON:")

    print(json.dumps(result, indent=2))
 
 
if __name__ == "__main__":

    main()
 


