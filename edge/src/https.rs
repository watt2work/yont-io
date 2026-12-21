use crate::{Scope, spool};
use anyhow::{Context, Result, ensure};
use reqwest::{Certificate, Client, Identity};
use rusqlite::{Connection, params};
use serde_json::{Value, json};
use std::{env, fs, path::PathBuf, time::Duration};

fn connection(site: &str, source: &str) -> Result<(Client, String)> {
    let pki = PathBuf::from(env::var("EDGE_PKI")?);
    let mut cert = fs::read(pki.join(format!("{site}.{source}.crt")))?;
    cert.extend(fs::read(pki.join(format!("{site}.{source}.key")))?);
    let client = Client::builder()
        .https_only(true)
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .tls_built_in_root_certs(false)
        .add_root_certificate(Certificate::from_pem(&fs::read(pki.join("ca.crt"))?)?)
        .identity(Identity::from_pem(&cert)?)
        .timeout(Duration::from_secs(20))
        .build()?;
    let base = env::var("EDGE_INGEST_ORIGIN").unwrap_or_else(|_| "https://localhost:58443".into());
    Ok((client, base))
}

pub async fn deliver(db: &Connection, scope: &Scope, source: &str, id: i64) -> Result<()> {
    let (client, base) = connection(&scope.site, source)?;
    let mut query=db.prepare("SELECT m.body FROM message m JOIN member b USING(digest) JOIN snapshot s ON s.id=b.snapshot_id WHERE s.id=? AND s.source=? ORDER BY m.record_id,m.revision")?;
    let rows = query
        .query_map(params![id, source], |r| r.get::<_, String>(0))?
        .collect::<rusqlite::Result<Vec<_>>>()?;
    let (start,end,epoch,count,digest,consistent):(String,String,String,i64,String,bool)=db.query_row(
        "SELECT start,stop,epoch,scanned,fingerprint,snapshot_is_consistent FROM snapshot WHERE id=? AND source=?",params![id,source],
        |r|Ok((r.get(0)?,r.get(1)?,r.get(2)?,r.get(3)?,r.get(4)?,r.get(5)?)))?;
    for chunk in rows.chunks(200) {
        let records = chunk
            .iter()
            .map(|r| serde_json::from_str::<Value>(r))
            .collect::<Result<Vec<_>, _>>()?;
        let answer: Value = client
            .post(format!("{base}/api/v1/ingest/measurements"))
            .json(&json!({"records":records}))
            .send()
            .await?
            .error_for_status()?
            .json()
            .await?;
        for row in answer["receipts"]
            .as_array()
            .context("invalid receipt response")?
        {
            spool::receipt(db, &scope.site, source, row)?;
        }
    }
    if !consistent {
        println!(
            "{}",
            json!({"snapshot":id,"verified":false,"reason":"source has no immutable history cut"})
        );
        return Ok(());
    }
    let input = json!({"site_id":scope.site,"source":source,"epoch":epoch,"start":start,"end":end,"expected_count":count,"expected_digest":digest});
    let answer: Value = client
        .post(format!("{base}/api/v1/ingest/reconcile"))
        .json(&input)
        .send()
        .await?
        .error_for_status()?
        .json()
        .await?;
    let confirmed:bool=db.query_row("SELECT NOT EXISTS (SELECT 1 FROM member JOIN message USING(digest) WHERE snapshot_id=? AND state<>'replay')",[id],|r|r.get(0))?;
    let verified = answer["verified"] == true && confirmed;
    db.execute(
        "UPDATE snapshot SET status=? WHERE id=?",
        params![if verified { "verified" } else { "unverified" }, id],
    )?;
    println!("{}", json!({"snapshot":id,"verified":verified}));
    ensure!(verified, "range or receipt mismatch");
    Ok(())
}

pub async fn wave(
    scope: &Scope,
    source: &str,
    epoch: &str,
    filename: &str,
    start: &str,
    rate: f64,
) -> Result<()> {
    use base64::Engine;
    use sha2::{Digest, Sha256};
    use std::io::Read;
    let root = PathBuf::from(env::var("EDGE_WAVE_ROOT")?).canonicalize()?;
    let name = std::path::Path::new(filename);
    ensure!(
        name.file_name().and_then(|v| v.to_str()) == Some(filename),
        "expected one waveform filename"
    );
    let path = root.join(name).canonicalize()?;
    ensure!(
        path.parent() == Some(root.as_path()) && path.is_file(),
        "file outside approved waveform directory"
    );
    let mut raw = Vec::new();
    fs::File::open(&path)?
        .take(65536 * 8 + 1)
        .read_to_end(&mut raw)?;
    ensure!(
        (16 * 8..=65536 * 8).contains(&raw.len()) && raw.len() % 8 == 0,
        "invalid float64 waveform length"
    );
    ensure!(
        rate > 80.0 && rate <= 500000.0,
        "sample rate outside pilot range"
    );
    let start = start.parse::<chrono::DateTime<chrono::Utc>>()?;
    ensure!(
        start.timestamp().rem_euclid(300) == 0 && start.timestamp_subsec_nanos() == 0,
        "window must be five-minute aligned"
    );
    ensure!(
        raw.as_chunks::<8>()
            .0
            .iter()
            .all(|v| f64::from_le_bytes(*v).is_finite()),
        "nonfinite waveform"
    );
    let digest = hex::encode(Sha256::digest(&raw));
    let (client, base) = connection(&scope.site, source)?;
    let payload = json!({"site_id":scope.site,"equipment_id":scope.equipment,"source":source,"epoch":epoch,"window_start":start,
        "sample_rate":rate,"axis":"radial-x","unit":"mm/s","samples":raw.len()/8,"sha256":digest,
        "data_base64":base64::engine::general_purpose::STANDARD.encode(raw)});
    let result: Value = client
        .post(format!("{base}/api/v1/ingest/waves"))
        .json(&payload)
        .send()
        .await?
        .error_for_status()?
        .json()
        .await?;
    ensure!(
        result["sha256"] == digest,
        "central waveform digest mismatch"
    );
    println!("{}", result);
    Ok(())
}
