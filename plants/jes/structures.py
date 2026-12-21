"""JES structures: air-cooled condensers, heat exchangers, the turbine-generator, wells and pipelines.

Built with the structure kit (`plants.core.kit`, `plants.core.parts`) like the HES and RES
structures; the 154 kV yard and the overhead lines are the RES ones (`plants.res.structures`).

Reference card (3D standard, part 4)
- Process (state table of the reference plant, `plants.jes.calibration`): two ORC levels on one
  generator, a turbine at each end of it; vaporizer and preheater per level and a recuperator
  on level I; air-cooled condensers with 48 and 36 fans; three self-flowing production wells
  with wellhead separators; one reinjection line.
- Sizes are generic for a 12 MW two-level binary plant (ASSUMPTION; `plants.jes.layout`):
  Ormat-type induced-draft condenser banks (`plants.jes.condensers`); shells sized from the
  duties; insulated brine lines (24") on supports 1 m up with expansion loops.
- Piping: every process line starts and ends on a named port (`plants.jes.piping`); the brine
  runs wells -> separators -> manifold -> vaporizer I -> vaporizer II -> both preheaters ->
  reinjection pumps -> reinjection well, and each level's n-pentane is a closed loop (feed pumps
  -> (recuperator) -> preheater -> vaporizer -> turbine -> condenser -> condensate tank). Elevated
  runs stand on posts or on the pipe rack.
- Appearance only: no manufacturer shapes or marks. Live signals: every part carries the
  `equipmentId` of its yont.io asset; the condenser fans turn with `fan_speed`.
"""

from __future__ import annotations

import math

import numpy as np

from ..core import parts
from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import ALUMINIUM, paint
from . import (
    auxiliaries,
    condensers,
    exchangers,
    feedpumps,
    machine,
    ncgvent,
    pentane,
    receivers,
    recuperator,
    reinjection,
    steelwork,
    wells,
)
from .layout import Layout
from .piping import SCENE, Frame, Piping, elbow_path

VESSEL = dict(surface="paint", tint=paint((0.66, 0.67, 0.66)), rough=0.55)  # light grey shells
STEEL = dict(surface="paint", tint=paint((0.30, 0.32, 0.34)), rough=0.7)
CASING = dict(surface="paint", tint=paint((0.20, 0.33, 0.45)), rough=0.5)  # turbines and generator
PENTANE = dict(surface="paint", tint=paint((0.55, 0.47, 0.12)), rough=0.55)  # working-fluid lines
GREEN = dict(surface="paint", tint=paint((0.17, 0.26, 0.20)), rough=0.6)  # pumps and motors
SUCTION_H = feedpumps.SUCTION_H  # m: suction nozzle height of the feed pumps
DISCHARGE_H = feedpumps.DISCHARGE_H


