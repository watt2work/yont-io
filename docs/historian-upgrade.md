# Moving an existing historian to the slim layout

The historian used to repeat every text (site, source, epoch, record identifier, equipment, signal, unit) in three tables and eight indexes, and kept a receipt for every record forever. The [slim layout](../server/yont_io/migrations/domain/0005_slim_historian.sql) stores each text once. The relay queue retains pending receipts. What sources and readers see is unchanged: the former table names (`measurements`, `source_records`, `all_measurements`, `measurement_receipts` and the others) are now read-only views with the same columns and rows.

New installations start with the slim layout. An existing historian with at most 100,000 records is carried over when the application starts. A larger one is not touched: this version refuses to start on it and names the commands below. The previous version can still be started, because nothing has changed.

## The relay setting

`YONT_IO_RECEIPT_OUTBOX` decides whether an answer to each record is queued for the MQTT relay ([ops/relay.py](../ops/relay.py)). It is on unless set to `0`. Keep it on wherever sources deliver over MQTT, with the same value for the portal and the relay. Set it to `0` where no relay runs, because nothing else empties the queue. The hosted fleet sets it to `0`.

## Steps for a large historian

Run the commands with the code of the new version and the historian's own `YONT_IO_DATABASE_URL`. An administrator of the cluster may use one address and name the databases with `--database`, repeated as needed. New tables always belong to the owner of the old ones.

1. Take a backup, or confirm the last one. Do not freeze, verify or prune archive periods until the upgrade is finished.
2. `python -m yont_io.domain.upgrade copy` while the previous version keeps running. It commits in slices. If it stops, run it again and it continues. `status` shows the progress.
3. Stop the portal and the relay. Sources keep their records and deliver them afterwards.
4. `YONT_IO_RECEIPT_OUTBOX=1 python -m yont_io.domain.upgrade finish`, or `0` as in the installation. It locks out writers, copies what arrived since step 2, compares the number of rows and a content hash of every old table with the new view of the same name, and only then switches the names in a single transaction. If anything differs, or the command is interrupted, the old layout stays in use.
5. Start the new version. The previous version cannot write to the slim layout.

The old tables remain as `legacy_*` and are no longer written.

## The way back

`python -m yont_io.domain.upgrade revert` works until the old tables are dropped. Stop the portal first. It returns the names to the old tables, adds everything accepted since the switch, and leaves the slim copy for a later `copy` and `finish`. Then start the previous version. It is refused if an archive period was pruned after the switch.

## Dropping the old tables

`python -m yont_io.domain.upgrade drop-legacy --confirm <database name>` deletes the `legacy_*` tables and returns their disk space. **This cannot be undone**, and `revert` is no longer possible. Nothing drops them automatically.
