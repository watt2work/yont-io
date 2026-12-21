use anyhow::{Context, Result, ensure};
use chrono::{DateTime, Utc};
use opcua_client::{ClientBuilder, HistoryReadAction, IdentityToken, Session};
use opcua_types::*;
use serde_json::Value;
use std::collections::BTreeSet;

async fn seal(session: &Session, namespace: u16) -> Result<Option<Value>> {
    let rows = session
        .read(
            &[NodeId::new(namespace, "SealedHistory").into()],
            TimestampsToReturn::Neither,
            0.,
        )
        .await?;
    Ok(rows.first().and_then(
        |r| match (&r.value, r.status.unwrap_or_default().is_good()) {
            (Some(Variant::String(s)), true) => serde_json::from_str(s.as_ref()).ok(),
            _ => None,
        },
    ))
}

async fn read_window(
    session: &Session,
    start: DateTime<Utc>,
    stop: DateTime<Utc>,
    epoch: &str,
) -> Result<(Vec<Value>, bool)> {
    let ns = session
        .read(
            &[NodeId::new(0, 2255u32).into()],
            TimestampsToReturn::Neither,
            0.,
        )
        .await?;
    let Some(Variant::Array(array)) = ns.first().and_then(|v| v.value.as_ref()) else {
        anyhow::bail!("namespace array unavailable")
    };
    let idx = array
        .values
        .iter()
        .position(|v| matches!(v,Variant::String(s) if s.as_ref()=="urn:yont-io:synthetic:power"))
        .context("report namespace missing")?;
    let node = NodeId::new(idx.try_into()?, "GeneratorPower");
    let current = session
        .read(&[node.clone().into()], TimestampsToReturn::Both, 0.)
        .await?;
    let status = current
        .first()
        .context("report node unavailable")?
        .status
        .unwrap_or_default();
    ensure!(
        !matches!(
            status,
            StatusCode::BadNodeIdUnknown
                | StatusCode::BadUserAccessDenied
                | StatusCode::BadAttributeIdInvalid
        ),
        "report node unavailable: {status}"
    );
    let before = seal(session, idx.try_into()?).await?;
    let mut restarted = false;
    let mut req = HistoryReadValueId {
        node_id: node,
        ..Default::default()
    };
    let mut values = Vec::new();
    let mut seen = BTreeSet::new();
    let mut empty_tokens = BTreeSet::new();
    let mut pages = 0u32;
    loop {
        pages += 1;
        ensure!(pages <= 50000, "history page budget exceeded");
        let details = ReadRawModifiedDetails {
            start_time: start.into(),
            end_time: stop.into(),
            num_values_per_node: 128,
            ..Default::default()
        };
        let mut page = session
            .history_read(
                HistoryReadAction::ReadRawModifiedDetails(details),
                TimestampsToReturn::Both,
                false,
                &[req.clone()],
            )
            .await?;
        ensure!(page.len() == 1, "unexpected history result count");
        let result = page.remove(0);
        if result.status_code == StatusCode::BadContinuationPointInvalid && !restarted {
            req.continuation_point = Default::default();
            values.clear();
            seen.clear();
            empty_tokens.clear();
            restarted = true;
            continue;
        }
        ensure!(
            result.status_code.is_good(),
            "history read status {}",
            result.status_code
        );
        let history = result
            .history_data
            .into_inner_as::<HistoryData>()
            .context("expected raw history")?;
        let prior_count = values.len();
        for v in history.data_values.unwrap_or_default() {
            let ts = v.source_timestamp.context("missing source timestamp")?;
            if ts.as_chrono() < start || ts.as_chrono() >= stop {
                continue;
            }
            let record = format!("power-{}-{}", ts.ticks(), v.source_picoseconds.unwrap_or(0));
            ensure!(
                seen.insert(record.clone()),
                "ambiguous same-time history records"
            );
            let quality = v.status.unwrap_or_default();
            let value = match v.value {
                Some(Variant::Double(n)) => Some(n),
                Some(Variant::Float(n)) => Some(n.into()),
                None if !quality.is_good() => None,
                _ => anyhow::bail!("invalid power history type"),
            };
            ensure!(value.is_none_or(f64::is_finite), "nonfinite power value");
            let mut row = super::measurement(
                "opcua-report",
                epoch,
                &record,
                1,
                ts.as_chrono(),
                value,
                "kW",
            );
            row["quality"] = Value::String(if quality.bits() == 0 {
                "good".into()
            } else {
                format!("0x{:08x}", quality.bits())
            });
            values.push(row);
            ensure!(values.len() <= 50000, "window exceeds local page budget");
        }
        if result.continuation_point.is_null_or_empty() {
            break;
        }
        if prior_count == values.len() {
            ensure!(
                empty_tokens.insert(result.continuation_point.as_ref().to_vec())
                    && empty_tokens.len() <= 128,
                "history continuation made no progress"
            );
        } else {
            empty_tokens.clear();
        }
        req.continuation_point = result.continuation_point;
    }
    let after = seal(session, idx.try_into()?).await?;
    let guarded = before.as_ref().is_some_and(|m| {
        before == after
            && m["epoch"] == epoch
            && m["generation"].as_str().is_some_and(|g| !g.is_empty())
            && m["start"]
                .as_str()
                .and_then(|v| v.parse::<DateTime<Utc>>().ok())
                .is_some_and(|s| s <= start)
            && m["end"]
                .as_str()
                .and_then(|v| v.parse::<DateTime<Utc>>().ok())
                .is_some_and(|s| s >= stop)
    });
    Ok((values, guarded))
}

