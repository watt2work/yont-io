FROM local/yont-io-historian:17.12-ts2.32.1
RUN apt-get update && apt-get install -y --no-install-recommends pgbackrest=2.60.1-1.pgdg12+1 && rm -rf /var/lib/apt/lists/* && install -d -m 0750 -o postgres -g postgres /var/lib/pgbackrest
COPY pgbackrest.conf /etc/pgbackrest/pgbackrest.conf
