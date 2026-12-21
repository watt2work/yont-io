use crate::features::{NAMES, VERSION, WINDOW};
use anyhow::{Result, ensure};
use linfa::{Dataset, traits::Fit};
use linfa_logistic::LogisticRegression;
use linfa_reduction::Pca;
use ndarray::{Array1, Array2};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

#[derive(Deserialize)]
pub struct Example {
    pub at: i64,
    pub x: Vec<f64>,
    pub label: Option<u8>,
    pub healthy: bool,
}
#[derive(Deserialize)]
pub struct Training {
    pub method: String,
    pub horizon_seconds: i64,
    pub rows: Vec<Example>,
}
#[derive(Serialize, Deserialize)]
pub struct Model {
    pub method: String,
    pub feature_version: String,
    pub names: Vec<String>,
    pub center: Vec<f64>,
    pub scale: Vec<f64>,
    pub axes: Vec<Vec<f64>>,
    pub pca_mean: Vec<f64>,
    pub weights: Vec<f64>,
    pub intercept: f64,
    pub threshold: f64,
}
#[derive(Serialize)]
pub struct Score {
    pub value: f64,
    pub contributions: Vec<f64>,
    pub alarm: bool,
}

pub fn score(model: &Model, x: &[f64]) -> Result<Score> {
    let n = NAMES.len();
    ensure!(
        model.feature_version == VERSION && x.len() == n && x.iter().all(|v| v.is_finite()),
        "incompatible features"
    );
    ensure!(
        model.center.len() == n && model.scale.len() == n && model.scale.iter().all(|s| *s > 0.),
        "invalid scaling"
    );
    let z: Vec<f64> = (0..n)
        .map(|i| (x[i] - model.center[i]) / model.scale[i])
        .collect();
    let (value, contributions) = if model.method == "pca" {
        ensure!(
            model.pca_mean.len() == n && model.axes.iter().all(|a| a.len() == n),
            "invalid PCA shape"
        );
        let v: Vec<f64> = (0..n).map(|i| z[i] - model.pca_mean[i]).collect();
        let mut reconstructed = vec![0.; n];
        for axis in &model.axes {
            let dot = axis.iter().zip(&v).map(|(a, b)| a * b).sum::<f64>();
            for i in 0..n {
                reconstructed[i] += dot * axis[i];
            }
        }
        let error: Vec<f64> = (0..n).map(|i| (v[i] - reconstructed[i]).powi(2)).collect();
        (error.iter().sum::<f64>() / n as f64, error)
    } else {
        ensure!(
            model.method == "logistic" && model.weights.len() == n,
            "invalid logistic shape"
        );
        let parts: Vec<f64> = model.weights.iter().zip(&z).map(|(w, z)| w * z).collect();
        let sum = model.intercept + parts.iter().sum::<f64>();
        (1. / (1. + (-sum).exp()), parts)
    };
    Ok(Score {
        value,
        contributions,
        alarm: value > model.threshold,
    })
}

