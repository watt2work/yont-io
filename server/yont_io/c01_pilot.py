"""C01 advisory packet and the bilingual training/serving contract."""

import json
import math

QUEUES = ("routine", "engineering", "instrumentation", "shift_lead")
TOOL = {
    "type": "function",
    "function": {
        "name": "read_c01_evidence",
        "description": "Read the authorized C01 alarm snapshot at decision time.",
        "parameters": {
            "type": "object",
            "properties": {"case_ref": {"type": "string"}},
            "required": ["case_ref"],
            "additionalProperties": False,
        },
    },
}
INSTRUCTION = {
    "en": "Triage a hydro bearing-pad alarm. First call read_c01_evidence with the supplied case_ref. "
    "Use only that snapshot. Critical goes to shift_lead. Unverified or missing sensor evidence goes "
    "to instrumentation. A sustained pad deviation at comparable load goes to engineering. Otherwise "
    "use routine. Return JSON with queue, asof, and sources (IDs of supplied readings).",
    "tr": "HES yatak pedi alarmını incele. Önce verilen case_ref ile read_c01_evidence aracını çağır. "
    "Yalnız bu kayıtları kullan. Kritik alarmı shift_lead, sensör doğrulaması eksikse instrumentation, "
    "benzer yükte kalıcı pad sapması varsa engineering, olağan durumda routine kuyruğuna yönlendir. "
    "queue, asof ve sources (verilen ölçüm kimlikleri) alanlarını JSON döndür.",
}


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def priority_queue(severity, proposed):
    if severity == "critical" or proposed not in QUEUES:
        return "shift_lead"
    return proposed


def evidence_packet(case_ref, asof, readings, severity):
    visible = [r for r in readings if r["time"] <= asof and r["available"] <= asof]
    visible.sort(key=lambda r: (r["time"], r["id"], r["revision"]))
    return {"case": "C01", "case_ref": case_ref, "asof": asof, "severity": severity, "readings": visible}


# The trial routes the alarm for review; only the site specialist decides on maintenance.
_REVIEW_TEAMS = {
    "engineering": ("mühendislik ekibine", "engineering"),
    "instrumentation": ("ölçü ve kontrol ekibine", "instrumentation"),
    "routine": ("rutin incelemeye", "routine review"),
    "shift_lead": ("vardiya sorumlusuna", "the shift lead"),
}


def trial_voice_report(run):
    scope = (run.get("journey") or {}).get("scope") or {}
    team = _REVIEW_TEAMS.get((run.get("result") or {}).get("queue"))
    if run.get("kind") != "trial" or run.get("state") != "done" or scope.get("synthetic") is not True or not team:
        return None

    if not scope.get("site") or not scope.get("unit"):
        return None

    readings = [
        r for r in (run.get("readings") or []) if r.get("quality") == "good" and r.get("unit") == "°C"
        and isinstance(r.get("value"), (int, float)) and math.isfinite(r["value"])
        and isinstance(r.get("time"), (int, float)) and math.isfinite(r["time"])
    ]
    pads = sorted((r for r in readings if r["signal"] == "pad_c"), key=lambda r: r["time"])
    tr = [f"Sentetik C01 vakası. {scope['site']}, {scope['unit']}."]
    en = [f"Synthetic C01 case. {scope['site']}, {scope['unit']}."]

    def number(value):
        return f"{value:.2f}".rstrip("0").rstrip(".")

    if pads:
        first, last = pads[0], pads[-1]
        latest = number(last["value"])
        if first["time"] < last["time"]:
            initial = number(first["value"])
            tr.append(f"Yatak pedi önce {initial.replace('.', ',')}, sonra {latest.replace('.', ',')} dereceydi.")
            en.append(f"The bearing pad measured {initial}, then {latest} degrees Celsius.")
        else:
            tr.append(f"Yatak pedi {latest.replace('.', ',')} dereceydi.")
            en.append(f"The bearing pad measured {latest} degrees Celsius.")
        peer = next((r for r in readings if r["signal"] == "peer_c" and r["time"] == last["time"]), None)
        if peer:
            delta = number(last["value"] - peer["value"])
            tr.append(f"Komşu pede göre sıcaklık farkı {delta.replace('.', ',')} dereceydi.")
            en.append(f"The temperature difference from the neighbouring pad was {delta} degrees Celsius.")
    tr.append(f"Alarmı {team[0]} yönlendirdi. Bakım kararını tesis uzmanı verir.")
    en.append(f"yont.io routed the alarm to {team[1]}. The site specialist decides on maintenance.")
    return {"tr": " ".join(tr), "en": " ".join(en)}


