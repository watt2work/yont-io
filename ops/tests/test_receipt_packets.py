import json
import os
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch


class ReceiptPacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        relay = Path(__file__).resolve().parents[1] / "relay.py"
        with (
            patch.dict(os.environ, YONT_IO_DATABASE_URL="test", EDGE_PKI="test"),
            patch.object(sys, "argv", [str(relay), "ingest"]),
        ):
            module = runpy.run_path(str(relay))
            cls.pack = staticmethod(module["receipt_packets"])
            cls.dispatch = staticmethod(module["dispatch"])

    def test_200_receipts_fit_and_round_trip(self):
        rows = [
            dict(
                site_id="hes-a",
                source="pg-report",
                epoch="test",
                record_id="ölçüm🧪" * 25 + str(i),
                revision=1,
                digest="a" * 64,
                result="accepted",
            )
            for i in range(200)
        ]
        packets = list(self.pack(rows))
        self.assertGreater(len(packets), 1)
        self.assertTrue(all(len(packet) <= 8192 for packet in packets))
        unpacked = []
        for packet in packets:
            body = json.loads(packet)
            unpacked.extend(body.get("receipts", [body]))
        self.assertEqual(unpacked, rows)

    def test_partial_puback_keeps_entire_batch_pending_for_retry(self):
        rows = [
            dict(
                tuple_id=f"(0,{i})",
                site_id="hes-a",
                source="pg-report",
                record_id="x" * 240 + str(i),
                revision=1,
                digest="f" * 64,
                epoch="r",
                result="accepted",
            )
            for i in range(200)
        ]
        db = MagicMock()

        def execute(query, args):
            assert len(args) > 0
            reply = MagicMock()
            if "SELECT ctid" in query:
                reply.fetchall.return_value = [dict(r) for r in rows]
            return reply

        db.execute.side_effect = execute
        factory = MagicMock()
        factory.return_value.__enter__.return_value = db
        acks = {}
        client = MagicMock()
        negative_packet = 2
        serial = 0

        def publish(topic, payload, **kwargs):
            nonlocal serial
            serial += 1
            self.assertLessEqual(len(payload), 8192)
            self.assertEqual(kwargs["qos"], 1)
            info = MagicMock(mid=serial)
            info.is_published.return_value = True
            acks[serial] = MagicMock(is_failure=serial == negative_packet)
            return info

        client.publish.side_effect = publish
        with patch.dict(self.dispatch.__globals__, connect=factory, PUBACK=acks):
            with self.assertRaisesRegex(RuntimeError, "broker refused"):
                self.dispatch(client)
            self.assertFalse(
                any("UPDATE measurement_receipts" in call.args[0] for call in db.execute.call_args_list)
            )
            self.assertTrue(self.dispatch(client))
            updates = [
                call for call in db.execute.call_args_list if "UPDATE measurement_receipts" in call.args[0]
            ]
            self.assertEqual(len(updates), 1)
            self.assertEqual(updates[0].args[1][0], [r["tuple_id"] for r in rows])

    def test_single_empty_and_oversize(self):
        self.assertEqual(list(self.pack([])), [])
        self.assertEqual(json.loads(next(self.pack([{"result": "duplicate"}]))), {"result": "duplicate"})
        with self.assertRaises(ValueError):
            list(self.pack([{"record_id": "a" * 8192}]))