# -- the plant ---------------------------------------------------------------------------------
def plant(g: Gltf, lay: Layout, origin, heading: float, ground: float, pipes: Piping | None = None) -> dict:
    """The power plant inside its fence, every process line on its ports (`pipes`); returns
    anchors (scene x, y, z) for the labels."""
    pipes = pipes if pipes is not None else Piping()
    fr = Frame(origin, heading)

    def world(a, h, b):
        return tuple(float(v) for v in fr.scene((a, h, b)))

    def ports(equipment: str, ends: dict) -> None:
        for name, p in ends.items():
            pipes.port(f"{equipment}.{name}", equipment, fr, p)

    anchors = {}
    # Condenser banks (plants.jes.condensers) in one row along +a, level I at -a. Bank 2 has its
    # ladder at the far end, so the gap between the banks stays free for the level II exhaust duct.
    fan = condensers.fan_meshes(g, lay.condensers[0].fan_diameter)
    a_start = -lay.condenser_row / 2
    banks, bank_ports = [], {}

    def bank_kit(name: str) -> Kit:
        return Kit(g, name, origin, heading, ground)

    for n, (cond, bay) in enumerate(zip(lay.condensers, lay.drain_cells, strict=True), start=1):
        kits, ends, hubs = condensers.bank(bank_kit, (a_start, ground, lay.condenser_b), cond, n, inside=False,
                                           ladder=-1 if n == 1 else 1, reach=lay.inlet_reach, drain_bay=bay,
                                           duct_r=machine.TURBINES[n - 1].exhaust_r)  # fmt: skip
        for mk in kits:
            mk.emit()
        condensers.place_fans(g, fan, f"condenser-{n}", hubs, world)
        bank_ports[n] = ends
        anchors[f"condenser-{n}"] = world(
            a_start + cond.length / 2, ground + cond.top + 4.0, lay.condenser_b + cond.width / 2
        )
        banks.append((a_start, cond))
        a_start += cond.length + lay.condenser_gap

    kit = Kit(g, "Santral", origin, heading, ground)
    fa0, fb0, fa1, fb1 = lay.fence
    pa, pb = lay.power_block
    pb_ = lay.power_block_b
    vb = lay.vessel_b
    kit.block((0.0, ground + 0.1, pb_), (pa + 2, 0.2, pb + 2), "slab", chamfer=0.02)
    kit.block((-4.0, ground + 0.1, vb), (158.0, 0.2, 9.0), "slab", chamfer=0.02)
    parts.fence(kit, [(fa0, fb0), (fa1, fb0), (fa1, fb1), (fa0, fb1)], ground, gate=(0, 30.0, 7.0))

    tg = kit.group("generator-1", {"equipmentId": "generator-1"})
    t1 = kit.group("turbine-1", {"equipmentId": "turbine-1"})
    t2 = kit.group("turbine-2", {"equipmentId": "turbine-2"})
    c1 = kit.group("condenser-1", {"equipmentId": "condenser-1"})
    c2 = kit.group("condenser-2", {"equipmentId": "condenser-2"})
    brine = kit.group("brine-1", {"equipmentId": "brine-1"})
    levels = {1: (t1, c1), 2: (t2, c2)}

    # -- turbine-generator: the set of `plants.jes.machine` (its outside) on the pedestal, generator
    # in the middle, turbine I at -a, turbine II at +a; the machine scene shows the same set inside.
    top = ground + 0.2 + lay.pedestal
    exhaust_h = top + machine.SHAFT_Y  # the shaft line
    kit.block((0.0, ground + 0.2 + lay.pedestal / 2, pb_), (19.0, lay.pedestal, 5.0), "board_concrete",
              chamfer=0.04, group=tg)  # fmt: skip
    pipes.solid(
        "Türbin-jeneratör kaidesi",
        "generator-1",
        fr,
        (0.0, (ground + top) / 2, pb_),
        (19.0, top - ground, 5.0),
    )

    def machine_kit(name: str) -> Kit:
        return Kit(g, name, origin, heading, ground)

    machine.materials(g)
    for mk in machine.fixed_parts(machine_kit, (0.0, top, pb_), inside=False):
        mk.emit()
    lf, lw, _, lt = machine.FRAME
    pipes.solid("Jeneratör", "generator-1", fr, (0.0, top + (lt + machine.COOLER[2]) / 2, pb_ + 0.25),
                (2 * machine.GEN_SHAFT_END, lt + machine.COOLER[2], 2 * lw + 1.2))  # fmt: skip
    pipes.solid("Yağlama ünitesi", "generator-1", fr, (0.3, ground + 0.95, pb_ - 3.7), (4.8, 1.5, 2.4))
    for t in machine.TURBINES:
        n, a0, a1 = t.level, t.x(machine.HOUSING[0]), t.x(t.duct_end)
        inlet = (t.x(machine.INLET_X), top + machine.INLET_TOP, pb_)
        ports(f"turbine-{n}", {"inlet": inlet, "exhaust": (a1, exhaust_h, pb_)})
        pipes.flow(f"turbine-{n}.inlet", f"turbine-{n}.exhaust")
        pipes.solid(f"Türbin {n}", f"turbine-{n}", fr, ((a0 + a1) / 2, top + 1.7, pb_ + 0.15),
                    (abs(a1 - a0), 3.4, 2.8))  # fmt: skip
        anchors[f"turbine-{n}"] = world(t.x(6.2), top + 9.0, pb_)
    anchors["generator-1"] = world(0.0, top + 7.5, pb_)

    # Canopy over the turbine-generator (plants.jes.steelwork): portal frames, the crane on its
    # runways, the roof.
    for mk in steelwork.canopy(machine_kit, (0.0, pb_), ground, pa, pb, False):
        mk.emit()
    for name, c, size in steelwork.canopy_solids((0.0, pb_), ground, pa, pb):
        pipes.solid(name, "turbine-canopy", fr, c, size)

    # -- equipment ------------------------------------------------------------------------------
    # Recuperator I (plants.jes.recuperator) on the turbine I shaft line: the exhaust duct joins
    # its +a cone, the condenser duct leaves its -a cone, the feed liquid comes in and out on top.
    rec = lay.recuperator
    kits, ends = recuperator.unit(machine_kit, (lay.recuperator_a, ground, pb_), exhaust_h, inside=False)
    for mk in kits:
        mk.emit()
    ports("recuperator-1", ends)
    pipes.flow("recuperator-1.hot_in", "recuperator-1.hot_out")
    pipes.flow("recuperator-1.cold_in", "recuperator-1.cold_out")
    pipes.solid(rec.name, "recuperator-1", fr, (lay.recuperator_a, (ground + exhaust_h + rec.diameter / 2) / 2, pb_ + 0.2),
                (rec.length, exhaust_h + rec.diameter / 2 - ground, rec.diameter + 0.9))  # fmt: skip

    # Exchanger trains on the slab (plants.jes.exchangers): brine through the tubes from -a to +a,
    # in at one channel and out at the other; pentane on the shell side, its nozzles towards +b.
    exchangers.materials(g)
    noz = {}
    for start, shells in zip(lay.vessel_starts, exchangers.TRAINS, strict=True):
        kits, eq_ports, centres = exchangers.train(machine_kit, start, ground, vb, shells, inside=False)
        for mk in kits:
            mk.emit()
        for eq, ends in eq_ports.items():
            noz[eq] = ends
            ports(eq, ends)
            pipes.flow(f"{eq}.brine_in", f"{eq}.brine_out")
            pipes.flow(f"{eq}.wf_in", f"{eq}.vapour" if "vapour" in ends else f"{eq}.wf_out")
            if "vent" in ends:
                pipes.flow(f"{eq}.brine_in", f"{eq}.vent")
            if "steam_in" in ends:
                pipes.flow(f"{eq}.steam_in", f"{eq}.vent")
        for sh in shells:
            ca_ = centres[sh.key]
            pipes.solid(sh.name, sh.eq, fr, (ca_, ground + (exchangers.SADDLE_H + sh.diameter) / 2, vb + 0.05),
                        (sh.length, exchangers.SADDLE_H + sh.diameter, sh.diameter + 0.6))  # fmt: skip
            if sh.vaporizer:
                deck = ground + exchangers.SADDLE_H + sh.diameter + 0.08
                pipes.solid(f"{sh.name} platformu", sh.eq, fr,
                            (ca_ - 0.25 * sh.tube_length, (ground + deck + 1.15) / 2, vb - sh.r - 0.45),
                            (0.34 * sh.tube_length + 0.8, deck + 1.15 - ground, 1.4))  # fmt: skip

    # Condensate tanks under each bank's drain, two feed pumps (duty and standby) beside them.
    rb = lay.receiver_b
    receiver_at = {}
    for lvl, ((bank_a, cond), tank, cell, pumps_a) in enumerate(
        zip(banks, lay.receivers, lay.drain_cells, lay.feed_pumps, strict=True), start=1
    ):
        drain_a = bank_a + (cell + 0.5) * cond.bay
        ra = drain_a - receivers.IN_A  # the condensate nozzle sits under the drain
        assert (tank.diameter, tank.length) == (receivers.DIAMETER, receivers.LENGTH), "layout and plants.jes.receivers"
        kits, ends = receivers.tank(machine_kit, (ra, ground, rb), f"receiver-{lvl}", False, tank.name)
        for mk in kits:
            mk.emit()
        ports(f"receiver-{lvl}", ends)
        pipes.flow(f"receiver-{lvl}.in", f"receiver-{lvl}.out")
        pipes.flow(f"receiver-{lvl}.makeup", f"receiver-{lvl}.out")
        th = receivers.AXIS + receivers.DIAMETER / 2
        pipes.solid(tank.name, f"receiver-{lvl}", fr, (ra, ground + th / 2, rb),
                    (receivers.LENGTH, th, receivers.DIAMETER + 0.5))  # fmt: skip
        drain = bank_ports[lvl]["drain"]
        pipes.port(f"condenser-{lvl}.drain", f"condenser-{lvl}", fr, drain)
        inlet = bank_ports[lvl]["inlet"]
        pipes.port(f"condenser-{lvl}.inlet", f"condenser-{lvl}", fr, inlet)
        pipes.flow(f"condenser-{lvl}.inlet", f"condenser-{lvl}.drain")
        # Keep-outs for the routes: the bundles, plenum and deck over a low line under the outer
        # bundle edges, and the column field under it.
        low = ground + cond.inlet_height - cond.tube * math.tan(math.radians(cond.slope)) - 1.3
        mid_b = lay.condenser_b + cond.width / 2
        pipes.solid(f"Kondenser {lvl} demetleri", f"condenser-{lvl}", fr,
                    (bank_a + (cond.length - 0.8) / 2, (low + ground + cond.top) / 2, mid_b),
                    (cond.length + 0.8, ground + cond.top - low, cond.width))  # fmt: skip
        pipes.solid(f"Kondenser {lvl} kolonları", f"condenser-{lvl}", fr,
                    (bank_a + cond.length / 2, (ground + low - 0.3) / 2, mid_b),
                    (cond.length, low - 0.3 - ground, cond.width))  # fmt: skip
        receiver_at[lvl] = (ra, drain)
        fp = feedpumps.PUMPS[lvl]
        top_fp = feedpumps.CAN_TOP + feedpumps.HEAD_H + feedpumps.STAND_H + fp.motor_h + 0.5
        for k, pa_ in enumerate(pumps_a):
            eq = f"feed-pump-{lvl}{'ab'[k]}"
            kits, ends = feedpumps.unit(machine_kit, (pa_, ground, lay.feed_pump_b), fp, eq, inside=False)
            for mk in kits:
                mk.emit()
            ports(eq, ends)
            pipes.flow(f"{eq}.suction", f"{eq}.discharge")
            pipes.solid(f"Besleme pompası {lvl}{'ab'[k]}", eq, fr, (pa_, ground + top_fp / 2, lay.feed_pump_b),
                        (1.8, top_fp, 1.6))  # fmt: skip

    # Reinjection pumps (plants.jes.reinjection: two running, one standby), the gas vent, the
    # n-pentane store and its fill point.
    hh = ground + lay.pipe_height + lay.insulated / 2  # brine lane axis on its sleepers
    assert abs(hh - ground - reinjection.AXIS) < 1e-6, "the pump shafts sit on the brine lanes' axis"
    for k, (pa_, pb2) in enumerate(lay.reinjection_pumps):
        eq, tag = f"reinjection-pump-{'abc'[k]}", "ABC"[k]
        kits, ends = reinjection.unit(machine_kit, (pa_, ground, pb2), eq, False, f"Reenjeksiyon pompası {tag}")
        for mk in kits:
            mk.emit()
        ports(eq, ends)
        pipes.flow(f"{eq}.suction", f"{eq}.discharge")
        pipes.solid(f"Reenjeksiyon pompası {tag}", eq, fr, (pa_ - 0.75, ground + 1.1, pb2), (5.5, 2.2, 1.5))
    # The gas vent on vaporizer II's top (plants.jes.ncgvent): no ground stack (Gürmat's Ormat
    # units vent "through a vessel on top of the vaporizer").
    tip = noz["vaporizer-2"]["vent"]
    kits, ends = ncgvent.vent(machine_kit, tip, "ncg-vent", False, "Gaz tahliyesi", neck=False)
    for mk in kits:
        mk.emit()
    pipes.port("ncg-vent.in", "ncg-vent", fr, ends["in"], "sink")
    pipes.line(kit, fr, "NCG tahliyesi", "gas", "vaporizer-2.vent", "ncg-vent.in", (), 0.13, style=STEEL,
               group=brine, supported=False)  # fmt: skip  the pot's neck, on the nozzle
    pipes.solid("Gaz tahliyesi", "ncg-vent", fr, (tip[0] - 0.6, tip[1] + ncgvent.RISER_TOP / 2, tip[2]),
                (2.4, ncgvent.RISER_TOP, 1.2))  # fmt: skip

    # n-pentane store and its truck unloading point (plants.jes.pentane).
    ta, tb = lay.pentane_tank_at
    kits, ends = pentane.tank(machine_kit, (ta, ground, tb), "pentane-tank", False, "n-Pentan tankı")
    for mk in kits:
        mk.emit()
    ports("pentane-tank", ends)
    pipes.flow("pentane-tank.fill", "pentane-tank.makeup")
    th = pentane.axis_height() + pentane.DIAMETER / 2
    pipes.solid("n-Pentan tankı", "pentane-tank", fr, (ta, ground + th / 2, tb),
                (pentane.length(), th, pentane.DIAMETER + 0.4))  # fmt: skip
    kits, fill = pentane.unloading(machine_kit, (ta + pentane.FILL_A, ground, tb + pentane.FILL_POINT_B), "fill-point",
                                   "Dolum noktası")  # fmt: skip
    for mk in kits:
        mk.emit()
    pipes.port("fill-point.out", "fill-point", fr, fill, "source")
    pipes.solid("Dolum noktası", "fill-point", fr, (fill[0], ground + 0.7, fill[2] - 0.6), (1.2, 1.4, 1.2))

    # Auxiliary systems (plants.jes.auxiliaries): the utility yard, the vapour recovery skid,
    # the hydrants.
    ya, yb = lay.utility_yard
    for mk in auxiliaries.yard(machine_kit, (ya, yb), ground, False):
        mk.emit()
    for eq, (da, db) in auxiliaries.UNITS.items():
        fa, fb, fh = auxiliaries.FOOTPRINTS[eq]
        pipes.solid(eq, eq, fr, (ya + da, ground + fh / 2, yb + db), (fa, fh, fb))
    va, vb_ = lay.vapour_recovery_at
    for mk in auxiliaries.recovery(machine_kit, (va, ground, vb_), False):
        mk.emit()
    pipes.solid("vapour-recovery", "vapour-recovery", fr, (va, ground + 1.0, vb_ - 2.8), (3.6, 2.0, 8.4))
    auxiliaries.hydrants(machine_kit, lay.hydrants, lambda a, b: ground).emit()

    # Pipe rack between the exchangers and the power block (plants.jes.steelwork), for the
    # working-fluid lines and the cable trays.
    rack_b, rack_h = lay.rack_b, ground + lay.rack_height
    rack_top = rack_h + steelwork.RACK_BEAM / 2
    for mk in steelwork.rack(machine_kit, lay.rack_span, rack_b, ground, lay.rack_height, lay.rack_anchors):
        mk.emit()
    for name, c, size in steelwork.rack_solids(lay.rack_span, rack_b, ground, lay.rack_height):
        pipes.solid(name, "pipe-rack", fr, c, size)

    def on_rack(p, r) -> bool:
        return (lay.rack_span[0] - 1 <= p[0] <= lay.rack_span[1] + 1 and abs(p[2] - rack_b) <= 1.8
                and abs(p[1] - r - rack_top) < 0.02)  # fmt: skip

    # -- brine: wells -> manifold -> vaporizer I -> vaporizer II -> both preheaters -> pumps -> out.
    ri = lay.insulated / 2
    brine_line = dict(style=ALUMINIUM, group=brine, sides=18)
    ma, hb = lay.manifold_a, lay.header_b
    pipes.junction("manifold", fr, (ma, hh, hb))
    for side, k in (("lo", -1), ("hi", 1)):
        pipes.junction(f"manifold-{side}", fr, (ma, hh, hb + k * lay.manifold_pitch))
        pipes.line(
            kit, fr, f"Kollektör ({side})", "brine", f"manifold-{side}", "manifold", radius=0.5, **brine_line
        )
    pipes.junction("reinjection-out", fr, (fa1, hh, lay.reinjection_b))

    def top_of(eq, name):
        return noz[eq][name]

    def from_top(eq, name, lane):
        """Up from a top nozzle, across to a lane, down onto it."""
        a, h, _ = top_of(eq, name)
        rise = max(0.6, 2 * ri + 0.15)  # a short-radius elbow above the flange
        return [(a, h + rise, vb), (a, h + rise, lane), (a, hh, lane)]

    def onto_top(eq, name, lane):
        return list(reversed(from_top(eq, name, lane)))

    lanes = lay.brine_lanes  # supply, vaporizer I -> II, to the preheaters, to the pumps
    pipes.line(kit, fr, "Brine ana hattı", "brine", "manifold", "vaporizer-1.brine_in",
               [(top_of("vaporizer-1", "brine_in")[0], hh, hb), *onto_top("vaporizer-1", "brine_in", hb)[1:]],
               ri, **brine_line)  # fmt: skip
    pipes.line(kit, fr, "Buharlaştırıcı I -> II", "brine", "vaporizer-1.brine_out", "vaporizer-2.brine_in",
               [*from_top("vaporizer-1", "brine_out", lanes[1]), *onto_top("vaporizer-2", "brine_in", lanes[1])],
               ri, **brine_line)  # fmt: skip
    split = (top_of("vaporizer-2", "brine_out")[0], hh, lanes[2])
    pipes.junction("brine-split", fr, split)
    pipes.line(kit, fr, "Buharlaştırıcı II çıkışı", "brine", "vaporizer-2.brine_out", "brine-split",
               from_top("vaporizer-2", "brine_out", lanes[2])[:-1], ri, **brine_line)  # fmt: skip
    for lvl in (1, 2):
        pipes.line(kit, fr, f"Ön ısıtıcı {lvl} girişi", "brine", "brine-split", f"preheater-{lvl}.brine_in",
                   onto_top(f"preheater-{lvl}", "brine_in", lanes[2]), ri, **brine_line)  # fmt: skip
    mix = (top_of("preheater-2", "brine_out")[0], hh, lanes[3])
    pipes.junction("brine-mix", fr, mix)
    pipes.line(kit, fr, "Ön ısıtıcı 1 çıkışı", "brine", "preheater-1.brine_out", "brine-mix",
               from_top("preheater-1", "brine_out", lanes[3]), ri, **brine_line)  # fmt: skip
    pipes.line(kit, fr, "Ön ısıtıcı 2 çıkışı", "brine", "preheater-2.brine_out", "brine-mix",
               from_top("preheater-2", "brine_out", lanes[3])[:-1], ri, **brine_line)  # fmt: skip
    # Suction header +a of the pumps (a branch to each), discharge header over them, then out.
    da = lay.reinjection_pumps[0][0]
    suction_a = da + reinjection.SUCTION_PORT + 0.6
    dh = ground + reinjection.HEADER_H
    suction, discharge = [], []
    for k, (_, pb2) in enumerate(lay.reinjection_pumps):
        suction.append("reinjection-suction" + ("" if k == 0 else f"-{'abc'[k]}"))
        discharge.append(f"reinjection-discharge-{'abc'[k]}")
        pipes.junction(suction[-1], fr, (suction_a, hh, pb2))
        pipes.junction(discharge[-1], fr, (da, dh, pb2))
    pipes.junction("reinjection-discharge", fr, (da, dh, lay.reinjection_b))
    pipes.line(kit, fr, "Reenjeksiyon emme kolektörü", "brine", "brine-mix", suction[0],
               [(suction_a, hh, lanes[3])], ri, **brine_line)  # fmt: skip
    for k in range(1, len(suction)):
        pipes.line(kit, fr, f"Reenjeksiyon emme kolektörü ({'abc'[k]})", "brine", suction[k - 1], suction[k],
                   radius=ri, **brine_line)  # fmt: skip
        pipes.line(kit, fr, f"Reenjeksiyon basma kolektörü ({'abc'[k]})", "brine", discharge[k - 1], discharge[k],
                   radius=ri, **brine_line)  # fmt: skip
    pipes.line(kit, fr, "Reenjeksiyon basma kolektörü (çıkış)", "brine", discharge[-1], "reinjection-discharge",
               radius=ri, **brine_line)  # fmt: skip
    for k, s_ in enumerate(suction):
        eq = f"reinjection-pump-{'abc'[k]}"
        pipes.line(kit, fr, f"Reenjeksiyon pompası {'ABC'[k]} emme", "brine", s_, f"{eq}.suction",
                   radius=reinjection.LINE_R, style=reinjection.DUPLEX, group=brine)  # fmt: skip
        pipes.line(kit, fr, f"Reenjeksiyon pompası {'ABC'[k]} basma", "brine", f"{eq}.discharge", discharge[k],
                   radius=reinjection.LINE_R, style=reinjection.DUPLEX, group=brine)  # fmt: skip
    pipes.line(kit, fr, "Reenjeksiyon çıkışı", "brine", "reinjection-discharge", "reinjection-out",
               [(da, hh, lay.reinjection_b)], ri, **brine_line)  # fmt: skip

    # -- separator steam: the three field lines join over the manifold, run on their own lane south
    # of the brine lanes and drop into vaporizer II from above.
    sh, sr = hh + lay.steam_rise, wells.STEAM_MAIN_R
    for side, k in (("steam-lo", -1), ("steam", 0), ("steam-hi", 1)):
        pipes.junction(side, fr, (ma, sh, hb + k * lay.manifold_pitch))
    steam_line = dict(style=ALUMINIUM, group=brine, sides=16)
    pipes.line(kit, fr, "Buhar kollektörü (hi)", "steam", "steam-hi", "steam", radius=sr, **steam_line)
    pipes.line(kit, fr, "Buhar kollektörü (lo)", "steam", "steam", "steam-lo", radius=sr, **steam_line)
    sa_, sh_, _ = top_of("vaporizer-2", "steam_in")
    over = sh_ + 1.0
    pipes.line(kit, fr, "Seperatör buharı -> Buharlaştırıcı II", "steam", "steam-lo", "vaporizer-2.steam_in",
               [(ma, sh, lay.steam_lane), (ma, hh, lay.steam_lane), (sa_, hh, lay.steam_lane),
                (sa_, over, lay.steam_lane), (sa_, over, vb)], sr, **steam_line)  # fmt: skip

    # -- working fluid: one closed loop per level.
    over = ground + lay.crossing_height  # over the rack, under the canopy's crane runway
    slot_vapour, slot_liquid, slot_makeup = (rack_b + d for d in lay.rack_slots)
    wf = dict(style=PENTANE, sides=14)

    def side_in(eq, name, run_b):
        """Down at `run_b` and into a +b side nozzle."""
        a, h, _ = noz[eq][name]
        return [(a, over, run_b), (a, h, run_b)]

    for lvl in (1, 2):
        grp, cgrp = levels[lvl]
        vap, pre = f"vaporizer-{lvl}", f"preheater-{lvl}"
        va = noz[vap]["vapour"][0]
        tin = fr.local(pipes.ports[f"turbine-{lvl}.inlet"].at)
        y_vap = rack_top + machine.INLET_R  # resting on the rack beams
        pipes.line(kit, fr, f"Kademe {lvl} buhar hattı", "pentane-vapour", f"{vap}.vapour", f"turbine-{lvl}.inlet",
                   [(va, over, vb), (va, over, slot_vapour), (va, y_vap, slot_vapour), (tin[0], y_vap, slot_vapour),
                    (tin[0], over, slot_vapour), (tin[0], over, pb_)], machine.INLET_R, group=grp, **wf)  # fmt: skip
        # Preheater outlet -> vaporizer inlet along a low lane on the +b side.
        lane = vb + 3.5
        pa1, ph1, pb1 = noz[pre]["wf_out"]
        va1, vh1, vb1 = noz[vap]["wf_in"]
        towards = math.copysign(1.0, va1 - pa1)
        pipes.line(kit, fr, f"Kademe {lvl} ön ısıtıcı -> buharlaştırıcı", "pentane-liquid", f"{pre}.wf_out",
                   f"{vap}.wf_in", [(pa1, ph1, lane), (va1 - towards * 1.5, ph1, lane), (va1, vh1, lane)], 0.2,
                   group=grp, **wf)  # fmt: skip
        # Condensate: bank drain down outside the bank, into its tank; tank -> both feed pumps.
        ra, drain = receiver_at[lvl]
        cin = fr.local(pipes.ports[f"receiver-{lvl}.in"].at)
        pipes.line(kit, fr, f"Kondensat {lvl}", "pentane-liquid", f"condenser-{lvl}.drain", f"receiver-{lvl}.in",
                   [(drain[0], drain[1], lay.condenser_b - 0.6), (drain[0], cin[1] + 0.6, lay.condenser_b - 0.6),
                    (drain[0], cin[1] + 0.6, rb)], 0.12, group=cgrp, **wf)  # fmt: skip
        pa_a, pa_b = lay.feed_pumps[lvl - 1]
        low = ground + 0.45
        header_b = lay.feed_pump_b + 1.6
        pipes.junction(f"feed-suction-{lvl}", fr, (pa_a, low, header_b))
        pipes.line(kit, fr, f"Besleme emme {lvl}", "pentane-liquid", f"receiver-{lvl}.out", f"feed-suction-{lvl}",
                   [(ra, low, rb), (ra, low, header_b)], 0.15, group=grp, **wf)  # fmt: skip
        pipes.line(kit, fr, f"Besleme pompası {lvl}a emme", "pentane-liquid", f"feed-suction-{lvl}",
                   f"feed-pump-{lvl}a.suction", [(pa_a, ground + SUCTION_H, header_b)], 0.15, group=grp, **wf)  # fmt: skip
        pipes.line(kit, fr, f"Besleme pompası {lvl}b emme", "pentane-liquid", f"feed-suction-{lvl}",
                   f"feed-pump-{lvl}b.suction", [(pa_b, low, header_b), (pa_b, ground + SUCTION_H, header_b)], 0.15,
                   group=grp, **wf)  # fmt: skip
        discharge_b = lay.feed_pump_b - 1.4
        pipes.junction(f"feed-discharge-{lvl}", fr, (pa_b, ground + DISCHARGE_H, discharge_b))
        pipes.line(kit, fr, f"Besleme pompası {lvl}a basma", "pentane-liquid", f"feed-pump-{lvl}a.discharge",
                   f"feed-discharge-{lvl}", [(pa_a, ground + DISCHARGE_H, discharge_b)], 0.12, group=grp, **wf)  # fmt: skip
        pipes.line(kit, fr, f"Besleme pompası {lvl}b basma", "pentane-liquid", f"feed-pump-{lvl}b.discharge",
                   f"feed-discharge-{lvl}", radius=0.12, group=grp, **wf)  # fmt: skip
        riser = lay.feed_risers[lvl - 1]
        wi = noz[pre]["wf_in"]
        drop_b = wi[2] + 1.0
        if lvl == 1:
            # Feed -> recuperator (cold side) -> preheater I, over the rack.
            ci = fr.local(pipes.ports["recuperator-1.cold_in"].at)
            co = fr.local(pipes.ports["recuperator-1.cold_out"].at)
            pipes.line(kit, fr, "Kademe 1 besleme", "pentane-liquid", "feed-discharge-1", "recuperator-1.cold_in",
                       [(riser, ground + DISCHARGE_H, discharge_b), (riser, over, discharge_b), (ci[0], over, discharge_b),
                        (ci[0], over, pb_)], 0.2, group=grp, **wf)  # fmt: skip
            y_liq = rack_top + 0.2
            pipes.line(kit, fr, "Reküperatör -> ön ısıtıcı 1", "pentane-liquid", "recuperator-1.cold_out",
                       "preheater-1.wf_in", [(co[0], over, pb_), (co[0], over, slot_liquid), (co[0], y_liq, slot_liquid),
                                             (wi[0], y_liq, slot_liquid), (wi[0], over, slot_liquid),
                                             *side_in(pre, "wf_in", drop_b)], 0.2, group=grp, **wf)  # fmt: skip
            # Turbine I exhaust -> recuperator (hot side) -> condenser 1.
            pipes.line(kit, fr, "Türbin 1 egzozu", "pentane-vapour", "turbine-1.exhaust", "recuperator-1.hot_in",
                       radius=machine.TURBINES[0].exhaust_r, style=VESSEL, group=grp, sides=24)  # fmt: skip
            inlet = fr.local(pipes.ports["condenser-1.inlet"].at)
            da_ = lay.recuperator_a - rec.length / 2 - 4.0
            pipes.line(kit, fr, "Reküperatör -> kondenser 1", "pentane-vapour", "recuperator-1.hot_out",
                       "condenser-1.inlet", [(da_, exhaust_h, pb_), (da_, inlet[1], pb_), (da_, inlet[1], lay.duct_b),
                                             (inlet[0] - 4.5, inlet[1], lay.duct_b), (inlet[0] - 4.5, inlet[1], inlet[2])],
                       machine.TURBINES[0].exhaust_r, style=VESSEL, group=grp, sides=24)  # fmt: skip
        else:
            pipes.line(kit, fr, "Kademe 2 besleme", "pentane-liquid", "feed-discharge-2", "preheater-2.wf_in",
                       [(riser, ground + DISCHARGE_H, discharge_b), (riser, over, discharge_b), (riser, over, drop_b),
                        *side_in(pre, "wf_in", drop_b)], 0.2, group=grp, **wf)  # fmt: skip
            inlet = fr.local(pipes.ports["condenser-2.inlet"].at)
            pipes.line(kit, fr, "Türbin 2 egzozu", "pentane-vapour", "turbine-2.exhaust", "condenser-2.inlet",
                       [(inlet[0], exhaust_h, pb_), (inlet[0], exhaust_h, lay.duct_b - 2.0),
                        (inlet[0], inlet[1], lay.duct_b - 2.0)], machine.TURBINES[1].exhaust_r, style=VESSEL, group=grp, sides=24)  # fmt: skip

    # n-pentane make-up: tank -> rack -> both condensate tanks; filled from the truck point.
    mk = dict(style=PENTANE, sides=10)
    y_mk = rack_top + 0.08
    m1, m2 = fr.local(pipes.ports["receiver-1.makeup"].at), fr.local(pipes.ports["receiver-2.makeup"].at)
    t_mk = fr.local(pipes.ports["pentane-tank.makeup"].at)
    mk_over = ground + lay.crossing_height + 0.4  # over the vapour lines, under the crane runway
    pipes.junction("makeup", fr, (m2[0], y_mk, slot_makeup))
    pipes.line(kit, fr, "n-Pentan takviye hattı", "pentane-liquid", "pentane-tank.makeup", "makeup",
               [(t_mk[0], mk_over, tb), (t_mk[0], mk_over, slot_makeup), (t_mk[0], y_mk, slot_makeup)], 0.08, **mk)  # fmt: skip
    pipes.line(kit, fr, "Takviye -> kondensat tankı 2", "pentane-liquid", "makeup", "receiver-2.makeup",
               [(m2[0], mk_over, slot_makeup), (m2[0], mk_over, m2[2])], 0.08, **mk)  # fmt: skip
    pipes.line(kit, fr, "Takviye -> kondensat tankı 1", "pentane-liquid", "makeup", "receiver-1.makeup",
               [(m1[0], y_mk, slot_makeup), (m1[0], mk_over, slot_makeup), (m1[0], mk_over, m1[2])], 0.08, **mk)  # fmt: skip
    f_ = fr.local(pipes.ports["pentane-tank.fill"].at)
    pipes.line(kit, fr, "n-Pentan dolum hattı", "pentane-liquid", "fill-point.out", "pentane-tank.fill",
               [(f_[0], fill[1], tb)], 0.06, **mk)  # fmt: skip

    # Posts under every run off the ground that is not on the rack.
    pipes.supports(kit, fr, ground, rested=on_rack)
    runs = []  # guides under the runs that lie on the rack
    for line in [ln for ln in pipes.lines if ln.frame is fr]:
        for p0, p1 in zip(line.local, line.local[1:], strict=False):
            if abs(p0[1] - p1[1]) < 1e-6 and abs(p0[2] - p1[2]) < 1e-6 and on_rack((p0 + p1) / 2, line.radius):
                runs.append((float(p0[0]), float(p1[0]), float(p0[2]), line.radius))
    steelwork.guides(machine_kit, runs, lay.rack_span, rack_b, rack_top).emit()
    anchors["brine-1"] = world(-60.0, ground + 12.0, vb)

    # Control building and workshop by the gate.
    from ..res.structures import _building

    _building(
        kit, ground, -60.0, -36.0, fb0 + 8.0, fb0 + 18.0, kit.group("meter-1", {"equipmentId": "meter-1"})
    )
    kit.emit()
    anchors["meter-1"] = world(-48.0, ground + 9.0, fb0 + 13.0)
    anchors["gate"] = world(fa0 + 30.0, ground, fb0)
    return anchors