pub async fn scan(
    start: DateTime<Utc>,
    stop: DateTime<Utc>,
    epoch: &str,
) -> Result<(Vec<Value>, bool)> {
    let plain = super::plaintext_fixture()?;
    let addr = std::env::var("EDGE_OPCUA_ENDPOINT").unwrap_or_else(|_| {
        if plain {
            "opc.tcp://127.0.0.1:54840/yont_io/"
        } else {
            "opc.tcp://localhost:54841/yont_io/"
        }
        .to_owned()
    });
    let builder = ClientBuilder::new()
        .application_name("yont.io synthetic reader")
        .application_uri("urn:yont-io:synthetic:reader")
        .trust_server_certs(false)
        .verify_server_certs(true)
        .session_retry_limit(0);
    let (builder, policy, mode) = if plain {
        ensure!(
            addr == "opc.tcp://127.0.0.1:54840/yont_io/",
            "plaintext requires the loopback OPC UA fixture"
        );
        let store =
            std::path::PathBuf::from(std::env::var("EDGE_SPOOL")?).with_extension("opc-pki");
        (builder.pki_dir(store), "None", MessageSecurityMode::None)
    } else {
        let store = std::env::var("EDGE_OPCUA_PKI")?;
        (
            builder
                .pki_dir(store)
                .certificate_path("client.der")
                .private_key_path("private.pem"),
            "Basic256Sha256",
            MessageSecurityMode::SignAndEncrypt,
        )
    };
    let mut client = builder
        .client()
        .map_err(|errors| anyhow::anyhow!("invalid OPC configuration: {errors:?}"))?;
    let endpoint: EndpointDescription =
        (addr.as_str(), policy, mode, UserTokenPolicy::anonymous()).into();
    let connect_timeout = std::time::Duration::from_secs(15);
    let (session, events) = tokio::time::timeout(
        connect_timeout,
        client.connect_to_matching_endpoint(endpoint, IdentityToken::Anonymous),
    )
    .await
    .context("OPC UA endpoint discovery timed out")??;
    let mut handle = events.spawn();
    let ready = tokio::select! {
        exit = &mut handle => anyhow::bail!("OPC UA session ended before activation: {}", exit?),
        ready = tokio::time::timeout(connect_timeout, session.wait_for_connection()) => ready.unwrap_or(false)
    };
    if !ready {
        handle.abort();
        anyhow::bail!("OPC UA secure session did not activate");
    }
    let result = read_window(&session, start, stop, epoch).await;
    let _ = tokio::time::timeout(connect_timeout, session.disconnect()).await;
    handle.abort();
    result
}
