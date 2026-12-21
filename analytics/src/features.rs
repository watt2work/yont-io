use anyhow::{Result, ensure};
use polars_core::prelude::*;
use rustfft::{FftPlanner, num_complex::Complex};
use serde::{Deserialize, Serialize};

pub const VERSION: &str = "hes-bearing-5m-fft-v1";
pub const NAMES: [&str; 5] = [
    "temperature_mean_c",
    "power_mean_mw",
    "slope_c_per_min",
    "vibration_rms",
    "band_mean_square",
];
pub const WINDOW: usize = 300;

#[derive(Deserialize)]
pub struct Sample {
    pub second: usize,
    pub temperature: Option<f64>,
    pub power: Option<f64>,
}

#[derive(Deserialize)]
pub struct Wave {
    pub samples: Vec<f64>,
    pub rate_hz: f64,
    pub passband_hz: [f64; 2],
    pub analysis_hz: [f64; 2],
}

#[derive(Deserialize)]
pub struct Window {
    pub samples: Vec<Sample>,
    pub wave: Option<Wave>,
}

#[derive(Debug, Serialize)]
pub struct Features {
    pub version: &'static str,
    pub coverage: f64,
    pub valid_count: usize,
    pub stable: bool,
    pub temperature_mean_c: Option<f64>,
    pub power_mean_mw: Option<f64>,
    pub slope_c_per_min: Option<f64>,
    pub vibration_rms: Option<f64>,
    pub band_mean_square: Option<f64>,
    pub vector: Option<Vec<f64>>,
}

fn spectrum(wave: &Wave) -> Result<(f64, f64)> {
    let n = wave.samples.len();
    let [lo, hi] = wave.analysis_hz;
    ensure!(
        (16..=65536).contains(&n)
            && wave.rate_hz > 0.
            && lo >= 0.
            && lo < hi
            && hi < wave.rate_hz / 2.,
        "invalid sampled band or length"
    );
    ensure!(
        lo >= wave.passband_hz[0] && hi <= wave.passband_hz[1],
        "band outside sensor bandwidth"
    );
    ensure!(
        wave.samples.iter().all(|v| v.is_finite()),
        "non-finite wave"
    );
    let mean_square = wave.samples.iter().map(|v| v * v).sum::<f64>() / n as f64;
    // One-sided Parseval sum for a rectangular window. Interior bins have a mirrored partner.
    let mut bins: Vec<_> = wave.samples.iter().map(|v| Complex::new(*v, 0.)).collect();
    FftPlanner::new().plan_fft_forward(n).process(&mut bins);
    let mut band = 0.;
    for (k, bin) in bins.iter().enumerate().take(n / 2 + 1) {
        let frequency = k as f64 * wave.rate_hz / n as f64;
        if frequency >= lo && frequency < hi {
            let factor = if k == 0 || k * 2 == n { 1. } else { 2. };
            band += factor * bin.norm_sqr() / (n * n) as f64;
        }
    }
    Ok((mean_square.sqrt(), band))
}

pub fn calculate(window: Window) -> Result<Features> {
    ensure!(window.samples.len() <= WINDOW, "too many slots");
    let mut slots = [false; WINDOW];
    let mut temp = Vec::new();
    let mut power = Vec::new();
    let mut seconds = Vec::new();
    for s in window.samples {
        ensure!(
            s.second < WINDOW && !slots[s.second],
            "duplicate or invalid sample slot"
        );
        slots[s.second] = true;
        if let (Some(t), Some(p)) = (s.temperature, s.power) {
            ensure!(t.is_finite() && p.is_finite(), "non-finite sample");
            temp.push(t);
            power.push(p);
            seconds.push(s.second as f64);
        }
    }
    let n = temp.len();
    let mut f = Features {
        version: VERSION,
        coverage: n as f64 / WINDOW as f64,
        valid_count: n,
        stable: false,
        temperature_mean_c: None,
        power_mean_mw: None,
        slope_c_per_min: None,
        vibration_rms: None,
        band_mean_square: None,
        vector: None,
    };
    if n != WINDOW {
        return Ok(f);
    }
    let temperatures = Float64Chunked::from_iter_values("temperature".into(), temp.iter().copied());
    let powers = Float64Chunked::from_iter_values("power".into(), power.iter().copied());
    let t = temperatures.mean().unwrap();
    let p = powers.mean().unwrap();
    f.temperature_mean_c = Some(t);
    f.power_mean_mw = Some(p);
    f.stable = p > 1. && powers.max().unwrap() - powers.min().unwrap() <= 3.;
    let mid = (WINDOW - 1) as f64 / 2.;
    let slope = 60.
        * seconds
            .iter()
            .zip(&temp)
            .map(|(s, v)| (s - mid) * (v - t))
            .sum::<f64>()
        / seconds.iter().map(|s| (s - mid).powi(2)).sum::<f64>();
    f.slope_c_per_min = Some(slope);
    if let Some(w) = window.wave {
        let (rms, band) = spectrum(&w)?;
        f.vibration_rms = Some(rms);
        f.band_mean_square = Some(band);
        if f.stable {
            f.vector = Some(vec![t, p, slope, rms, band]);
        }
    }
    Ok(f)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ten_hz_sine_in_band() {
        let wave = Wave {
            samples: (0..1024)
                .map(|i| (2. * std::f64::consts::PI * 10. * i as f64 / 256.).sin())
                .collect(),
            rate_hz: 256.,
            passband_hz: [0., 100.],
            analysis_hz: [9., 11.],
        };
        let (rms, band) = spectrum(&wave).unwrap();
        assert!((rms - 0.5_f64.sqrt()).abs() < 1e-10 && (band - 0.5).abs() < 1e-10);
    }
}