# -- wells and pipelines -----------------------------------------------------------------------
def wellhead(g: Gltf, lay: Layout, name: str, eq: str, origin, heading: float, ground: float,
             pipes: Piping | None = None, tag: str | None = None, separator: bool = True) -> dict:  # fmt: skip
    """A well pad (`wells`): the cellar and the wellhead; on a producer the separator, its vent
    silencer and the inhibitor skid; every line on its ports (`tag`.*). Returns the label anchor."""
    pipes = pipes if pipes is not None else Piping()
    tag = tag or eq
    fr = Frame(origin, heading)

    def make(part: str) -> Kit:
        return Kit(g, part, origin, heading, ground)

    wells.ex.materials(g)
    oh = ground + lay.pipe_height + lay.insulated / 2
    kits, ends, _ = wells.tree(make, eq, tag, ground, separator, False, name, wing_h=oh)
    kits += wells.rtu(make, eq, tag, ground, name)
    kit = Kit(g, name, origin, heading, ground, extras={"equipmentId": eq})
    pipes.solid("Kuyu başı", tag, fr, (0.0, ground + 1.5, 0.0), (1.0, 3.0, 1.0))
    bore = ends["bore"]
    pipes.port(f"{tag}.bore", tag, fr, bore, "source" if separator else "sink")
    pipes.junction(f"{tag}.outlet", fr, (14.0, oh, 0.0))
    if separator:
        s_kits, s_ends = wells.separator(make, eq, tag, ground, False, name)
        m_kits, muffler = wells.silencer(make, eq, tag, ground, name)
        i_kits, i_ends = wells.inhibitor_skid(make, eq, tag, ground, name)
        kits += s_kits + m_kits + i_kits
        sx, sep = wells.SEP_X, f"{tag}-separator"
        for key in ("in", "brine", "steam"):
            pipes.port(f"{sep}.{key}", sep, fr, s_ends[key])
        pipes.flow(f"{sep}.in", f"{sep}.brine")
        pipes.flow(f"{sep}.in", f"{sep}.steam")
        top = wells.SEP_BOTTOM + wells.SEP_SHELL + wells.SEP_R
        pipes.solid("Seperatör", sep, fr, (sx, ground + top / 2, 0.0), (2.4, top, 2.4))
        pipes.line(kit, fr, f"{name} akış hattı", "two-phase", f"{tag}.bore", f"{sep}.in",
                   [(5.6, bore[1], 0.0), (5.6, s_ends["in"][1], 0.0)], wells.WING, style=STEEL)  # fmt: skip
        pipes.line(kit, fr, f"{name} brine çıkışı", "brine", f"{sep}.brine", f"{tag}.outlet",
                   [(sx, oh, 0.0)], lay.insulated / 2, style=ALUMINIUM, sides=18)  # fmt: skip
        wells.control_valve(kit, (10.8, oh, 0.0), (1.0, 0.0, 0.0), 0.3, "")  # separator level valve
        sa, sb = wells.SILENCER
        pipes.port(f"{tag}.silencer", f"{tag}-silencer", fr, muffler, "sink")
        pipes.solid("Susturucu", f"{tag}-silencer", fr, (sa, ground + 2.15, sb), (4.6, 4.3, 4.6))
        # The steam goes to the plant (vaporizer II) on its own field line over the brine line; the
        # silencer is its vent branch (start-up, tests, upsets) behind the pressure valve.
        steam_h = ground + wells.STEAM_H
        pipes.junction(f"{tag}.steam_tee", fr, (sx, steam_h, 0.0))
        pipes.junction(f"{tag}.steam_outlet", fr, (14.0, oh + lay.steam_rise, 0.0))
        pipes.line(kit, fr, f"{name} buhar çıkışı", "steam", f"{sep}.steam", f"{tag}.steam_tee", radius=0.18,
                   style=STEEL)  # fmt: skip
        pipes.line(kit, fr, f"{name} buhar tahliyesi", "steam", f"{tag}.steam_tee", f"{tag}.silencer",
                   [(sx, steam_h, sb)], 0.18, style=STEEL)  # fmt: skip
        wells.control_valve(kit, (sx, steam_h, 5.0), (0.0, 0.0, 1.0), 0.18, "")  # vent valve
        pipes.line(kit, fr, f"{name} buhar hattı", "steam", f"{tag}.steam_tee", f"{tag}.steam_outlet",
                   wells.steam_route(steam_h, oh + lay.steam_rise), wells.STEAM_R, style=ALUMINIUM,
                   sides=14)  # fmt: skip
        # Scale inhibitor: tank and dosing pump, the capillary into the tree cap.
        dose = f"{tag}-inhibitor"
        pipes.port(f"{dose}.tank", f"{dose}-tank", fr, i_ends["tank"])
        pipes.port(f"{dose}.in", dose, fr, i_ends["in"])
        pipes.port(f"{dose}.out", dose, fr, i_ends["out"])
        pipes.port(f"{tag}.injection", tag, fr, ends["injection"], "sink")
        pipes.flow(f"{dose}.in", f"{dose}.out")
        ka, kb = wells.SKID
        pipes.solid("İnhibitör ünitesi", dose, fr, (ka - 0.6, ground + 1.25, kb), (3.6, 2.5, 1.8))
        pipes.line(kit, fr, f"{name} inhibitör emme", "inhibitor", f"{dose}.tank", f"{dose}.in", radius=0.03,
                   style=STEEL, supported=False)  # fmt: skip
        route = wells.inhibitor_route(i_ends["out"], ends["injection"], ground)
        pipes.line(kit, fr, f"{name} inhibitör hattı", "inhibitor", f"{dose}.out", f"{tag}.injection", route[1:-1],
                   0.03, style=STEEL, supported=False)  # fmt: skip
    else:
        pipes.line(kit, fr, f"{name} giriş", "brine", f"{tag}.outlet", f"{tag}.bore",
                   [], 0.3, style=ALUMINIUM, sides=18)  # fmt: skip  the wing sits on the line's axis
    half = 7.0
    parts.fence(
        kit,
        [(-half, -half), (half - 3, -half), (half - 3, half), (-half, half)],
        ground,
        height=1.8,
        gate=(1, half, 3.0),
    )
    def on_separator(p, r) -> bool:  # the steam line's turn over the separator rests on its bracket
        return separator and math.hypot(p[0] - wells.SEP_X, p[2]) <= wells.SEP_R + 1.2

    pipes.supports(kit, fr, ground, rested=on_separator)
    for k in kits:
        k.emit()
    kit.emit()
    return {"top": (origin[0], ground + 14.0, origin[1])}


