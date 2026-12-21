"""Every measurement role named on a thermal case can be traced to historian channels."""

from yont_io.anomaly_library import cases_for


def test_every_bilingual_source_role_has_concrete_displayed_channels():
    from yont_io.cfb_coverage import signal_groups
    from yont_io.cfb_models import case_display_channels, channel_inventory

    catalog = {c['tag']:c for c in channel_inventory()}
    cards = cases_for('cfb')
    for card in cards:
        case_id = card['id']
        groups = signal_groups(case_id)
        assert [g['tr'] for g in groups] == card['tr']['signals']
        assert [g['en'] for g in groups] == card['en']['signals']
        available = set(case_display_channels(case_id))
        for group in groups:
            assert group['tags'] and len(set(group['tags'])) == len(group['tags'])
            for tag in group['tags']:
                assert tag in available, (case_id, group['en'], tag)
                assert case_id in catalog[tag]['cases'] and catalog[tag]['unit']
    flow = next(g for g in signal_groups('TC-11') if g['en'] == 'Boiler feedwater and steam flows')
    assert set(flow['tags']) == {
        'cfb_boiler_feed_flow', 'cfb_spray_water_flow', 'cfb_boiler_steam_flow', 'cfb_boiler_steam_balance_residual',
    }
    bearings = next(g for g in signal_groups('TC-05') if g['en'] == 'Winding and bearing temperature')
    assert set(bearings['tags']) == {'cfb_fgd_winding_temp','cfb_fgd_bearing_temp_de','cfb_fgd_bearing_temp_nde'}
