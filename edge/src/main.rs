mod canonical;
mod https;
mod opc;
mod spool;

use anyhow::{Context, Result, ensure};
use chrono::{DateTime, Utc};
use rumqttc::{
    Transport,
    v5::{AsyncClient, Event, Incoming, MqttOptions, mqttbytes::QoS},
};
use serde_json::{Value, json};
use sqlx::{
    Connection, PgConnection, Row,
    postgres::{PgConnectOptions, PgSslMode},
};
use std::{env, fs, path::PathBuf, time::Duration};

struct Scope {
    site: String,
    equipment: String,
}

impl Scope {
    fn from_env() -> Result<Self> {
        let site = env::var("YONT_IO_SITE_ID").unwrap_or_else(|_| "hes-a".into());
        ensure!(
            !site.is_empty()
                && site.len() <= 63
                && site
                    .bytes()
                    .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-')
                && !site.starts_with('-')
                && !site.ends_with('-'),
            "invalid site identifier"
        );
        let equipment = env::var("EDGE_EQUIPMENT_ID").unwrap_or_else(|_| "generator-1".into());
        ensure!(
            !equipment.is_empty()
                && equipment.len() <= 128
                && !equipment.chars().any(char::is_control),
            "invalid equipment identifier"
        );
        Ok(Self { site, equipment })
    }
}

fn measurement(
    source: &str,
    epoch: &str,
    id: &str,
    revision: i64,
    time: DateTime<Utc>,
    value: Option<f64>,
    unit: &str,
) -> Value {
    json!({"source":source,"signal":"active_power","epoch":epoch,"record_id":id,"revision":revision,"source_time":time.to_rfc3339_opts(chrono::SecondsFormat::AutoSi,true),"value":value,"unit":unit,"quality":"good"})
}

fn plaintext_fixture() -> Result<bool> {
    match env::var("EDGE_SOURCE_PROFILE").as_deref() {
        Ok("loopback-plaintext") => Ok(true),
        Ok("tls") | Err(env::VarError::NotPresent) => Ok(false),
        _ => anyhow::bail!("unknown source security profile"),
    }
}