fn performance(model: &Model, rows: &[&Example]) -> Result<Value> {
    let (mut tp, mut fp, mut tn, mut fn_) = (0, 0, 0, 0);
    for row in rows {
        if let Some(label) = row.label {
            match (score(model, &row.x)?.alarm, label) {
                (true, 1) => tp += 1,
                (true, 0) => fp += 1,
                (false, 0) => tn += 1,
                (false, 1) => fn_ += 1,
                _ => (),
            }
        }
    }
    Ok(
        json!({"true_positive":tp,"false_positive":fp,"true_negative":tn,"false_negative":fn_,"labeled":tp+fp+tn+fn_}),
    )
}
pub fn train(mut input: Training) -> Result<Value> {
    let n = NAMES.len();
    ensure!(
        (40..=20000).contains(&input.rows.len()) && (0..=86400).contains(&input.horizon_seconds),
        "insufficient rows or invalid horizon"
    );
    ensure!(
        input.method == "pca" || input.method == "logistic",
        "unsupported method"
    );
    input.rows.sort_by_key(|r| r.at);
    ensure!(
        input.rows.windows(2).all(|a| a[0].at < a[1].at),
        "duplicate time windows"
    );
    ensure!(
        input.rows.iter().all(|r| r.x.len() == n
            && r.x.iter().all(|v| v.is_finite())
            && r.label.is_none_or(|l| l <= 1)),
        "invalid input"
    );
    let len = input.rows.len();
    let split1 = input.rows[len * 6 / 10].at;
    let split2 = input.rows[len * 8 / 10].at;
    let gap = WINDOW as i64 + input.horizon_seconds;
    let train: Vec<_> = input
        .rows
        .iter()
        .filter(|r| {
            r.at + gap <= split1
                && if input.method == "pca" {
                    r.healthy
                } else {
                    r.label.is_some()
                }
        })
        .collect();
    let validation: Vec<_> = input
        .rows
        .iter()
        .filter(|r| r.at >= split1 && r.at + gap <= split2)
        .collect();
    let test: Vec<_> = input.rows.iter().filter(|r| r.at >= split2).collect();
    ensure!(
        train.len() >= 12 && validation.len() >= 4 && test.len() >= 4,
        "insufficient chronological partitions after embargo"
    );
    let positive = train.iter().filter(|r| r.label == Some(1)).count();
    let negative = train.iter().filter(|r| r.label == Some(0)).count();
    if input.method == "logistic" {
        ensure!(
            positive >= 5
                && negative >= 5
                && validation.iter().any(|r| r.label == Some(1))
                && validation.iter().any(|r| r.label == Some(0)),
            "insufficient positive and negative maintenance labels"
        );
    }
    let center: Vec<f64> = (0..n)
        .map(|i| train.iter().map(|r| r.x[i]).sum::<f64>() / train.len() as f64)
        .collect();
    let scale: Vec<f64> = (0..n)
        .map(|i| {
            let sd = (train
                .iter()
                .map(|r| (r.x[i] - center[i]).powi(2))
                .sum::<f64>()
                / train.len() as f64)
                .sqrt();
            if sd < 1e-9 { 1. } else { sd }
        })
        .collect();
    let x = Array2::from_shape_fn((train.len(), n), |(j, i)| {
        (train[j].x[i] - center[i]) / scale[i]
    });
    let mut model = Model {
        method: input.method,
        feature_version: VERSION.to_string(),
        names: NAMES.iter().map(|s| s.to_string()).collect(),
        center,
        scale,
        axes: vec![],
        pca_mean: vec![],
        weights: vec![],
        intercept: 0.,
        threshold: 0.5,
    };
    if model.method == "pca" {
        let fitted = Pca::params(2).fit(&Dataset::from(x))?;
        model.axes = fitted
            .components()
            .outer_iter()
            .map(|r| r.to_vec())
            .collect();
        model.pca_mean = fitted.mean().to_vec();
        let mut errors: Vec<f64> = validation
            .iter()
            .filter(|r| r.healthy)
            .map(|r| score(&model, &r.x).map(|s| s.value))
            .collect::<Result<_>>()?;
        ensure!(errors.len() >= 3, "missing healthy validation windows");
        errors.sort_by(f64::total_cmp);
        model.threshold = errors[((errors.len() as f64 * 0.95).ceil() as usize) - 1];
    } else {
        let labels = Array1::from_iter(train.iter().map(|r| r.label.unwrap() as usize));
        let fitted = LogisticRegression::default()
            .max_iterations(150)
            .fit(&Dataset::new(x, labels))?;
        let sign = if fitted.labels().pos.class == 1 {
            1.
        } else {
            -1.
        };
        model.intercept = sign * fitted.intercept();
        model.weights = fitted.params().iter().map(|w| sign * w).collect();
        let mut best: (f64, f64) = (f64::NEG_INFINITY, 0.5);
        for i in 1..20 {
            model.threshold = i as f64 / 20.;
            let m = performance(&model, &validation)?;
            let tp = m["true_positive"].as_f64().unwrap();
            let denom = 2. * tp
                + m["false_negative"].as_f64().unwrap()
                + m["false_positive"].as_f64().unwrap();
            let f1 = if denom > 0. { 2. * tp / denom } else { 0. };
            if f1 > best.0 || (f1 == best.0 && (model.threshold - 0.5).abs() < (best.1 - 0.5).abs())
            {
                best = (f1, model.threshold);
            }
        }
        model.threshold = best.1;
    }
    Ok(
        json!({"model":model,"metrics":{"train_n":train.len(),"train_positive":positive,"train_negative":negative,
       "train_first":train.first().unwrap().at,"train_last":train.last().unwrap().at,"validation_first":split1,"test_first":split2,
       "validation_n":validation.len(),"test_n":test.len(),"embargo_seconds":gap,"horizon_seconds":input.horizon_seconds,
       "validation":performance(&model,&validation)?,"test":performance(&model,&test)?}}),
    )
}
