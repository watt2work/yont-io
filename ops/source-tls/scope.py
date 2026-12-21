"""Verify the authenticated reporting reader can read only the configured OPC UA nodes."""

import asyncio
import json
import os
from pathlib import Path

from asyncua import Client, ua
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256


async def verify():
    pki = Path(os.environ["EDGE_OPCUA_PKI"])
    client = Client(os.environ["EDGE_OPCUA_ENDPOINT"])
    endpoints = await client.connect_and_get_server_endpoints()
    assert [(e.SecurityMode, e.SecurityPolicyUri) for e in endpoints] == [
        (ua.MessageSecurityMode.SignAndEncrypt, SecurityPolicyBasic256Sha256.URI)
    ]
    client.application_uri = "urn:yont-io:synthetic:reader"
    (server_cert,) = (pki / "trusted").glob("CN=opc-server *.der")
    await client.set_security(
        SecurityPolicyBasic256Sha256,
        pki / "client.der",
        pki / "private.pem",
        server_certificate=server_cert,
        mode=ua.MessageSecurityMode.SignAndEncrypt,
    )
    async with client:
        ns = await client.get_namespace_index("urn:yont-io:synthetic:power")
        power = client.get_node(ua.NodeId("GeneratorPower", ns))
        before = await power.read_value()
        for action in (client.get_node(ua.NodeId(2258, 0)).read_value, lambda: power.write_value(before)):
            try:
                await action()
            except ua.UaStatusCodeError as exc:
                assert exc.code == ua.StatusCodes.BadUserAccessDenied
            else:
                raise AssertionError("operation outside reporting permissions accepted")
        assert await power.read_value() == before
    print(json.dumps({"secure_endpoint_only": True, "foreign_node_read_denied": True, "write_denied": True}))


if __name__ == "__main__":
    asyncio.run(verify())
