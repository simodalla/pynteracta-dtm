# Catalog

The `catalog` commands show what the datamart contains: the tables and views of the datasets of
a [profile](../getting-started/configuration.md), the columns of each of them and, for the per-community views,
which Interacta field each column belongs to.

They only read metadata through the BigQuery API: no query runs, no job is created and nothing is
billed. They need a Google session for the profile; see [authentication](../getting-started/authentication.md).

The examples below use the fake profile values of the [configuration](../getting-started/configuration.md) page:
project `example-project`, read dataset `example_read`, custom dataset `example_custom`.

## The two datasets

A profile names up to two datasets:

- the **read** dataset (`read_dataset`), with the tables and views provided by Interacta;
- the **custom** dataset (`custom_dataset`), where your organisation keeps its own views.

`catalog list` looks at both by default. `catalog schema` and `catalog fields` look only in the
read dataset unless you pass `--dataset custom`; they never search both.

## List tables and views

```bash
pynteracta-dtm catalog list
pynteracta-dtm catalog list --dataset read
pynteracta-dtm --output json catalog list --dataset custom
```

Each row has the dataset, the name, the BigQuery type (`TABLE`, `VIEW`, `MATERIALIZED_VIEW`…) and
the creation date in UTC. Rows are sorted by dataset (read first) and by name. Without
`custom_dataset` in the profile only the read dataset is listed, and `--dataset custom` fails
with exit code 3.

If one of the datasets to list is missing or access to it is denied, the command fails with exit
code 5 and prints nothing on standard output: a partial list could be mistaken for a complete one.

With `--output json`, [before or after the command](../getting-started/configuration.md#output-format),
standard output is a JSON array:

```json
[
  {
    "dataset": "read",
    "dataset_id": "example_read",
    "name": "DATAMART_COMM1234_POST_M",
    "type": "VIEW",
    "created": "2026-01-02T03:04:05+00:00"
  }
]
```

## Show the columns of a table or view

```bash
pynteracta-dtm catalog schema DATAMART_COMM1234_POST_M
pynteracta-dtm catalog schema example_view --dataset custom
```

The table shows the name, type, mode (`NULLABLE`, `REQUIRED`, `REPEATED`) and description of
every column. Nested columns get one row each, with their dotted path from the top of the schema
(`parent.child.leaf`). With `--output json` the columns stay nested: each one has a `fields` list
with its sub-columns.

For a view of the custom dataset these are the columns that BigQuery lists for it. They can lag
behind what the view returns, when something that the view reads has changed: see
[Columns that BigQuery has not updated](views.md#columns-that-bigquery-has-not-updated).

Give the name alone, without project or dataset: a name containing `.` is reported as not found.
A missing object, or one whose metadata you may not read, gives exit code 5 with the dataset and
object in the message.

## Map the fields of a community view

Interacta provides one view per community, named `DATAMART_COMM<id>_POST_M`, where `<id>` is the
community id. Besides a set of fixed columns, the view has one or more columns for each field:

| Column | Meaning |
| --- | --- |
| `id_<field id>_<name>` | value of a post field |
| `wf_<field id>_<name>` | value of a field of the workflow screens |
| `…_plain` | plain text version of a text field |
| `…_delta` | formatted text version of a text field |
| `…_label` and `…_url` | text and address of a link field, when both are present |

A field with more than one value has a repeated column (`ARRAY<STRUCT<…>>`). A post field and a
workflow screen field can share the same id: they are different fields. A `…_label` or `…_url`
column alone is an ordinary value column: a field label may end with those words. Text fields
with variants often carry a `_column_<field id>` tail in their name; the name shown drops it.

```bash
pynteracta-dtm catalog fields DATAMART_COMM1234_POST_M
```

The command prints one row per field (origin `post` or `workflow`, field id, name from the
column, type, whether it is multiple, and the value, plain and formatted columns, plus the link
columns when a field has them), then the fixed columns. Any other name gives exit code 2 before any request to BigQuery.

For example, the columns `id_101_example_text`, `id_101_example_text_plain`,
`id_101_example_text_delta` and `wf_202_example_choice` become two fields: post field 101 with
three columns, and workflow field 202 with one.

### Labels from Interacta

The column names carry the field id and a short name. To see the label and the type of each
field as Interacta shows them, add `--labels`:

```bash
pynteracta-dtm catalog fields DATAMART_COMM1234_POST_M --labels
```

The labels are read with [`pynteracta`](https://github.com/simodalla/pynteracta), using the
`pynteracta` profile named by `pynteracta_profile` in the profile: post fields come from the post
definition of the community, workflow fields from the workflow screens of the same definition. A
field that the definition does not have is shown as `(not found)`. Without `--labels` Interacta is
never contacted.

Labels are optional. If they cannot be read (no `pynteracta_profile`, unknown `pynteracta`
profile, Interacta session missing or expired, Interacta not responding), the command still
prints the map without labels, writes a warning with the reason on standard error and exits
with 0. For an expired session the warning gives the command to sign in again:

```bash
pynteracta --profile example auth login
```

With `--output json` standard output stays a valid JSON document, with `labels` set to `none`,
`loaded` or `unavailable` and the reason in `labels_problem`.

## From Python

The same functions are available from the library; see the [catalog API](../api/catalog.md):

```python
from pynteracta_dtm import catalog
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")
for obj in catalog.list_objects(profile):
    print(obj.dataset, obj.name, obj.type)

mapping = catalog.field_map(profile, "DATAMART_COMM1234_POST_M", labels=True)
for field in mapping.fields:
    print(field.origin, field.field_id, field.label)
```

The functions never print or read from the terminal; errors derive from `DtmError`.

## Exit codes

On top of the [configuration exit codes](../getting-started/configuration.md#exit-codes):

| Code | Meaning |
| --- | --- |
| 2 | `catalog fields` with a name that is not `DATAMART_COMM<id>_POST_M` |
| 3 | `project` or `read_dataset` missing; `--dataset custom` without `custom_dataset` |
| 4 | Google session missing, expired or revoked: run `pynteracta-dtm auth login` |
| 5 | dataset or object missing or denied, BigQuery or network error |
