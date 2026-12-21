use anyhow::{Context, Result, ensure};
use rusqlite::{Connection, params};
use serde_json::Value;
use sha2::{Digest, Sha256};

pub fn open(path: &str) -> Result<Connection> {
    let db = Connection::open(path)?;
    db.busy_timeout(std::time::Duration::from_secs(5))?;
    db.execute_batch("PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
      CREATE TABLE IF NOT EXISTS message(
        digest TEXT PRIMARY KEY, source TEXT NOT NULL, epoch TEXT NOT NULL, record_id TEXT NOT NULL,
        revision INTEGER NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending', attempted INTEGER NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS source_revision ON message(source,epoch,record_id,revision);
      CREATE TABLE IF NOT EXISTS scan_failure(source TEXT,epoch TEXT,start TEXT,stop TEXT,observed INTEGER DEFAULT(unixepoch()));
      CREATE INDEX IF NOT EXISTS pending ON message(source,state,attempted);
      CREATE TABLE IF NOT EXISTS snapshot(id INTEGER PRIMARY KEY,source TEXT,epoch TEXT,start TEXT,stop TEXT,
        scanned INTEGER, fingerprint TEXT, snapshot_is_consistent INTEGER, status TEXT NOT NULL DEFAULT 'unverified');
      CREATE TABLE IF NOT EXISTS member(snapshot_id INTEGER,digest TEXT,PRIMARY KEY(snapshot_id,digest));")?;
    Ok(db)
}

/// Bind each spool to one installation and sensor mapping. Legacy rows predate configurable scope.
pub fn bind_scope(db: &mut Connection, site: &str, equipment: &str) -> Result<()> {
    let tx = db.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
    tx.execute_batch("CREATE TABLE IF NOT EXISTS installation (singleton INTEGER PRIMARY KEY CHECK(singleton=1),site TEXT NOT NULL,equipment TEXT NOT NULL)")?;
    let configured: bool = tx.query_row("SELECT EXISTS(SELECT 1 FROM installation)", [], |r| {
        r.get(0)
    })?;
    if !configured {
        let legacy: bool = tx.query_row("SELECT EXISTS(SELECT 1 FROM snapshot) OR EXISTS(SELECT 1 FROM message) OR EXISTS(SELECT 1 FROM scan_failure)", [], |r| r.get(0))?;
        ensure!(
            !legacy || (site == "hes-a" && equipment == "generator-1"),
            "legacy spool belongs to hes-a/generator-1"
        );
        tx.execute(
            "INSERT INTO installation VALUES(1,?,?)",
            params![site, equipment],
        )?;
    }
    let matches: bool = tx.query_row(
        "SELECT site=? AND equipment=? FROM installation WHERE singleton=1",
        params![site, equipment],
        |r| r.get(0),
    )?;
    ensure!(matches, "spool belongs to another site or equipment");
    tx.commit()?;
    Ok(())
}

pub fn stage(
    db: &mut Connection,
    source: &str,
    epoch: &str,
    start: &str,
    stop: &str,
    rows: &[Value],
    consistent: bool,
) -> Result<i64> {
    let tx = db.transaction()?;
    let mut contents = Vec::new();
    for row in rows {
        let body = crate::canonical::encode(row);
        let digest = hex::encode(Sha256::digest(body.as_bytes()));
        let (record, revision) = (
            row["record_id"].as_str().context("record")?,
            row["revision"].as_i64().context("revision")?,
        );
        tx.execute("INSERT OR IGNORE INTO message(digest,source,epoch,record_id,revision,body) VALUES(?,?,?,?,?,?)",params![digest,source,epoch,record,revision,body])?;
        tx.execute("UPDATE message SET state='conflict' WHERE source=? AND epoch=? AND record_id=? AND revision=? AND EXISTS(SELECT 1 FROM message m WHERE m.source=? AND m.epoch=? AND m.record_id=? AND m.revision=? AND m.digest<>?)",
            params![source,epoch,record,revision,source,epoch,record,revision,digest])?;
        contents.push((record.to_owned(), revision, digest));
    }
    contents.sort();
    let fingerprint = hex::encode(Sha256::digest(crate::canonical::encode(
        &serde_json::to_value(&contents)?,
    )));
    tx.execute("INSERT INTO snapshot(source,epoch,start,stop,scanned,fingerprint,snapshot_is_consistent) VALUES(?,?,?,?,?,?,?)",
        params![source,epoch,start,stop,rows.len(),fingerprint,consistent])?;
    let id = tx.last_insert_rowid();
    for (_, _, digest) in contents {
        tx.execute(
            "INSERT OR IGNORE INTO member VALUES(?,?)",
            params![id, digest],
        )?;
    }
    tx.commit()?;
    Ok(id)
}

pub fn receipt(db: &Connection, site: &str, source: &str, row: &Value) -> Result<()> {
    ensure!(
        row["source"] == source && row["site_id"] == site,
        "receipt scope"
    );
    let state = match row["result"].as_str() {
        Some("accepted" | "duplicate") => "replay",
        Some("conflict") => "conflict",
        _ => anyhow::bail!("unknown receipt result"),
    };
    db.execute("UPDATE message SET state=? WHERE state<>'conflict' AND digest=? AND source=? AND epoch=? AND record_id=? AND revision=?",
       params![state,row["digest"].as_str(),source,row["epoch"].as_str(),row["record_id"].as_str(),row["revision"].as_i64()])?;
    Ok(())
}

pub fn next(db: &Connection, source: &str) -> Result<Vec<String>> {
    let mut q=db.prepare("SELECT body,digest FROM message WHERE source=? AND state='pending' AND attempted<=unixepoch()-10 ORDER BY attempted,rowid LIMIT 24")?;
    let rows = q
        .query_map([source], |r| {
            Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?))
        })?
        .collect::<rusqlite::Result<Vec<_>>>()?;
    for (_, digest) in &rows {
        db.execute(
            "UPDATE message SET attempted=unixepoch() WHERE digest=?",
            [digest],
        )?;
    }
    Ok(rows.into_iter().map(|r| r.0).collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn receipt_cannot_cross_source_or_ack_another_revision() {
        let mut db = open(":memory:").unwrap();
        let row = json!({"record_id":"k","revision":1,"value":0.0});
        stage(&mut db, "pg-report", "e", "start", "end", &[row], true).unwrap();
        let hash: String = db
            .query_row("SELECT digest FROM message", [], |r| r.get(0))
            .unwrap();
        let mut ack = json!({"source":"pg-report","site_id":"hes-a","epoch":"e","record_id":"k","revision":2,"digest":hash,"result":"accepted"});
        let status = |db: &Connection| {
            db.query_row("SELECT state FROM message", [], |r| r.get::<_, String>(0))
                .unwrap()
        };
        assert!(receipt(&db, "hes-a", "opcua-report", &ack).is_err());
        receipt(&db, "hes-a", "pg-report", &ack).unwrap();
        assert_eq!(status(&db), "pending");
        ack["revision"] = 1.into();
        receipt(&db, "hes-a", "pg-report", &ack).unwrap();
        assert_eq!(status(&db), "replay");
        let changed = json!({"record_id":"k","revision":1,"value":42.0});
        stage(&mut db, "pg-report", "e", "start", "end", &[changed], true).unwrap();
        receipt(&db, "hes-a", "pg-report", &ack).unwrap();
        assert_eq!(
            db.query_row(
                "SELECT count(*) FROM message WHERE state='conflict'",
                [],
                |r| r.get::<_, i32>(0)
            )
            .unwrap(),
            2
        );
    }

    #[test]
    fn spool_binding_survives_failed_rebinding_and_preserves_legacy_scope() {
        let mut db = open(":memory:").unwrap();
        bind_scope(&mut db, "hes-b", "generator-2").unwrap();
        assert!(bind_scope(&mut db, "hes-a", "generator-2").is_err());
        assert!(bind_scope(&mut db, "hes-b", "generator-1").is_err());
        bind_scope(&mut db, "hes-b", "generator-2").unwrap();
        let mut legacy = open(":memory:").unwrap();
        stage(&mut legacy, "pg-report", "e", "a", "b", &[], true).unwrap();
        assert!(bind_scope(&mut legacy, "hes-b", "generator-2").is_err());
        bind_scope(&mut legacy, "hes-a", "generator-1").unwrap();
    }

    #[test]
    fn incomplete_page_does_not_advance_snapshot() {
        let mut db = open(":memory:").unwrap();
        let rows = [json!({"record_id":"a","revision":1}), json!({"revision":1})];
        assert!(stage(&mut db, "pg-report", "e", "start", "end", &rows, true).is_err());
        for table in ["snapshot", "message", "member"] {
            assert_eq!(
                db.query_row(&format!("SELECT count(*) FROM {table}"), [], |r| r
                    .get::<_, i32>(0))
                    .unwrap(),
                0
            );
        }
    }
}