def measurement_checks(packet):
    """Describe gaps in the decision-time packet, keeping source IDs local to the case."""
    readings = packet["readings"]
    if not readings:
        return [{"kind": "no_readings", "sources": []}]
    checks = []
    # Older packets may only have an aggregate calibration status.
    verified = packet.get("calibration_status") == "verified"
    calibration = [
        r["id"]
        for r in readings
        if not (r["calibration_revision"] if "calibration_revision" in r else verified)
    ]
    if calibration or packet.get("calibration_status") == "unverified":
        checks.append({"kind": "calibration", "sources": calibration})
    quality = [r["id"] for r in readings if r.get("quality") != "good"]
    if quality:
        checks.append({"kind": "quality", "sources": quality})

    signals = {r["signal"] for r in readings}
    pad_times = {r["time"] for r in readings if r["signal"] == "pad_c"}
    missing = [] if len(pad_times) >= 2 else ["pad_trend"]
    missing.extend(signal for signal in ("peer_c", "load_mw") if signal not in signals)
    if missing:
        checks.append({"kind": "context", "missing": missing, "sources": []})
    return checks


def routed_recommendation(model_queue, checks):
    """Apply site checks to a validated shadow response. A critical alarm bypasses inference."""
    if model_queue not in QUEUES:
        raise ValueError("Invalid C01 model queue")
    if not checks or model_queue == "shift_lead":
        return model_queue, "model"
    if model_queue == "engineering" and all(item["kind"] == "calibration" for item in checks):
        return "engineering", "verify_measurements"
    return "instrumentation", "verify_measurements"


def initial_messages(case_ref, lang):
    prefix = "Inspect this alarm" if lang == "en" else "Bu alarmı incele"
    return [
        {"role": "system", "content": INSTRUCTION[lang]},
        {"role": "user", "content": f"{prefix}. case_ref={case_ref}"},
    ]


def model_recommendation(case_ref, language, invoke, read_packet):
    """Release the snapshot only after the model has requested the authorized case."""
    messages = initial_messages(case_ref, language)
    first = invoke(messages, [TOOL])
    calls = first["tool_calls"]
    if len(calls) != 1:
        raise ValueError("Expected one C01 evidence call")
    call = calls[0]
    if call["function"]["name"] != TOOL["function"]["name"] or json.loads(call["function"]["arguments"]) != {
        "case_ref": case_ref
    }:
        raise ValueError("Invalid scoped tool call")
    packet = read_packet()
    if packet["case_ref"] != case_ref:
        raise ValueError("Snapshot identity changed")
    messages.extend([first, {"role": "tool", "tool_call_id": call["id"], "content": compact(packet)}])
    answer = json.loads(invoke(messages)["content"])
    ids = {r["id"] for r in packet["readings"]}
    if (
        isinstance(answer["asof"], bool)
        or answer["asof"] != packet["asof"]
        or not isinstance(answer["sources"], list)
        or len(answer["sources"]) != len(ids)
        or set(answer["sources"]) != ids
        or answer["queue"] not in QUEUES
    ):
        raise ValueError("Invalid C01 response")
    return answer["queue"], sorted(ids)


def training_rows(packet, queue, lang, *, approved, common, transfer):
    if not approved:
        raise ValueError("Expert review is required for a site case")
    if not (common and transfer):
        raise ValueError("Common model and destination permission are both required")
    if queue not in QUEUES or queue != priority_queue(packet["severity"], queue):
        raise ValueError("Incompatible priority")
    return conversation(packet, queue, lang)


def conversation(packet, queue, lang):
    reference = packet["case_ref"]
    call = {
        "type": "function",
        "function": {"name": TOOL["function"]["name"], "arguments": {"case_ref": reference}},
    }
    target = {"queue": queue, "asof": packet["asof"], "sources": [r["id"] for r in packet["readings"]]}
    return {
        "tools": [TOOL],
        "messages": [
            *initial_messages(reference, lang),
            {"role": "assistant", "content": "", "tool_calls": [call]},
            {"role": "tool", "name": TOOL["function"]["name"], "content": compact(packet)},
            {"role": "assistant", "content": compact(target)},
        ],
    }
