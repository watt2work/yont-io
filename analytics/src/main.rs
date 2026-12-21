mod features;
mod model;
use anyhow::{Result, bail};
use serde_json::{Value, json};
use std::io::{self, Read};

fn main() -> Result<()> {
    let mut raw = String::new();
    io::stdin()
        .take(48 * 1024 * 1024 + 1)
        .read_to_string(&mut raw)?;
    if raw.len() > 48 * 1024 * 1024 {
        bail!("input exceeds local worker quota");
    }
    let mut input: Value = serde_json::from_str(&raw)?;
    let result = match std::env::args().nth(1).as_deref() {
        Some("features") => {
            let windows: Vec<features::Window> = serde_json::from_value(input)?;
            let result: Vec<_> = windows
                .into_iter()
                .map(features::calculate)
                .collect::<Result<_>>()?;
            json!(result)
        }
        Some("train") => model::train(serde_json::from_value(input)?)?,
        Some("score") => {
            let fitted: model::Model = serde_json::from_value(input["model"].take())?;
            let vectors: Vec<Vec<f64>> = serde_json::from_value(input["vectors"].take())?;
            let scores: Vec<_> = vectors
                .iter()
                .map(|x| model::score(&fitted, x))
                .collect::<Result<_>>()?;
            json!(scores)
        }
        _ => bail!("expected features, train or score"),
    };
    println!("{}", serde_json::to_string(&result)?);
    Ok(())
}
