# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["asyncua==2.1.0"]
# ///
"""Isolated, read-only OPC UA history fixture with explicit source timestamps."""

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from asyncua import Server, ua
from asyncua.ua.ua_binary import struct_from_binary


class ReportingReads:
    def __init__(self, namespace):
        self.power = ua.NodeId("GeneratorPower", namespace)
        self.current = {ua.NodeId(2255, 0), self.power, ua.NodeId("SealedHistory", namespace)}

    def check_validity(self, user, action_type, body):
        if action_type == ua.NodeId(ua.ObjectIds.ReadRequest_Encoding_DefaultBinary):
            request = struct_from_binary(ua.ReadParameters, body.copy())
            return all(node.NodeId in self.current for node in request.NodesToRead)
        if action_type == ua.NodeId(ua.ObjectIds.HistoryReadRequest_Encoding_DefaultBinary):
            request = struct_from_binary(ua.HistoryReadParameters, body.copy())
            return all(node.NodeId == self.power for node in request.NodesToRead)
        return False


async def secure_policy(server, rules):
    from asyncua.common.utils import ServiceError
    from asyncua.crypto.validator import CertificateValidator, CertificateValidatorOptions
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    keys = Path(os.environ["EDGE_PKI"]) / "source"
    await server.set_application_uri("urn:yont-io:synthetic:report-server")
    await server.load_certificate(keys / "opc-server.crt", format="pem")
    await server.load_private_key(keys / "opc-server.key", format="pem")
    reader = x509.load_pem_x509_certificate((keys / "opc-reader.crt").read_bytes())
    validator = CertificateValidator(
        CertificateValidatorOptions.EXT_VALIDATION | CertificateValidatorOptions.PEER_CLIENT
    )

    async def validate(cert, description):
        if cert.fingerprint(hashes.SHA256()) != reader.fingerprint(hashes.SHA256()):
            raise ServiceError(ua.StatusCodes.BadCertificateUntrusted)
        await validator.validate(cert, description)

    server.set_certificate_validator(validate)
    server.set_security_policy([ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt], rules)


async def main():
    server = Server()
    await server.init()
    server.set_endpoint(os.environ.get("FIXTURE_ENDPOINT", "opc.tcp://127.0.0.1:54840/yont_io/"))
    ns = await server.register_namespace("urn:yont-io:synthetic:power")
    if os.getenv("EDGE_SOURCE_PROFILE") == "tls":
        await secure_policy(server, ReportingReads(ns))
    else:
        if server.endpoint.hostname != "127.0.0.1":
            raise ValueError("plaintext OPC UA fixture requires loopback")
        server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    power = await server.nodes.objects.add_variable(
        ua.NodeId("GeneratorPower", ns), "GeneratorPower", 48000.0
    )
    sealed = await server.nodes.objects.add_variable(ua.NodeId("SealedHistory", ns), "SealedHistory", "")
    # The history is frozen after startup. All client access is read-only.
    async with server:
        history = server.iserver.history_manager.storage
        await server.historize_node_data_change(power, period=None, count=0)
        flags = await power.read_attribute(ua.AttributeIds.AccessLevel)
        assert flags.Value.Value & ua.AccessLevel.HistoryRead.mask
        for minute, value in enumerate([48000.0, 48100.0]):
            stamp = datetime(2026, 11, 26, 10, tzinfo=UTC) + timedelta(minutes=minute)
            sample = ua.DataValue(
                ua.Variant(value, ua.VariantType.Double), SourceTimestamp=stamp, ServerTimestamp=stamp
            )
            await history.save_node_value(power.nodeid, sample)
        await sealed.write_value(
            json.dumps(
                {
                    "epoch": "fixture-v1",
                    "generation": "synthetic-power-v1",
                    "start": "2026-11-26T09:00:00Z",
                    "end": "2026-11-26T11:00:00Z",
                }
            )
        )
        print("Synthetic read-only OPC UA history ready", flush=True)
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
