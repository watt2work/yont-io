//! Match the historian's sorted, compact, ASCII-escaped Python JSON contract.
use serde_json::Value;
use std::fmt::Write;

fn string(value: &str) -> String {
    let raw = serde_json::to_string(value).expect("string encoding");
    let mut out = String::new();
    for c in raw.chars() {
        if c <= '~' {
            out.push(c)
        } else {
            for word in c.encode_utf16(&mut [0; 2]) {
                write!(&mut out, "\\u{word:04x}").unwrap();
            }
        }
    }
    out
}

pub fn encode(v: &Value) -> String {
    match v {
        Value::String(s) => string(s),
        Value::Number(n) if n.is_f64() => {
            let repr = format!("{:?}", n.as_f64().unwrap());
            if let Some((mantissa, exp)) = repr.split_once('e') {
                format!("{mantissa}e{:+03}", exp.parse::<i32>().unwrap())
            } else {
                repr
            }
        }
        Value::Object(o) => {
            let pairs = o
                .iter()
                .map(|(k, v)| format!("{}:{}", string(k), encode(v)))
                .collect::<Vec<_>>();
            format!("{{{}}}", pairs.join(","))
        }
        Value::Array(a) => format!("[{}]", a.iter().map(encode).collect::<Vec<_>>().join(",")),
        _ => v.to_string(),
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn utf16_and_float_exponents() {
        let input = serde_json::json!({"unit":"°C🚀","values":[1e-5,1e16,0.0001,-0.0]});
        assert_eq!(
            super::encode(&input),
            r#"{"unit":"\u00b0C\ud83d\ude80","values":[1e-05,1e+16,0.0001,-0.0]}"#
        );
    }
}