async fn pg(start: DateTime<Utc>, stop: DateTime<Utc>, epoch: &str) -> Result<Vec<Value>> {
    let options: PgConnectOptions = env::var("EDGE_REPORT_DSN")?.parse()?;
    let options = if plaintext_fixture()? {
        ensure!(
            matches!(options.get_host(), "127.0.0.1" | "localhost") && options.get_port() == 55434,
            "plaintext requires the loopback reporting fixture"
        );
        options.ssl_mode(PgSslMode::Disable)
    } else {
        options
            .ssl_mode(PgSslMode::VerifyFull)
            .ssl_root_cert(env::var("EDGE_REPORT_CA")?)
    };
    let mut pg = PgConnection::connect_with(&options).await?;
    let mut tx = pg.begin().await?;
    sqlx::query("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        .execute(&mut *tx)
        .await?;
    let records=sqlx::query("SELECT record_id,revision,source_time,value,
          COALESCE(to_jsonb(r)->>'quality',CASE WHEN value IS NULL THEN 'missing' ELSE 'good' END) AS quality,
          COALESCE((to_jsonb(r)->>'withdrawn')::boolean,false) AS withdrawn
          FROM public.yont_io_power_report AS r WHERE source_time >= $1 AND source_time < $2 ORDER BY record_id,revision LIMIT 50001")
        .bind(start).bind(stop).fetch_all(&mut *tx).await?;
    ensure!(records.len() <= 50000, "split oversized reporting window");
    let mut rows = Vec::new();
    for r in records {
        let value: Option<f64> = r.try_get("value")?;
        ensure!(
            value.is_none_or(f64::is_finite),
            "invalid nonfinite reporting value"
        );
        let mut row = measurement(
            "pg-report",
            epoch,
            r.try_get("record_id")?,
            r.try_get("revision")?,
            r.try_get("source_time")?,
            value,
            "MW",
        );
        row["quality"] = r.try_get::<String, _>("quality")?.into();
        if r.try_get::<bool, _>("withdrawn")? {
            row["withdrawn"] = true.into();
        }
        rows.push(row);
    }
    tx.commit().await?;
    Ok(rows)
}

async fn relay(scope: &Scope, source: &str, db: &rusqlite::Connection) -> Result<()> {
    let site = &scope.site;
    let pki = PathBuf::from(env::var("EDGE_PKI")?);
    let file = |name: &str| fs::read(pki.join(name));
    let mut options = MqttOptions::new(
        format!("yont-io-{site}-{source}"),
        env::var("EDGE_BROKER_HOST").unwrap_or_else(|_| "localhost".into()),
        env::var("EDGE_BROKER_PORT")
            .unwrap_or_else(|_| "58883".into())
            .parse()?,
    );
    options.set_transport(Transport::tls(
        file("ca.crt")?,
        Some((
            file(&format!("{site}.{source}.crt"))?,
            file(&format!("{site}.{source}.key"))?,
        )),
        None,
    ));
    options
        .set_clean_start(false)
        .set_session_expiry_interval(Some(86400))
        .set_keep_alive(Duration::from_secs(20));
    let (client, mut events) = AsyncClient::new(options, 64);
    let inbox = format!("yont-io/v1/{site}/receipt/{source}");
    let out = format!("yont-io/v1/{site}/in/{source}/telemetry");
    let mut tick = tokio::time::interval(Duration::from_secs(2));
    let mut connected = false;
    loop {
        tokio::select! {
           event=events.poll()=>match event{
              Ok(Event::Incoming(Incoming::ConnAck(_)))=>{connected=true;client.subscribe(&inbox,QoS::AtLeastOnce).await?;},
              Ok(Event::Incoming(Incoming::Publish(p))) if p.topic.as_ref()==inbox.as_bytes()=>{match serde_json::from_slice(&p.payload) {
                    Ok(value) => {
                        let value:Value=value;
                        let receipts=value["receipts"].as_array().map(Vec::as_slice).unwrap_or_else(||std::slice::from_ref(&value));
                        for receipt in receipts {
                            if let Err(error)=spool::receipt(db,site,source,receipt) {eprintln!("receipt rejected: {error}");}
                        }
                    },
                    Err(_) => eprintln!("invalid receipt JSON")
                }},
              Ok(_)=>{},
              Err(e)=>{connected=false;eprintln!("broker disconnected: {e}");tokio::time::sleep(Duration::from_secs(2)).await;}
           },
           _=tick.tick(), if connected=>for body in spool::next(db,source)?{if client.try_publish(&out,QoS::AtLeastOnce,false,body).is_err() {break;}},
           _=tokio::signal::ctrl_c()=>return Ok(())
        }
    }
}
#[tokio::main]
async fn main() -> Result<()> {
    let _ = rustls::crypto::ring::default_provider().install_default();
    let args: Vec<_> = env::args().collect();
    let source = args
        .get(2)
        .context("usage: yont-io-edge scan|relay|status pg-report|opcua-report [START END]")?;
    ensure!(
        matches!(source.as_str(), "pg-report" | "opcua-report"),
        "unknown reporting source"
    );
    let mut db = spool::open(&env::var("EDGE_SPOOL")?)?;
    let scope = Scope::from_env()?;
    spool::bind_scope(&mut db, &scope.site, &scope.equipment)?;
    let epoch = env::var("EDGE_SOURCE_EPOCH").unwrap_or_else(|_| "fixture-v1".into());
    match args[1].as_str() {
        "scan" => {
            let start = args
                .get(3)
                .context("start RFC3339")?
                .parse::<DateTime<Utc>>()?;
            let stop = args
                .get(4)
                .context("end RFC3339")?
                .parse::<DateTime<Utc>>()?;
            ensure!(stop > start, "empty time range");
            let scan = if source == "pg-report" {
                pg(start, stop, &epoch).await.map(|rows| (rows, true))
            } else {
                opc::scan(start, stop, &epoch).await
            };
            let (mut rows, consistent) = match scan {
                Ok(result) => result,
                Err(error) => {
                    db.execute(
                        "INSERT INTO scan_failure(source,epoch,start,stop) VALUES(?,?,?,?)",
                        rusqlite::params![source, epoch, start.to_rfc3339(), stop.to_rfc3339()],
                    )?;
                    return Err(error);
                }
            };
            for row in &mut rows {
                row["site_id"] = scope.site.clone().into();
                row["equipment_id"] = scope.equipment.clone().into();
            }
            let id = spool::stage(
                &mut db,
                source,
                &epoch,
                &start.to_rfc3339(),
                &stop.to_rfc3339(),
                &rows,
                consistent,
            )?;
            println!(
                "{}",
                json!({"snapshot":id,"records":rows.len(),"source":source})
            );
        }
        "wave" => {
            https::wave(
                &scope,
                source,
                &epoch,
                args.get(3).context("waveform filename")?,
                args.get(4).context("window start")?,
                args.get(5).context("sample rate")?.parse()?,
            )
            .await?
        }
        "backfill" => {
            https::deliver(
                &db,
                &scope,
                source,
                args.get(3).context("snapshot id")?.parse()?,
            )
            .await?
        }
        "relay" => relay(&scope, source, &db).await?,
        "status" => {
            let mut q = db.prepare(
                "SELECT state,count(*) FROM message WHERE source=? GROUP BY state ORDER BY state",
            )?;
            for r in q.query_map([source], |r| {
                Ok((r.get::<_, String>(0)?, r.get::<_, u64>(1)?))
            })? {
                let (s, n) = r?;
                println!("{s} {n}");
            }
        }
        _ => anyhow::bail!("unknown command"),
    }
    Ok(())
}
