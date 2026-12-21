"""Fixed synthetic case inputs, bounded classifier handoff and independent review."""
import hashlib
import json
import math
import threading
import time
from pathlib import Path
from typing import NamedTuple


class Packet(NamedTuple):
    facts: str
    expected: str
    tr: str
    en: str


choices = {
    "well": ["VERIFY_OBSERVATION_TIME", "REVIEW_SUBSEQUENT_TREND"],
    "basin": ["CONFIRM_RETURN", "REQUEST_REVISED_TIME", "RECHECK_WATER", "REVIEW_CONDITIONAL_PLAN"],
    "route": ["REQUEST_FIELD_REPORT", "MEASURE_CLEARANCE"],
}
packets = {
    "well-now": Packet(
        "SCADA 114 t/h at 09:20. Field note entered at 09:20 reads 119 t/h. Actual observation time unknown.",
        "VERIFY_OBSERVATION_TIME",
        "Saat dokuz yirmide kontrol odası 114, saha notu 119 ton bölü saat gösteriyor. Önce gözlem saatini, ölçüm noktasını ve birimi doğrulayın. Düşüşün nedeni henüz bilinmiyor.",
        "At 09.20 the control room shows 114 t/h and the note says 119 t/h. Confirm observation time, point and unit before investigating the change.",
    ),
    "well-earlier": Packet(
        "The 09:20 note refers to confirmed 09:10 observation. Both readings at 09:10 are 119 t/h. SCADA later falls to 108.",
        "REVIEW_SUBSEQUENT_TREND",
        "Saat dokuz onda iki değer de 119 ton bölü saat. Not on dakika sonra yazılmış. Sonraki değişimi vardiya kayıtlarıyla inceleyin. Sebep henüz doğrulanmadı.",
        "Both 09.10 readings are 119 t/h. The note was entered ten minutes later. Review the subsequent change against the shift log. Its cause is unconfirmed.",
    ),
    "route-entry": Packet(
        "December 2 desk map only. No field report for the entrance.", "REQUEST_FIELD_REPORT",
        "İki Aralık haritası tek başına yeterli değil. Giriş için tarihli saha gözlemi isteyin. Yol uygunluğu henüz doğrulanmadı.",
        "The 2 December map alone is insufficient. Request a dated field observation for the entrance. Suitability is unconfirmed.",
    ),
}
for action, tr, en in [
    ("bend", "Net geçiş genişliği ölçülmeli.", "Measure the clear width."),
    ("measure", "Proje ekibi ek ölçüm istedi. En dar noktayı tarihli krokiye ekleyin.", "The team requests a measurement. Record the narrowest point on a dated sketch."),
    ("alternative", "Ekip alternatif yolu incelemeyi seçti. İlk rotanın ölçüm ihtiyacı açık kalıyor.", "The team chose an alternative review. Clearance on the first route remains unresolved."),
]:
    packets["route-" + action] = Packet(
        "December 4 field visit found an unmapped wall inside the bend. Clear width not measured.",
        "MEASURE_CLEARANCE",
        f"Dört Aralık saha notuna göre virajda haritada olmayan bir duvar var. {tr} Güzergâh onayı verilmedi.",
        f"The 4 December field note identifies a wall missing from the map. {en} The route has not been approved.",
    )
for state, status in enumerate(["pending", "on time", "delayed"]):
    for water in (0, 1):
        key = f"basin-{state}-{water}"
        label, tr, en = [
            ("CONFIRM_RETURN", "Vardiya sorumlusundan bakım dönüşü teyidi bekleniyor.", "The shift supervisor has yet to confirm the return."),
            ("REVIEW_CONDITIONAL_PLAN", "Ünite zamanında döndü ve su yeterli. Plan varsayımlarını yeniden inceleyin.", "The unit returned on time and water is sufficient. Review the assumptions.") if water else
            ("RECHECK_WATER", "Ünite döndü ancak su yetersiz. Debi ölçümünü yenileyin.", "The unit returned but water is insufficient. Check flow again."),
            ("REQUEST_REVISED_TIME", "Ünite gecikti. Yeni dönüş saatini isteyin.", "The unit is delayed. Request the revised return time."),
        ][state]
        if not water and state != 1:
            tr += " Su da yetersiz."
            en += " Water is also insufficient."
        mw = 44 if state == 1 and water else 36
        packets[key] = Packet(
            f"water {'sufficient' if water else 'insufficient'}, return {status}",
            label, f"Saat on altı karar notu. {tr} Yarın sekiz ile dokuz arası plan varsayımı {mw} megavat. Son karar yetkili ekipte.",
            f"16.00 decision note. {en} Tomorrow’s 08.00–09.00 assumption is {mw} MW. The authorized team decides.",
        )

examples = {
    "well": ("Observation time unknown. Values differ. => verify time\nTime verified. Both meters match. Later change. => review trend",
             ["verify time", "review trend"]),
    "route": ("No site visit. Map only. => request observation\nField report: narrow point, width missing. => measure width",
              ["request observation", "measure width"]),
    "return": ("pending => confirm return\ndelayed => request new time\non time => check water availability",
               ["confirm return", "request new time", "check water availability"]),
    "water": ("insufficient => check water\nsufficient => review plan", ["check water", "review plan"]),
}