def pipeline(g: Gltf, lay: Layout, name: str, eq: str, route, ground_at, pipes: Piping | None = None,
             src: str | None = None, dst: str | None = None, loops: float = 160.0, rise: float = 0.0,
             radius: float | None = None, fluid: str = "brine") -> None:  # fmt: skip
    """An insulated line on supports along `route` (scene x, z), with horizontal expansion loops;
    it starts on port `src` and ends on port `dst` (scene). A line `rise` m over the brine line
    (the separator steam) follows it in plan and rides on portals over its supports."""
    r = lay.insulated / 2 if radius is None else radius
    kit = Kit(g, name, (0.0, 0.0), 0.0, 0.0, extras={"equipmentId": eq})
    pts = []
    route = [np.asarray(p, dtype=float) for p in route]
    for p0, p1 in zip(route, route[1:], strict=False):
        d = p1 - p0
        length = float(np.linalg.norm(d))
        u = d / max(length, 1e-9)
        nrm = np.array([-u[1], u[0]])
        stations = [0.0]
        k = loops
        while k < length - 40.0:  # a loop: out 10 m to the side, 8 m along, back
            stations += [k - 4.0, ("loop", k)]
            k += loops
        for st in stations:
            if isinstance(st, tuple):
                k = st[1]
                for along, side in ((-4.0, 10.0), (4.0, 10.0), (4.0, 0.0)):
                    pts.append(p0 + u * (k + along) + nrm * side)
            else:
                pts.append(p0 + u * st)
    pts.append(route[-1])
    # Heights: the pipe axis 1 m over the ground, sampled every support.
    dense = [pts[0]]
    for p0, p1 in zip(pts, pts[1:], strict=False):
        n = max(1, int(np.linalg.norm(p1 - p0) // lay.support_spacing))
        dense += [p0 + (p1 - p0) * (k / n) for k in range(1, n + 1)]
    ys = [float(ground_at(*p)) + lay.pipe_height + lay.insulated / 2 + rise for p in dense]
    path = [(float(p[0]), y, float(p[1])) for p, y in zip(dense, ys, strict=True)]
    if pipes is not None and src is not None and dst is not None:
        # The ends sit on the pads, levelled: the line meets its ports exactly.
        for k, port in ((0, src), (-1, dst)):
            at = pipes.ports[port].at
            if math.hypot(at[0] - path[k][0], at[2] - path[k][2]) > 1e-6 or abs(at[1] - path[k][1]) > 0.05:
                raise ValueError(f"{name}: route does not start or end on {port}")
            path[k] = tuple(float(v) for v in at)
        pipes.record(SCENE, name, fluid, src, dst, path, r)
    bent = elbow_path(path, r)
    kit.tube(bent, [r] * len(bent), **ALUMINIUM, sides=16)
    for k, ((x, y, z), p) in enumerate(zip(path[1:-1], dense[1:-1], strict=False), start=1):
        gy = float(ground_at(*p))
        if rise:  # a portal astride the brine line's support: two posts and a cross beam
            u = np.asarray(path[k + 1], float) - np.asarray(path[k - 1], float)
            u = np.array([u[0], u[2]]) / max(math.hypot(u[0], u[2]), 1e-9)
            n = np.array([-u[1], u[0]]) * 0.8
            top = y - r - 0.06
            for s in (-1.0, 1.0):
                fx, fz = x + s * n[0], z + s * n[1]
                kit.block((fx, gy + 0.1, fz), (0.45, 0.3, 0.45), "formed_concrete", chamfer=0.02)
                kit.cylinder((fx, gy + 0.2, fz), (fx, top, fz), 0.07, **STEEL, sides=6)
            kit.beam((x - n[0], top, z - n[1]), (x + n[0], top, z + n[1]), 0.12, 0.12, **STEEL)
            continue
        kit.block((x, gy + 0.1, z), (0.7, 0.35, 0.7), "formed_concrete", chamfer=0.02)
        kit.cylinder((x, gy + 0.25, z), (x, y - lay.insulated / 2, z), 0.1, **STEEL, sides=6)
        kit.block((x, y - lay.insulated / 2 - 0.08, z), (0.3, 0.16, 1.1), **STEEL, chamfer=0.005)
    kit.emit()
