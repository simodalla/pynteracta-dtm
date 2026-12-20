# Content repository

This repository holds the custom views of our BigQuery datamart as SQL files, the tables that copy
some of them and the exports that write some of them to files, managed with `pynteracta-dtm`.

Run `pynteracta-dtm guide` first: it describes the commands, the format of the files in `views/`,
`tables/` and `exports/`, and the workflow. This file adds what is specific to our organisation.

Replace the notes in parentheses with your own conventions.

## View names

(How custom views are named, for example a prefix per subject: `example_tasks_open`.)

## Datasets and objects to use

(Which tables and views to start from, and which ones to avoid.)

## Columns not to expose

(Columns with personal data that a custom view must not select, for example `example_email`.)

## SQL style

(Upper or lower case keywords, indentation, comments.)

## Review and publication

(Who reviews a change, who approves the plan shown by `pynteracta-dtm views deploy --dry-run` and
who publishes it.)

## Materialized tables

(Which views are copied into tables declared in `tables/`, and why: for example a daily history
of open tasks with `mode = "history"`. How long the history is kept, with `retention_days`.)

(Who approves the plan shown by `pynteracta-dtm tables materialize --dry-run`, and which timer
runs `pynteracta-dtm tables materialize --yes`.)

## Exports

(Which views and tables are written to files, as declared in `exports/`, and in which format: for
example the open tasks as a dated CSV. Export only the columns that are needed: the files hold
rows of the datamart, and may hold personal data.)

(Who uses the files, and who can read the directory they are written to. For how long the dated
files are kept, and who deletes the old ones: `pynteracta-dtm` never deletes a file.)

(Who reviews the plan shown by `pynteracta-dtm export run --dry-run`, and which timer runs
`pynteracta-dtm export run`, usually after `pynteracta-dtm tables materialize --yes`.)