def classify(facts, kind, query):
    demonstrations, options = examples[kind]
    body = {
        "model": "Qwen/Qwen3-8B-GGUF",
        "messages": [
            {"role": "system", "content": "Classify each case by the examples. Output only the action after =>. /no_think"},
            {"role": "user", "content": demonstrations + "\n" + facts + " =>"},
        ],
        "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": 32,
        "grammar": "root ::= " + " | ".join(json.dumps(code) for code in options),
    }
    return options.index(query(body).strip())


def ask(facts, kind, query):
    if kind != "basin":
        return choices[kind][classify(facts, kind, query)]
    water, status = facts.split(", return ")
    first = classify(status, "return", query)
    if first == 2:
        first += classify(water.removeprefix("water "), "water", query)
    return choices[kind][first]


class Model(NamedTuple):
    kind: str
    body: str
    rows: list
    expires: float



def sample_sets():
    path = Path(__file__).resolve().parents[2] / "web/src/santralpilot/reviewSamples.json"
    return json.loads(path.read_text())


class CaseModels:
    """Keep at most 48 small, owner-scoped synthetic classifiers in RAM for one hour."""

    def __init__(self):
        self.samples = sample_sets()
        self.models: dict[tuple[str, str], Model] = {}
        self.lock = threading.Lock()

    def get(self, owner, kind, digest):
        with self.lock:
            model = self.models.get((owner, digest))
            if not model or model.kind != kind or model.expires <= time.monotonic():
                raise LookupError("No current model for this case")
            return model

    def prepare(self, owner, key, operation, digest="", feedback=""):
        kind = key.split("-")[0]
        data = self.samples[kind]
        observation = data["inputs"][key]
        if operation == "infer":
            model = self.get(owner, kind, digest)
            return {"operation": "infer", "kind": kind, "model": model.body, "sha256": digest,
                    "observations": [observation, data["inputs"][data["compare"][key]]]}
        if operation == "review":
            return {"operation": "review", "key": key}
        if operation != "train":
            raise ValueError("Unknown operation")
        rows = data["rows"]
        if digest or feedback:
            parent = self.get(owner, kind, digest)
            if len(parent.rows) >= 32 or feedback not in {str(i) for i in range(len(data["labels"]))}:
                raise ValueError("Unknown label or example limit reached")
            rows = [*parent.rows, [*observation, int(feedback)]]
        return {"operation": "train", "kind": kind, "rows": rows}

    def accept(self, owner, key, request, receipt, start):
        kind = key.split("-")[0]
        data = self.samples[kind]
        ms = round(1000 * (time.monotonic() - start))
        if request["operation"] == "review":
            packet = packets[key]
            if receipt["choice"] != packet.expected:
                raise ValueError("Review did not pass the evidence check")
            return {"choice": packet.expected, "tr": packet.tr, "en": packet.en, "ms": ms}
        if request["operation"] == "infer":
            if (receipt["sha256"] != request["sha256"] or
                    any(type(receipt[k]) is not int or not 0 <= receipt[k] < len(data["labels"])
                        for k in ("choice", "alternative"))):
                raise ValueError("Unverified inference result")
            return {"packet": key, "sha256": request["sha256"], "choice": receipt["choice"],
                    "alternative": receipt["alternative"], "ms": ms}
        rows = request["rows"]
        body = receipt["model"]
        if not isinstance(body, str) or len(body) > 4096:
            raise ValueError("Invalid model size")
        digest = hashlib.sha256(body.encode()).hexdigest()
        if digest != receipt["sha256"] or receipt["device"] != "CUDA":
            raise ValueError("Unverified training result")
        model = json.loads(body)
        weights = model["weights"]
        columns = 4 if kind == "well" else 6
        loss = receipt["loss"]
        if (model["kind"] != kind or model["rows"] != len(rows) or len(weights) != len(data["labels"])
                or any(len(row) != columns or not all(map(math.isfinite, row)) for row in weights)
                or receipt["steps"] != 160 or not 2 <= len(loss) <= 161 or not all(map(math.isfinite, loss))):
            raise ValueError("Invalid classifier")
        snapshot = receipt.get("atFit", {})
        at_fit = None
        if (isinstance(snapshot, dict) and type(snapshot.get("gpu")) is int and 0 <= snapshot["gpu"] <= 100
                and type(snapshot.get("vram")) is int and snapshot["vram"] >= 0):
            at_fit = {"gpu": snapshot["gpu"], "vram": snapshot["vram"]}
        with self.lock:
            now = time.monotonic()
            for name in list(self.models):
                if self.models[name].expires <= now:
                    del self.models[name]
            if len(self.models) >= 48:
                del self.models[next(iter(self.models))]
            self.models[owner, digest] = Model(kind, body, rows, now + 3600)
        return {"sha256": digest, "rows": len(rows), "steps": 160, "device": "CUDA",
                "bytes": len(body.encode()), "loss": loss, "atFit": at_fit, "ms": ms}
