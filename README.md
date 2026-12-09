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
