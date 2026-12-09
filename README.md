PHOIBLE Online
==============

Cite
----

PHOIBLE Online is licensed under a Creative Commons Attribution-ShareAlike 3.0 Unported License. Cite as

  Moran, Steven & McCloy, Daniel (eds.) 2019.
  PHOIBLE Online.
  Jena: Max Planck Institute for the Science of Human History.
  (Available online at https://phoible.org) 
  [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.2677911.svg)](https://doi.org/10.5281/zenodo.2677911)


Running locally
---------------

Tested on Debian 13 with Python 3.13 and PostgreSQL 17. `./run-locally.sh` does all of the steps below
(`./run-locally.sh setup|initdb|start|stop|restart`).

1. Install PostgreSQL and build deps, and allow local-socket logins as `postgres`
   (`development.ini` uses `postgresql://postgres@/phoible`):
   ```shell
   sudo apt-get install -y postgresql-17 libpq-dev python3-dev python3-venv build-essential
   sudo sed -i -E 's/^(local\s+all\s+(postgres|all)\s+)peer/\1trust/' /etc/postgresql/17/main/pg_hba.conf
   sudo pg_ctlcluster 17 main start   # or: sudo service postgresql start
   ```
2. Create a virtualenv and install the pinned requirements:
   ```shell
   python3 -m venv .venv && . .venv/bin/activate
   grep -v '^-e ' requirements.txt > /tmp/req.txt && pip install -r /tmp/req.txt
   pip install -e '.[test]'
   ```
3. Get the data (PHOIBLE CLDF v2.0.1 and Glottolog v5.3, ~670 MB) and load it (~3-4 minutes):
   ```shell
   git clone --branch v2.0.1 --depth 1 https://github.com/cldf-datasets/phoible ../phoible-data/phoible-cldf
   git clone --branch v5.3 --depth 1 https://github.com/glottolog/glottolog ../phoible-data/glottolog
   PGUSER=postgres clld initdb development.ini \
       --cldf ../phoible-data/phoible-cldf/cldf/StructureDataset-metadata.json \
       --glottolog ../phoible-data/glottolog
   ```
   `PGUSER=postgres` is needed because `clld initdb` shells out to `psql`/`createdb`/`dropdb`.
4. Run the app at http://localhost:6543 (`--server-name=public` binds to 0.0.0.0, omit it for 127.0.0.1 only):
   ```shell
   pserve development.ini --server-name=public
   ```
5. Tests: `python -m pytest -m "not selenium" --no-cov`

Admin
-----

A password-protected admin area at http://localhost:6543/admin lets you add data through forms:

| URL | What |
| --- | --- |
| `/admin` | Dashboard: links to the forms and a list of everything added through the admin, with *Edit* / *Delete* buttons |
| `/admin/languages/new` | Add a language: Glottocode (used as ID), name, ISO 639-3, macroarea, latitude/longitude, family (existing or new Glottocode + name) |
| `/admin/segments/new` | Add a segment: IPA symbol (stored as NFD), description (defaults to the Unicode character names; the ID is its MD5 hash, as in PHOIBLE), class and the 37 distinctive features (`+`, `-`, `0` or contours like `-,+`). Defaults are the most common value per feature for the class; values can be copied from an existing segment |
| `/admin/inventories/new` | Add an inventory for an existing language: contributor, name, URL, existing source keys and/or new BibTeX entries, and segments picked from the existing ones (search by IPA symbol, diacritic-insensitive, or paste a space-separated list), each with *marginal* and allophones. Consonant/vowel/tone counts are computed |

**Password.** Taken from the `phoible.admin_password` setting in `development.ini`, else from the
environment variable `PHOIBLE_ADMIN_PASSWORD`, else from the file `.admin_password` in the repository root
(`phoible.admin_password_file`). That file is generated with a random password (mode 600) on first start
and is git-ignored. Log in at `/admin/login`; the session cookie is signed with a key derived from the
password (changing the password logs everyone out) and expires after 8 hours. All forms are protected with
CSRF tokens. When logged in, an *Admin* item appears on the right of the navigation bar.

**Where the data goes.** Every add/edit/delete is written to the PostgreSQL database with the app's
clld/phoible models, so it shows up on the public pages immediately (language, inventory and segment pages,
the lists and the maps; segment frequencies and inventory counts are updated). The same rows are written to
the CLDF dataset that `clld initdb` loads (`phoible.cldf_dir`, default `../phoible-data/phoible-cldf/cldf`):
`languages.csv`, `parameters.csv`, `contributions.csv`, `values.csv` and `sources.bib`. The IDs of items
added through the admin are kept in `admin-additions.json` in the same directory, so `./run-locally.sh initdb`
rebuilds them exactly as entered (they are not overwritten from Glottolog) and they stay editable.
File writes are undone if the database transaction fails.

Only items added through the admin can be edited or deleted there; the original PHOIBLE data is read-only.
A language can only be deleted once it has no inventories, a segment only if no inventory uses it. Deleting
an inventory also removes sources that were added with it and are no longer used.

Tests: `python -m pytest -m "not selenium" --no-cov` (the admin round-trip test writes to the database and
deletes its data again; its CSV writes go to a temporary copy of the CLDF directory).

## Deploying on Render (with the database on Neon)

`render.yaml` describes a free Render web service. The database is a Postgres on
[Neon](https://neon.tech) loaded with `pg_dump`/`pg_restore` from a local `clld initdb` run.

* Build command: `pip install -r requirements-render.txt && pip install --no-deps -e .`
* Start command: `pserve production.ini http_port=$PORT`
* Python: 3.13.5 (`PYTHON_VERSION`)
* Environment variables: `DATABASE_URL` (Neon connection string, `sslmode=require`),
  `PHOIBLE_ADMIN_PASSWORD` (password for `/admin`).

`production.ini` saves admin edits to the database only (`phoible.cldf_sync = false`), since the
disk on the host is ephemeral and there is no CLDF checkout there. Note that re-running
`clld initdb` from the CLDF data would therefore not contain edits made on the hosted site.
