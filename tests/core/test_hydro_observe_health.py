from pathlib import Path

import httpx
import pytest


def test_grafana_requests_pass_scope_check_and_drop_portal_credentials(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / 'ops/demo'))
    from hosted import gateway_config

    hes = 'http://127.0.0.1:18141'
    plain = gateway_config(8000, 'localhost:18140', {'demo-hes': hes})
    configured = gateway_config(8000, 'localhost:18140', {'demo-hes': hes}, hydro_monitor=hes)
    assert '/hydro-observe' not in plain
    assert configured.index(f'forward_auth {hes}') < configured.index('reverse_proxy hydro-grafana:3000')
    assert 'uri /api/v1/hydro-monitor/access?site_id=demo-hes&equipment_id=generator-1' in configured
    assert 'header_up -Cookie' in configured and 'header_up -Authorization' in configured
    assert 'bind {$YONT_IO_HYDRO_METRICS_BIND}' in configured
    assert 'header_up X-YONT-IO-Proxy-Token {env.YONT_IO_HYDRO_METRICS_TOKEN}' in configured


def probe(monkeypatch, *, stamp=1000, omit=False, dashboard=True, missing_tag=False, previous_rule=False, previous_panels=False):
    from yont_io import hydro_observe_health as health
    from yont_io.hydro_stream_models import channel_inventory, reference_model

    def response(request):
        if request.url.path.endswith('/api/dashboards/uid/yont-io-hydro-ml'):
            names = ('decision', 'trip_timestamp_seconds', 'critical_group')
            panels = [] if previous_panels else [
                {'targets': [{'expr': f'yont_io_hydro_monitor_first_out_{name}', 'datasource': {'uid': 'hydro-prom'}}]}
                for name in names
            ]
            return httpx.Response(200, json={'dashboard': {
                'uid': 'yont-io-hydro-ml' if dashboard else 'other', 'panels': panels,
            }})
        assert request.url.path.endswith('/api/datasources/proxy/uid/hydro-prom/api/v1/query')
        if 'yont_io_hydro_monitor_measurement' in request.url.params['query']:
            channels = channel_inventory()[1 if missing_tag else 0:]
            return httpx.Response(200, json={'status': 'success', 'data': {'resultType': 'vector', 'result': [
                {'metric': {'tag': channel['tag'], 'unit': channel['unit']}, 'value': [1000, '1']} for channel in channels
            ]}})
        assert 'yont_io_hydro_monitor_regime' in request.url.params['query']
        version = reference_model('C16', cadence_seconds=15)['version']
        assert f'case_id="C16",version="{version}"' in request.url.params['query']
        samples = [{'metric': {'case_id': f'C{i:02}'}, 'value': [1000, str(stamp)]}
                   for i in range(1, 17 if omit else 18) if not (previous_rule and i == 16)]
        return httpx.Response(200, json={'status': 'success', 'data': {'resultType': 'vector', 'result': samples}})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        return health.probe(client, 1000)


def test_monitor_health_needs_dashboard_and_fresh_real_pipeline_samples(monkeypatch):
    from yont_io.hydro_stream_models import reference_model

    version = reference_model('C16', cadence_seconds=15)['version']
    assert probe(monkeypatch) == {'status': 'ready', 'source': 'synthetic', 'cases': 17,
                                  'clustered_models': 15, 'channels': 60, 'extension_channels': 51, 'source_time': 1000,
                                  'first_out_schema': 2, 'first_out_version': version}
    for kwargs in ({'stamp': 500}, {'stamp': 1100}, {'omit': True}, {'dashboard': False}, {'missing_tag': True},
                   {'previous_rule': True}, {'previous_panels': True}):
        with pytest.raises(ValueError):
            probe(monkeypatch, **kwargs)
