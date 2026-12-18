# Content repository

This repository holds the custom views of our BigQuery datamart as SQL files, and the tables that
copy some of them, managed with `pynteracta-dtm`.

Run `pynteracta-dtm guide` first: it describes the commands, the format of the files in `views/`
and `tables/`, and the workflow. This file adds what is specific to our organisation.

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
