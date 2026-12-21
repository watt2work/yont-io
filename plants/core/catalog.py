"""Signal catalog: what each simulated signal is, in a form yont.io's dictionary can load.

yont.io's telemetry model rejects unknown message fields (`Measurement` uses extra="forbid"),
so per-signal facts such as "this value is computed, not measured" travel here, once per
signal, instead of inside every message. An agent answers "what is this signal and what is
normal" from the dictionary built from this catalog.
"""

from dataclasses import asdict, dataclass

# measured: a modelled sensor reading. derived: computed from other signals, no sensor.
# state: an enumerated operating state; `states` maps names to the numeric codes sent.
KINDS = {"measured", "derived", "state"}


@dataclass(frozen=True)
class SignalSpec:
    equipment_id: str
    signal: str
    unit: str
    kind: str
    description_tr: str
    description_en: str
    normal_low: float | None = None
    normal_high: float | None = None
    derivation: str | None = None
    states: dict[str, int] | None = None

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"Unknown signal kind: {self.kind}")
        if (self.kind == "derived") != (self.derivation is not None):
            raise ValueError("Exactly the derived signals carry a derivation")
        if (self.kind == "state") != (self.states is not None):
            raise ValueError("Exactly the state signals carry state codes")

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}
